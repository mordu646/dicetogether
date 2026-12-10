"""Spielwerte für Cities Without Number: deutsche Bezeichnungen, abgeleitete Werte und Würfe.

Die Bezeichnungen sind eigene Übersetzungen; gerechnet wird nur mit den Spielmechaniken
(Modifikatoren, Rettungswürfe, Angriffsbonus), keine Regeltexte aus dem Buch.
"""
from __future__ import annotations

import random
import re
import secrets
import time
import unicodedata


def norm(s: str) -> str:
    """Vergleichsform für Namen: klein, ohne Akzente/Anführungszeichen, ß → ss, Umlaute → ae/oe/ue."""
    s = s.lower().replace("ß", "ss").replace("ä", "ae").replace("ö", "oe").replace("ü", "ue")
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9 ]+", " ", s).strip()


def lp_minus(lp: int, menge: int) -> int:
    """LP nach einem Verlust: höchstens bis 0 – wer schon bei 0 oder darunter liegt, bleibt, wo er ist."""
    return max(lp - menge, 0) if lp > 0 else lp


def lp_folge(name: str, menge: int, lp: int, lp_max: int) -> str:
    """Folgetext eines Treffers für Protokoll und KI, z. B. „Kira verliert 5 LP (1/6)“."""
    return f"{name} verliert {menge} LP ({lp}/{lp_max})" + (" – ausgeschaltet" if lp <= 0 else "")

ATTRIBUTE = [  # Schlüssel, Kürzel, Name
    ("str", "STÄ", "Stärke"),
    ("ges", "GES", "Geschick"),
    ("kon", "KON", "Konstitution"),
    ("int", "INT", "Intelligenz"),
    ("wei", "WEI", "Weisheit"),
    ("cha", "CHA", "Charisma"),
]
ATTRIBUT_NAMEN = {k: name for k, _, name in ATTRIBUTE}

FERTIGKEITEN = [  # Schlüssel, Name, naheliegendes Attribut für Proben (am Tisch frei änderbar)
    ("verwalten", "Verwalten", "int"), ("kontakte", "Kontakte", "cha"), ("fahren", "Fahren", "ges"),
    ("kraftakt", "Kraftakt", "str"), ("reparieren", "Reparieren", "int"), ("heilen", "Heilen", "int"),
    ("wissen", "Wissen", "int"), ("fuehren", "Führen", "cha"), ("bemerken", "Bemerken", "wei"),
    ("auftreten", "Auftreten", "cha"), ("programmieren", "Programmieren", "int"), ("faustkampf", "Faustkampf", "str"),
    ("schiessen", "Schießen", "ges"), ("schleichen", "Schleichen", "ges"), ("nahkampf", "Nahkampfwaffen", "str"),
    ("ueberleben", "Überleben", "wei"), ("reden", "Reden", "cha"), ("handeln", "Handeln", "cha"),
    ("arbeiten", "Arbeiten", "int"),
]
FERTIGKEIT_NAMEN = {k: name for k, name, _ in FERTIGKEITEN}


