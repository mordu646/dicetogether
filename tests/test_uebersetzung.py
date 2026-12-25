"""Findet fehlende englische Texte: Servermeldungen (meldungen_en.py), Skripte (tr) und HTML (data-en).
Regeln und Wortliste: UEBERSETZEN.md."""
import ast
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from dicetogether import meldungen_en, regeln

from conftest import anmelden

PAKET = Path(regeln.__file__).parent
STATISCH = PAKET / "statisch"

# Noch deutsche Skripte. Fertig übersetzt → hier streichen, ab dann wacht der Test darüber.
NOCH_DEUTSCH = {"archiv.js", "erzaehlung.js", "figur.js", "galerie.js", "proben.js", "tisch.js", "wiki.js", "zusatz.js"}


# ---------------------------------------------------------------- Servermeldungen

def _vorlagen(n) -> list[str]:
    """Mögliche Texte eines Ausdrucks, eingesetzte Werte als {}"""
    if isinstance(n, ast.Constant) and isinstance(n.value, str):
        return [n.value]
    if isinstance(n, ast.JoinedStr):
        return ["".join(t.value if isinstance(t, ast.Constant) else "{}" for t in n.values)]
    if isinstance(n, ast.IfExp):
        return _vorlagen(n.body) + _vorlagen(n.orelse)
    if isinstance(n, ast.BoolOp):
        return [t for w in n.values for t in _vorlagen(w)]
    if isinstance(n, ast.BinOp):
        return [a + b for a in _vorlagen(n.left) or ["{}"] for b in _vorlagen(n.right) or ["{}"]]
    return []


def _servermeldungen() -> set[str]:
    """Alles, was als Fehlermeldung im Browser landen kann"""
    gefunden = set()
    for datei in PAKET.glob("*.py"):
        for n in ast.walk(ast.parse(datei.read_text(encoding="utf-8"))):
            if not isinstance(n, ast.Call) or not isinstance(n.func, ast.Name):
                continue
            name = n.func.id
            if name in ("fehler", "Ungueltig", "Verboten", "SpielleiterFehler") or \
                    name == "ValueError" and datei.name in ("app.py", "regeln.py"):  # sonst nur fürs Server-Log
                gefunden.update(t for a in n.args[:1] for t in _vorlagen(a))
            elif name == "_nur":
                gefunden.update(_vorlagen(n.args[1]))
    return gefunden - {"Ollama: {}"}  # Text von Ollama selbst


def test_jede_servermeldung_hat_einen_englischen_text():
    im_code = _servermeldungen()
    assert len(im_code) > 150  # die Suche selbst funktioniert noch
    assert not sorted(im_code - set(meldungen_en.MELDUNGEN)), "in meldungen_en.py ergänzen"
    assert not sorted(set(meldungen_en.MELDUNGEN) - im_code), "gibt es im Code nicht mehr – streichen"


def test_platzhalter_der_meldungen_passen():
    for de, en in meldungen_en.MELDUNGEN.items():
        nummern = {int(x) for x in re.findall(r"\{(\d+)(?::t)?\}", en)}
        assert nummern <= set(range(de.count("{}"))), de
        assert en.count("{") == len(re.findall(r"\{\d+(?::t)?\}", en)), de


@pytest.fixture
def englisch_an():
    marke = meldungen_en.SPRACHE.set("en")
    yield
    meldungen_en.SPRACHE.reset(marke)


@pytest.mark.parametrize("de,en", [
    ("Das Passwort ist zu lang.", "The password is too long."),
    ("Ganger ist ausgeschaltet.", "Ganger is out of action."),
    ("Ganger ist schon ausgeschaltet.", "Ganger is already out of action."),
    ("Für Stufe 3 braucht Kira 6 EP – es sind erst 4.", "Kira needs 6 XP for level 3 – so far it's 4."),
    ("Auf Stufe 1 geht Schießen höchstens bis 1.", "At level 1, Shoot can go up to 1 at most."),
    ("Zu wenig Geld: Traumapflaster kostet 50 $.", "Not enough money: Trauma Patch costs $50."),
    ("Bitte genau 1 Schwerpunkt-Wahl treffen.", "Focus picks needed: exactly 1."),
    ("Ganz neue Meldung {mit} Klammern", "Ganz neue Meldung {mit} Klammern"),
])
def test_meldung(englisch_an, de, en):
    assert meldungen_en.meldung(de).casefold() == en.casefold()


