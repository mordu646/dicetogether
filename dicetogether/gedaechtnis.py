"""Langzeitgedächtnis: Nebenfiguren, Orte, Fraktionen, offene Fäden und Entscheidungen einer Kampagne (Tabelle
`eintrag`).

Die KI trägt sie mit Steuerzeilen ein ([NSC …], [ORT …], [FRAKTION …], [FADEN …], [ENTSCHEIDUNG …], [ERLEDIGT …]); am
Sitzungsende
schlägt sie vor, was fehlt, und die Spielleitung bestätigt. Im Wiki kann die Spielleitung alles berichtigen, Doppeltes
zusammenführen (der zweite Name bleibt als „anderer Name“, damit die KI ihn nicht neu anlegt) und als Markdown sichern.
Anders als Zusammenfassung und Fakten geht nicht alles in jeden Prompt: `erinnern` sucht pro Zug die Einträge heraus,
die zur aktuellen Lage passen – so vergisst die KI nichts und der Prompt bleibt kurz.
"""
from __future__ import annotations

import re
import time

from .datenbank import Datenbank
from .regeln import norm
from .speicher import Ungueltig

TYPEN = {"nsc": "Person", "ort": "Ort", "fraktion": "Fraktion", "faden": "Offener Faden", "entscheidung": "Entscheidung"}
# Nur diese Arten können erledigt sein (ein Faden ist abgeschlossen, die Folgen einer Entscheidung sind abgegolten) –
# so heißen sie dann
ERLEDIGT_TEXT = {"faden": "Erledigter Faden", "entscheidung": "Abgegoltene Entscheidung"}
MIT_STATUS = tuple(ERLEDIGT_TEXT)
OFFEN_SQL = f"typ IN ({', '.join('?' * len(MIT_STATUS))}) AND status = 'aktiv'"  # Werte dazu: *MIT_STATUS
MAX_ENTSCHEIDUNGEN = 3  # je Zug im Prompt
MAX_NAME = 80
MAX_TEXT = 400        # je Steuerzeile
MAX_BESCHREIBUNG = 600
MAX_ALIASE = 8
STATUS = ("aktiv", "erledigt")
FELDER = ("id", "typ", "name", "schluessel", "aliase", "beschreibung", "status", "zuerst", "zuletzt", "geaendert")
VORHER = ("beschreibung", "status", "zuletzt", "geaendert")  # was `rueckgaengig` wiederherstellt

# Wörter ab vier Buchstaben (kürzere zählen ohnehin nicht), die nichts Bestimmtes bezeichnen – sonst holte
# „Rache für Viktor“ jedes „für“ am Tisch ins Gedächtnis (Vergleichsform: ü → ue usw.)
FUELLWOERTER = {
    # Artikel, Pronomen
    "eine", "einen", "einem", "einer", "eines", "diese", "dieser", "dieses", "diesen", "jene", "jener", "welche",
    "welcher", "sein", "seine", "seinen", "seinem", "seiner", "ihre", "ihren", "ihrem", "ihrer", "unser", "unsere",
    "euer", "eure", "alle", "alles", "allen", "jeder", "jede", "jedes", "etwas", "nichts", "jemand", "niemand",
    # Präpositionen, Konjunktionen, Adverbien
    "fuer", "nach", "gegen", "ueber", "unter", "durch", "ohne", "beim", "zwischen", "neben", "hinter", "statt",
    "seit", "waehrend", "wegen", "oder", "aber", "denn", "dass", "wenn", "weil", "doch", "auch", "noch", "schon",
    "jetzt", "hier", "dort", "dann", "immer", "wieder", "mehr", "sehr", "nicht", "kein", "keine", "keinen",
    "bevor", "nachdem", "sobald", "damit", "darum", "also", "sondern", "sowie", "endlich",
    # Hilfs- und Allerweltsverben
    "sind", "wird", "werden", "wurde", "wurden", "haben", "hatte", "hatten", "habe", "kann", "koennen", "konnte",
    "muss", "muessen", "soll", "sollen", "will", "wollen", "gibt", "geht", "machen", "macht",
    # Allerwelts-Adjektive und -Nomen in Namen
    "alte", "alter", "altes", "neue", "neuer", "neues", "grosse", "grosser", "kleine", "kleiner", "mann", "frau",
    # Englisch (Namen und Fäden auf Englisch)
    "with", "from", "that", "this", "your", "their", "into", "about", "against", "have", "what", "when", "then", "them",
    "they", "will", "over", "after", "before", "some", "more", "just", "like", "here", "there", "where", "which", "been", "were",
}


