"""Geführte Charaktererstellung nach Cities Without Number: prüft die Auswahl gegen die Regeln und baut den Bogen.

Ablauf (eigene Kurzfassung der Buchschritte): Attribute (6× 3W6 der Reihe nach, eins darf auf 14 – oder 14/12/11/10/9/7
frei verteilt), Hintergrund mit Fertigkeiten, zwei Vorzüge (drei, wenn die Attributmodifikatoren zusammen −1 oder
schlechter sind), ein Schwerpunkt (+1 je „Fokussiert“), eine freie Bonusfertigkeit, Lebenspunkte 1W6 (+2 mit „Zäh“)
+ KON-Modifikator, Ausrüstung: Startpaket oder 500 $ Einkauf plus ein Gegenstand bis 1000 $.
Die einzelnen Fertigkeitswahlen setzt der Browser zusammen; hier wird nur geprüft, dass nichts über Stufe 1 liegt.
"""
from __future__ import annotations

import random
from collections import Counter

from . import inventar, regeln, regelwerk as rw
from .speicher import Ungueltig, neuer_charakter

ATTRIBUT_TOKENS = {"stat1": 1, "koerper2": 2, "geist2": 2}  # Wachstums-Ergebnisse, die Attributpunkte geben
WUERFE_JE_HINTERGRUND = 3


def neuer_stand() -> dict:
    """Was der Server pro Konto von den Erstellungswürfen weiß – nur damit kann der fertige Bogen geprüft werden."""
    return {"attribute": None, "hintergrund": None, "tabelle": []}


def attribute_wuerfeln(stand: dict, rng: random.Random | None = None) -> list[dict]:
    """6× 3W6 der Reihe nach; neuer Wurf beginnt die Erstellung neu (steht offen im Protokoll)."""
    wuerfe = [regeln.wurf_frei("3W6", name, rng=rng) for _, _, name in regeln.ATTRIBUTE]
    stand.update(neuer_stand(), attribute={k: w["summe"] for (k, _, _), w in zip(regeln.ATTRIBUTE, wuerfe)})
    return wuerfe


def tabelle_wuerfeln(stand: dict, hintergrund: str, tabelle: str, rng: random.Random | None = None) -> tuple[dict, str]:
    """Wachstum (W6) oder Lernen (W8) des Hintergrunds; höchstens drei Würfe je Hintergrund."""
    hg = next((h for h in rw.HINTERGRUENDE if h["key"] == hintergrund), None)
    if not hg or tabelle not in ("wachstum", "lernen"):
        raise Ungueltig("Unbekannter Hintergrund oder unbekannte Tabelle.")
    if stand["hintergrund"] != hintergrund:
        stand.update(hintergrund=hintergrund, tabelle=[])
    if len(stand["tabelle"]) >= WUERFE_JE_HINTERGRUND:
        raise Ungueltig(f"Für {hg['name']} ist schon dreimal gewürfelt.")
    wurf = regeln.wurf_frei("1W6" if tabelle == "wachstum" else "1W8",
                            f"{hg['name']} – {'Wachstum' if tabelle == 'wachstum' else 'Lernen'}", rng=rng)
    token = hg[tabelle][wurf["summe"] - 1]
    stand["tabelle"].append(token)
    return wurf, token


def aussenseiter(attribute: dict) -> bool:
    """Außenseiter-Regel: zusammen −1 oder schlechter → ein Vorzug mehr."""
    return sum(regeln.modifikator(attribute[k]) for k, _, _ in regeln.ATTRIBUTE) <= -1


def lebenspunkte(c: dict, rng: random.Random | None = None) -> dict:
    """Wurf für die Lebenspunkte (fürs Würfelprotokoll): 1W6, mit „Zäh“ +2, dazu KON-Modifikator; mindestens 1."""
    wurf = regeln.wurf_frei("1W6", f"Lebenspunkte {c['name']}", rng=rng)
    zuschlaege = [("Zäh", 2 if regeln.hat_vorzug(c, "zaeh") else 0), ("KON", regeln.abgeleitet(c)["mods"]["kon"])]
    wurf["zuschlaege"] = [{"name": n, "wert": w} for n, w in zuschlaege if w]
    wurf["summe"] = max(sum(wurf["wuerfel"]) + sum(w for _, w in zuschlaege), 1)
    return wurf