def test_fehler_kommen_in_der_sprache_der_anfrage(app_bauen):
    with TestClient(app_bauen()) as c:
        falsch = {"name": "Nix", "passwort": "falschfalsch"}
        en, de = "Name or password is wrong.", "Name oder Passwort stimmt nicht."
        assert c.post("/api/anmeldung", json=falsch, headers={"X-Sprache": "en"}).json()["fehler"] == en
        assert c.post("/api/anmeldung", json=falsch).json()["fehler"] == de  # bleibt nicht hängen
        assert c.get("/api/konten", headers={"X-Sprache": "en"}).json()["fehler"] == "Please log in first."
        anmelden(c, "Mira", "spieler", "spielen123")
        c.put("/api/ich/sprache", json={"sprache": "en"})
        # ohne Kopfzeile gilt die Sprache des Kontos, mit ihr die der Seite
        assert c.put("/api/ich/sprache", json={"sprache": "xx"}).json()["fehler"] == "Unknown language."
        assert c.put("/api/ich/sprache", json={"sprache": "xx"}, headers={"X-Sprache": "de"}).json()["fehler"] == "Unbekannte Sprache."


# ---------------------------------------------------------------- Skripte

_SPRUNG = re.compile(r"""\s+|//[^\n]*|/\*.*?\*/""", re.S)
_WORT = re.compile(r"[A-Za-zÀ-ÿ_$][\w$]*|\d[\w.]*")


def _js_teile(q: str, i: int = 0, ende: str | None = None):
    """Zerlegt JavaScript grob: ([(Art, Wert, Zeile)], Position). Arten: wort, zeichen, text (Zeichenkette oder
    Vorlage; bei Vorlagen steht jedes ${…} als ${} im Text, sein Inhalt folgt als eigene Teile)."""
    teile, tiefe = [], 0
    while i < len(q):
        zeile = q.count("\n", 0, i) + 1
        if m := _SPRUNG.match(q, i):
            i = m.end()
        elif q[i] in "\"'":
            m = re.compile(rf"{q[i]}((?:\\.|[^\\{q[i]}])*){q[i]}").match(q, i)
            teile.append(("text", m[1], zeile))
            i = m.end()
        elif q[i] == "`":
            text, innen, i = "", [], i + 1
            while q[i] != "`":
                if q.startswith("${", i):
                    mehr, i = _js_teile(q, i + 2, "}")
                    innen += mehr
                    text += "${}"
                else:
                    schritt = 2 if q[i] == "\\" else 1
                    text += q[i:i + schritt]
                    i += schritt
            i += 1
            teile += [("text", text, zeile), *innen]
        elif q[i] == "/" and (not teile or teile[-1][1] in tuple("(,=:[!&|?{};") or teile[-1][1] == "return"):
            m = re.compile(r"/(?:\\.|\[(?:\\.|[^\]\\])*\]|[^/\\\n])+/\w*").match(q, i)
            teile.append(("regex", m[0], zeile))
            i = m.end()
        elif m := _WORT.match(q, i):
            teile.append(("wort", m[0], zeile))
            i = m.end()
        else:
            if ende and q[i] == ende and not tiefe:
                return teile, i + 1
            tiefe += {"{": 1, "}": -1}.get(q[i], 0)
            teile.append(("zeichen", q[i], zeile))
            i += 1
    return teile, i


def _tr_grenzen(teile):
    """Bereiche (Anfang, Komma, Ende) aller tr(…, …)"""
    for i, t in enumerate(teile[:-1]):
        if t[:2] == ("wort", "tr") and teile[i + 1][1] == "(" and (not i or teile[i - 1][1] != "const"):
            tiefe, komma = 0, None
            for j in range(i + 1, len(teile)):
                art, wert, _ = teile[j]
                if art != "zeichen":
                    continue
                tiefe += {"(": 1, "[": 1, "{": 1, ")": -1, "]": -1, "}": -1}.get(wert, 0)
                if wert == "," and tiefe == 1 and komma is None:
                    komma = j
                if tiefe == 0:
                    yield i, komma, j
                    break


_DEUTSCH = re.compile(r"[äöüßÄÖÜ„“]|[A-ZÄÖÜ][a-zäöüß]{2}")  # Umlaut, deutsche Anführung oder ein großes Wort
_ANZEIGE = {"text", "title", "placeholder", "aria-label", "alt"}  # Felder von el(…), die man sieht
# heißt in beiden Sprachen gleich oder ist gar kein Text für Menschen (Tasten, Kopfzeilen)
_GLEICH = re.compile(r"\b(Dicetogether|Trauma|Discord|Wiki|Name|Cyberware|Community|Escape|Enter|Arrow\w+|Content-Type|X-\w+"
                     r"|DOMContentLoaded)\b|DICE|TOGETHER")