def vergleichsform(s: str) -> str:
    """Vergleichsform mit einfachen Leerzeichen („Dr. Vale“ = „Dr Vale“)."""
    return " ".join(norm(s).split())


def name_bereinigen(s: str) -> str:
    """Name, wie er gespeichert wird („|“ trennt die anderen Namen in der Datenbank)."""
    return " ".join(str(s).replace("|", " ").split())[:MAX_NAME]


def _namen(e: dict) -> list[str]:
    """Name und andere Namen eines Eintrags in Vergleichsform."""
    return [e["schluessel"], *map(vergleichsform, e["aliase"])]


def finden(eintraege: list[dict], typ: str, name: str) -> dict | None:
    """Eintrag dieses Typs, der so heißt (auch unter einem anderen Namen)."""
    schluessel = vergleichsform(name)
    return next((e for e in eintraege if e["typ"] == typ and schluessel in _namen(e)), None)


def faden_finden(offen: list[dict], name: str) -> dict | None:
    """Offener Faden oder offene Entscheidung zu einem Namen ([ERLEDIGT …]) – genau passend, Fäden vor Entscheidungen;
    sonst der eine Faden, dessen Name alle Wörter des genannten enthält (oder umgekehrt). Entscheidungen nur mit genauem
    Namen: ein wiederholtes [ERLEDIGT Vargas] gölte sonst „Verrat an Vargas“ ab. Mehrdeutig: keiner."""
    woerter = set(norm(name).split())
    if not woerter:
        return None
    wortmengen = [(e, [set(k.split()) for k in _namen(e)]) for e in offen]
    for typ in MIT_STATUS:
        if genau := [e for e, mengen in wortmengen if e["typ"] == typ and woerter in mengen]:
            return genau[0] if len(genau) == 1 else None
    passend = [e for e, mengen in wortmengen if e["typ"] == "faden" and any(woerter <= m or m <= woerter for m in mengen)]
    return passend[0] if len(passend) == 1 else None


def offen_genau(eintraege: list[dict], name: str, typ: str | None = None) -> dict | None:
    """Offener Eintrag der Art `typ` (ohne: Faden, sonst Entscheidung) mit genau diesem Namen – für Erledigtes ohne Id,
    das es erst durch einen Nachtrag-Posten davor gibt. Erledigtes zählt nicht: das schließt niemand ein zweites Mal."""
    k = vergleichsform(name)
    typen = (typ,) if typ in MIT_STATUS else MIT_STATUS
    return next((e for t in typen for e in eintraege if e["typ"] == t and e["status"] == "aktiv" and k in _namen(e)), None)


def _zeile(s: str) -> str:
    """Eine Zeile Text: einfache Leerzeichen, ohne „ · “ (das trennt die Nachträge einer Beschreibung)."""
    return " ".join(str(s).replace(" · ", ", ").split())


def text_bereinigen(s: str) -> str:
    """Ein Nachtrag, wie er gespeichert wird (Steuerzeile der KI, Vorschlag am Sitzungsende)."""
    return _zeile(s)[:MAX_TEXT]


def _kuerzen(teile: list[str]) -> str:
    """Nachträge auf MAX_BESCHREIBUNG: der erste (wer oder was das ist) und der neueste bleiben, die ältesten
    dazwischen fallen weg; reicht das nicht, wird der erste gekürzt."""
    while len(" · ".join(teile)) > MAX_BESCHREIBUNG and len(teile) > 2:
        del teile[1]
    if len(teile) == 2 and len(" · ".join(teile)) > MAX_BESCHREIBUNG:
        # das Neueste höchstens auf MAX_TEXT (so bleibt Platz für den Anfang), dann notfalls den Anfang kürzen
        teile[1] = teile[1][:max(MAX_TEXT, MAX_BESCHREIBUNG - len(" · ") - len(teile[0]))]
        if len(teile[0]) > (platz := MAX_BESCHREIBUNG - len(" · ") - len(teile[1])):
            teile[0] = teile[0][:platz - 1].rstrip() + "…"
    return " · ".join(teile)[:MAX_BESCHREIBUNG]