def _dict(wert, was: str) -> dict:
    if wert is None:
        return {}
    if not isinstance(wert, dict):
        raise Ungueltig(f"{was}: ungültige Angabe.")
    return wert


def _attribute(daten: dict, stand: dict, hg: dict, art: str) -> dict:
    """Attribute vor Vorzügen: Grundwerte (gegen Wurf bzw. Standardwerte geprüft) + Steigerungen aus Wachstumswürfen."""
    grund_in, steig_in = _dict(daten.get("grundwerte"), "Grundwerte"), _dict(daten.get("steigerungen"), "Steigerungen")
    grund = {k: _zahl(grund_in.get(k), 3, 18, name) for k, _, name in regeln.ATTRIBUTE}
    if daten.get("methode") == "verteilen":
        if sorted(grund.values()) != sorted(rw.STANDARDWERTE):
            raise Ungueltig("Beim Verteilen genau die Werte 14, 12, 11, 10, 9 und 7 nutzen.")
    elif daten.get("methode") == "wuerfeln":
        gewuerfelt = stand.get("attribute")
        if not gewuerfelt:
            raise Ungueltig("Bitte zuerst die Attribute würfeln.")
        anders = [k for k in grund if grund[k] != gewuerfelt[k]]
        if len(anders) > 1 or (anders and grund[anders[0]] != 14):
            raise Ungueltig("Die Attribute müssen dem Wurf entsprechen (eins darf auf 14).")
    else:
        raise Ungueltig("Bitte Attribute würfeln oder verteilen.")
    steig = {k: _zahl(steig_in.get(k, 0), 0, 4, f"Steigerung {name}") for k, _, name in regeln.ATTRIBUTE}
    erlaubt = (sum(ATTRIBUT_TOKENS.get(t, 0) for t in stand["tabelle"])
               if art == "wuerfeln" and stand.get("hintergrund") == hg["key"] else 0)
    if sum(steig.values()) > erlaubt:
        raise Ungueltig(f"Attributsteigerungen: laut den Würfen sind {erlaubt} Punkte erlaubt.")
    return {k: min(18, grund[k] + steig[k]) for k in grund}


def _fertigkeitspunkte(hg_art: str, stand: dict, vorzuege: list[str], stufen: dict[str, int]) -> int:
    """Wie viele Fertigkeitspunkte die Auswahl hergibt (jeder Punkt: neu auf 0 oder von 0 auf 1)."""
    hintergrund = 2 if hg_art in ("schnell", "waehlen") else sum(t not in ATTRIBUT_TOKENS for t in stand["tabelle"])
    vorzug = sum(1 for v in vorzuege if rw.VORZUG_NACH_KEY[v].get("fertigkeit"))
    schwerpunkte = rw.SCHWERPUNKT_NACH_KEY
    schwerpunkt = sum(len(schwerpunkte[k]["fertigkeiten"][min(i, len(schwerpunkte[k]["fertigkeiten"])) - 1])
                      for k, n in stufen.items() for i in range(1, n + 1))
    return 1 + hintergrund + vorzug + schwerpunkt + 1  # frei + … + Bonusfertigkeit


def _zahl(wert, unten: int, oben: int, was: str) -> int:
    if isinstance(wert, bool) or not isinstance(wert, int) or not unten <= wert <= oben:
        raise Ungueltig(f"{was}: erlaubt ist {unten}–{oben}.")
    return wert