# Was eine Fertigkeit am Tisch abdeckt – kurz und in eigenen Worten (für den Bogen)
FERTIGKEIT_TEXT = {
    "verwalten": "Organisieren, Papierkram, Firmen und Behörden durchschauen, Budgets, Logistik.",
    "kontakte": "Leute kennen, Gefallen einfordern, Gerüchte und Ansprechpartner auftreiben.",
    "fahren": "Autos, Bikes, Drohnen steuern – Verfolgungsjagden, Stunts, Fluchtfahrten.",
    "kraftakt": "Heben, Klettern, Springen, Schwimmen, Türen eintreten, Ausdauer.",
    "reparieren": "Technik bauen, reparieren, umbauen, sabotieren; Fahrzeuge und Cyberware warten.",
    "heilen": "Erste Hilfe, Sterbende stabilisieren, Medikamente geben, Cyberware einbauen (mit Ausrüstung).",
    "wissen": "Bildung und Fachwissen: Geschichte, Wissenschaft, Recht, Kultur der Stadt.",
    "fuehren": "Andere anleiten und mitreißen, Moral halten, Befehle geben, Gruppen organisieren.",
    "bemerken": "Wahrnehmen, Spuren und Fallen entdecken, Lügen und Hinterhalte erkennen.",
    "auftreten": "Schauspiel, Musik, Reden vor Publikum, Verkleidung, Ablenkung durch Show.",
    "programmieren": "Hacken, Systeme knacken, Programme schreiben, im Netz und mit Cyberdecks arbeiten.",
    "faustkampf": "Kämpfen ohne Waffe – Schläge, Tritte, Griffe, Cyber-Fäuste.",
    "schiessen": "Pistolen, Gewehre, Schrotflinten, schwere und geworfene Waffen benutzen.",
    "schleichen": "Unbemerkt bewegen, verstecken, Schlösser öffnen, Taschendiebstahl.",
    "nahkampf": "Messer, Klingen, Knüppel und andere Nahkampfwaffen führen.",
    "ueberleben": "Draußen und auf der Straße zurechtkommen: Spuren lesen, Unterschlupf, Nahrung, Orientierung.",
    "reden": "Überzeugen, lügen, verhandeln, einschüchtern, bezirzen.",
    "handeln": "Kaufen und verkaufen, Preise drücken, Schwarzmarkt und Waren einschätzen.",
    "arbeiten": "Ein Beruf oder Handwerk (Koch, Barkeeper, Mechaniker …) – Arbeit und Fachjargon.",
}

# Stufenaufstieg: neue LP 1W6 + KON-Modifikator (mindestens 1), Fertigkeitspunkte zum Verteilen, neuer Schwerpunkt
PUNKTE_JE_STUFE = 3
SCHWERPUNKT_BEI_STUFE = (2, 5, 7, 10)
MAX_ATTRIBUT_STEIGERUNGEN = 5


def max_fertigkeit(stufe: int) -> int:
    """Höchste Fertigkeitsstufe, die eine Figur dieser Stufe lernen kann (1–2: 1, 3–5: 2, 6–8: 3, ab 9: 4)."""
    return 1 if stufe <= 2 else 2 if stufe <= 5 else 3 if stufe <= 8 else 4
STANDARD_ATTRIBUT = {k: a for k, _, a in FERTIGKEITEN}
KAMPF_FERTIGKEITEN = ("schiessen", "nahkampf", "faustkampf")

RETTUNGSWUERFE = [  # Schlüssel, Name, Attribute (das bessere zählt)
    ("koerper", "Körper", ("str", "kon")),
    ("ausweichen", "Ausweichen", ("ges", "int")),
    ("geist", "Geist", ("wei", "cha")),
    ("glueck", "Glück", ()),
]
RETTUNG_NAMEN = {k: name for k, name, _ in RETTUNGSWUERFE}

# Erfahrungspunkte, ab denen Stufe 2, 3, … 10 erreicht ist; danach je Stufe 24 mehr
EP_GRENZEN = [3, 6, 12, 18, 27, 39, 54, 72, 93]
EP_NACH_10 = 24
MAX_STUFE = 20


def modifikator(wert: int) -> int:
    if wert <= 3:
        return -2
    if wert <= 7:
        return -1
    if wert <= 13:
        return 0
    if wert <= 17:
        return 1
    return 2


def ep_fuer_stufe(stufe: int) -> int:
    """Erfahrungspunkte, die man für diese Stufe braucht (Stufe 1 = 0)."""
    if stufe <= 1:
        return 0
    if stufe <= 10:
        return EP_GRENZEN[stufe - 2]
    return EP_GRENZEN[-1] + (stufe - 10) * EP_NACH_10


def zeichen(zahl: int) -> str:
    return f"+{zahl}" if zahl >= 0 else str(zahl)