def beschreibung_aus(text: str) -> str:
    """Beschreibung aus Zeilen (Wiki: eine Zeile je Nachtrag) – gespeichert mit „ · “ dazwischen."""
    return _kuerzen([z for z in map(_zeile, str(text).splitlines()) if z])


def zusammenfuegen(alt: str, neu: str) -> str:
    """Neues Wissen anhängen (nichts Neues: alle Wörter stehen schon da), zu lang: siehe `_kuerzen`."""
    if not neu or set(norm(neu).split()) <= set(norm(alt).split()):
        return alt
    return _kuerzen((alt.split(" · ") if alt else []) + [neu])


def ergaenzt(e: dict, text: str) -> str | None:
    """Beschreibung von `e` samt `text` – None, wenn sich nichts ändert (steht schon da und `e` ist offen)."""
    neu = zusammenfuegen(e["beschreibung"], text)
    return None if neu == e["beschreibung"] and e["status"] == "aktiv" else neu


def _woerter(s: str) -> set[str]:
    """Markante Wörter einer Vergleichsform, auf ihre ersten sechs Buchstaben gekürzt – so passen auch gebeugte
    Formen zusammen („Schmugglern“ ~ „Schmuggler“, „Kaskaden“ ~ „Kaskade“)."""
    return {w[:6] for w in s.split() if len(w) >= 4 and w not in FUELLWOERTER}


def erinnern(eintraege: list[dict], lage: str, anzahl: int = 8) -> list[dict]:
    """Was zur Lage passt (`lage`: die letzten Zeilen am Tisch und die Szene), wichtigstes zuerst:
    1. Einträge, deren Name gerade fällt (ganz oder ein markantes Wort davon, z. B. „Vargas“ für „Mama Vargas“ – bei
       Entscheidungen holt ein Wort nur höchstens MAX_ENTSCHEIDUNGEN offene: ihre Titel nennen oft Spielerfiguren,
       die in fast jeder Lage vorkommen),
    2. die zuletzt bewegten offenen Fäden (sie treiben die Geschichte – höchstens drei),
    3. offene Entscheidungen, deren Beschreibung mehrere Wörter mit der Lage teilt (höchstens MAX_ENTSCHEIDUNGEN –
       ein Wort reicht nicht: die Spielerfiguren darin kommen in fast jeder Lage vor),
    4. andere Einträge (und weitere Entscheidungen), deren Beschreibung mehrere Wörter mit der Lage teilt.
    `eintraege` kommen zuletzt geänderte zuerst (wie `Gedaechtnis.liste`)."""
    text = f" {vergleichsform(lage)} "
    lage_woerter = _woerter(text)
    namen, faeden, entscheidungen, rest = [], [], [], []
    per_wort = 0  # Entscheidungen, von deren Namen nur ein Wort fällt
    for e in eintraege:
        ganz = any(f" {k} " in text for k in _namen(e))
        faellt = ganz or any(_woerter(k) & lage_woerter for k in _namen(e))
        if faellt and not ganz and e["typ"] == "entscheidung":
            faellt = e["status"] == "aktiv" and per_wort < MAX_ENTSCHEIDUNGEN
            per_wort += faellt
        if faellt:
            namen.append(e)
        elif e["status"] != "aktiv":
            continue  # Erledigtes nur, wenn es ausdrücklich zur Sprache kommt
        elif e["typ"] == "faden" and len(faeden) < 3:
            faeden.append(e)
        elif (gemeinsam := len(_woerter(norm(e["beschreibung"])) & lage_woerter)) < 2:
            continue
        elif e["typ"] == "entscheidung" and len(entscheidungen) < MAX_ENTSCHEIDUNGEN:
            entscheidungen.append(e)
        else:
            rest.append((gemeinsam, e))
    rest.sort(key=lambda x: -x[0])  # stabil: bei Gleichstand das zuletzt Geänderte zuerst
    return (namen + faeden + entscheidungen + [e for _, e in rest])[:anzahl]


def _kennung(e: dict) -> tuple:
    """Id samt Typ und Name: Rückgängig-Daten stehen in kampagne.json und könnten nach einem Notbetrieb (Datenbank
    nur im Arbeitsspeicher) auf Ids zeigen, die inzwischen anderen Einträgen gehören."""
    return e["id"], e["typ"], e["schluessel"]