def _ausruestung(c: dict, daten: dict) -> dict:
    """Startpaket oder Einkauf in den Bogen legen; Ergebnis: geänderter Charakter (inkl. Geld)."""
    teile: list[tuple[str, int]] = []
    if daten.get("paket") is not None and not isinstance(daten["paket"], str):
        raise Ungueltig("Startpaket ungültig.")
    if daten.get("paket"):
        paket = next((p for p in rw.STARTPAKETE if p["key"] == daten["paket"]), None)
        if not paket:
            raise Ungueltig("Dieses Startpaket gibt es nicht.")
        teile, geld, extra = list(paket["inhalt"]), paket["geld"], paket["extra"]
    else:
        einkauf = daten.get("einkauf") or []
        if (not isinstance(einkauf, list) or len(einkauf) > 20 or not all(isinstance(k, str) for k in einkauf)
                or not isinstance(daten.get("startteil") or "", str)):
            raise Ungueltig("Einkaufsliste ungültig (höchstens 20 Posten).")
        posten = [rw.NACH_KEY.get(k) for k in einkauf]
        if None in posten:
            raise Ungueltig("Unbekannter Gegenstand auf der Einkaufsliste.")
        startteil = rw.NACH_KEY.get(daten.get("startteil") or "")
        if daten.get("startteil") and not startteil:
            raise Ungueltig("Unbekannter Start-Gegenstand.")
        if startteil and startteil["preis"] > rw.STARTTEIL_MAX:
            raise Ungueltig(f"Der Start-Gegenstand darf höchstens {rw.STARTTEIL_MAX} $ kosten.")
        if any(x.get("kontakt") for x in posten + [startteil] if x):
            raise Ungueltig("Waren „nur über Kontakt“ gibt es nicht zum Start.")
        kosten = sum(x["preis"] for x in posten)
        if kosten > rw.STARTGELD:
            raise Ungueltig(f"Der Einkauf kostet {kosten} $ – zum Start gibt es {rw.STARTGELD} $.")
        teile = [(x["key"], 1) for x in posten] + ([(startteil["key"], 1)] if startteil else [])
        geld, extra = rw.STARTGELD - kosten, []
    for key, anzahl in teile:
        k = rw.NACH_KEY[key]
        for _ in range(max(anzahl, 1)):
            felder, _ = inventar.nehmen(c, {"name": k["name"], "ort": "verstaut"})
            c = {**c, **felder}
    c["verstaut"] = c["verstaut"] + [{"name": name, "last": last} for name, last in extra]
    c["geld"] = geld
    return c


def _spezialist(wert, anzahl: int) -> dict[str | None, int]:
    """Fertigkeit → Stufe aus den Wahlen für „Spezialist“: dieselbe Fertigkeit noch einmal = Stufe 2, eine andere = der
    Schwerpunkt ein weiteres Mal. Ein einzelner Name (Seiten von vor dem Update) gilt für alle Wahlen; None = offen."""
    wahlen = wert if isinstance(wert, list) else [wert] * anzahl
    if not anzahl:
        return {}
    if len(wahlen) != anzahl:
        raise Ungueltig("Spezialist: bitte für jede Wahl eine Fertigkeit angeben.")
    stufen = Counter(regeln.fertigkeit_aus(str(w or "")) for w in wahlen)
    if max(stufen.values()) > 2:
        raise Ungueltig("Spezialist geht je Fertigkeit nur bis Stufe 2.")
    return dict(stufen)