def abgeleitet(c: dict) -> dict:
    """Alles, was sich aus dem Bogen ausrechnen lässt – wird nie gespeichert, immer neu berechnet."""
    mods = {k: modifikator(c["attribute"][k]) for k, _, _ in ATTRIBUTE}
    stufe = c["stufe"]
    rettung = {}
    for key, _, attrs in RETTUNGSWUERFE:
        bester = max((mods[a] for a in attrs), default=0)
        rettung[key] = 16 - stufe - bester
    angriffsbonus = stufe if c["auf_ziel"] else stufe // 2
    belastung_dauerhaft = round(sum(float(cw["belastung"] or 0) for cw in c["cyberware"]), 2)
    wartung = sum(int(cw["kosten"] or 0) * 0.05 for cw in c["cyberware"])
    max_belastung = c["attribute"]["kon"] + c["lebensstil_mod"]
    ruestung = c["ruestung"]
    werte = {
        "mods": mods,
        "rettung": rettung,
        "angriffsbonus": angriffsbonus,
        "rk_nah": ruestung["rk_nah"] + mods["ges"],
        "rk_fern": ruestung["rk_fern"] + mods["ges"],
        "belastung_dauerhaft": belastung_dauerhaft,
        "belastung_max": max_belastung,
        "max_griffbereit": c["attribute"]["str"] // 2,
        "max_last": c["attribute"]["str"],
        "last_verstaut": sum(g["last"] for g in c["verstaut"]),
        "ep_naechste_stufe": ep_fuer_stufe(stufe + 1) if stufe < MAX_STUFE else None,
        "cyber_wartung": round(wartung),
    }
    werte["waffen_angriff"] = [sum(z for _, z in angriff_zuschlaege(c, w, werte)) for w in c["waffen"]]
    return werte


def angriff_zuschlaege(c: dict, w: dict, werte: dict) -> list[tuple[str, int]]:
    """Was zum W20 eines Angriffs dazukommt: Angriffsbonus, Kampffertigkeit (ungeübt −2), Attributmodifikator."""
    stufe = c["fertigkeiten"].get(w["fertigkeit"])
    return [
        ("Angriffsbonus", werte["angriffsbonus"]),
        (FERTIGKEIT_NAMEN.get(w["fertigkeit"], "Fertigkeit") if stufe is not None else "ungeübt",
         stufe if stufe is not None else -2),
        (ATTRIBUT_NAMEN.get(w["attribut"], "Attribut"), werte["mods"].get(w["attribut"], 0)),
    ]


# ---------------------------------------------------------------- Würfe

FORMEL = re.compile(r"^\s*(\d{0,2})[dDwW](\d{1,3})\s*(?:([+-])\s*(\d{1,3}))?\s*$")


def _wuerfel(anzahl: int, seiten: int, rng: random.Random) -> list[int]:
    return [rng.randint(1, seiten) for _ in range(anzahl)]


def _formel_wuerfeln(formel: str, rng: random.Random) -> tuple[list[int], int]:
    anzahl, seiten, zuschlag = formel_lesen(formel)
    return _wuerfel(anzahl, seiten, rng), zuschlag


def formel_lesen(formel: str) -> tuple[int, int, int]:
    """„2d6+1“ / „W8“ / „3w6-2“ → (Anzahl, Seiten, Zuschlag). ValueError bei Unsinn."""
    m = FORMEL.match(formel or "")
    if not m:
        raise ValueError(f"Würfelformel nicht verstanden: {formel!r} (Beispiel: 2W6+1)")
    anzahl = int(m.group(1) or 1)
    seiten = int(m.group(2))
    zuschlag = int(m.group(4) or 0) * (-1 if m.group(3) == "-" else 1)
    if not (1 <= anzahl <= 20 and 2 <= seiten <= 100):
        raise ValueError("Höchstens 20 Würfel mit 2 bis 100 Seiten.")
    return anzahl, seiten, zuschlag


