"""Protokoll: alles, was am Tisch gespielt wurde – lückenlos und dauerhaft.

Der Verlauf in kampagne.json ist das Arbeitsgedächtnis der KI und wird gekürzt, das Protokoll (Tabelle
`protokoll` in dicetogether.db) wird nur ergänzt. Weg ist es nur, wenn die Spielleitung das Abenteuer ausdrücklich
komplett löscht. Einträge stehen in derselben Reihenfolge wie im Verlauf (`reihe`): Eine Antwort der Spielleitung
reserviert beim Start ihren Platz (noch ohne Text) und bekommt ihn, wenn sie fertig ist.
"""
from __future__ import annotations

import bisect
import json
import time

from .datenbank import Datenbank

EIGENE_FELDER = {"id", "rolle", "name", "charakter_id", "text", "schreibt"}  # alles andere landet in `mehr`
FELDER = ("nr", "nid", "sitzung", "zeit", "rolle", "name", "charakter_id", "text", "mehr", "entfernt")


def _mehr(n: dict) -> str:
    return json.dumps({k: v for k, v in n.items() if k not in EIGENE_FELDER}, ensure_ascii=False, sort_keys=True)


class Protokoll:
    def __init__(self, datenbank: Datenbank):
        self.datenbank = datenbank
        self.db, self.lock = datenbank.db, datenbank.lock

    @staticmethod
    def _einfuegen(db, kampagne: str, sitzung: int, n: dict, reihe: float | None = None, zeit: float | None = None):
        """Ohne `reihe`: hinten anhängen."""
        db.execute("INSERT OR IGNORE INTO protokoll (kampagne, nid, reihe, sitzung, zeit, rolle, name, charakter_id, "
                   "text, mehr, schreibt) VALUES (?, ?, coalesce(?, (SELECT coalesce(max(reihe), 0) + 1 FROM protokoll "
                   "WHERE kampagne = ?)), ?, ?, ?, ?, ?, ?, ?, ?)",
                   (kampagne, n["id"], reihe, kampagne, sitzung, zeit, n.get("rolle") or "", n.get("name") or "",
                    n.get("charakter_id"), n.get("text") or "", _mehr(n), int(bool(n.get("schreibt")))))

    @classmethod
    def _einreihen(cls, db, kampagne: str, fehlt: list[tuple[int, dict]], reihen: list[float], bis: float) -> None:
        """Fehlende Einträge direkt vor die Reihe `bis` setzen – gleichmäßig zwischen `bis` und den Eintrag, der in
        der Datenbank davor steht (`reihen`: alle vorhandenen, sortiert)."""
        i = bisect.bisect_left(reihen, bis)
        von = reihen[i - 1] if i else 0.0
        for k, (sitzung, n) in enumerate(fehlt, 1):
            cls._einfuegen(db, kampagne, sitzung, n, reihe=von + (bis - von) * k / (len(fehlt) + 1))

    @staticmethod
    def _korrigieren(db, nr: int, alt: str, text: str) -> None:
        db.execute("INSERT INTO fassung (nr, zeit, text) VALUES (?, ?, ?)", (nr, time.time(), alt))
        db.execute("UPDATE protokoll SET text = ? WHERE nr = ?", (text, nr))

    def anhaengen(self, kampagne: str, sitzung: int, n: dict) -> None:
        with self.lock:
            self._einfuegen(self.db, kampagne, sitzung, n, zeit=time.time())

    def fertig(self, kampagne: str, sitzung: int, n: dict) -> None:
        """Platzhalter bekommt den fertigen Text (Zeitpunkt: jetzt – die Stelle in der Reihe bleibt). Fehlt der
        Platzhalter (sein Schreiben war gescheitert), kommt die Antwort hinten dazu."""
        with self.lock:
            if not self.db.execute("UPDATE protokoll SET text = ?, mehr = ?, schreibt = 0, zeit = ? "
                                   "WHERE kampagne = ? AND nid = ?",
                                   (n.get("text") or "", _mehr(n), time.time(), kampagne, n["id"])).rowcount:
                self._einfuegen(self.db, kampagne, sitzung, {**n, "schreibt": False}, zeit=time.time())

    def mehr_setzen(self, kampagne: str, n: dict) -> None:
        """Proben abgehakt, Fund genommen …: die Zusatzfelder eines Eintrags nachziehen."""
        with self.lock:
            self.db.execute("UPDATE protokoll SET mehr = ? WHERE kampagne = ? AND nid = ?", (_mehr(n), kampagne, n["id"]))

    def korrigieren(self, kampagne: str, nid: str, text: str) -> None:
        """Neuer Text – der alte bleibt als frühere Fassung erhalten."""
        with self.datenbank.transaktion() as db:
            zeile = db.execute("SELECT nr, text FROM protokoll WHERE kampagne = ? AND nid = ?", (kampagne, nid)).fetchone()
            if zeile and zeile[1] != text:
                self._korrigieren(db, zeile[0], zeile[1], text)

    def entfernen(self, kampagne: str, n: dict) -> None:
        """Platzhalter (laut Verlauf) verschwinden ganz, fertige Einträge (neu erzählt) bleiben als entfernt stehen –
        mit ihrem Text, auch wenn er wegen eines gescheiterten Schreibens noch nicht im Protokoll war."""
        with self.lock:
            if n.get("schreibt"):
                self.db.execute("DELETE FROM protokoll WHERE kampagne = ? AND nid = ?", (kampagne, n["id"]))
            else:
                self.db.execute("UPDATE protokoll SET text = ?, mehr = ?, schreibt = 0, entfernt = ? "
                                "WHERE kampagne = ? AND nid = ? AND entfernt IS NULL",
                                (n.get("text") or "", _mehr(n), time.time(), kampagne, n["id"]))

    def abgleichen(self, kampagne: str, eintraege: list[tuple[int, dict]]) -> None:
        """Verlauf → Protokoll beim Start: übernimmt, was fehlt (bestehende Kampagnen und Archive, ein früher
        fehlgeschlagenes Schreiben) an seiner Stelle zwischen den Nachbarn, zieht Texte und Zusatzfelder nach und
        räumt Platzhalter weg, die beim Beenden noch schrieben. `eintraege`: (Sitzung, Verlaufseintrag) in
        Verlaufsreihenfolge."""
        with self.datenbank.transaktion() as db:
            db.execute("DELETE FROM protokoll WHERE kampagne = ? AND schreibt = 1", (kampagne,))
            da = {nid: rest for nid, *rest in db.execute(
                "SELECT nid, nr, reihe, text, mehr FROM protokoll WHERE kampagne = ?", (kampagne,))}
            reihen = sorted(reihe for _, reihe, _, _ in da.values())
            fehlt: list[tuple[int, dict]] = []
            for sitzung, n in eintraege:
                if n.get("schreibt"):
                    continue
                if n["id"] not in da:
                    fehlt.append((sitzung, n))
                    continue
                nr, reihe, text, mehr = da[n["id"]]
                self._einreihen(db, kampagne, fehlt, reihen, reihe)
                fehlt = []
                if text != (n.get("text") or ""):
                    self._korrigieren(db, nr, text, n.get("text") or "")
                if mehr != (neu := _mehr(n)):
                    db.execute("UPDATE protokoll SET mehr = ? WHERE nr = ?", (neu, nr))
            self._einreihen(db, kampagne, fehlt, reihen, (reihen[-1] if reihen else 0) + 1)

    def liste(self, kampagne: str, entfernte: bool = False) -> list[dict]:
        """Das Protokoll eines Abenteuers in Tisch-Reihenfolge (ohne Platzhalter; neu Erzähltes nur mit `entfernte`)."""
        with self.lock:
            zeilen = self.db.execute(
                f"SELECT {', '.join(FELDER)} FROM protokoll WHERE kampagne = ? AND schreibt = 0"
                + ("" if entfernte else " AND entfernt IS NULL") + " ORDER BY reihe, nr", (kampagne,)).fetchall()
        return [d | {"mehr": json.loads(d["mehr"])} for d in (dict(zip(FELDER, z)) for z in zeilen)]

    def fassungen(self, nr: int) -> list[str]:
        """Frühere Texte eines Eintrags, der älteste zuerst."""
        with self.lock:
            return [t for (t,) in self.db.execute("SELECT text FROM fassung WHERE nr = ? ORDER BY rowid", (nr,))]
