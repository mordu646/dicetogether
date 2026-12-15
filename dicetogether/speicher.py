"""Charaktere, Szene und Würfelprotokoll als JSON-Dateien – klein, lesbar, ohne Datenbank.

Ein Schema (SCHEMA) beschreibt jeden Wert des Bogens: Typ, Grenzen, Länge, Standardwert.
Änderungen kommen als Pfad + Wert („lp.aktuell“, „waffen.2.name“) und werden am Schema entlang
geprüft – so können mehrere Leute gleichzeitig verschiedene Felder desselben Bogens ändern.
"""
from __future__ import annotations

import copy
import json
import math
import os
import re
import secrets
import tempfile
import threading
from pathlib import Path
from typing import Any

from .regeln import ATTRIBUTE, FERTIGKEITEN, MAX_STUFE

MAX_PROTOKOLL = 200

# Lange Freitexte: Schlüssel, Überschrift, Reiter in Dicetogether
FREITEXTE = [
    ("unbelastet", "Ohne Last", "ausruestung"), ("eingelagert", "Eingelagert", "ausruestung"),
    ("cyberdeck", "Cyberdeck & Hacking", "ausruestung"), ("fahrzeuge", "Fahrzeuge & Drohnen", "ausruestung"),
    ("aussehen", "Aussehen (für Bilder)", "notizen"), ("freunde", "Freunde & Bekannte", "notizen"), ("decknamen", "Decknamen & IDs", "notizen"),
    ("sprachen", "Sprachen", "notizen"), ("ziele", "Aktuelle Ziele", "notizen"),
    ("besitz", "Besitz & Immobilien", "notizen"), ("auftraege", "Bemerkenswerte Aufträge", "notizen"),
    ("notizen", "Notizen", "notizen"),
]


class Ungueltig(ValueError):
    pass


class NichtGefunden(Exception):
    pass


# ---------------------------------------------------------------- Schema-Bausteine

class Feld:
    def standard(self):
        raise NotImplementedError

    def bereinigen(self, wert):
        raise NotImplementedError

    def unter(self, teil: str, daten) -> tuple[Feld, Any]:
        """Unterfeld für einen Pfadteil: (Schema, Schlüssel in den Daten)."""
        raise Ungueltig("Unbekanntes Feld.")


class Zahl(Feld):
    def __init__(self, lo: float, hi: float, start: Any = 0, komma: bool = False):
        self.lo, self.hi, self.start, self.komma = lo, hi, start, komma

    def standard(self):
        return self.start

    def bereinigen(self, wert):
        if isinstance(wert, bool):
            raise Ungueltig("Zahl erwartet.")
        try:
            zahl = (float if self.komma else int)(wert or 0)
            if not math.isfinite(zahl):
                raise ValueError
        except (TypeError, ValueError, OverflowError):
            raise Ungueltig("Zahl erwartet.") from None
        zahl = min(max(zahl, self.lo), self.hi)
        return round(zahl, 2) if self.komma else zahl


class Stufe(Zahl):
    """Fertigkeitsstufe 0–4 oder None (ungeübt)."""

    def __init__(self):
        super().__init__(0, 4, None)

    def bereinigen(self, wert) -> Any:
        return None if wert in (None, "", "-") else super().bereinigen(wert)


class Text(Feld):
    def __init__(self, laenge=120, start=""):
        self.laenge, self.start = laenge, start

    def standard(self):
        return self.start

    def bereinigen(self, wert):
        if wert is None:
            return ""
        if not isinstance(wert, (str, int, float)) or isinstance(wert, bool):
            raise Ungueltig("Text erwartet.")
        return str(wert)[: self.laenge]


class Haken(Feld):
    def __init__(self, start=False):
        self.start = start

    def standard(self):
        return self.start

    def bereinigen(self, wert):
        return bool(wert)


class Objekt(Feld):
    def __init__(self, felder: dict[str, Feld]):
        self.felder = felder

    def standard(self):
        return {k: f.standard() for k, f in self.felder.items()}

    def bereinigen(self, wert):
        if not isinstance(wert, dict):
            raise Ungueltig("Objekt erwartet.")
        neu = self.standard()
        for k, v in wert.items():
            if k in self.felder:
                neu[k] = self.felder[k].bereinigen(v)  # unbekannte Schlüssel fallen weg
        return neu

    def unter(self, teil, daten):
        if teil not in self.felder:
            raise Ungueltig("Unbekanntes Feld.")
        return self.felder[teil], teil