def _ergebnis(art: str, titel: str, wuerfel: list[int], zuschlaege: list[tuple[str, int]],
              charakter: dict | None = None, **mehr) -> dict:
    summe = sum(wuerfel) + sum(w for _, w in zuschlaege)
    return {
        "id": secrets.token_hex(6),
        "zeit": time.time(),
        "art": art,
        "titel": titel,
        "charakter_id": charakter["id"] if charakter else None,
        "charakter_name": charakter["name"] if charakter else None,
        "wuerfel": wuerfel,
        "zuschlaege": [{"name": n, "wert": w} for n, w in zuschlaege if w],
        "summe": summe,
        **mehr,
    }


def wurf_probe(c: dict, attribut: str, fertigkeit: str, bonus: int = 0, schwierigkeit: int | None = None,
               rng: random.Random | None = None) -> dict:
    """Fertigkeitsprobe: 2W6 + Attributmodifikator + Fertigkeitsstufe (ohne Fertigkeit −1).
    Ohne Attribut gilt das naheliegende der Fertigkeit."""
    rng = rng or random.SystemRandom()
    attribut = attribut or STANDARD_ATTRIBUT.get(fertigkeit, "")
    if attribut not in ATTRIBUT_NAMEN or fertigkeit not in FERTIGKEIT_NAMEN:
        raise ValueError("Unbekanntes Attribut oder unbekannte Fertigkeit.")
    stufe = c["fertigkeiten"][fertigkeit]
    zuschlaege = [
        (ATTRIBUT_NAMEN[attribut], abgeleitet(c)["mods"][attribut]),
        (FERTIGKEIT_NAMEN[fertigkeit] if stufe is not None else "ungeübt", stufe if stufe is not None else -1),
        ("Bonus", bonus),
    ]
    wuerfel = _wuerfel(2, 6, rng)
    e = _ergebnis("probe", f"{FERTIGKEIT_NAMEN[fertigkeit]} ({ATTRIBUT_NAMEN[attribut]})",
                  wuerfel, zuschlaege, c, ziel=schwierigkeit, fertigkeit=fertigkeit)
    if schwierigkeit is not None:
        e["erfolg"] = e["summe"] >= schwierigkeit
    return e


def wurf_angriff(c: dict, waffe_nr: int, bonus: int = 0, rk: int | None = None,
                 rng: random.Random | None = None) -> dict:
    """Angriff: W20 + Angriffsbonus + Kampffertigkeit (ohne −2) + Attributmodifikator, dazu Schaden und Trauma."""
    rng = rng or random.SystemRandom()
    if not isinstance(waffe_nr, int) or not 0 <= waffe_nr < len(c["waffen"]):
        raise ValueError("Diese Waffe gibt es auf dem Bogen nicht.")
    w = c["waffen"][waffe_nr]
    werte = abgeleitet(c)
    zuschlaege = angriff_zuschlaege(c, w, werte) + [("Bonus", bonus)]
    treffer = _wuerfel(1, 20, rng)
    e = _ergebnis("angriff", f"Angriff: {w['name'] or 'Waffe'}", treffer, zuschlaege, c, ziel=rk)
    if treffer[0] == 1:
        e["erfolg"], e["hinweis"] = False, "Natürliche 1 – daneben"
    elif treffer[0] == 20:
        e["erfolg"], e["hinweis"] = True, "Natürliche 20 – Treffer"
    elif rk is not None:
        e["erfolg"] = e["summe"] >= rk
    # Schaden gleich mitwürfeln: bei Treffer zählt er, bei Fehlschlag ggf. der Schock
    attr_mod = werte["mods"].get(w["attribut"], 0)
    try:
        schaden, z = _formel_wuerfeln(w["schaden"], rng)
        e["schaden"] = {"formel": w["schaden"], "wuerfel": schaden, "summe": max(sum(schaden) + z + attr_mod, 0)}
    except ValueError:
        pass
    try:
        trauma, z = _formel_wuerfeln(w["trauma_wuerfel"], rng)
        e["trauma"] = {"formel": w["trauma_wuerfel"], "wuerfel": trauma, "summe": sum(trauma) + z,
                       "faktor": w["trauma_faktor"]}
    except ValueError:
        pass
    if w["schock"]:  # Text wie „2/RK15“
        e["schock"] = w["schock"]
    return e


