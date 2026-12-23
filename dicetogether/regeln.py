"""Spielwerte für Cities Without Number: deutsche Bezeichnungen, abgeleitete Werte und Würfe.

Die Bezeichnungen sind eigene Übersetzungen; gerechnet wird nur mit den Spielmechaniken
(Modifikatoren, Rettungswürfe, Angriffsbonus), keine Regeltexte aus dem Buch.
"""
from __future__ import annotations

import functools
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


# ---------------------------------------------------------------- Schwerpunkte und Vorzüge, die Würfe ändern
# Die Bögen speichern Namen (deutsch, früher auch frei getippt) – erkannt wird ein Eintrag an seinem Namen oder an
# der Originalbezeichnung aus dem Regelwerk. „wahl“ an der Schwerpunkt-Zeile: Spezialist = Fertigkeit,
# Naturbelassen = Attribut(e).

NATUR_STUFEN = (1, 3, 5, 7, 10)  # Naturbelassen: je eine Attributwahl auf diesen Charakterstufen
MOD_HOECHSTENS = 3               # Naturbelassen hebt einen Modifikator höchstens auf +3


@functools.cache
def _namen(liste: str, key: str) -> frozenset[str]:
    """Vergleichsformen von Name und Originalbezeichnung eines Schwerpunkts („schwerpunkt“) oder Vorzugs."""
    from . import regelwerk  # spät: regelwerk lädt dieses Modul
    e = (regelwerk.SCHWERPUNKT_NACH_KEY if liste == "schwerpunkt" else regelwerk.VORZUG_NACH_KEY)[key]
    return frozenset({norm(e["name"]), norm(e.get("original", ""))} - {""})


def _hoechste_stufe(zeilen) -> int:
    return max((int(s.get("stufe") or 1) for s in zeilen), default=0)


def schwerpunkt_zeilen(c: dict, key: str) -> list[dict]:
    """Alle Zeilen dieses Schwerpunkts im Bogen (Spezialist geht mehrfach, je Fertigkeit eine Zeile)."""
    namen = _namen("schwerpunkt", key)
    return [s for s in c.get("schwerpunkte", []) if s.get("name") and norm(s["name"]) in namen]


def schwerpunkt_stufe(c: dict, key: str) -> int:
    return _hoechste_stufe(schwerpunkt_zeilen(c, key))


def hat_vorzug(c: dict, key: str) -> bool:
    namen = _namen("vorzug", key)
    return any(v and norm(v) in namen for v in c.get("vorzuege", []))


@functools.cache
def _wahl_namen() -> tuple[dict[str, str], dict[str, str]]:
    """Vergleichsform → Schlüssel für Fertigkeiten und Attribute (deutsch, Kürzel, englisch)."""
    from . import englisch
    fert = {norm(n): k for k, name, _ in FERTIGKEITEN for n in (k, name, englisch.FERTIGKEITEN.get(k, "")) if n}
    attr = {norm(n): k for k, kurz, name in ATTRIBUTE for n in (k, kurz, name, *englisch.ATTRIBUTE.get(k, []))}
    return fert, attr


def fertigkeit_aus(text: str) -> str | None:
    """„programmieren“, „Programmieren“ oder „Program“ → Schlüssel der Fertigkeit."""
    return _wahl_namen()[0].get(norm(text or ""))


def attribute_aus(text: str) -> list[str]:
    """„WEI“, „wei, int“, „Weisheit Intelligenz“, „WIS“ → Schlüssel der Attribute in dieser Reihenfolge."""
    namen = _wahl_namen()[1]
    return [namen[t] for t in re.split(r"[\s,;/+]+", norm(text or "")) if t in namen]


def wunderkind_attribut(c: dict) -> str | None:
    """Attribut des Vorzugs „Wunderkind“: eingetragen oder – bei alten Bögen – das einzige 18er außer KON."""
    if not hat_vorzug(c, "wunderkind"):
        return None
    if c.get("wunderkind") in ATTRIBUT_NAMEN and c["wunderkind"] != "kon":
        return c["wunderkind"]
    achtzehn = [k for k, _, _ in ATTRIBUTE if k != "kon" and c["attribute"][k] >= 18]
    return achtzehn[0] if len(achtzehn) == 1 else None


