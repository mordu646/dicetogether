"""Regelcheck eines Bogens: nur eindeutige Verstöße gegen das Regelwerk – je mit Begründung, Fundstelle (Seite im
Regelwerk-PDF) und, wo eindeutig, einer Korrektur, die der Spieler übernehmen lassen kann.

Bewusst NICHT geprüft (nicht eindeutig): gewürfelte Attribute, Startausrüstung, Cyberware-Budget (Beute/Geld der
Spielleitung), Waffen mit Mods, waffenlose Angriffe (steigen mit der Fertigkeit).
"""
import copy

from . import regeln, regelwerk as rw

# Seiten im PDF (nicht die gedruckte Seitenzahl – die liegt 4 darunter); der Link öffnet genau dort.
SEITE = {"lp": 48, "fertigkeit": 49, "fern": 59, "nah": 60, "ruestung": 57, "cyber": 66}
WAFFE_NACH_NAME = {w["name"]: w for w in rw.WAFFEN}
RUESTUNG_NACH_NAME = {r["name"]: r for r in rw.RUESTUNGEN}
CYBER_NACH_NAME = {z["name"]: z for z in rw.CYBERWARE}
RUESTUNG_ZUSATZ = ("Absorptionsplatten", "Gelenkverstärkung")  # erhöhen die RK legitim, wenn getragen


def _befund(key: str, seite: str, titel: str, warum: str, ist: str, soll: str, korrektur: list) -> dict:
    """korrektur: [(pfad, wert), …] – Pfad wie beim Bogen-Ändern, z. B. "fertigkeiten.programmieren"."""
    return {"key": key, "seite": SEITE[seite], "titel": titel, "warum": warum, "ist": ist, "soll": soll,
            "korrektur": [[p, w] for p, w in korrektur]}


def lp_max_moeglich(c: dict) -> int:
    """Höchste LP, die die Würfel erlauben: je Level 1W6 + KON-Modifikator (Zäh +2), mindestens 1."""
    kon = regeln.abgeleitet(c)["mods"]["kon"]
    return c["stufe"] * max(1, 6 + kon + (2 if regeln.hat_vorzug(c, "zaeh") else 0))


def pruefen(c: dict) -> list[dict]:
    befunde = []
    stufe, hoechst = c["stufe"], regeln.max_fertigkeit(c["stufe"])
    for k, s in c["fertigkeiten"].items():
        if s is not None and s > hoechst:
            befunde.append(_befund(
                f"fertigkeit.{k}", "fertigkeit", f"{regeln.FERTIGKEIT_NAMEN.get(k, k)}: Stufe {s}",
                f"Auf Level {stufe} geht jede Fertigkeit höchstens bis Stufe {hoechst} "
                "(Stufe 2 ab Level 3, Stufe 3 ab Level 6, Stufe 4 ab Level 9).",
                f"Stufe {s}", f"Stufe {hoechst}", [(f"fertigkeiten.{k}", hoechst)]))

    lp, grenze = c["lp"], lp_max_moeglich(c)
    if lp["max"] > grenze:
        kon = regeln.abgeleitet(c)["mods"]["kon"]
        befunde.append(_befund(
            "lp", "lp", f"Lebenspunkte: {lp['max']}",
            f"LP werden je Level gewürfelt: 1W6 + KON-Modifikator ({regeln.zeichen(kon)})"
            + (" + 2 (Zäh)" if regeln.hat_vorzug(c, "zaeh") else "") + f". Auf Level {stufe} sind selbst mit lauter "
            f"Sechsen höchstens {grenze} LP möglich. Andere Attribute zählen für die LP nicht.",
            f"{lp['max']} LP", f"höchstens {grenze} LP",
            [("lp.max", grenze), ("lp.aktuell", min(lp["aktuell"], grenze))]))

    for i, w in enumerate(c["waffen"]):
        k = WAFFE_NACH_NAME.get(w["name"])
        if not k or k["key"] == "waffenlos" or w.get("mods"):
            continue
        falsch = [(f, w.get(f), k.get(f)) for f in ("schaden", "trauma_wuerfel")
                  if k.get(f) and (w.get(f) or "").replace(" ", "").upper() != k[f].replace(" ", "").upper()]
        if falsch:
            namen = {"schaden": "Schaden", "trauma_wuerfel": "Trauma-Würfel"}
            befunde.append(_befund(
                f"waffe.{w['rid']}", "nah" if k["fertigkeit"] == "nahkampf" else "fern", f"Waffe {w['name']}",
                "Die Werte einer Katalogwaffe stehen fest; Verbesserungen laufen über Mods, nicht über die Würfel.",
                ", ".join(f"{namen[f]} {a}" for f, a, _ in falsch), ", ".join(f"{namen[f]} {b}" for f, _, b in falsch),
                [(f"waffen.{i}.{f}", b) for f, _, b in falsch]))

    r = RUESTUNG_NACH_NAME.get(c["ruestung"]["name"])
    getragen = " ".join(x["name"] for x in c.get("griffbereit", []) + c.get("verstaut", []))
    if r and not any(z in getragen for z in RUESTUNG_ZUSATZ):
        falsch = [(f, c["ruestung"][f], r[f]) for f in ("rk_nah", "rk_fern") if c["ruestung"][f] > r[f]]
        if falsch:
            befunde.append(_befund(
                "ruestung", "ruestung", f"Rüstung {r['name']}", "Die Rüstungsklasse steht in der Rüstungstabelle fest.",
                ", ".join(f"RK {f[3:]} {a}" for f, a, _ in falsch), ", ".join(f"RK {f[3:]} {b}" for f, _, b in falsch),
                [(f"ruestung.{f}", b) for f, _, b in falsch]))

    for i, z in enumerate(c["cyberware"]):
        k = CYBER_NACH_NAME.get(z["name"])
        if k and float(z["belastung"] or 0) < k["belastung"]:
            befunde.append(_befund(
                f"cyber.{z['rid']}", "cyber", f"Cyberware {z['name']}",
                "Die Systembelastung eines Implantats steht in der Cyberware-Liste fest.",
                f"Systembelastung {z['belastung']}", f"Systembelastung {k['belastung']}",
                [(f"cyberware.{i}.belastung", k["belastung"])]))
    return befunde


def anwenden(c: dict, befunde: list[dict]) -> dict:
    """Korrekturen auf eine Kopie anwenden → {oberstes Feld: neuer Wert} für speicher.aendern_mehrere."""
    neu, felder = copy.deepcopy(c), set()
    for b in befunde:
        for pfad, wert in b["korrektur"]:
            teile = pfad.split(".")
            ziel = neu
            for t in teile[:-1]:
                ziel = ziel[int(t)] if isinstance(ziel, list) else ziel[t]
            ziel[teile[-1]] = wert
            felder.add(teile[0])
    return {f: neu[f] for f in felder}
