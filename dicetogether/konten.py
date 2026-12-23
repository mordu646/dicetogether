"""Konten für Spielleitung und Spieler – gespeichert in konten.json, ohne Datenbank und ohne Zusatzpakete.

- Passwörter: scrypt (Python-Standardbibliothek) mit eigenem Salz je Konto, nie im Klartext.
- Sitzung: Cookie „kid.version.ablauf.signatur“ (HMAC-SHA256 mit einem zufälligen Server-Geheimnis). Ändert sich das
  Passwort oder wird das Konto gelöscht, passt die Version nicht mehr – alle alten Sitzungen sind sofort ungültig.
- Ersteinrichtung: Solange es kein Konto gibt, kann die Spielleitung nur mit dem Einrichtungscode angelegt werden
  (steht in einrichtung.txt im Datenordner und im Server-Log) – so kann sich niemand Fremdes zuerst eintragen.
- Inhaber: das Konto, das Dicetogether eingerichtet hat (bei älteren Tischen die älteste Spielleitung). Andere
  Spielleitungen können ihn weder löschen noch zum Spieler machen.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
import time
from pathlib import Path

from .speicher import Text, Ungueltig, json_laden, json_schreiben

SITZUNG_TAGE = 30
ROLLEN = ("sl", "spieler")
SPRACHEN = ("de", "en")  # Oberfläche je Konto; fehlt sie, fragt der Tisch beim Anmelden einmal nach
NEUES_STAND = "2026-12-15"  # Stand von „Was ist neu“ (#dlg-neues in tisch.html) – neues Datum = alle sehen es einmal
MIN_PASSWORT = 8


def _hash(passwort: str, salz: bytes) -> str:
    return hashlib.scrypt(passwort.encode(), salt=salz, n=2**14, r=8, p=1, dklen=32).hex()


class Konten:
    def __init__(self, ordner: Path):
        self.ordner = Path(ordner)
        self.datei = self.ordner / "konten.json"
        self.lock = threading.RLock()
        d = json_laden(self.datei, {}) or {}
        self.d = {"geheim": d.get("geheim") or secrets.token_hex(32),
                  "konten": d.get("konten") or {}}
        if d.get("inhaber") in self.d["konten"]:
            self.d["inhaber"] = d["inhaber"]
        else:  # älterer Tisch: die älteste Spielleitung (sonst die erste, die `anlegen` anlegt)
            sl = [(k.get("erstellt", 0), kid) for kid, k in self.d["konten"].items() if k["rolle"] == "sl"]
            self.d["inhaber"] = min(sl)[1] if sl else None
        if d != self.d:
            self._schreiben()
        self.einrichtungscode = None
        if not self.d["konten"]:
            self.einrichtungscode = secrets.token_urlsafe(9)
            (self.ordner / "einrichtung.txt").write_text(self.einrichtungscode + "\n", encoding="utf-8")

    def _schreiben(self) -> None:
        json_schreiben(self.datei, self.d)

    # ---------------------------------------------------------------- Konten

    def oeffentlich(self, kid: str, k: dict) -> dict:
        return {"id": kid, "name": k["name"], "rolle": k["rolle"], "inhaber": kid == self.d["inhaber"],
                "sprache": k.get("sprache"), "neues": NEUES_STAND if k.get("neues") != NEUES_STAND else None}

    def liste(self) -> list[dict]:
        with self.lock:
            return sorted((self.oeffentlich(kid, k) for kid, k in self.d["konten"].items()),
                          key=lambda k: (k["rolle"] != "sl", k["name"].lower()))

    def holen(self, kid: str) -> dict | None:
        with self.lock:
            k = self.d["konten"].get(kid)
            return self.oeffentlich(kid, k) if k else None

    def _name_pruefen(self, name, ausser: str | None = None) -> str:
        name = " ".join(Text(40).bereinigen(name).split())
        if not name:
            raise Ungueltig("Bitte einen Namen angeben.")
        if any(k["name"].lower() == name.lower() and kid != ausser for kid, k in self.d["konten"].items()):
            raise Ungueltig("Diesen Namen gibt es schon.")
        return name

    @staticmethod
    def _passwort_pruefen(passwort) -> str:
        if not isinstance(passwort, str) or len(passwort) < MIN_PASSWORT:
            raise Ungueltig(f"Das Passwort braucht mindestens {MIN_PASSWORT} Zeichen.")
        if len(passwort) > 200:
            raise Ungueltig("Das Passwort ist zu lang.")
        return passwort

    def _neuer_hash(self, passwort) -> dict:
        """Passwort prüfen und mit frischem Salz hashen → {"salz", "hash"} fürs Konto."""
        salz = secrets.token_bytes(16)
        return {"salz": salz.hex(), "hash": _hash(self._passwort_pruefen(passwort), salz)}

    def _konto(self, kid: str) -> dict:
        k = self.d["konten"].get(kid)
        if not k:
            raise Ungueltig("Konto nicht gefunden.")
        return k

    @staticmethod
    def _rolle_pruefen(rolle) -> str:
        if rolle not in ROLLEN:
            raise Ungueltig("Unbekannte Rolle.")
        return rolle

    def anlegen(self, name, passwort, rolle: str = "spieler") -> dict:
        rolle = self._rolle_pruefen(rolle)
        geheim = self._neuer_hash(passwort)  # dauert ~50 ms – außerhalb der Sperre
        with self.lock:
            name = self._name_pruefen(name)
            kid = secrets.token_hex(6)
            self.d["konten"][kid] = {"name": name, "rolle": rolle, **geheim, "version": 1, "erstellt": int(time.time()),
                                     "neues": NEUES_STAND}  # wer neu ist, muss nicht wissen, was früher anders war
            if self.d["inhaber"] is None and rolle == "sl":  # die erste Spielleitung (beim Einrichten)
                self.d["inhaber"] = kid
            self._schreiben()
            return self.oeffentlich(kid, self.d["konten"][kid])

    def einrichten(self, code, name, passwort) -> dict:
        """Erstes Konto (Spielleitung) – nur mit dem Einrichtungscode und nur, solange es noch keins gibt."""
        with self.lock:
            if self.d["konten"] or not self.einrichtungscode:
                raise Ungueltig("Dicetogether ist schon eingerichtet.")
            if not isinstance(code, str) or not hmac.compare_digest(code.encode(), self.einrichtungscode.encode()):
                raise Ungueltig("Der Einrichtungscode stimmt nicht.")
            konto = self.anlegen(name, passwort, "sl")
            self.einrichtungscode = None
            (self.ordner / "einrichtung.txt").unlink(missing_ok=True)
            return konto

    def passwort_setzen(self, kid: str, passwort) -> None:
        geheim = self._neuer_hash(passwort)
        with self.lock:
            k = self._konto(kid)
            k.update(**geheim, version=k["version"] + 1)  # meldet alle alten Sitzungen ab
            self._schreiben()

    def umbenennen(self, kid: str, name) -> dict:
        with self.lock:
            k = self._konto(kid)
            k["name"] = self._name_pruefen(name, ausser=kid)
            self._schreiben()
            return self.oeffentlich(kid, k)

    def rolle_setzen(self, kid: str, rolle) -> dict:
        """Spieler ↔ Spielleitung – es darf mehrere Spielleitungen geben, aber nie keine."""
        rolle = self._rolle_pruefen(rolle)
        with self.lock:
            k = self._konto(kid)
            if rolle != "sl" and kid == self.d["inhaber"]:  # so gibt es auch immer eine Spielleitung
                raise Ungueltig("Der Inhaber dieses Tisches bleibt Spielleitung.")
            k["rolle"] = rolle
            self._schreiben()
            return self.oeffentlich(kid, k)

    def sprache_setzen(self, kid: str, sprache) -> dict:
        if sprache not in SPRACHEN:
            raise Ungueltig("Unbekannte Sprache.")
        with self.lock:
            k = self._konto(kid)
            k["sprache"] = sprache
            self._schreiben()
            return self.oeffentlich(kid, k)

    def neues_gelesen(self, kid: str) -> None:
        with self.lock:
            self._konto(kid)["neues"] = NEUES_STAND
            self._schreiben()

    def loeschen(self, kid: str) -> None:
        with self.lock:
            k = self._konto(kid)
            if kid == self.d["inhaber"]:
                raise Ungueltig("Das Konto des Inhabers kann nicht gelöscht werden.")
            del self.d["konten"][kid]
            self._schreiben()

    def pruefen(self, name, passwort) -> dict | None:
        """Anmeldung: Konto bei passendem Namen + Passwort, sonst None (gleich lange Prüfung, ob es den Namen gibt
        oder nicht – verrät nicht, welche Namen existieren)."""
        if not isinstance(name, str) or not isinstance(passwort, str) or len(passwort) > 200:
            return None
        with self.lock:
            treffer = next(((kid, k) for kid, k in self.d["konten"].items()
                            if k["name"].lower() == " ".join(name.split()).lower()), None)
        kid, k = treffer or (None, {"salz": "00" * 16, "hash": ""})
        ok = hmac.compare_digest(_hash(passwort, bytes.fromhex(k["salz"])), k["hash"])
        return self.oeffentlich(kid, k) if ok and kid else None

    # ---------------------------------------------------------------- Sitzung

    def _signatur(self, text: str) -> str:
        return hmac.new(bytes.fromhex(self.d["geheim"]), text.encode(), hashlib.sha256).hexdigest()

    def sitzung_ausstellen(self, kid: str) -> str:
        with self.lock:
            text = f"{kid}.{self.d['konten'][kid]['version']}.{int(time.time()) + SITZUNG_TAGE * 86400}"
        return f"{text}.{self._signatur(text)}"

    def sitzung_pruefen(self, wert: str | None) -> dict | None:
        if not wert or wert.count(".") != 3:
            return None
        text, signatur = wert.rsplit(".", 1)
        if not hmac.compare_digest(signatur, self._signatur(text)):
            return None
        kid, version, ablauf = text.split(".")
        with self.lock:
            k = self.d["konten"].get(kid)
            if not k or str(k["version"]) != version or not ablauf.isdigit() or int(ablauf) < time.time():
                return None
            return self.oeffentlich(kid, k)