class Liste(Feld):
    """Liste gleichartiger Einträge; `fest` = immer genau so viele (z. B. drei Vorzüge).

    Zeilen aus Objekten bekommen eine feste Kennung „rid“. Pfade dürfen eine Zeile über diese Kennung
    ansprechen („waffen.a1b2c3d4.name“) – so trifft eine Änderung auch dann die richtige Zeile,
    wenn jemand anderes zwischendurch eine Zeile davor gelöscht hat."""

    def __init__(self, eintrag: Feld, maximal=30, start=0, fest=False):
        self.eintrag, self.maximal, self.start, self.fest = eintrag, maximal, start, fest

    def neuer_eintrag(self):
        e = self.eintrag.standard()
        if isinstance(e, dict):
            e["rid"] = secrets.token_hex(4)
        return e

    def standard(self):
        return [self.neuer_eintrag() for _ in range(self.start)]

    def bereinigen(self, wert):
        if not isinstance(wert, list):
            raise Ungueltig("Liste erwartet.")
        neu = [self.eintrag.bereinigen(e) for e in wert[: self.maximal]]
        if isinstance(self.eintrag, Objekt):
            gesehen = set()
            for e in neu:  # fehlende oder doppelte Kennungen neu vergeben
                if not e["rid"] or e["rid"] in gesehen:
                    e["rid"] = secrets.token_hex(4)
                gesehen.add(e["rid"])
        if self.fest:
            neu += [self.neuer_eintrag() for _ in range(self.maximal - len(neu))]
        return neu

    def unter(self, teil, daten):
        for i, e in enumerate(daten):  # erst die feste Kennung, dann die Zeilennummer
            if isinstance(e, dict) and e.get("rid") == teil:
                return self.eintrag, i
        if teil.isdigit() and int(teil) < len(daten):
            return self.eintrag, int(teil)
        raise Ungueltig("Diese Zeile gibt es nicht (mehr).")


def zeile(**felder: Feld) -> Objekt:
    """Schema einer Listenzeile (mit fester Kennung „rid“)."""
    return Objekt({"rid": Text(12), **felder})


SCHEMA = Objekt({
    "id": Text(16),
    "besitzer": Text(16),  # Konto, dem die Figur gehört (nur über Speicher.besitzer_setzen änderbar)
    "name": Text(start="Neuer Charakter"),
    "spieler": Text(),
    "hintergrund": Text(),
    "stufe": Zahl(1, MAX_STUFE, 1),
    "ep": Zahl(0, 9999),
    "fertigkeitspunkte": Zahl(0, 99),       # beim Stufenaufstieg bekommen, noch nicht verteilt
    "attribut_steigerungen": Zahl(0, 5),    # schon mit Fertigkeitspunkten gesteigerte Attribute (kosten 1, 2, 3 …)
    "aussenseiter": Haken(),                # Außenseiter-Regel bei der Erschaffung: Attribute nie mit Punkten steigern
    "attribute": Objekt({k: Zahl(3, 18, 10) for k, _, _ in ATTRIBUTE}),
    "fertigkeiten": Objekt({k: Stufe() for k, _, _ in FERTIGKEITEN}),
    "vorzuege": Liste(Text(), maximal=3, start=3, fest=True),
    # Schwerpunkte haben Stufe 1–2; wahl: Spezialist = Fertigkeit, Naturbelassen = Attribut(e)
    "schwerpunkte": Liste(zeile(name=Text(), stufe=Zahl(1, 2, 1), wahl=Text(40)), start=1),
    "wunderkind": Text(3),                  # Attribut des Vorzugs „Wunderkind“ (gibt +3 statt +2)
    "lp": Objekt({"aktuell": Zahl(-99, 999, 4), "max": Zahl(0, 999, 4)}),
    "belastung": Zahl(0, 99, 0.0, komma=True),
    "lebensstil_mod": Zahl(-5, 5),
    "auf_ziel": Haken(),
    "ruestung": Objekt({"name": Text(), "rk_nah": Zahl(0, 30, 10), "rk_fern": Zahl(0, 30, 10),
                        "abfangen": Zahl(0, 99), "trauma_schwelle": Zahl(0, 20, 6)}),
    "waffen": Liste(zeile(
        name=Text(), reichweite=Text(), schaden=Text(), schock=Text(), trauma_wuerfel=Text(),
        trauma_faktor=Text(), munition=Text(), mods=Text(), attribut=Text(start="ges"), fertigkeit=Text(start="schiessen"),
    ), start=1),
    "cyberware": Liste(zeile(name=Text(), kosten=Zahl(0, 10**9), typ=Text(), tarnung=Text(),
                             belastung=Zahl(0, 99, 0.0, komma=True), wirkung=Text(400))),
    # laufende Wirkungen von Drogen/Medikamenten: dauer "szene" | "frei" | "runden" (rest = verbleibende Kampfrunden)
    "wirkungen": Liste(zeile(name=Text(60), solange=Text(200), dauer=Text(10), rest=Zahl(0, 99),
                             ende_lp=Zahl(-99, 99), ende_belastung=Zahl(0, 99, 0.0, komma=True), je_runde=Text(20)),
                       maximal=12),
    # was in dieser Szene schon verbraucht ist („wiederholen:meisterhaft“ …) – der Szenenwechsel leert es
    "szene_genutzt": Liste(Text(80), maximal=60),
    "griffbereit": Liste(zeile(name=Text(), last=Zahl(0, 99))),
    "verstaut": Liste(zeile(name=Text(), last=Zahl(0, 99))),
    "geld": Zahl(-10**9, 10**9, 500),
    "schwere_verletzungen": Text(4000),
    **{k: Text(4000) for k, _, _ in FREITEXTE},
})

