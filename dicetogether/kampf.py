"""Kampf-Tracker: Gegner mit Lebenspunkten, Initiative je Seite, Runden – gespeichert in kampf.json.

Ablauf (nur Spielmechanik, eigene Formulierung): Zu Beginn würfelt jede Seite einmal Initiative (1W8 + bester
GES-Modifikator der Seite), die höhere fängt an, bei Gleichstand die Gruppe. Dann wechseln sich die Seiten ab, bis der
Kampf endet – neu gewürfelt wird nicht. Gegner haben einfache Werte: LP, RK, Angriffsbonus, Schaden.
"""
from __future__ import annotations

import random
import re
import secrets
import threading
from contextlib import contextmanager
from pathlib import Path

from . import regeln
from .speicher import Objekt, Text, Ungueltig, Zahl, json_laden, json_schreiben

GEGNER = Objekt({
    "id": Text(12),
    "name": Text(60, "Gegner"),
    "lp": Zahl(-99, 999, 6),
    "lp_max": Zahl(1, 999, 6),
    "rk": Zahl(0, 30, 12),
    "angriff": Zahl(-5, 20, 1),
    "schaden": Text(20, "1W6"),
    "ini": Zahl(-3, 5, 0),      # GES-Modifikator für die Initiative
    "art": Text(4, "fern"),     # greift Nah- oder Fern-RK der Spielerfiguren an
})
MAX_GEGNER = 20
SEITEN = {"gruppe": "Gruppe", "gegner": "Gegner"}


def namensschluessel(name: str) -> str:
    """Name zum Vergleichen (regeln.norm); „Ganger 1“ ist der erste „Ganger“."""
    return re.sub(r" 1$", "", regeln.norm(name))


