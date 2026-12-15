"""Grundregel „Hitze“ von Cities Without Number – je Kampagne schaltbar (Standard: an).

Wie in regelwerk.py: Spielwerte stammen aus dem Regelwerk, alle Beschreibungen sind eigene Kurzfassungen – kein
Buchtext. Jedes Modul ist ein Schalter, den die Spielleitung je Kampagne setzt.
"""
from __future__ import annotations

import random

from . import regeln, regelwerk
from .speicher import Ungueltig

# ---------------------------------------------------------------- Module

MODULE = [
    {"key": "hitze", "name": "Hitze", "standard": True,
     "kurz": "Grundregel: Wie sehr Konzerne und Stadt der Gruppe auf den Fersen sind (0–10+)."},
]
MODUL_NACH_KEY = {m["key"]: m for m in MODULE}


def standard_module() -> dict[str, bool]:
    return {m["key"]: m["standard"] for m in MODULE}


def module_bereinigen(roh) -> dict[str, bool]:
    """Gespeicherte Schalter einer Kampagne: fehlende Module bekommen ihren Standard, Unbekanntes fällt weg."""
    roh = roh if isinstance(roh, dict) else {}
    return {k: bool(roh[k]) if k in roh else v for k, v in standard_module().items()}


def aktiv(schalter: dict | None) -> frozenset[str]:
    return frozenset(k for k, an in module_bereinigen(schalter).items() if an)


# ---------------------------------------------------------------- Hitze (Grundregel)

HITZE_MAX = 30
HITZE_STUFEN = [  # ab Wert, Kurzbeschreibung (eigene Worte)
    (0, "Die Konzerne lassen die Gruppe in Ruhe – saubere Profis sind nützlich."),
    (1, "Die Büros und Wachen der Opfer meiden; sonst keine Jagd. Gefangene überleben meist."),
    (4, "Ernsthafte Verfolgung bei Aufträgen; Gefangene werden eher getötet."),
    (6, "Man will die Gruppe tot sehen: mindestens ein Killerteam ist auf ihrer Spur – untertauchen oder kämpfen."),
    (8, "Mehrere, deutlich stärkere Teams jagen die Gruppe; nur ein blutiger Sieg schreckt sie ab."),
    (10, "Ein Megakonzern oder die Stadt selbst will die Gruppe und alle ihre Leute vernichten."),
]
HITZE_ANLAESSE = [  # (Anlass, +Hitze) – bei mehreren gleichartigen zählt der schlimmste
    ("Stadtpolizist getötet", 3), ("vier oder mehr Polizisten getötet", 5),
    ("einfacher Konzernangestellter (nicht Wache) getötet", 1), ("Filialleitung getötet", 2),
    ("Regionalleitung getötet", 4), ("Konzernchef getötet", 10), ("Splittergranaten oder kleine Sprengsätze", 1),
    ("Wände gesprengt", 3), ("Konzerngebäude gesprengt", 5), ("wichtiges Konzerngebäude gesprengt", 10),
    ("großflächige Zerstörung", 5), ("Giftgas oder weit verteiltes Gift", 4), ("wichtigen Konzernplan vereitelt", 2),
    ("entscheidenden Konzernplan vereitelt", 5),
]
HITZE_ABBAU = [
    ("Untertauchen: erster Monat −1, danach je −1 nach weiteren 2, 4, 8, 16 Monaten", -1),
    ("Bestechung", -1), ("Strafe zahlen (nur bis Hitze 3): 1W6 × 1.000 $ × Hitze", -1),
    ("Racheversuch zurückgeschlagen", -2), ("Stellen (nur bis Hitze 3): 1W6 Monate Haft, danach Hitze 0", 0),
    ("Gratisarbeit für den beleidigten Konzern", 0),
]


def hitze_text(wert: int) -> str:
    return next(t for ab, t in reversed(HITZE_STUFEN) if wert >= ab)


def strafe_wurf(hitze: int, rng: random.Random | None = None) -> dict:
    """Strafe zahlen, um eine Hitze-Stufe loszuwerden: 1W6 × 1.000 $ × Hitze (nur bis Hitze 3)."""
    if not 1 <= hitze <= 3:
        raise Ungueltig("Strafe zahlen geht nur bei Hitze 1 bis 3.")
    wurf = regeln.wurf_frei("1W6", "Strafe gegen Hitze", rng=rng)
    wurf["betrag"] = wurf["summe"] * 1000 * hitze
    wurf["folge"] = f"{regelwerk.zeigen_preis(wurf['betrag'])} Strafe – Hitze −1"
    return wurf


# ---------------------------------------------------------------- Für die KI

def pruefen_text(module: frozenset[str]) -> str:
    """Was die KI beim Prüfen der Aktionen auf Proben wegen eingeschalteter Zusatzregeln zusätzlich beachten muss."""
    return ""


def regeln_text(module: frozenset[str]) -> str:
    """Kurzfassung der eingeschalteten Zusatzregeln für die KI-Spielleitung (eigene Worte)."""
    teile = []
    if "hitze" in module:
        anlaesse = "; ".join(f"{a} +{n}" for a, n in HITZE_ANLAESSE)
        teile.append(
            "Hitze (Ruf der Gruppe bei Konzernen und Stadt; der aktuelle Wert steht unter „## Hitze der Gruppe“). Stufen: "
            + "; ".join(f"ab {ab}: {t}" for ab, t in HITZE_STUFEN) + "\n"
            "Rücksichtsloses, zerstörerisches Vorgehen bringt Hitze; saubere Arbeit nicht. Persönliche Feinde (Gangboss, "
            "gedemütigter Manager) sind davon unabhängig. Anlässe: " + anlaesse + ". Bei mehreren gleichartigen zählt "
            "der schlimmste. Abbau: Untertauchen, Bestechung, Strafe, zurückgeschlagene Racheakte.\n"
            "Lass die Hitze spürbar werden (Verfolger, Kopfgeld, misstrauische Kontakte). Steigt oder fällt sie, schreib "
            "[HITZE +Zahl | Anlass] bzw. [HITZE -Zahl | Grund] – der Tisch rechnet.")
    return ("## Zusatzregeln dieser Kampagne\n" + "\n".join(f"- {t}" for t in teile)) if teile else ""