PFADTEIL = re.compile(r"^(?:[a-z_]{1,40}|\d{1,2}|[0-9a-f]{1,12})$")


def neuer_charakter(name: str = "Neuer Charakter") -> dict:
    return {**SCHEMA.standard(), "id": secrets.token_hex(4), "name": name}


def bereinigter_charakter(daten) -> dict:
    c = SCHEMA.bereinigen(daten)
    c["id"] = str(daten.get("id") or secrets.token_hex(4))[:16]
    return c


def feld_setzen(c: dict, pfad: str, wert=None, op: str | None = None) -> dict:
    """Wert am Pfad setzen („name“, „lp.aktuell“, „waffen“, „waffen.2“, „waffen.2.name“, „vorzuege.1“).
    op="anhaengen": leere Zeile an die Liste am Pfad hängen; op="entfernen": Zeile am Pfad löschen."""
    teile = (pfad or "").split(".")
    if not 1 <= len(teile) <= 3 or not all(PFADTEIL.match(t) for t in teile) or teile[0] in ("id", "besitzer"):
        raise Ungueltig("Unbekanntes Feld.")
    neu = copy.deepcopy(c)
    schema: Feld = SCHEMA
    eltern_schema: Feld = SCHEMA
    eltern: Any = None
    schluessel: Any = None
    daten: Any = neu
    for teil in teile:
        if teil == "rid":
            raise Ungueltig("Die Zeilenkennung ist fest.")
        eltern_schema = schema
        schema, schluessel = schema.unter(teil, daten)
        eltern, daten = daten, daten[schluessel]
    if op is None:
        eltern[schluessel] = schema.bereinigen(wert)
    elif op == "anhaengen" and isinstance(schema, Liste) and not schema.fest:
        if len(daten) >= schema.maximal:
            raise Ungueltig(f"Höchstens {schema.maximal} Zeilen.")
        daten.append(schema.neuer_eintrag())
    elif op == "entfernen" and isinstance(eltern_schema, Liste) and not eltern_schema.fest:
        del eltern[schluessel]
    else:
        raise Ungueltig("Unbekannte Änderung.")
    return neu


def atomar_schreiben(pfad: Path, daten: bytes) -> None:
    """Erst in eine Nachbardatei, dann umbenennen – so bleibt bei Absturz nie eine halbe Datei."""
    pfad.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=pfad.parent, prefix=".tmp-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(daten)
        os.replace(tmp, pfad)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def json_schreiben(pfad: Path, daten) -> None:
    atomar_schreiben(pfad, json.dumps(daten, ensure_ascii=False).encode())


def json_aus_text(text: str) -> dict:
    """Erstes JSON-Objekt aus einer Modellantwort (auch mit ```-Zaun oder Vorrede)."""
    anfang, ende = text.find("{"), text.rfind("}")
    if anfang < 0 or ende <= anfang:
        raise ValueError("kein JSON in der Antwort")
    daten = json.loads(text[anfang:ende + 1])
    if not isinstance(daten, dict):
        raise ValueError("JSON ist kein Objekt")
    return daten