def bauen(daten: dict, stand: dict) -> dict:
    """Bogen aus der Auswahl im Browser bauen und dabei gegen die Regeln und die gemerkten Würfe (`stand`) prüfen.
    Lebenspunkte würfelt danach der Aufrufer (lebenspunkte). Wirft Ungueltig mit verständlicher Meldung."""
    daten = _dict(daten, "Angaben")
    hg = rw.HINTERGRUND_NACH_KEY.get(daten.get("hintergrund")) if isinstance(daten.get("hintergrund"), str) else None
    if not hg:
        raise Ungueltig("Bitte einen Hintergrund wählen.")
    hg_art = daten.get("hintergrund_art")
    if hg_art not in ("schnell", "waehlen", "wuerfeln"):
        raise Ungueltig("Bitte wählen, wie die Hintergrund-Fertigkeiten bestimmt werden.")
    if hg_art == "wuerfeln" and (stand.get("hintergrund") != hg["key"] or len(stand["tabelle"]) < WUERFE_JE_HINTERGRUND):
        raise Ungueltig("Bitte alle drei Hintergrund-Würfe machen.")
    attribute = _attribute(daten, stand, hg, hg_art)

    vorzuege = daten.get("vorzuege") or []
    if not isinstance(vorzuege, list) or any(not isinstance(v, str) or v not in rw.VORZUG_NACH_KEY for v in vorzuege):
        raise Ungueltig("Unbekannter Vorzug.")
    aus = aussenseiter(attribute)  # vor „Wunderkind“ entschieden
    soll = 3 if aus else 2
    if len(vorzuege) != soll:
        raise Ungueltig(f"Bitte genau {soll} Vorzüge wählen.")
    einmalig = [v for v in vorzuege if v != "fokussiert"]
    if len(set(einmalig)) != len(einmalig):
        raise Ungueltig("Jeden Vorzug nur einmal (außer „Fokussiert“).")
    if "wunderkind" in vorzuege:
        if aus:
            raise Ungueltig("„Wunderkind“ geht nicht zusammen mit der Außenseiter-Regel.")
        wk = daten.get("wunderkind")
        if wk not in attribute or wk == "kon":
            raise Ungueltig("„Wunderkind“: bitte ein Attribut außer Konstitution wählen.")
        attribute[wk] = 18

    schwer_in = daten.get("schwerpunkte")
    stufen: dict[str, int] = {}
    for s in schwer_in if isinstance(schwer_in, list) else [None]:
        if not isinstance(s, dict) or s.get("key") not in rw.SCHWERPUNKT_NACH_KEY:
            raise Ungueltig("Unbekannter Schwerpunkt.")
        stufen[s["key"]] = stufen.get(s["key"], 0) + 1
    picks = 1 + vorzuege.count("fokussiert") + sum(
        1 for k in stufen if rw.SCHWERPUNKT_NACH_KEY[k].get("bonus_schwerpunkt"))
    if sum(stufen.values()) != picks:
        raise Ungueltig(f"Bitte genau {picks} Schwerpunkt-Wahl{'en' if picks > 1 else ''} treffen.")
    for key, n in stufen.items():
        sp = rw.SCHWERPUNKT_NACH_KEY[key]
        if n > len(sp["stufen"]) and not sp.get("mehrfach"):
            raise Ungueltig(f"{sp['name']} hat nur {len(sp['stufen'])} Stufe(n).")
    spezialist = _spezialist(daten.get("spezialist"), stufen.get("spezialist", 0))
    sp_wahl = {}  # Schwerpunkt → Spalte „Wahl“ im Bogen; steht schon vor dem LP-Wurf fest (KON)
    if "naturbelassen" in stufen and "naturbelassen" in daten:  # fehlt auf Seiten von vor dem Update – dann mahnt der Bogen
        sp_wahl["naturbelassen"] = next((kurz for k, kurz, _ in regeln.ATTRIBUTE if k == daten.get("naturbelassen")), None)
        if sp_wahl["naturbelassen"] is None:
            raise Ungueltig("„Naturbelassen“: bitte das Attribut wählen, dessen Modifikator um 1 steigt.")

    fert_in = _dict(daten.get("fertigkeiten"), "Fertigkeiten")
    if set(fert_in) - set(regeln.FERTIGKEIT_NAMEN):
        raise Ungueltig("Unbekannte Fertigkeit.")
    fertigkeiten: dict[str, int | None] = {k: None for k in regeln.FERTIGKEIT_NAMEN}
    for k, stufe in fert_in.items():
        if stufe is not None:
            fertigkeiten[k] = _zahl(stufe, 0, 1, f"{regeln.FERTIGKEIT_NAMEN[k]} (zum Start höchstens Stufe 1)")
    punkte = sum(s + 1 for s in fertigkeiten.values() if s is not None)
    erlaubt = _fertigkeitspunkte(hg_art, stand, vorzuege, stufen)
    erlaubt += max(len(spezialist) - 1, 0)  # jede weitere Spezialist-Fertigkeit ist wieder eine Bonusfertigkeit
    if punkte > erlaubt:
        raise Ungueltig(f"Zu viele Fertigkeiten: die Auswahl gibt {erlaubt} Punkte her, eingetragen sind {punkte}.")

    if any(f in regeln.KAMPF_FERTIGKEITEN or fertigkeiten[f] is None for f in spezialist if f):
        raise Ungueltig("Spezialist: bitte eine Nicht-Kampffertigkeit wählen, die die Figur auch hat.")

    c = neuer_charakter(str(daten.get("name") or "Neuer Charakter")[:80])
    c.update(
        attribute=attribute, fertigkeiten=fertigkeiten, hintergrund=hg["name"],
        vorzuege=[rw.VORZUG_NACH_KEY[v]["name"] for v in vorzuege] + [""] * (3 - len(vorzuege)),
        schwerpunkte=[{"name": rw.SCHWERPUNKT_NACH_KEY[k]["name"], "stufe": min(n, 2), "wahl": sp_wahl.get(k, "")}
                      for k, n in stufen.items() if k != "spezialist"]
        + [{"name": rw.SCHWERPUNKT_NACH_KEY["spezialist"]["name"], "stufe": n, "wahl": f or ""}
           for f, n in spezialist.items()],
        auf_ziel="treffsicher" in vorzuege, ziele=str(daten.get("ziele") or "")[:2000],
        wunderkind=daten["wunderkind"] if "wunderkind" in vorzuege else "",
        aussenseiter=aus,
    )
    c["ruestung"] = inventar.ruestung_fuer(c)  # „Zäh“ gilt auch ohne gekaufte Rüstung
    c = _ausruestung(c, _dict(daten.get("ausruestung"), "Ausrüstung"))
    c = _extras(c, vorzuege, stufen)
    return _cyberware(c, daten.get("cyberware"), vorzuege)


