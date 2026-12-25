"""Findet fehlende englische Texte: Servermeldungen (meldungen_en.py), Skripte (tr) und HTML (data-en).
Regeln und Wortliste: UEBERSETZEN.md."""
import ast
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from dicetogether import englisch, erschaffung, inventar, meldungen_en, module, pruefung, regeln, regelwerk, stufe
from dicetogether.kampf import SEITEN
from dicetogether.speicher import Ungueltig, neuer_charakter

from conftest import anmelden

PAKET = Path(regeln.__file__).parent
STATISCH = PAKET / "statisch"

# Noch deutsche Skripte. Fertig übersetzt → hier streichen, ab dann wacht der Test darüber.
NOCH_DEUTSCH: set[str] = set()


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
    for de, en in meldungen_en.MELDUNGEN.items() | meldungen_en.ANZEIGE.items() | meldungen_en.BEFUNDE.items():
        nummern = {int(x) for x in re.findall(r"\{(\d+)(?::[tlg])?\}", en)}
        assert nummern <= set(range(de.count("{}"))), de
        assert en.count("{") == len(re.findall(r"\{\d+(?::[tlg])?\}", en)), de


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


# ---------------------------------------------------------------- Bogen und Würfe: gespeichert deutsch, gezeigt englisch

_REST = re.compile(r"[äöüßÄÖÜ„]|\d?W\d|\b(und|bei|noch|jetzt|Stufe|Heilen|Schaden|Angriff|Wurf|LP|RK|EP|Zug|Hitze|Strafe|Waffe|Runden?|Punkte)\b")