def json_laden(pfad: Path, standard=None):
    """JSON-Datei lesen; fehlt sie oder ist sie kaputt, gilt der Standardwert."""
    try:
        return json.loads(Path(pfad).read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return standard


class Speicher:
    def __init__(self, ordner: Path):
        self.ordner = Path(ordner)
        self.lock = threading.RLock()
        self.charaktere: dict[str, dict] = {}
        self.szene = {"titel": "", "untertitel": ""}
        self.protokoll: list[dict] = []
        self._laden()

    def _laden(self) -> None:
        for datei in sorted((self.ordner / "charaktere").glob("*.json")):
            try:
                c = bereinigter_charakter(json.loads(datei.read_text(encoding="utf-8")))
            except (ValueError, OSError, AttributeError):
                continue  # kaputte Datei überspringen statt den ganzen Tisch zu blockieren
            self.charaktere[c["id"]] = c
        self.szene = json_laden(self.ordner / "szene.json", self.szene)
        self.protokoll = json_laden(self.ordner / "wuerfe.json", self.protokoll)

    def _charakter_schreiben(self, c: dict) -> None:
        json_schreiben(self.ordner / "charaktere" / f"{c['id']}.json", c)

    # Gespeicherte Charaktere werden nie verändert, nur ersetzt – deshalb dürfen sie ohne Kopie herausgegeben werden.
    def liste(self) -> list[dict]:
        with self.lock:
            return sorted(self.charaktere.values(), key=lambda c: c["name"].lower())

    def holen(self, cid: str) -> dict | None:
        with self.lock:
            return self.charaktere.get(cid)

    def anlegen(self, name: str = "Neuer Charakter", besitzer: str = "", daten: dict | None = None) -> dict:
        """Neuer Charakter – leer oder aus fertigen Daten (geführte Erstellung), in einem Schritt gespeichert."""
        with self.lock:
            c = bereinigter_charakter({**(daten or neuer_charakter(name)), "besitzer": besitzer})
            self.charaktere[c["id"]] = c
            self._charakter_schreiben(c)
            return c

    def aendern(self, cid: str, pfad: str, wert=None, op: str | None = None) -> dict:
        with self.lock:
            c = self.charaktere.get(cid)
            if c is None:
                raise NichtGefunden(cid)
            neu = feld_setzen(c, pfad, wert, op)
            self.charaktere[cid] = neu
            self._charakter_schreiben(neu)
            return neu

    def aendern_mehrere(self, cid: str, felder: dict) -> dict:
        """Mehrere Felder auf einmal setzen ({pfad: wert}) – ein Schreibvorgang; ist ein Wert ungültig, bleibt alles."""
        with self.lock:
            c = self.charaktere.get(cid)
            if c is None:
                raise NichtGefunden(cid)
            neu = c
            for pfad, wert in felder.items():
                neu = feld_setzen(neu, pfad, wert)
            self.charaktere[cid] = neu
            self._charakter_schreiben(neu)
            return neu

    def besitzer_setzen(self, cid: str, kid: str) -> dict:
        with self.lock:
            c = self.charaktere.get(cid)
            if c is None:
                raise NichtGefunden(cid)
            neu = {**c, "besitzer": kid}
            self.charaktere[cid] = neu
            self._charakter_schreiben(neu)
            return neu

    def loeschen(self, cid: str) -> bool:
        with self.lock:
            if self.charaktere.pop(cid, None) is None:
                return False
            (self.ordner / "charaktere" / f"{cid}.json").unlink(missing_ok=True)
            return True

    def szene_setzen(self, titel, untertitel) -> dict:
        with self.lock:
            self.szene = {"titel": Text().bereinigen(titel), "untertitel": Text().bereinigen(untertitel)}
            json_schreiben(self.ordner / "szene.json", self.szene)
            return dict(self.szene)

    def wurf_merken(self, wurf: dict) -> None:
        with self.lock:
            self.protokoll.append(wurf)
            del self.protokoll[:-MAX_PROTOKOLL]
            json_schreiben(self.ordner / "wuerfe.json", self.protokoll)

    def protokoll_leeren(self) -> None:
        with self.lock:
            self.protokoll = []
            json_schreiben(self.ordner / "wuerfe.json", self.protokoll)