def _cyberware(c: dict, auswahl, vorzuege: list[str]) -> dict:
    """Vorzug „Verdrahtet“: Cyberware bis 200.000 $ einbauen (Einbau gratis, zwei Monate Wartung bezahlt)."""
    budget = rw.CYBER_BUDGET
    if auswahl is None:
        auswahl = []
    if not isinstance(auswahl, list) or len(auswahl) > 20 or not all(isinstance(k, str) for k in auswahl):
        raise Ungueltig("Cyberware-Auswahl ungültig (höchstens 20 Teile).")
    if not auswahl:
        if "verdrahtet" not in vorzuege:
            return c
        return {**c, "notizen": c["notizen"] + f"\nVerdrahtet: Cyberware bis {rw.zeigen_preis(budget)} "
                                               "aussuchen (Einbau gratis, zwei Monate Wartung bezahlt)."}
    if "verdrahtet" not in vorzuege:
        raise Ungueltig("Cyberware zum Start gibt es nur mit dem Vorzug „Verdrahtet“.")
    teile = [rw.CYBER_NACH_KEY.get(k) for k in auswahl]
    if None in teile:
        raise Ungueltig("Unbekannte Cyberware.")
    kosten = sum(x["preis"] for x in teile)
    if kosten > budget:
        raise Ungueltig(f"Die Cyberware kostet {rw.zeigen_preis(kosten)} – „Verdrahtet“ gibt {rw.zeigen_preis(budget)}.")
    inventar.cyber_pruefen(c, teile)  # Naturbelassen, nur einmal (auch gegen die Buchse von „Hacker“), Belastung
    for x in teile:
        c = {**c, **inventar.cyber_einbauen(c, x)}
    return {**c, "notizen": c["notizen"] + f"\nVerdrahtet: Cyberware für {rw.zeigen_preis(kosten)} eingebaut, "
                                           "zwei Monate Wartung bezahlt."}


def _extras(c: dict, vorzuege: list[str], schwerpunkte: dict[str, int]) -> dict:
    """Was Vorzüge und Schwerpunkte zum Start mitbringen (Ausrüstung, Implantate, Budgets als Notiz)."""
    notizen = []
    mitgebracht = [rw.CYBER_NACH_KEY[k] for v in vorzuege for k in rw.VORZUG_NACH_KEY.get(v, {}).get("cyberware", [])]
    c["cyberware"] = [x for x in c["cyberware"] if x["name"]] + [rw.cyber_zeile(x) for x in mitgebracht]
    if "hacker" in vorzuege:
        c["verstaut"] = c["verstaut"] + [{"name": "Schrott-Cyberdeck", "last": 1}]
        notizen.append("Hacker: acht Programmteile (Verben/Subjekte) nach Wahl.")
    if "cyberdoc" in schwerpunkte:
        c["verstaut"] = c["verstaut"] + [{"name": "Cyberdoc-Koffer", "last": 2}]
    if "fahrass" in schwerpunkte or "herumtreiber" in schwerpunkte:
        notizen.append("Fahrzeugbudget Stufe 1: 5.000 $ (inkl. Ausbau).")
    if "drohnenpilot" in schwerpunkte:
        notizen.append("Drohnenbudget Stufe 1: 1.000 $; Fernsteuer-Implantat inklusive.")
    notizen.append("Lebensstil: ein Monat Mittelschicht ist bezahlt.")
    c["notizen"] = "\n".join(notizen)
    return c