def _spieltexte() -> list[str]:
    """Was der Tisch über eine Figur mit vielen Besonderheiten sagt: Würfe, Wirkungen, Hinweise, Rückmeldungen"""
    c = neuer_charakter("Kira")
    c.update(id="k", stufe=4, ep=99, fertigkeitspunkte=20, vorzuege=["Zäh", "Todesstoß", "Wunderkind"],
             schwerpunkte=[{"name": n, "stufe": 2, "wahl": w} for n, w in (
                 ("Spezialist", "programmieren"), ("Spezialist", ""), ("Spezialist", "schiessen"), ("Naturbelassen", ""),
                 ("Heiler", ""), ("Scharfes Auge", ""), ("Waffenmeister", ""), ("Kunstschütze", ""))],
             waffen=[regelwerk.waffen_zeile(w) for w in regelwerk.WAFFEN],
             griffbereit=[{"name": x["name"], "last": 1} for x in regelwerk.MEDIKAMENTE] + [{"name": "Medkit (3 Ladungen)", "last": 1}])
    c["fertigkeiten"] |= dict.fromkeys(c["fertigkeiten"], 1) | {"heilen": 2, "reden": None}
    wuerfe = [regeln.wurf_probe(c, "", f, 1, 8, zielschuss=True) for f in c["fertigkeiten"]]
    wuerfe += [regeln.wurf_rettung(c, r[0], -1) for r in regeln.RETTUNGSWUERFE]
    wuerfe += [regeln.wurf_nsc("Rex", "rettung", r[1], None, 1) for r in regeln.RETTUNGSWUERFE]
    wuerfe += [regeln.wurf_angriff(c, i, 10) for i in range(len(c["waffen"])) for _ in range(20)]
    wuerfe += [regeln.wurf_initiative(s, 1, zweimal="Wachsam") for s in SEITEN.values()]
    wuerfe += [regeln.wurf_gegner_angriff({"id": "g", "name": "Rex", "angriff": 2, "schaden": "1W6"}, c) for _ in range(60)]
    wuerfe += [regeln.wurf_schaden(c, "1W6+1"), regeln.wurf_schaden(c, "3"), regeln.wurf_frei("1W6+2"), regeln.wurf_frei("1W20", "Hintergrund")]
    wuerfe += erschaffung.attribute_wuerfeln(erschaffung.neuer_stand()) + [erschaffung.lebenspunkte(c)]
    wuerfe += [erschaffung.tabelle_wuerfeln(erschaffung.neuer_stand() | {"hintergrund": h["key"]}, h["key"], t)[0]
               for h in regelwerk.HINTERGRUENDE for t in ("wachstum", "lernen")]
    texte = [t for w in wuerfe for t in (w["titel"], f"Erstellung Kira: {w['titel']}", w.get("hinweis", ""),
                                         *(z["name"] for z in w["zuschlaege"] + w.get("schaden", {}).get("zuschlaege", [])))]
    texte += [regeln.lp_folge("Kira", 5, lp, 6) for lp in (0, 1)] + regeln.bogen_hinweise({**c, "wunderkind": ""})
    ziel = {**c, "id": "z", "name": "Mo"}
    for wen in (c, ziel):
        for x in c["griffbereit"]:
            for lp in (0, 3):
                try:
                    neu, text = inventar.benutzen({**c, "fertigkeiten": c["fertigkeiten"] | {"heilen": 4}},
                                                  {**wen, "lp": {"aktuell": lp, "max": 9}}, x["name"])
                except Ungueltig as e:
                    text, neu = str(e), {}
                texte.append(text)
                for w in neu.get(wen["id"], {}).get("wirkungen", []):
                    for y in (w, {**w, "dauer": "runden", "rest": 1}, {**w, "dauer": "runden", "rest": 3}):
                        a = inventar.wirkung_anzeige(y)
                        texte += [a["dauer"], a["folgen"], y["solange"], inventar.wirkung_beenden({**c, "wirkungen": [y]}, y, {})]
    texte += [stufe.aufsteigen({**c, "stufe": s, "vorzuege": v})[1] for s in range(1, 9) for v in ([], ["Zäh"])]
    texte += [stufe.punkte_ausgeben(c, "fertigkeit", "wissen")[1]]
    texte += [stufe.punkte_ausgeben({**c, "aussenseiter": False}, "attribut", a)[1] for a in c["attribute"]]
    texte += [t for m in module.MODULE for t in (m["name"], m["kurz"])] + [module.hitze_text(n) for n in range(12)]
    texte += [f"🔥 Hitze 1 → 2 ({a}): {module.hitze_text(2)}" for a, _ in module.HITZE_ANLAESSE]
    strafe = module.strafe_wurf(2)
    texte += [strafe["titel"], strafe["folge"], "🔥 Hitze 0 → 1: " + module.hitze_text(1), "🔥 Hitze bleibt bei 0",
              f"🔥 Hitze 3 → 2 (Mo zahlt 3000 $ Strafe): {module.hitze_text(2)}", "Mo hat zu wenig Geld – keine Strafe gezahlt"]
    for v in (["Zäh"], []):  # ein Bogen, an dem der Regelcheck alles zu beanstanden hat
        falsch = {**c, "vorzuege": v, "lp": {"aktuell": 99, "max": 99}, "fertigkeiten": dict.fromkeys(c["fertigkeiten"], 4),
                  "ruestung": {**regelwerk.ruestung_wert(regelwerk.RUESTUNGEN[3]), "rk_nah": 25, "rk_fern": 25},
                  "waffen": [{**w, "rid": "r", "schaden": "9W9", "trauma_wuerfel": t, "mods": ""} for w in c["waffen"] for t in ("9W9", w["trauma_wuerfel"])],
                  "cyberware": [{**regelwerk.cyber_zeile(x), "rid": "r", "belastung": -1} for x in regelwerk.CYBERWARE]}
        befunde = pruefung.pruefen(falsch)
        assert {b["key"].split(".")[0] for b in befunde} == {"fertigkeit", "lp", "waffe", "ruestung", "cyber"}
        texte += [b[f] for b in befunde for f in ("titel", "warum", "ist", "soll")]
    return [t for t in texte if t]


def test_texte_des_bogens_und_der_wuerfe_sind_englisch():
    deutsch = {t: en for t in _spieltexte() if _REST.search(en := f"{meldungen_en._Wert(t):t}")}
    assert not deutsch


def test_regelcheck_antwortet_in_der_sprache_der_seite(app_bauen):
    with TestClient(app_bauen()) as c:
        anmelden(c, "Mira", "spieler", "spielen123")
        cid = c.post("/api/charaktere", json={"name": "Kira"}).json()["id"]
        rid = c.app.state.speicher.aendern(cid, "waffen", None, "anhaengen")["waffen"][-1]["rid"]
        for feld, wert in (("name", "Messer"), ("schaden", "1W12"), ("trauma_wuerfel", "1W6")):
            c.app.state.speicher.aendern(cid, f"waffen.{rid}.{feld}", wert)
        pfad, en = f"/api/charaktere/{cid}/pruefung", {"X-Sprache": "en"}
        b = c.get(pfad, headers=en).json()["befunde"][0]
        assert (b["titel"], b["ist"], b["soll"]) == ("Weapon: Knife", "damage 1d12", "damage 1d4")
        assert c.get(pfad).json()["befunde"][0]["titel"] == "Waffe Messer"
        assert c.post(pfad, json={}, headers=en).json()["text"] == "🛠 Kira: sheet matched to the rules – Weapon: Knife → damage 1d4"
        assert c.post(pfad, json={}, headers=en).json()["text"] == "Nothing to change."
        assert c.app.state.speicher.holen(cid)["waffen"][-1]["schaden"] == "1W4"  # gespeichert bleibt deutsch