def natur_wahl(c: dict) -> tuple[list[str], int]:
    """Naturbelassen: die gültigen Attributwahlen und wie viele die Charakterstufe erlaubt (0 = Schwerpunkt fehlt)."""
    zeilen = schwerpunkt_zeilen(c, "naturbelassen")
    if not zeilen:
        return [], 0
    erlaubt = sum(1 for s in NATUR_STUFEN if c["stufe"] >= s)
    return [a for z in zeilen for a in attribute_aus(z.get("wahl", ""))][:erlaubt], erlaubt


def attribut_mods(c: dict) -> dict[str, int]:
    """Attributmodifikatoren samt Wunderkind (+3 auf das 18er) und Naturbelassen (+1 je Wahl, höchstens +3)."""
    mods = {k: modifikator(c["attribute"][k]) for k, _, _ in ATTRIBUTE}
    wk = wunderkind_attribut(c)
    if wk and c["attribute"][wk] >= 18:
        mods[wk] = 3
    for a in natur_wahl(c)[0]:
        mods[a] = max(mods[a], min(mods[a] + 1, MOD_HOECHSTENS))
    return mods


def spezialist_stufe(c: dict, fertigkeit: str) -> int:
    """Spezialist gilt laut Regelwerk nur für eine Nicht-Kampffertigkeit."""
    if fertigkeit in KAMPF_FERTIGKEITEN:
        return 0
    return _hoechste_stufe(s for s in schwerpunkt_zeilen(c, "spezialist")
                           if fertigkeit_aus(s.get("wahl", "")) == fertigkeit)


def probe_wuerfel(c: dict, fertigkeit: str, zielschuss: bool = False) -> tuple[int, str]:
    """Wie viele W6 eine Probe nimmt (die zwei besten zählen) und warum: Spezialist 3 bzw. 4, Heiler bei Heilen 3,
    Scharfes Auge 3 – aber nur bei Schießen für Hinrichtungsschuss oder Zielschießen (`zielschuss`)."""
    return max([(2, ""),
                (2 + spezialist_stufe(c, fertigkeit), "Spezialist"),
                (3 if fertigkeit == "heilen" and schwerpunkt_stufe(c, "heiler") else 0, "Heiler"),
                (3 if zielschuss and fertigkeit == "schiessen" and schwerpunkt_stufe(c, "scharfes_auge") else 0,
                 "Scharfes Auge")], key=lambda x: x[0])  # bei Gleichstand gewinnt der erste


SINNE_HOECHSTENS = 2  # Sinnesprozessor hebt den WEI-Modifikator bei Bemerken höchstens auf +2


def cyber_eintraege(c: dict) -> list[dict]:
    """Eingebaute Cyberware der Figur, soweit sie im Regelkatalog steht (am Namen erkannt)."""
    from . import regelwerk  # spät: regelwerk lädt dieses Modul
    return [x for z in c.get("cyberware", []) if (x := regelwerk.CYBER_NACH_NAME.get(norm(z["name"])))]


def probe_hinweise(c: dict) -> dict:
    """Cyberware-Boni, die nur in bestimmten Lagen gelten – die Spielleitung liest sie beim Prüfen der Aktionen und
    rechnet sie bei den Umständen mit ein. „eigen“: für die Proben dieser Figur, „patient“: für alle, die diese Figur behandeln."""
    teile = cyber_eintraege(c)
    return {"eigen": [{"fertigkeit": x["probe"][0], "text": x["probe"][1]} for x in teile if x.get("probe")],
            "patient": [{"fertigkeit": x["patient"][0], "text": x["patient"][1].format(name=c["name"])}
                        for x in teile if x.get("patient")]}


def bogen_hinweise(c: dict) -> list[str]:
    """Was im Bogen fehlt, damit Schwerpunkte und Vorzüge richtig rechnen."""
    hinweise = []
    spezialist = [fertigkeit_aus(s.get("wahl", "")) for s in schwerpunkt_zeilen(c, "spezialist")]
    if None in spezialist:
        hinweise.append("Spezialist: unter „Wahl“ die Fertigkeit eintragen (z. B. Programmieren) – sonst würfelt "
                        "die Probe nur 2W6.")
    if any(f in KAMPF_FERTIGKEITEN for f in spezialist):
        hinweise.append("Spezialist gilt nur für eine Nicht-Kampffertigkeit – Schießen, Nahkampf und Faustkampf "
                        "würfeln weiter 2W6.")
    gewaehlt, erlaubt = natur_wahl(c)
    if (fehlen := erlaubt - len(gewaehlt)) > 0:
        hinweise.append(f"Naturbelassen: unter „Wahl“ noch {fehlen} Attribut{'e' if fehlen > 1 else ''} eintragen "
                        "(z. B. WEI) – jedes gibt +1 auf den Modifikator, höchstens +3.")
    if hat_vorzug(c, "wunderkind") and not wunderkind_attribut(c):
        hinweise.append("Wunderkind: das 18er-Attribut unter „Vorzüge“ auswählen.")
    return hinweise