def ohne_aenderungen(eintraege: list[dict], aenderungen: list[dict]) -> list[dict]:
    """Die Einträge, wie sie vor `aenderungen` waren (für den Prompt, während eine Antwort neu erzählt wird –
    was sie notiert hatte, soll die KI dabei nicht wieder vorgesetzt bekommen)."""
    neu = {_kennung(a) for a in aenderungen if a.get("neu")}
    vorher: dict[tuple, dict] = {}
    for a in aenderungen:  # bei mehreren Änderungen am selben Eintrag zählt der Stand vor der ersten
        if not a.get("neu"):
            vorher.setdefault(_kennung(a), a["vorher"])
    return sorted((e | vorher.get(_kennung(e), {}) for e in eintraege if _kennung(e) not in neu),
                  key=lambda e: (e["geaendert"], e["id"]), reverse=True)  # Reihenfolge wie `liste`


def doppelte(eintraege: list[dict], anzahl: int = 20) -> list[dict]:
    """Vermutlich doppelt Notiertes desselben Typs: {"behalten", "weg", "sicher"} (Einträge). Sicher, wenn alle Wörter
    des einen Namens im anderen stehen („Vargas“ / „Mama Vargas“); sonst teilen die Namen ein markantes Wort (bei Fäden
    zu unsicher – da nur sichere). Behalten wird der ausführlichere Name (bei Gleichstand der ältere Eintrag), jeder
    Eintrag kommt höchstens einmal vor."""
    je_typ: dict[str, list] = {}
    for e in eintraege:  # Wortmengen nur einmal je Eintrag
        je_typ.setdefault(e["typ"], []).append((e, set(e["schluessel"].split()), _woerter(e["schluessel"])))
    paare = []
    for typ, liste in je_typ.items():
        for i, (a, wa, ma) in enumerate(liste):
            for b, wb, mb in liste[i + 1:]:
                teilmenge = wa <= wb or wb <= wa
                if teilmenge or (typ not in MIT_STATUS and ma & mb):  # Titel teilen oft ein Wort
                    lang, kurz = (a, b) if (len(wa), -a["id"]) >= (len(wb), -b["id"]) else (b, a)
                    # offen + erledigt: zusammengeführt wäre der Faden wieder offen – das soll niemand übersehen
                    paare.append({"behalten": lang, "weg": kurz, "sicher": teilmenge and a["status"] == b["status"]})
    paare.sort(key=lambda p: not p["sicher"])  # stabil: sichere zuerst
    benutzt, ergebnis = set(), []
    for p in paare:
        if not {p["behalten"]["id"], p["weg"]["id"]} & benutzt:
            benutzt |= {p["behalten"]["id"], p["weg"]["id"]}
            ergebnis.append(p)
    return ergebnis[:anzahl]


def erinnerung_text(e: dict) -> str:
    art = (e["status"] != "aktiv" and ERLEDIGT_TEXT.get(e["typ"])) or TYPEN.get(e["typ"], e["typ"])
    auch = f" (auch: {', '.join(e['aliase'])})" if e.get("aliase") else ""
    return f"- {art} {e['name']}{auch}: {e['beschreibung']}"


GRUPPEN = (("nsc", "aktiv", "Personen"), ("ort", "aktiv", "Orte"), ("fraktion", "aktiv", "Fraktionen"),
           ("faden", "aktiv", "Offene Fäden"), ("entscheidung", "aktiv", "Entscheidungen mit offenen Folgen"),
           ("faden", "erledigt", "Erledigte Fäden"), ("entscheidung", "erledigt", "Abgegoltene Entscheidungen"))


def gruppe(eintraege: list[dict], typ: str, status: str) -> list[dict]:
    """Einträge einer Gruppe aus GRUPPEN (der Status zählt nur bei MIT_STATUS)."""
    return [e for e in eintraege if e["typ"] == typ and (typ not in MIT_STATUS or e["status"] == status)]


def _md(s: str) -> str:
    """Text für Markdown: Zeichen mit Bedeutung (Fett, Überschrift, Link …) bleiben Text."""
    return re.sub(r"([\\`*_#\[\]<>])", r"\\\1", s)


GRUPPEN_EN = ("People", "Places", "Factions", "Open threads", "Decisions with open consequences", "Completed threads",
              "Settled decisions")  # Reihenfolge wie GRUPPEN