@pytest.mark.parametrize("de,en", [
    ("💊 Kira benutzt Lurch bei Mo: +5 LP (1W10: 4 + Heilen 1), jetzt 7/8 LP, Systembelastung +1",
     "💊 Kira uses Lurch on Mo: +5 HP (1d10: 4 + Heal 1), now 7/8 HP, System Strain +1"),
    ("⬆ Kira steigt auf Stufe 2: +5 LP (W6: 4, KON +1, Zäh +2), +3 Fertigkeitspunkte, Angriffsbonus +1",
     "⬆ Kira reaches level 2: +5 HP (d6: 4, CON +1, Hard To Kill +2), +3 skill points, attack bonus +1"),
    ("Verdrahtet: Cyberware bis 200.000 $ aussuchen (Einbau gratis, zwei Monate Wartung bezahlt).",
     "Wired: pick cyberware up to $200,000 (installation free, two months of maintenance paid)."),
])
def test_zusammengesetzte_texte(englisch_an, de, en):
    assert meldungen_en.meldung(de) == en


def test_englische_namen_fuehren_eindeutig_zurueck():
    """Der Bogen speichert deutsch: Aus jedem gezeigten englischen Namen muss wieder derselbe deutsche werden."""
    b = meldungen_en.fuer_browser()
    for art in ("namen", "einheiten", "cyberware"):
        en = [e.lower() for e in b[art].values()]
        assert not {e for e in en if en.count(e) > 1}, art
    zurueck = {en.lower(): de for de, en in b["wahl"].items()}
    assert all(regeln.fertigkeit_aus(zurueck[en.lower()]) == k for k, en in englisch.FERTIGKEITEN.items())
    assert all(regeln.attribute_aus(zurueck[en.lower()]) == [k] for k, (en, _) in englisch.ATTRIBUTE.items())


def test_regeln_und_katalog_ganz_englisch(app_bauen):
    with TestClient(app_bauen()) as c:
        anmelden(c, "Mira", "spieler", "spielen123")
        de, en = (c.get("/api/regeln", headers={"X-Sprache": s}).json() for s in ("de", "en"))
        kat = c.get("/api/regelwerk?sprache=en").json()
    assert "englisch" not in de and de["attribute"][0] == ["str", "STÄ", "Stärke"]
    assert en["attribute"][0] == ["str", "STR", "Strength"] and en["fertigkeiten"][0][2] == de["fertigkeiten"][0][2]
    assert en["vorzuege"].keys() == de["vorzuege"].keys()  # Bögen speichern deutsche Namen
    for feld in ("attribute", "fertigkeiten", "schwierigkeiten", "rettungswuerfe", "freitexte", "fertigkeit_text", "vorzuege", "schwerpunkte"):
        werte = en[feld].values() if isinstance(en[feld], dict) else [x[1:] for x in en[feld]]
        assert not [w for w in werte if _REST.search(str(w))], feld
    for liste in ("waffen", "ruestungen", "ausruestung", "medikamente", "cyberware"):
        for x in kat[liste]:
            assert not _REST.search(" ".join(str(x.get(f) or "") for f in ("name", "hinweis", "kurz", "schaden", "schock", "trauma_wuerfel"))), x
            assert not x.get("hinweis") or x["hinweis"] in englisch.HINWEISE.values() or "1d6" in x["hinweis"], x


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


def test_skripte_des_tisches_ueberschreiben_sich_nicht():
    """Alle Skripte einer Seite teilen sich einen Namensraum: Zwei gleichnamige Funktionen – die spätere gewinnt still."""
    html = (STATISCH / "tisch.html").read_text(encoding="utf-8")
    skripte = re.findall(r'src="/statisch/([\w-]+\.js)', html)
    assert len(skripte) > 8
    namen = [(n, s) for s in skripte for n in re.findall(r"^(?:async )?(?:function\*? |const |let |class )(\w+)",
                                                         (STATISCH / s).read_text(encoding="utf-8"), re.M)]
    doppelt = sorted(x for x in namen if [n for n, _ in namen].count(x[0]) > 1)
    assert not doppelt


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