def wurf_rettung(c: dict, art: str, bonus: int = 0, rng: random.Random | None = None) -> dict:
    """Rettungswurf: W20 ≥ Zielwert; 1 misslingt, 20 gelingt immer."""
    rng = rng or random.SystemRandom()
    if art not in RETTUNG_NAMEN:
        raise ValueError("Unbekannter Rettungswurf.")
    ziel = abgeleitet(c)["rettung"][art]
    w = _wuerfel(1, 20, rng)
    e = _ergebnis("rettung", f"Rettungswurf {RETTUNG_NAMEN[art]}", w, [("Bonus", bonus)], c, ziel=ziel, rettung=art)
    e["erfolg"] = w[0] != 1 and (w[0] == 20 or e["summe"] >= ziel)
    return e


def wurf_frei(formel: str, titel: str = "", charakter: dict | None = None,
              rng: random.Random | None = None) -> dict:
    rng = rng or random.SystemRandom()
    wuerfel, zuschlag = _formel_wuerfeln(formel, rng)
    name = titel.strip()[:60] or formel.strip().upper().replace("D", "W")
    return _ergebnis("frei", name, wuerfel, [("Zuschlag", zuschlag)], charakter)


def wurf_initiative(seite: str, mod: int, rng: random.Random | None = None) -> dict:
    """Initiative einer Seite: 1W8 + bester GES-Modifikator der Seite."""
    rng = rng or random.SystemRandom()
    return _ergebnis("initiative", f"Initiative: {seite}", _wuerfel(1, 8, rng), [("GES", mod)], None,
                     seite_name=seite)


def wurf_gegner_angriff(g: dict, ziel: dict, rng: random.Random | None = None) -> dict:
    """Angriff eines Gegners auf eine Spielerfigur: W20 + Angriffsbonus gegen deren RK (nah oder fern), 1 verfehlt
    und 20 trifft immer; bei Treffer zählt der Schaden aus der Schadensformel des Gegners."""
    rng = rng or random.SystemRandom()
    werte = abgeleitet(ziel)
    rk = werte["rk_nah"] if g.get("art") == "nah" else werte["rk_fern"]
    treffer = _wuerfel(1, 20, rng)
    e = _ergebnis("gegner_angriff", f"Angriff auf {ziel['name']}", treffer, [("Angriff", g["angriff"])], None,
                  ziel=rk, ziel_charakter_id=ziel["id"], gegner_id=g["id"])
    e["charakter_name"] = g["name"]
    e["erfolg"] = treffer[0] != 1 and (treffer[0] == 20 or e["summe"] >= rk)
    if treffer[0] in (1, 20):
        e["hinweis"] = "Natürliche 1 – daneben" if treffer[0] == 1 else "Natürliche 20 – Treffer"
    try:
        schaden, z = _formel_wuerfeln(g["schaden"], rng)
        e["schaden"] = {"formel": g["schaden"], "wuerfel": schaden, "summe": max(sum(schaden) + z, 0)}
    except ValueError:
        e["schaden"] = {"formel": g["schaden"], "wuerfel": [], "summe": 0}
    return e


def wurf_schaden(ziel: dict, formel: str, titel: str = "Schaden", rng: random.Random | None = None) -> dict:
    """Schaden aus der Umgebung (Sturz, Explosion …): Formel oder feste Zahl, trifft immer."""
    rng = rng or random.SystemRandom()
    formel = (formel or "").strip()
    if formel.isdigit():
        wuerfel, zuschlag = [], int(formel)
    else:
        wuerfel, zuschlag = _formel_wuerfeln(formel, rng)
    e = _ergebnis("schaden", f"{titel}: {ziel['name']}", wuerfel, [("fest", zuschlag)], None,
                  ziel_charakter_id=ziel["id"])
    e["summe"] = max(e["summe"], 0)
    e["schaden"] = {"formel": formel, "wuerfel": wuerfel, "summe": e["summe"]}
    return e
