"""Die Datenbank von Dicetogether: daten/dicetogether.db (SQLite).

SQLite statt eines Datenbank-Servers: eine Datei neben den übrigen Daten, gesichert wird sie mit dem Ordner.
Eine Verbindung für alles (Protokoll, Gedächtnis, später Drehbücher), damit Änderungen über mehrere Tabellen in
einer Transaktion gehen. Der Aufbau wächst in Schritten (SCHEMA) – PRAGMA user_version merkt sich, wie weit eine
Datei schon ist; neue Schritte nur hinten anhängen, alte nie ändern.
"""
from __future__ import annotations

import logging
import sqlite3
import threading
import weakref
from contextlib import contextmanager
from pathlib import Path

from .speicher import Ungueltig

log = logging.getLogger("dicetogether.datenbank")


def alte_datei_umziehen(daten: Path) -> None:
    """Bis 10.12.2026 hieß die Datenbank spieltisch.db: einmalig umbenennen – die WAL-Dateien zuerst und mit, sonst
    gingen noch nicht eingespielte Schreibvorgänge verloren. Bricht es mittendrin ab, holt der nächste Start den Rest."""
    if (daten / "dicetogether.db").exists() or not (daten / "spieltisch.db").exists():
        return
    for endung in ("-wal", "-shm", ""):
        alt = daten / f"spieltisch.db{endung}"
        if alt.exists():
            alt.rename(daten / f"dicetogether.db{endung}")
    log.info("Datenbank spieltisch.db → dicetogether.db umbenannt")

SCHEMA = [
    # 1 – Protokoll (protokoll.py)
    """
    CREATE TABLE protokoll (
        nr INTEGER PRIMARY KEY,
        kampagne TEXT NOT NULL,
        nid TEXT NOT NULL,                   -- Kennung des Verlaufseintrags
        reihe REAL NOT NULL,                 -- Reihenfolge am Tisch (Nachgetragenes rutscht dazwischen)
        sitzung INTEGER NOT NULL,
        zeit REAL,                           -- NULL: nachträglich übernommen, Zeitpunkt unbekannt
        rolle TEXT NOT NULL,                 -- spieler | spielleitung | wurf
        name TEXT NOT NULL,
        charakter_id TEXT,
        text TEXT NOT NULL,
        mehr TEXT NOT NULL,                  -- übrige Felder des Eintrags als JSON (Wurf, Proben, Funde …)
        schreibt INTEGER NOT NULL DEFAULT 0, -- Platzhalter einer Antwort, die gerade entsteht
        entfernt REAL,                       -- neu erzählt: steht noch da, gehört aber nicht mehr zur Geschichte
        UNIQUE (kampagne, nid)
    );
    CREATE INDEX protokoll_reihe ON protokoll (kampagne, reihe);
    CREATE TABLE fassung (                   -- frühere Texte nachträglich korrigierter Antworten
        nr INTEGER NOT NULL REFERENCES protokoll (nr) ON DELETE CASCADE,
        zeit REAL NOT NULL,
        text TEXT NOT NULL
    );
    CREATE INDEX fassung_nr ON fassung (nr);
    """,
    # 2 – Langzeitgedächtnis (gedaechtnis.py)
    """
    CREATE TABLE eintrag (
        id INTEGER PRIMARY KEY,
        kampagne TEXT NOT NULL,
        typ TEXT NOT NULL,                   -- nsc | ort | fraktion | faden
        name TEXT NOT NULL,
        schluessel TEXT NOT NULL,            -- Vergleichsform des Namens (regeln.norm)
        beschreibung TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'aktiv',-- aktiv | erledigt (Fäden)
        zuerst INTEGER NOT NULL,             -- Sitzung, in der er auftauchte …
        zuletzt INTEGER NOT NULL,            -- … und zuletzt geändert wurde
        geaendert REAL NOT NULL,
        UNIQUE (kampagne, typ, schluessel)
    );
    """,
    # 3 – andere Namen eines Eintrags (zusammengeführt oder umbenannt), mit „|“ getrennt
    """
    ALTER TABLE eintrag ADD COLUMN aliase TEXT NOT NULL DEFAULT '';
    """,
]


class Datenbank:
    notbetrieb = False  # Datei ließ sich nicht öffnen – es wird nur im Arbeitsspeicher geschrieben

    def __init__(self, datei: Path | str):
        self.lock = threading.Lock()
        # isolation_level=None: jede Anweisung gilt sofort; mehrere zusammen nur in `transaktion`
        self.db = sqlite3.connect(datei, check_same_thread=False, isolation_level=None)
        weakref.finalize(self, self.db.close)
        self.db.execute("PRAGMA foreign_keys = ON")
        stand = self.db.execute("PRAGMA user_version").fetchone()[0]
        for nr, skript in enumerate(SCHEMA[stand:], stand + 1):
            try:
                self.db.executescript(f"BEGIN; {skript}; PRAGMA user_version = {nr}; COMMIT;")
            except BaseException:
                if self.db.in_transaction:
                    self.db.rollback()
                raise

    @classmethod
    def oeffnen(cls, datei: Path) -> Datenbank:
        """Kaputte Datei, falsche Rechte …: das Spiel geht vor – dann bis zum Neustart nur im Arbeitsspeicher."""
        try:
            return cls(datei)
        except Exception:
            log.exception("Datenbank %s lässt sich nicht öffnen – bis zum Neustart nur im Arbeitsspeicher", datei)
            notfall = cls(":memory:")
            notfall.notbetrieb = True
            return notfall

    def loeschen(self, kampagne: str) -> None:
        """Abenteuer komplett gelöscht: alles, was ihm gehört (jede Tabelle mit Spalte `kampagne` – auch künftige),
        in einem Zug (ganz oder gar nicht)."""
        if self.notbetrieb:  # sonst wäre es nur im Arbeitsspeicher weg und nach dem Neustart wieder da
            raise Ungueltig("Die Datenbank ist gerade nicht erreichbar (siehe Server-Log) – endgültig löschen geht "
                            "erst nach einem Neustart von Dicetogether.")
        with self.transaktion() as db:
            tabellen = [n for (n,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
                        if any(spalte[1] == "kampagne" for spalte in db.execute(f'PRAGMA table_info("{n}")'))]
            for tabelle in tabellen:  # Namen aus dem eigenen Schema, nicht von außen
                db.execute(f'DELETE FROM "{tabelle}" WHERE kampagne = ?', (kampagne,))

    @contextmanager
    def transaktion(self):
        with self.lock:
            self.db.execute("BEGIN")
            try:
                yield self.db
                self.db.commit()
            except BaseException:  # auch ein gescheitertes COMMIT (Platte voll): sonst bliebe die Transaktion offen
                if self.db.in_transaction:
                    self.db.rollback()
                raise