def fehlende_texte(quelle: str) -> list[str]:
    """Zeilen mit dem Kommentar „nicht übersetzen“ zählen nicht (z. B. Sprachwahl, Übersetzungstabellen)."""
    ausgenommen = {n for n, z in enumerate(quelle.split("\n"), 1) if "nicht übersetzen" in z}
    teile, _ = _js_teile(quelle)
    uebersetzt = {k for a, _, e in _tr_grenzen(teile) for k in range(a, e)}
    fehlt = []
    for i, (art, wert, zeile) in enumerate(teile):
        if art != "text" or i in uebersetzt or zeile in ausgenommen:
            continue
        rest = _GLEICH.sub("", wert)
        angezeigt = i > 1 and teile[i - 1][1] == ":" and teile[i - 2][1] in _ANZEIGE and re.search(r"[A-Za-z]{2}", rest)
        if _DEUTSCH.search(rest) or angezeigt:
            fehlt.append(f"Zeile {zeile}: {wert}")
    return fehlt


def test_suche_findet_deutsche_texte():
    """Der Prüfer selbst: findet Fehlendes, übersieht Übersetztes und stört sich nicht an Kommentaren und Mustern."""
    assert fehlende_texte('el("b", { text: "Gegner" })') == ["Zeile 1: Gegner"]
    assert fehlende_texte('// "Gegner"\nel("b", { text: `${n} löschen`, class: "mini leise" })') == ["Zeile 2: ${} löschen"]
    assert fehlende_texte('x.text = `a ${tr("Gegner", "Enemy")} ${ok ? "Schaden" : ""}`') == ["Zeile 1: Schaden"]
    assert not fehlende_texte('el("b", { text: tr("Gegner", an ? "Enemy" : `Foe ${f("Xyz")}`) }); s.replace(/"Über/g, "")')
    assert fehlende_texte('el("b", { text: "leeren" })') == ["Zeile 1: leeren"]


def test_liste_der_deutschen_skripte_stimmt():
    assert NOCH_DEUTSCH <= {p.name for p in STATISCH.glob("*.js")}
    fertig = [n for n in NOCH_DEUTSCH if not fehlende_texte((STATISCH / n).read_text(encoding="utf-8"))]
    assert not fertig, f"schon übersetzt – aus NOCH_DEUTSCH streichen: {fertig}"


@pytest.mark.parametrize("name", sorted({p.name for p in STATISCH.glob("*.js")} - NOCH_DEUTSCH))
def test_skript_ist_uebersetzt(name):
    assert not fehlende_texte((STATISCH / name).read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", sorted(p.name for p in STATISCH.glob("*.js")))
def test_uebersetzung_setzt_dieselben_werte_ein(name):
    """Was im deutschen Text eingesetzt wird, muss auch im englischen vorkommen"""
    teile, _ = _js_teile((STATISCH / name).read_text(encoding="utf-8"))
    for a, komma, e in _tr_grenzen(teile):
        if komma is None:  # tr(...PAAR)
            continue
        worte = [{w for art, w, _ in teile[x:y] if art == "wort"} - {"tr", "length"} for x, y in ((a + 2, komma), (komma, e))]
        assert worte[0] == worte[1], f"{name} Zeile {teile[a][2]}: {worte[0] ^ worte[1]}"


# ---------------------------------------------------------------- HTML

class _Seite(HTMLParser):
    LEER = {"meta", "link", "img", "input", "br", "hr"}

    def __init__(self):
        super().__init__()
        self.stapel, self.fehlt = [], []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        frei = bool(self.stapel and self.stapel[-1]) or "data-en" in a or \
            tag in ("title", "script") or a.get("class", "").split()[:1] in (["nur-de"], ["nur-en"])
        for name in ("title", "placeholder", "aria-label"):
            if _GLEICH.sub("", a.get(name) or "") and f"data-en-{name}" not in a and " · " not in a[name]:  # „Sprache · Language“
                self.fehlt.append(f"Zeile {self.getpos()[0]}: {name}={a[name]!r}")
        if tag not in self.LEER:
            self.stapel.append(frei)

    def handle_endtag(self, tag):
        if tag not in self.LEER:
            self.stapel.pop()

    def handle_data(self, text):
        if re.search(r"[A-Za-zÄÖÜäöü]{2}", _GLEICH.sub("", text)) and not self.stapel[-1]:
            self.fehlt.append(f"Zeile {self.getpos()[0]}: {text.strip()}")


def test_tischseite_ist_uebersetzt():
    seite = _Seite()
    seite.feed((STATISCH / "tisch.html").read_text(encoding="utf-8"))
    assert not [f for f in seite.fehlt if not f.endswith("🌐 DE")]  # setzt spracheAnzeigen


def test_data_en_nur_an_reinem_text():
    """seiteUebersetzen ersetzt den ganzen Inhalt – ein Element mit Kindern verlöre sie"""
    html = (STATISCH / "tisch.html").read_text(encoding="utf-8")
    assert not re.findall(r'<(?:\w+)(?=[^>]*\sdata-en=)[^>]*>[^<]*<(?!/)[^>]*>', html)