def markdown(eintraege: list[dict], titel: str, sprache: str = "de") -> str:
    """Das Wiki als Markdown-Datei (zum Sichern oder Weitergeben): je Gruppe alphabetisch, Nachträge als Liste."""
    en = sprache == "en"
    zeilen = [f"# {'Campaign wiki' if en else 'Kampagnen-Wiki'} – {_md(titel or ('no name' if en else 'ohne Namen'))}", ""]
    for (typ, status, ueberschrift), englisch in zip(GRUPPEN, GRUPPEN_EN, strict=True):
        liste = sorted(gruppe(eintraege, typ, status), key=lambda e: e["schluessel"])
        if not liste:
            continue
        zeilen += [f"## {englisch if en else ueberschrift}", ""]
        for e in liste:
            sitzungen = f"{'Session' if en else 'Sitzung'} {e['zuerst']}" + (f"–{e['zuletzt']}" if e["zuletzt"] != e["zuerst"] else "")
            auch = f" · {'also' if en else 'auch'}: {_md(', '.join(e['aliase']))}" if e["aliase"] else ""
            zeilen += [f"### {_md(e['name'])}", "", f"*{sitzungen}{auch}*", ""]
            zeilen += [f"- {_md(teil)}" for teil in e["beschreibung"].split(" · ") if teil] + [""]
    return "\n".join(zeilen).rstrip() + "\n"


def _zeilen(db, bedingung: str, werte: tuple) -> list[dict]:
    zeilen = db.execute(f"SELECT {', '.join(FELDER)} FROM eintrag WHERE {bedingung} ORDER BY geaendert DESC, id DESC",
                        werte).fetchall()
    return [dict(zip(FELDER, z)) | {"aliase": [a for a in z[4].split("|") if a]} for z in zeilen]


def _belegt(db, kampagne: str, typ: str, namen: list[str], ohne: tuple = ()) -> list[tuple[str, dict]]:
    """Welche `namen` schon zu einem Eintrag dieses Typs passen (auch als anderer Name) – außer `ohne`: (Name,
    Eintrag). Eine Abfrage, gelesen werden nur genaue Treffer und Einträge mit anderen Namen (die Steuerzeilen der
    KI kommen bei jeder Antwort hier vorbei). Hier steht die Regel „kein Name passt zu zwei Einträgen“."""
    if not namen:
        return []
    schluessel = [vergleichsform(n) for n in namen]
    bedingung = f"kampagne = ? AND typ = ? AND (schluessel IN ({', '.join('?' * len(namen))}) OR aliase != '')"
    if ohne:
        bedingung += f" AND id NOT IN ({', '.join('?' * len(ohne))})"
    zeilen = _zeilen(db, bedingung, (kampagne, typ, *schluessel, *ohne))
    return [(n, e) for n in namen if (e := finden(zeilen, typ, n))]


def _offene(db, kampagne: str) -> list[dict]:
    """Offene Fäden und Entscheidungen."""
    return _zeilen(db, f"kampagne = ? AND {OFFEN_SQL}", (kampagne, *MIT_STATUS))


def _mit_namen(db, kampagne: str, typ: str, name: str) -> dict | None:
    return next((e for _, e in _belegt(db, kampagne, typ, [name])), None)


def _anlegen(db, kampagne: str, sitzung: int, typ: str, name: str, beschreibung: str) -> int:
    return db.execute("INSERT INTO eintrag (kampagne, typ, name, schluessel, beschreibung, zuerst, zuletzt, geaendert) "
                      "VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (kampagne, typ, name, vergleichsform(name), beschreibung,
                                                          sitzung, sitzung, time.time())).lastrowid


def _erledigt_setzen(db, kampagne: str, eid: int, sitzung: int) -> bool:
    """Offenen Faden bzw. offene Entscheidung abschließen (MAX: ein Nachtrag aus alten Sitzungen macht „zuletzt“ nicht
    älter)."""
    return bool(db.execute("UPDATE eintrag SET status = 'erledigt', zuletzt = MAX(zuletzt, ?), geaendert = ? "
                           f"WHERE kampagne = ? AND id = ? AND {OFFEN_SQL}",
                           (sitzung, time.time(), kampagne, eid, *MIT_STATUS)).rowcount)