class Kampf:
    def __init__(self, ordner: Path):
        self.datei = Path(ordner) / "kampf.json"
        self.lock = threading.RLock()
        # haupt: Figur-Kennung → Runde, in der sie ihre Hauptaktion (z. B. Angriff) schon genutzt hat
        self.d = {"aktiv": False, "runde": 0, "am_zug": None, "erster": None, "ini": {}, "gegner": [], "haupt": {}}
        geladen = json_laden(self.datei, {})
        if isinstance(geladen, dict):
            self.d.update({k: geladen[k] for k in self.d if k in geladen})
            self.d["gegner"] = [self._gegner(g) for g in self.d["gegner"] if isinstance(g, dict)]
            haupt = self.d["haupt"] if isinstance(self.d["haupt"], dict) else {}
            self.d["haupt"] = {str(k): v for k, v in haupt.items() if isinstance(v, int)}

    def _schreiben(self) -> None:
        json_schreiben(self.datei, self.d)

    @staticmethod
    def _gegner(daten: dict) -> dict:
        g = GEGNER.bereinigen(daten)
        g["id"] = g["id"] or secrets.token_hex(4)
        g["art"] = "nah" if g["art"] == "nah" else "fern"
        g["lp_max"] = max(g["lp_max"], g["lp"])
        return g

    def stand(self) -> dict:
        with self.lock:
            return {**self.d, "gegner": [dict(g) for g in self.d["gegner"]], "ini": dict(self.d["ini"]),
                    "haupt": dict(self.d["haupt"])}

    # ---------------------------------------------------------------- Hauptaktion (Regelwerk: eine je Runde)

    def hauptaktion_pruefen(self, c: dict, nachtrag: bool = False) -> None:
        """Im laufenden Kampf handelt eine Figur nur, wenn die Gruppe am Zug ist – und einmal je Runde (z. B. ein
        Angriff). Außerhalb eines Kampfes gibt es keine Runden. Kampfunfähig (0 LP) geht beides nie.
        `nachtrag`: die KI erzählt den Zug der Gruppe erst, wenn schon die Gegner dran sind (Gruppenrunde) – dann zählt
        nur „einmal je Runde“."""
        if c["lp"]["aktuell"] <= 0:
            raise Ungueltig(f"{c['name']} ist kampfunfähig (0 LP) und kann nicht handeln.")
        with self.lock:
            if not self.d["aktiv"]:
                return
            if self.d["am_zug"] == "gegner" and not nachtrag:
                raise Ungueltig("Die Gegner sind gerade am Zug.")
            if self.d["haupt"].get(c["id"]) == self._haupt_runde(nachtrag):
                raise Ungueltig(f"{c['name']} hat die Hauptaktion dieser Runde schon genutzt – erst in der nächsten "
                                "Runde wieder (Bewegen und Sprechen gehen weiter).")

    @contextmanager
    def hauptaktion(self, c: dict, nachtrag: bool = False):
        """`with kampf.hauptaktion(c): <Aktion>` – prüft vorher, bucht nur, wenn die Aktion gelingt. Die Aktion darf
        nichts awaiten: sonst käme ein Doppelklick zwischen Prüfen und Buchen durch."""
        self.hauptaktion_pruefen(c, nachtrag)
        yield
        self.hauptaktion_buchen(c, nachtrag)

    def hauptaktion_buchen(self, c: dict, nachtrag: bool = False) -> None:
        with self.lock:
            if self.d["aktiv"]:
                self.d["haupt"][c["id"]] = self._haupt_runde(nachtrag)
                self._schreiben()

    def _haupt_runde(self, nachtrag: bool) -> int:
        """Haben die Gegner die Initiative, beginnt mit ihrem Zug schon die nächste Runde – ein Nachtrag der KI zum
        Zug der Gruppe gehört dann noch zur vorigen (aufrufen nur mit self.lock)."""
        return self.d["runde"] - int(nachtrag and self.d["am_zug"] == "gegner" and self.d["erster"] == "gegner")

    # ---------------------------------------------------------------- Gegner

    def gegner_hinzu(self, **werte) -> dict:
        werte = {k: v for k, v in werte.items() if k in GEGNER.felder and k not in ("id", "lp_max")}
        with self.lock:
            if len(self.d["gegner"]) >= MAX_GEGNER:
                raise Ungueltig(f"Höchstens {MAX_GEGNER} Gegner.")
            g = self._gegner({"lp_max": werte.get("lp"), **werte, "id": ""})
            # gleiche Namen durchnummerieren („Ganger“, „Ganger 2“ …), damit Angriffe eindeutig zugeordnet werden
            namen = {x["name"].lower() for x in self.d["gegner"]}
            basis, n = g["name"], 2
            while g["name"].lower() in namen:
                g["name"], n = f"{basis} {n}"[:60], n + 1
            self.d["gegner"].append(g)
            self._schreiben()
            return dict(g)

    def _finden(self, gid: str) -> dict:
        g = next((g for g in self.d["gegner"] if g["id"] == gid), None)
        if g is None:
            raise Ungueltig("Diesen Gegner gibt es nicht (mehr).")
        return g

    def gegner(self, gid: str) -> dict:
        with self.lock:
            return dict(self._finden(gid))

    def gegner_aendern(self, gid: str, **werte) -> dict:
        with self.lock:
            g = self._finden(gid)
            neu = self._gegner({**g, **{k: v for k, v in werte.items() if k in GEGNER.felder and k != "id"}})
            g.update(neu)
            self._schreiben()
            return dict(g)

    def gegner_entfernen(self, gid: str) -> None:
        with self.lock:
            self._finden(gid)
            self.d["gegner"] = [g for g in self.d["gegner"] if g["id"] != gid]
            self._schreiben()

    def gegner_am_zug(self) -> bool:
        with self.lock:
            return self.d["aktiv"] and self.d["am_zug"] == "gegner"

    def namen(self) -> set[str]:
        """Vergleichbare Namen aller Gegner (siehe namensschluessel)."""
        with self.lock:
            return {namensschluessel(g["name"]) for g in self.d["gegner"]}

    def gegner_nach_name(self, name: str) -> dict | None:
        """Für Steuerzeilen der KI: exakter Name, sonst eindeutiger Wortanfang („Ganger“ → „Ganger“ vor „Ganger 2“)."""
        n = namensschluessel(name)
        with self.lock:
            lebend = [g for g in self.d["gegner"] if g["lp"] > 0] or self.d["gegner"]
            for g in lebend:
                if namensschluessel(g["name"]) == n:
                    return dict(g)
            treffer = [g for g in lebend if n and regeln.norm(g["name"]).startswith(n)]
            return dict(treffer[0]) if treffer else None

    def treffer(self, gid: str, schaden: int) -> dict:
        with self.lock:
            g = self._finden(gid)
            g["lp"] = max(g["lp"] - max(int(schaden), 0), 0)
            self._schreiben()
            return dict(g)

    # ---------------------------------------------------------------- Ablauf

    def beginnen(self, charaktere: list[dict], rng: random.Random | None = None) -> list[dict]:
        """Initiative würfeln und Runde 1 starten. Ergebnis: die beiden Initiative-Würfe (fürs Protokoll)."""
        rng = rng or random.SystemRandom()
        with self.lock:
            mod_gruppe = max((regeln.abgeleitet(c)["mods"]["ges"] for c in charaktere), default=0)
            mod_gegner = max((g["ini"] for g in self.d["gegner"]), default=0)
            # Wachsam: die Gruppe würfelt zweimal und nimmt den besseren Wurf; ab Stufe 2 handelt sie immer zuerst
            wachsam = max((regeln.schwerpunkt_stufe(c, "wachsam") for c in charaktere), default=0)
            grund = ("Wachsam – die Gruppe handelt immer zuerst" if wachsam >= 2 else "Wachsam") if wachsam else ""
            wuerfe = [regeln.wurf_initiative(SEITEN["gruppe"], mod_gruppe, rng, zweimal=grund),
                      regeln.wurf_initiative(SEITEN["gegner"], mod_gegner, rng)]
            ini = {"gruppe": wuerfe[0]["summe"], "gegner": wuerfe[1]["summe"]}
            erster = "gruppe" if wachsam >= 2 or ini["gruppe"] >= ini["gegner"] else "gegner"  # Gleichstand: Gruppe
            self.d.update(aktiv=True, runde=1, am_zug=erster, erster=erster, ini=ini, haupt={})
            self._schreiben()
            return wuerfe

    def weiter(self) -> dict:
        """Die andere Seite ist dran; kommt die erste wieder an die Reihe, beginnt eine neue Runde."""
        with self.lock:
            if not self.d["aktiv"]:
                raise Ungueltig("Es läuft gerade kein Kampf.")
            andere = "gegner" if self.d["am_zug"] == "gruppe" else "gruppe"
            if andere == self.d["erster"]:
                self.d["runde"] += 1
            self.d["am_zug"] = andere
            self._schreiben()
            return self.stand()

    def beenden(self) -> None:
        with self.lock:
            self.d.update(aktiv=False, runde=0, am_zug=None, erster=None, ini={}, gegner=[], haupt={})
            self._schreiben()


def kampf_text(stand: dict) -> str:
    """Kampfstand für den Kontext der KI."""
    if not stand["aktiv"] and not stand["gegner"]:
        return ""
    kopf = (f"Runde {stand['runde']}, am Zug: {SEITEN.get(stand['am_zug'], '?')} "
            f"(Initiative Gruppe {stand['ini'].get('gruppe', '?')}, Gegner {stand['ini'].get('gegner', '?')})"
            if stand["aktiv"] else "noch nicht begonnen")
    zeilen = [f"- {g['name']}: LP {g['lp']}/{g['lp_max']}, RK {g['rk']}, Angriff {regeln.zeichen(g['angriff'])}, "
              f"Schaden {g['schaden']}" + (" – AUSGESCHALTET" if g["lp"] <= 0 else "") for g in stand["gegner"]]
    return f"## Kampf ({kopf})\n" + "\n".join(zeilen)