def abgeleitet(c: dict) -> dict:
    """Alles, was sich aus dem Bogen ausrechnen lässt – wird nie gespeichert, immer neu berechnet."""
    mods = attribut_mods(c)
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
        "bogen_hinweise": bogen_hinweise(c),
        "wunderkind_vorzug": hat_vorzug(c, "wunderkind"),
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
        ("Waffenmeister", 1 if w["fertigkeit"] == "nahkampf" and schwerpunkt_stufe(c, "waffenmeister") >= 2 else 0),
    ]


def schaden_zuschlaege(c: dict, w: dict) -> dict:
    """Was Schwerpunkte und Vorzüge zu einem Treffer dieser Waffe beitragen: {"schaden": [(Name, Zahl)], "schock",
    "trauma"}. Waffenmeister: Nahkampfwaffen-Stufe auf Schaden und Schock von Nahkampf- und Wurfwaffen (nicht
    waffenlos). Kunstschütze: Schießen-Stufe auf den Schaden von Fernwaffen. Todesstoß: jeder LP-Schaden (auch
    Schock) +1 je zwei Stufen, Trauma-Würfel +1."""
    stufe = c["fertigkeiten"].get(w["fertigkeit"]) or 0
    waffenmeister = stufe if w["fertigkeit"] == "nahkampf" and schwerpunkt_stufe(c, "waffenmeister") else 0
    kunstschuetze = stufe if w["fertigkeit"] == "schiessen" and schwerpunkt_stufe(c, "scharfschuetze") else 0
    todesstoss = hat_vorzug(c, "todesstoss")
    plus = -(-c["stufe"] // 2) if todesstoss else 0
    return {"schaden": [("Waffenmeister", waffenmeister), ("Kunstschütze", kunstschuetze), ("Todesstoß", plus)],
            "schock": waffenmeister + plus, "trauma": int(todesstoss)}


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


SCHWIERIGKEITEN = [(6, "einfach"), (8, "fordernd"), (10, "schwer"), (12, "sehr schwer"), (14, "fast unmöglich")]
UMSTAENDE_HOECHSTENS = 2  # Regelwerk: gute oder schlechte Umstände geben einer Probe höchstens +2 oder −2
NSC_RETTUNG = 15         # Rettungswurf einer Nebenfigur (Regelwerk: 15, stärkere besser – die nennt die Umstände)


def probe_attribut(fertigkeit: str, attribut: str = "") -> str:
    """Gewähltes Attribut der Probe, sonst das naheliegende der Fertigkeit."""
    return attribut if attribut in ATTRIBUT_NAMEN else STANDARD_ATTRIBUT.get(fertigkeit, "")


def wiederholung(c: dict, wurf: dict) -> tuple[str, str] | None:
    """(Schlüssel, Name) der Fähigkeit, mit der die Figur diesen misslungenen Wurf einmal pro Szene wiederholen darf –
    None, wenn keine passt oder sie in dieser Szene schon benutzt ist (`szene_genutzt`)."""
    f = wurf.get("fertigkeit")
    if wurf.get("art") != "probe" or wurf.get("erfolg") is not False:
        return None
    for key, name, passt in (
            ("phantom", "Phantom", f == "schleichen" and hat_vorzug(c, "phantom")),
            ("fahrass", "Fahr-Ass", f == "fahren" and schwerpunkt_stufe(c, "fahrass") >= 1),
            ("herumtreiber", "Herumtreiber", f in ("fahren", "ueberleben") and schwerpunkt_stufe(c, "herumtreiber") >= 2),
            ("meisterhaft", "Meisterhaft", f not in KAMPF_FERTIGKEITEN and hat_vorzug(c, "meisterhaft"))):
        if passt and f"wiederholen:{key}" not in c.get("szene_genutzt", []):
            return key, name
    return None


def wurf_nsc(name: str, art: str, was: str, ziel: int | None, bonus: int = 0, rng: random.Random | None = None) -> dict:
    """Probe (2W6 + Umstände) oder Rettungswurf (W20) einer Nebenfigur – die würfelt der Tisch."""
    rng = rng or random.SystemRandom()
    if art == "rettung":
        e = _ergebnis(art, f"Rettungswurf {was}", _wuerfel(1, 20, rng), [("Umstände", bonus)], None, ziel=NSC_RETTUNG)
        e["erfolg"] = _rettung_gelungen(e)
    else:
        e = _ergebnis(art, was, _wuerfel(2, 6, rng), [("Umstände", bonus)], None, ziel=ziel)
        e["erfolg"] = e["summe"] >= ziel
    return {**e, "charakter_name": name}


def _rettung_gelungen(e: dict) -> bool:
    """W20 ≥ Zielwert; 1 misslingt, 20 gelingt immer."""
    return e["wuerfel"][0] != 1 and (e["wuerfel"][0] == 20 or e["summe"] >= e["ziel"])


def probe_zuschlaege(c: dict, attribut: str, fertigkeit: str, bonus: int = 0) -> list[tuple[str, int]]:
    """Alles Plus und Minus einer Probe aus dem Bogen, dazu die Umstände (`bonus`), über die die Spielleitung entscheidet."""
    stufe = c["fertigkeiten"][fertigkeit]
    mod = attribut_mods(c)[attribut]
    sinne = sum(x.get("sinne", 0) for x in cyber_eintraege(c)) if (fertigkeit, attribut) == ("bemerken", "wei") else 0
    return [
        (ATTRIBUT_NAMEN[attribut], mod),
        ("Sinnesprozessor", max(min(mod + sinne, SINNE_HOECHSTENS) - mod, 0)),  # nie unter den eigenen Modifikator
        (FERTIGKEIT_NAMEN[fertigkeit] if stufe is not None else "ungeübt", stufe if stufe is not None else -1),
        ("Umstände", bonus),
    ]


def wurf_verlangt(c: dict | None, p: dict, rng: random.Random | None = None) -> dict:
    """Den Wurf zu einer verlangten Probe `p` ausführen – alle Werte kommen aus der Probe und dem Bogen. Ohne Bogen
    (Nebenfigur) würfelt der Tisch nur mit den Umständen."""
    if p["art"] == "frei":
        wurf = wurf_frei(p["formel"], p.get("grund", ""), c, rng)
    elif c is None:
        wurf = wurf_nsc(p["charakter_name"], p["art"], p["titel"], p.get("ziel"), p.get("umstaende", 0), rng)
    elif p["art"] == "rettung":
        wurf = wurf_rettung(c, p["rettung"], p.get("umstaende", 0), rng)
    else:
        wurf = wurf_probe(c, p.get("attribut", ""), p["fertigkeit"], p.get("umstaende", 0), p["ziel"], rng,
                          zielschuss=bool(p.get("zielschuss")))
    wurf["charakter_name"] = wurf["charakter_name"] or p["charakter_name"]
    return {**wurf, "grund": p.get("grund", "") if p["art"] != "frei" else "", "probe": p["id"]}


def wuerfel_hinweis(anzahl: int, grund: str) -> str:
    return f"{anzahl}W6, die zwei besten zählen ({grund})" if anzahl > 2 else ""


def wurf_probe(c: dict, attribut: str, fertigkeit: str, bonus: int = 0, schwierigkeit: int | None = None,
               rng: random.Random | None = None, zielschuss: bool = False) -> dict:
    """Fertigkeitsprobe: 2W6 + Attributmodifikator + Fertigkeitsstufe (ohne Fertigkeit −1); Spezialist, Heiler und
    Scharfes Auge (`zielschuss`: Hinrichtungsschuss oder Zielschießen) würfeln mehr W6, die zwei besten zählen.
    Ohne Attribut gilt das naheliegende der Fertigkeit."""
    rng = rng or random.SystemRandom()
    attribut = attribut or probe_attribut(fertigkeit)
    if attribut not in ATTRIBUT_NAMEN or fertigkeit not in FERTIGKEIT_NAMEN:
        raise ValueError("Unbekanntes Attribut oder unbekannte Fertigkeit.")
    zuschlaege = probe_zuschlaege(c, attribut, fertigkeit, bonus)
    anzahl, grund = probe_wuerfel(c, fertigkeit, zielschuss)
    alle = _wuerfel(anzahl, 6, rng)
    wuerfel = sorted(alle, reverse=True)[:2] if anzahl > 2 else alle  # Spezialist/Heiler: die zwei besten zählen
    mehr = {"weg": sorted(alle)[: anzahl - 2], "hinweis": wuerfel_hinweis(anzahl, grund)} if anzahl > 2 else {}
    e = _ergebnis("probe", f"{FERTIGKEIT_NAMEN[fertigkeit]} ({ATTRIBUT_NAMEN[attribut]})",
                  wuerfel, zuschlaege, c, ziel=schwierigkeit, fertigkeit=fertigkeit, **mehr)
    if schwierigkeit is not None:
        e["erfolg"] = e["summe"] >= schwierigkeit
    return e


def wurf_angriff(c: dict, waffe_nr: int, rk: int | None = None, rng: random.Random | None = None) -> dict:
    """Angriff: W20 + Angriffsbonus + Kampffertigkeit (ohne −2) + Attributmodifikator, dazu Schaden und Trauma."""
    rng = rng or random.SystemRandom()
    if not isinstance(waffe_nr, int) or not 0 <= waffe_nr < len(c["waffen"]):
        raise ValueError("Diese Waffe gibt es auf dem Bogen nicht.")
    w = c["waffen"][waffe_nr]
    werte = abgeleitet(c)
    zuschlaege = angriff_zuschlaege(c, w, werte)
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
    extra = schaden_zuschlaege(c, w)
    try:
        schaden, z = _formel_wuerfeln(w["schaden"], rng)
        e["schaden"] = {"formel": w["schaden"], "wuerfel": schaden,
                        "summe": max(sum(schaden) + z + attr_mod + sum(x for _, x in extra["schaden"]), 0),
                        "zuschlaege": [{"name": n, "wert": x} for n, x in extra["schaden"] if x]}
    except ValueError:
        pass
    try:
        trauma, z = _formel_wuerfeln(w["trauma_wuerfel"], rng)
        e["trauma"] = {"formel": w["trauma_wuerfel"], "wuerfel": trauma, "summe": sum(trauma) + z + extra["trauma"],
                       "faktor": w["trauma_faktor"]}
    except ValueError:
        pass
    if w["schock"]:  # Text wie „2/RK15“ – Waffenmeister und Todesstoß erhöhen die Zahl vorn
        e["schock"] = re.sub(r"^\s*(\d+)", lambda m: str(int(m.group(1)) + extra["schock"]), w["schock"])
    return e


def wurf_rettung(c: dict, art: str, bonus: int = 0, rng: random.Random | None = None) -> dict:
    """Rettungswurf mit den Werten aus dem Bogen (siehe _rettung_gelungen)."""
    rng = rng or random.SystemRandom()
    if art not in RETTUNG_NAMEN:
        raise ValueError("Unbekannter Rettungswurf.")
    ziel = abgeleitet(c)["rettung"][art]
    e = _ergebnis("rettung", f"Rettungswurf {RETTUNG_NAMEN[art]}", _wuerfel(1, 20, rng), [("Umstände", bonus)], c, ziel=ziel, rettung=art)
    e["erfolg"] = _rettung_gelungen(e)
    return e


def wurf_frei(formel: str, titel: str = "", charakter: dict | None = None,
              rng: random.Random | None = None) -> dict:
    rng = rng or random.SystemRandom()
    wuerfel, zuschlag = _formel_wuerfeln(formel, rng)
    name = titel.strip()[:60] or formel.strip().upper().replace("D", "W")
    return _ergebnis("frei", name, wuerfel, [("Zuschlag", zuschlag)], charakter)


def wurf_initiative(seite: str, mod: int, rng: random.Random | None = None, zweimal: str = "") -> dict:
    """Initiative einer Seite: 1W8 + bester GES-Modifikator der Seite. `zweimal` (Grund, z. B. „Wachsam“): zwei W8,
    der bessere zählt."""
    rng = rng or random.SystemRandom()
    alle = _wuerfel(2 if zweimal else 1, 8, rng)
    mehr = {"weg": [min(alle)], "hinweis": f"zweimal gewürfelt, der bessere zählt ({zweimal})"} if zweimal else {}
    return _ergebnis("initiative", f"Initiative: {seite}", [max(alle)], [("GES", mod)], None, seite_name=seite, **mehr)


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
