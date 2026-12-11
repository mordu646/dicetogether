"""Stufenaufstieg und Fertigkeitspunkte – reine Spiellogik, Ergebnis sind die geänderten Felder und eine Verlaufszeile."""
from __future__ import annotations

from . import regeln
from .speicher import Ungueltig


def aufsteigen(c: dict, rng=None) -> tuple[dict, str]:
    """Eine Stufe höher, wenn die EP reichen: LP würfeln (1W6 + KON-Mod., „Zäh“ +2, mindestens 1), Fertigkeitspunkte
    gutschreiben (mit „Gebildet“ einer mehr), Hinweis auf neuen Schwerpunkt."""
    neu = c["stufe"] + 1
    if neu > regeln.MAX_STUFE:
        raise Ungueltig("Höchste Stufe erreicht.")
    noetig = regeln.ep_fuer_stufe(neu)
    if c["ep"] < noetig:
        raise Ungueltig(f"Für Stufe {neu} braucht {c['name']} {noetig} EP – es sind erst {c['ep']}.")
    zaeh = regeln.hat_vorzug(c, "zaeh")
    wurf = regeln.wurf_frei("1W6", "Neue LP", rng=rng)
    kon = regeln.attribut_mods(c)["kon"]  # mit Naturbelassen
    plus = max(1, wurf["summe"] + kon + (2 if zaeh else 0))
    punkte = regeln.PUNKTE_JE_STUFE + regeln.hat_vorzug(c, "gebildet")
    felder = {"stufe": neu, "lp": {"aktuell": c["lp"]["aktuell"] + plus, "max": c["lp"]["max"] + plus},
              "fertigkeitspunkte": min(99, c["fertigkeitspunkte"] + punkte)}
    teile = [f"+{plus} LP (W6: {wurf['summe']}, KON {regeln.zeichen(kon)}" + (", Zäh +2" if zaeh else "") + ")",
             f"+{punkte} Fertigkeitspunkte"]
    if neu in regeln.SCHWERPUNKT_BEI_STUFE:
        teile.append("neuer Schwerpunkt (oder Stufe 2 eines vorhandenen) wählbar")
    if neu % 2 == 0 and not c["auf_ziel"]:
        teile.append("Angriffsbonus +1")
    return felder, f"⬆ {c['name']} steigt auf Stufe {neu}: " + ", ".join(teile)


def kosten(c: dict, art: str, key: str) -> int:
    """Fertigkeitspunkte für den nächsten Schritt: Fertigkeit auf Stufe n kostet n+1 (ungeübt → 0 kostet 1);
    die k-te Attributsteigerung kostet k Punkte."""
    if art == "fertigkeit":
        stufe = c["fertigkeiten"][key]
        return 1 if stufe is None else stufe + 2
    return c["attribut_steigerungen"] + 1


def punkte_ausgeben(c: dict, art: str, key: str) -> tuple[dict, str]:
    if art == "fertigkeit":
        if key not in regeln.FERTIGKEIT_NAMEN:
            raise Ungueltig("Unbekannte Fertigkeit.")
        alt = c["fertigkeiten"][key]
        neu = 0 if alt is None else alt + 1
        if neu > regeln.max_fertigkeit(c["stufe"]):
            raise Ungueltig(f"Auf Stufe {c['stufe']} geht {regeln.FERTIGKEIT_NAMEN[key]} höchstens bis "
                            f"{regeln.max_fertigkeit(c['stufe'])}.")
        preis = kosten(c, art, key)
        felder = {"fertigkeiten": {**c["fertigkeiten"], key: neu}}
        text = f"{regeln.FERTIGKEIT_NAMEN[key]} {'–' if alt is None else alt} → {neu}"
    elif art == "attribut":
        if key not in c["attribute"]:
            raise Ungueltig("Unbekanntes Attribut.")
        if c["aussenseiter"]:
            raise Ungueltig(f"{c['name']} kam mit der Außenseiter-Regel ins Spiel – Attribute lassen sich nicht mit "
                            "Fertigkeitspunkten steigern.")
        if c["attribut_steigerungen"] >= regeln.MAX_ATTRIBUT_STEIGERUNGEN:
            raise Ungueltig(f"Attribute lassen sich höchstens {regeln.MAX_ATTRIBUT_STEIGERUNGEN}-mal steigern.")
        if c["attribute"][key] >= 18:
            raise Ungueltig("18 ist das Maximum.")
        preis = kosten(c, art, key)
        felder = {"attribute": {**c["attribute"], key: c["attribute"][key] + 1},
                  "attribut_steigerungen": c["attribut_steigerungen"] + 1}
        text = f"{key.upper()} {c['attribute'][key]} → {c['attribute'][key] + 1}"
    else:
        raise Ungueltig("Art muss fertigkeit oder attribut sein.")
    if preis > c["fertigkeitspunkte"]:
        raise Ungueltig(f"Das kostet {preis} Fertigkeitspunkte – {c['name']} hat {c['fertigkeitspunkte']}.")
    felder["fertigkeitspunkte"] = c["fertigkeitspunkte"] - preis
    return felder, f"📈 {c['name']}: {text} (−{preis} Punkte, {felder['fertigkeitspunkte']} übrig)"