def _rueck(e: dict) -> dict:
    """Wie sich eine Änderung an `e` zurücknehmen lässt (Stand davor)."""
    return {"id": e["id"], "typ": e["typ"], "schluessel": e["schluessel"], "vorher": {k: e[k] for k in VORHER}}


def _aliase(liste, schluessel: str) -> str:
    """Andere Namen fürs Speichern: ohne Doppelte und ohne den Namen selbst, höchstens MAX_ALIASE (die neuesten)."""
    gesehen, ergebnis = {schluessel}, []
    for a in map(name_bereinigen, liste):
        if (k := vergleichsform(a)) and k not in gesehen:
            gesehen.add(k)
            ergebnis.append(a)
    return "|".join(ergebnis[-MAX_ALIASE:])


class Gedaechtnis:
    def __init__(self, datenbank: Datenbank):
        self.datenbank = datenbank

    def anwenden(self, kampagne: str, sitzung: int, befehle: list[dict]) -> list[dict]:
        """Gedächtnis-Steuerzeilen einer Antwort in einem Zug ({"typ": "nsc"|…|"erledigt", "name", "text"}).
        Ergebnis: wie es sich rückgängig machen lässt (für `rueckgaengig`, wenn die Antwort neu erzählt wird)."""
        with self.datenbank.transaktion() as db:
            aenderungen = [self._erledigen(db, kampagne, sitzung, b["name"]) if b["typ"] == "erledigt"
                           else self._eintragen(db, kampagne, sitzung, b["typ"], b["name"], b.get("text", ""))
                           for b in befehle]
        return [a for a in aenderungen if a]

    def eintragen(self, kampagne: str, sitzung: int, typ: str, name: str, text: str) -> dict | None:
        with self.datenbank.transaktion() as db:
            return self._eintragen(db, kampagne, sitzung, typ, name, text)

    def erledigen(self, kampagne: str, sitzung: int, name: str) -> dict | None:
        with self.datenbank.transaktion() as db:
            return self._erledigen(db, kampagne, sitzung, name)

    @staticmethod
    def _eintragen(db, kampagne: str, sitzung: int, typ: str, name: str, text: str) -> dict | None:
        """Neuer Eintrag oder neues Wissen zu einem bekannten (gleicher Typ, gleicher Name). Ein schon erledigter
        Faden, der wieder auftaucht, ist wieder offen. Ergebnis: wie es sich rückgängig machen lässt (None: nichts
        geändert)."""
        name, text = name_bereinigen(name), text_bereinigen(text)
        schluessel = vergleichsform(name)
        if typ not in TYPEN or not schluessel:
            return None
        alt = _mit_namen(db, kampagne, typ, name)
        if alt is None:
            return {"id": _anlegen(db, kampagne, sitzung, typ, name, text), "typ": typ, "schluessel": schluessel, "neu": True}
        if (beschreibung := ergaenzt(alt, text)) is None:
            return None
        db.execute("UPDATE eintrag SET beschreibung = ?, status = 'aktiv', zuerst = MIN(zuerst, ?), zuletzt = MAX(zuletzt, ?), "
                   "geaendert = ? WHERE id = ?", (beschreibung, sitzung, sitzung, time.time(), alt["id"]))  # Nachtrag: alte Sitzungen
        return _rueck(alt)

    @staticmethod
    def _erledigen(db, kampagne: str, sitzung: int, name: str) -> dict | None:
        """Offenen Faden bzw. offene Entscheidung abschließen (per Name, siehe `faden_finden`). Ergebnis wie bei
        `_eintragen`."""
        e = faden_finden(_offene(db, kampagne), name)
        if e is None:
            return None
        _erledigt_setzen(db, kampagne, e["id"], sitzung)
        return _rueck(e)

    # ------------------------------------------------ Änderungen der Spielleitung (Wiki, Sitzungsende)
    # Ergebnis jeweils: die Ids der berührten Einträge – die nimmt „neu erzählen“ danach nicht mehr zurück.

    def neu(self, kampagne: str, sitzung: int, typ: str, name: str, beschreibung: str) -> set[int]:
        name = name_bereinigen(name)
        if typ not in TYPEN or not vergleichsform(name):
            raise Ungueltig("Typ und Name fehlen.")
        with self.datenbank.transaktion() as db:
            if schon := _mit_namen(db, kampagne, typ, name):
                raise Ungueltig(f"„{name}“ gibt es schon („{schon['name']}“) – dort ergänzen.")
            return {_anlegen(db, kampagne, sitzung, typ, name, beschreibung_aus(beschreibung))}

    def aendern(self, kampagne: str, eid: int, felder: dict) -> set[int]:
        """Eintrag berichtigen: typ, name, aliase (Liste), beschreibung (Zeilen), status – nur, was in `felder`
        steht. Ein geänderter Name bleibt als anderer Name erhalten (die KI kennt ihn vielleicht noch)."""
        with self.datenbank.transaktion() as db:
            alt = next(iter(_zeilen(db, "kampagne = ? AND id = ?", (kampagne, eid))), None)
            if alt is None:
                return set()
            e = dict(alt)
            if "typ" in felder:
                if felder["typ"] not in TYPEN:
                    raise Ungueltig("Unbekannter Typ.")
                e["typ"] = felder["typ"]
            if "name" in felder:
                e["name"] = name_bereinigen(felder["name"])
                e["schluessel"] = vergleichsform(e["name"])
                if not e["schluessel"]:
                    raise Ungueltig("Der Name fehlt.")
            aliase = list(felder.get("aliase", e["aliase"]))
            if e["schluessel"] != alt["schluessel"]:
                aliase.append(alt["name"])
            if "beschreibung" in felder:
                e["beschreibung"] = beschreibung_aus(felder["beschreibung"])
            if "status" in felder:
                if felder["status"] not in STATUS:
                    raise Ungueltig("Status: aktiv oder erledigt.")
                e["status"] = felder["status"]
            if e["typ"] not in MIT_STATUS:  # sonst sähe die KI den Eintrag kaum noch
                if e["status"] != "aktiv" and "status" in felder:
                    raise Ungueltig("Erledigt gibt es nur bei Fäden und Entscheidungen.")
                e["status"] = "aktiv"
            aliase = _aliase(aliase, e["schluessel"])
            # geprüft werden nur neue Namen (sonst ließen sich alte Doppelungen nicht einmal mehr bearbeiten)
            bisher = {alt["schluessel"], *map(vergleichsform, alt["aliase"])} if e["typ"] == alt["typ"] else set()
            neue = [n for n in [e["name"], *filter(None, aliase.split("|"))] if vergleichsform(n) not in bisher]
            if belegt := _belegt(db, kampagne, e["typ"], neue, ohne=(eid,)):
                name, schon = belegt[0]
                raise Ungueltig(f"„{name}“ passt schon zu „{schon['name']}“ – mit ⇄ zusammenführen.")
            db.execute("UPDATE eintrag SET typ = ?, name = ?, schluessel = ?, aliase = ?, beschreibung = ?, status = ?, "
                       "geaendert = ? WHERE id = ?", (e["typ"], e["name"], e["schluessel"], aliase,
                                                       e["beschreibung"], e["status"], time.time(), eid))
            return {eid}

    def zusammenfuehren(self, kampagne: str, behalten: int, weg: int) -> set[int]:
        with self.datenbank.transaktion() as db:
            return self._zusammenfuehren(db, kampagne, behalten, weg)

    @staticmethod
    def _zusammenfuehren(db, kampagne: str, behalten: int, weg: int) -> set[int]:
        """`weg` geht in `behalten` auf: Beschreibungen zusammen, sein Name wird ein anderer Name, offen bleibt offen.
        Ist einer schon weg (gelöscht, schon zusammengeführt), passiert nichts."""
        if behalten == weg:
            raise Ungueltig("Ein Eintrag lässt sich nicht mit sich selbst zusammenführen.")
        paar = {e["id"]: e for e in _zeilen(db, "kampagne = ? AND id IN (?, ?)", (kampagne, behalten, weg))}
        if len(paar) != 2:
            return set()
        a, b = paar[behalten], paar[weg]
        beschreibung = a["beschreibung"]
        for teil in b["beschreibung"].split(" · "):
            beschreibung = zusammenfuegen(beschreibung, teil)
        # Namen, die schon zu einem dritten Eintrag passen, wandern nicht mit (sonst passte ein Name zu zweien)
        namen = [b["name"], *b["aliase"]]
        belegt = {n for n, _ in _belegt(db, kampagne, a["typ"], namen, ohne=(behalten, weg))}
        aliase = [n for n in namen if n not in belegt]
        db.execute("UPDATE eintrag SET aliase = ?, beschreibung = ?, status = ?, zuerst = ?, zuletzt = ?, geaendert = ? "
                   "WHERE id = ?", (_aliase([*a["aliase"], *aliase], a["schluessel"]), beschreibung,
                                    "aktiv" if "aktiv" in (a["status"], b["status"]) else a["status"],
                                    min(a["zuerst"], b["zuerst"]), max(a["zuletzt"], b["zuletzt"]), time.time(), behalten))
        db.execute("DELETE FROM eintrag WHERE id = ?", (weg,))
        return {behalten, weg}

    def uebernehmen(self, kampagne: str, sitzung: int, posten: list[dict]) -> set[int]:
        """Bestätigte Vorschläge (Sitzungsende, Nachtrag aus dem Protokoll) in einem Zug – erst die Zusammenführungen,
        dann der Reihe nach:
        {"art": "eintrag", "typ", "name", "text"}, {"art": "erledigt", "id" oder "name"} (beim Nachtrag gibt es den
        Faden vielleicht erst durch einen Posten davor) oder {"art": "gleich", "behalten", "weg"}; jeder Posten darf
        seine "sitzung" mitbringen (geprüft von der App)."""
        ids: set[int] = set()
        aufgegangen: dict[int, int] = {}  # weg → behalten: Posten zu einem zusammengeführten Eintrag treffen den behaltenen

        def jetzt(eid: int) -> int:
            while eid in aufgegangen:
                eid = aufgegangen[eid]
            return eid

        with self.datenbank.transaktion() as db:
            # erst zusammenführen: sonst machte ein Zusammenführen einen eben erledigten Faden wieder offen
            for p in sorted(posten, key=lambda p: p["art"] != "gleich"):
                nr = p.get("sitzung") or sitzung
                if p["art"] == "gleich":
                    behalten, weg = jetzt(p["behalten"]), jetzt(p["weg"])
                    if behalten != weg and (geaendert := self._zusammenfuehren(db, kampagne, behalten, weg)):
                        aufgegangen[weg] = behalten
                        ids |= geaendert
                elif p["art"] == "erledigt":
                    if p.get("id") is not None:
                        e = {"id": jetzt(p["id"])}
                    else:  # erst durch einen Posten davor angelegt – nur der genaue Name, nie ein ähnlicher
                        e = offen_genau(_offene(db, kampagne), p["name"], p.get("typ"))
                    if e and _erledigt_setzen(db, kampagne, e["id"], nr):
                        ids.add(e["id"])
                elif a := self._eintragen(db, kampagne, nr, p["typ"], p["name"], p["text"]):
                    ids.add(a["id"])
        return ids

    def rueckgaengig(self, kampagne: str, aenderungen: list[dict]) -> None:
        """Änderungen einer Antwort zurücknehmen, die neu erzählt wird (neueste zuerst; inzwischen von der
        Spielleitung gelöschte Einträge bleiben weg)."""
        with self.datenbank.transaktion() as db:
            for a in reversed(aenderungen):
                wo = {"kampagne": kampagne, "id": a["id"], "typ": a["typ"], "schluessel": a["schluessel"]}
                bedingung = "WHERE kampagne = :kampagne AND id = :id AND typ = :typ AND schluessel = :schluessel"
                if a.get("neu"):
                    db.execute(f"DELETE FROM eintrag {bedingung}", wo)
                else:  # auch zuletzt/geaendert: sonst zählte der Eintrag weiter als „gerade bewegt“
                    db.execute(f"UPDATE eintrag SET {', '.join(f'{k} = :{k}' for k in VORHER)} {bedingung}",
                               a["vorher"] | wo)

    def liste(self, kampagne: str) -> list[dict]:
        """Alle Einträge einer Kampagne, zuletzt geänderte zuerst."""
        with self.datenbank.lock:
            return _zeilen(self.datenbank.db, "kampagne = ?", (kampagne,))

    def entfernen(self, kampagne: str, eid: int) -> set[int]:
        with self.datenbank.lock:
            return {eid} if self.datenbank.db.execute("DELETE FROM eintrag WHERE kampagne = ? AND id = ?",
                                                      (kampagne, eid)).rowcount else set()
