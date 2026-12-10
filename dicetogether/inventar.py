"""Inventar der Spielerfiguren aus den Steuerzeilen der KI: Gegenstände nehmen und abgeben, Geld buchen.

Reine Spiellogik ohne Speicher und Netz – `anwenden` sagt nur, welche Felder sich ändern; eintragen tut app.py.
"""
from __future__ import annotations

import re
import secrets

from . import regeln, regelwerk
from .speicher import Ungueltig

# Anzahl im Namen: „Medkit (3 Ladungen)“, „Munition (20 Schuss)“ – nicht „Pistole (9mm)“ (Wort nach Leerzeichen nötig)
ANZAHL = re.compile(r"\((\d+)(\s+[^\W\d][^)]*)\)")
GELD_GRENZE = 10**9  # wie im Bogen (speicher.py)


VORNE_ANZAHL = re.compile(r"^\s*(\d+)(?:\s*[x×]\s*|\s+)(?=\D)")  # „3 Traumapflaster“, „2x Ration“ – nicht „9mm“


def menge(name: str, k: dict | None = None) -> tuple[int, str]:
    """(Anzahl, Einheit) im Namen: „Medkit (3 Ladungen)“ → (3, " Ladungen"), „2x Lurch“ → (2, " Stück"), sonst 1.
    Klammern, die zum Katalognamen selbst gehören („Militärration (1 Tag)“), sind keine Anzahl."""
    rest = name
    for teil in re.findall(r"\([^)]*\)", k["name"]) if k else ():
        rest = rest.replace(teil, "", 1)
    if m := _letzte_anzahl(rest):
        return max(1, int(m.group(1))), m.group(2)
    m = VORNE_ANZAHL.match(name)
    return (max(1, int(m.group(1))) if m else 1), " Stück"


def _letzte_anzahl(s: str) -> re.Match | None:
    m = None
    for m in ANZAHL.finditer(s):
        pass
    return m


def mit_anzahl(name: str, n: int, einheit: str = " Stück") -> str:
    return name if n <= 1 else f"{name} ({n}{einheit})"


def katalog_name(k: dict, roh: str) -> str:
    """Name eines Fundstücks/Gegenstands so, wie er in der Ausrüstungsliste heißt – die Anzahl bleibt erhalten (in
    Klammern, damit „benutzen“ sie herunterzählen kann): „3 Trauma-Pflaster“ → „Traumapflaster (3 Stück)“. Steckt der
    Katalogname schon wörtlich drin („Medkit (2 Ladungen)“, „Schwere Pistole von Vargas“), bleibt der Name."""
    if not VORNE_ANZAHL.match(roh) and regeln.norm(k["name"]) in regeln.norm(roh):
        return roh
    return mit_anzahl(k["name"], *menge(roh, k))


def weniger(name: str) -> str | None:
    """Eins weniger, wenn der Name eine Anzahl trägt (die letzte Klammer zählt: „Militärration (1 Tag) (3 Stück)“) –
    sonst None (der Gegenstand ist dann ganz weg)."""
    m = _letzte_anzahl(name)
    if not m or int(m.group(1)) <= 1:
        return None
    return f"{name[:m.start()]}({int(m.group(1)) - 1}{m.group(2)}){name[m.end():]}"


def _eins_weniger(c: dict, ort: str, i: int) -> tuple[list[dict], str | None]:
    """Zeile i der Liste `ort` um eins verringern (ohne Anzahl: ganz weg). → (neue Liste, Rest-Name oder None)."""
    zeilen, rest = list(c[ort]), weniger(c[ort][i]["name"])
    zeilen[i:i + 1] = [{**zeilen[i], "name": rest}] if rest else []
    return zeilen, rest


def _ganzes_wort(kurz: str, lang: str) -> bool:
    """„Medkit“ passt zu „Medkit (2 Ladungen)“, „Seil“ nicht zu „Seilwinde“ (beides schon mit regeln.norm)."""
    return len(kurz) >= 3 and re.search(rf"\b{re.escape(kurz)}\b", lang) is not None


ORTE = ("griffbereit", "verstaut", "waffen")
OHNE_RUESTUNG = {"name": "", "rk_nah": 10, "rk_fern": 10, "abfangen": 0, "trauma_schwelle": 6}
MAX_ZEILEN = 30  # wie im Speicher-Schema – mehr würde dort stillschweigend abgeschnitten


def cyber_teile(c: dict) -> list[dict]:
    """Eingebaute Cyberware der Figur, soweit sie im Regelkatalog steht."""
    return [x for z in c.get("cyberware", []) if (x := regelwerk.CYBER_NACH_NAME.get(regeln.norm(z["name"])))]


def _trauma_bonus(c: dict) -> int:
    return ("Zäh" in c.get("vorzuege", [])) + sum(x.get("trauma", 0) for x in cyber_teile(c))


def ruestung_fuer(c: dict, r: dict | None = None) -> dict:
    """Rüstungswerte (ohne Angabe: keine Rüstung) für Figur `c`: „Zäh“ und Cyberware heben die Trauma-Schwelle,
    Dermalpanzer gibt eine Grund-RK, die zählt, wenn sie besser ist als die getragene Rüstung."""
    r = dict(r or OHNE_RUESTUNG)
    r["trauma_schwelle"] += _trauma_bonus(c)
    teile = cyber_teile(c)
    haut = max([x.get("ruestung", 0) for x in teile], default=0)
    r["rk_fern"], r["rk_nah"] = max(r["rk_fern"], haut), max(r["rk_nah"], haut)
    return r


def grund_ruestung(c: dict) -> dict | None:
    """Getragene Rüstung ohne Boni von Vorzügen und Cyberware (Katalogrüstung: Werte aus dem Regelwerk)."""
    r = c["ruestung"]
    if not r["name"]:
        return None
    k = regelwerk.finden(r["name"])
    if k and k["typ"] == "ruestung":
        return regelwerk.ruestung_wert(k)
    return {**r, "trauma_schwelle": max(r["trauma_schwelle"] - _trauma_bonus(c), 0)}


def cyber_pruefen(c: dict, teile: list[dict]) -> None:
    """Passen die neuen Teile (Katalogeinträge) noch in die Figur? Jedes Teil nur einmal (außer Gliedmaßen und
    Prothesen); dauerhafte Systembelastung höchstens KON (Cyber-Grundgerüst: 12) plus Lebensstil-Modifikator."""
    if any(regeln.norm(s["name"]) == "naturbelassen" for s in c["schwerpunkte"]):
        raise Ungueltig(f"{c['name'] or 'Die Figur'} ist „Naturbelassen“ – keine Cyberware möglich.")
    gesehen = [x["key"] for x in cyber_teile(c)]  # nur die neuen Teile prüfen – Altlasten im Bogen blockieren nichts
    for x in teile:
        if x["key"] in gesehen and x["key"] not in regelwerk.CYBER_MEHRFACH:
            raise Ungueltig(f"{x['name']} gibt es nur einmal.")
        gesehen.append(x["key"])
    neu = sum(x["belastung"] for x in teile)
    belastung = regeln.abgeleitet(c)["belastung_dauerhaft"] + neu
    grenze = regelwerk.cyber_grenze(c["attribute"], gesehen) + c["lebensstil_mod"]
    if belastung > grenze:
        lebensstil = f", Lebensstil {regeln.zeichen(c['lebensstil_mod'])}" if c["lebensstil_mod"] else ""
        raise Ungueltig(f"Systembelastung {belastung:g} – mehr als {grenze} verträgt der Körper nicht "
                        f"(KON, mit Cyber-Grundgerüst 12{lebensstil}).")


def cyber_einbauen(c: dict, x: dict) -> dict:
    """Cyberware `x` (Katalogeintrag) einbauen: Zeile in die Liste und was sie am Bogen ändert – Attribut, Rüstung,
    Trauma-Schwelle, Waffe. Ergebnis: die geänderten Felder."""
    neu = {**c, "cyberware": [z for z in c["cyberware"] if z["name"]] + [regelwerk.cyber_zeile(x)]}
    felder: dict = {"cyberware": neu["cyberware"]}
    if "attribut" in x:
        a, mindest, bonus = x["attribut"]
        alt = c["attribute"][a]
        wert = mindest if bonus is None else (alt + bonus if alt >= mindest else mindest)
        if (wert := min(max(alt, wert), 18)) != alt:
            felder["attribute"] = neu["attribute"] = {**c["attribute"], a: wert}
    if (r := ruestung_fuer(neu, grund_ruestung(c))) != c["ruestung"]:
        felder["ruestung"] = r
    if "waffe" in x:
        felder["waffen"] = [w for w in c["waffen"] if w["name"]] + [regelwerk.waffen_zeile(x["waffe"], neu)]
    if any(isinstance(v, list) and len(v) > MAX_ZEILEN for v in felder.values()):
        raise Ungueltig(f"{c['name']} hat keinen Platz mehr (höchstens {MAX_ZEILEN} Zeilen je Liste).")
    return felder


def cyber_kaufen(c: dict, x: dict) -> dict:
    """Cyberware `x` (Katalogeintrag) kaufen und einbauen – erst prüfen, dann die geänderten Felder."""
    cyber_pruefen(c, [x])
    return cyber_einbauen(c, x)


def gegenstand_finden(c: dict, name: str) -> tuple[str | None, int]:
    """Gegenstand im Inventar (griffbereit, verstaut, dann Waffen; die getragene Rüstung als Ort „ruestung“): gleicher
    Name, sonst ist der eine als ganzes Wort im anderen enthalten."""
    gesucht = regeln.norm(name)
    if not gesucht:
        return None, -1
    for passt in (lambda n: regeln.norm(n) == gesucht,
                  lambda n: _ganzes_wort(gesucht, regeln.norm(n)) or _ganzes_wort(regeln.norm(n), gesucht),
                  lambda n: regelwerk.gleich(name, n)):  # „Trauma-Pflaster“ ↔ „Traumapflaster (2 Stück)“
        if c["ruestung"]["name"] and passt(c["ruestung"]["name"]):
            return "ruestung", 0
        for ort in ORTE:
            for i, x in enumerate(c[ort]):
                if x["name"] and passt(x["name"]):
                    return ort, i
    return None, -1


def anwenden(c: dict, b: dict) -> tuple[dict, str] | None:
    """Befehl aus spielleiter.auswerten auf Figur `c` anwenden. Ergebnis: (geänderte Felder, Zeile für den Verlauf)
    oder None, wenn es nichts zu tun gibt (z. B. abgeben, was sie gar nicht hat)."""
    if b["befehl"] == "nehmen":
        return nehmen(c, b)
    if b["befehl"] == "abgeben":
        ort, i = gegenstand_finden(c, b["name"])
        if ort is None:
            return None
        if ort == "ruestung":  # ausgezogen und weg – zurück auf Kleidung ohne Schutz
            return {"ruestung": ruestung_fuer(c)}, f"🎒 {c['name']}: {c['ruestung']['name']} abgegeben"
        name = c[ort][i]["name"]
        zeilen, rest = _eins_weniger(c, ort, i)
        return {ort: zeilen}, f"🎒 {c['name']}: {name} → {rest}" if rest else f"🎒 {c['name']}: {name} abgegeben"
    geld = max(-GELD_GRENZE, min(GELD_GRENZE, c["geld"] + b["betrag"]))
    return {"geld": geld}, f"💰 {c['name']}: {geld - c['geld']:+} Credits ({geld})"


def nehmen(c: dict, b: dict) -> tuple[dict, str]:
    """Gegenstand aufnehmen. Steht er im Regelkatalog, kommen seine Spielwerte mit: Waffen in die Waffenliste, Rüstung
    wird angezogen (die alte wandert ins Gepäck), alles andere mit der Last aus dem Regelwerk ins Inventar.
    Ist die Liste voll, gibt es Ungueltig (statt dass der Gegenstand verloren geht)."""
    felder, text = _nehmen(c, b)
    if any(isinstance(v, list) and len(v) > MAX_ZEILEN for v in felder.values()):
        raise Ungueltig(f"{c['name']} hat keinen Platz mehr (höchstens {MAX_ZEILEN} Zeilen je Liste).")
    return felder, text


def _nehmen(c: dict, b: dict) -> tuple[dict, str]:
    k = regelwerk.finden(b["name"])
    wer = c["name"]
    if k and k["typ"] == "waffe":
        waffen = [w for w in c["waffen"] if w["name"]]  # leere Vorlagezeile ersetzen
        return ({"waffen": waffen + [regelwerk.waffen_zeile(k, c)]},
                f"🎒 {wer}: {k['name']} (Waffe, {k['schaden'] or 'Spezial'})")
    if k and k["typ"] == "ruestung":
        felder = {"ruestung": ruestung_fuer(c, regelwerk.ruestung_wert(k))}
        alt = c["ruestung"]["name"]
        if alt:
            felder["verstaut"] = c["verstaut"] + [{"name": alt, "last": 1}]
        return felder, f"🎒 {wer}: {k['name']} angezogen (RK {k['rk_fern']}/{k['rk_nah']})" + (
            f", {alt} verstaut" if alt else "")
    if not k:
        return {b["ort"]: c[b["ort"]] + [{"name": b["name"], "last": 1}]}, f"🎒 {wer}: {b['name']} ({b['ort']})"
    name = katalog_name(k, b["name"])
    for ort in ("griffbereit", "verstaut") if stapelbar(k) else ():  # hat sie das schon? Dann nur die Anzahl erhöhen
        for i, x in enumerate(c[ort]):
            if x["name"] and regelwerk.finden(x["name"]) is k:
                da, einheit = menge(x["name"], k)
                gesamt = mit_anzahl(k["name"], da + menge(name, k)[0], einheit)
                zeilen = list(c[ort])
                zeilen[i] = {**x, "name": gesamt}
                return {ort: zeilen}, f"🎒 {wer}: {name} → jetzt {gesamt} ({ort})"
    return {b["ort"]: c[b["ort"]] + [{"name": name, "last": k.get("last") or 0}]}, f"🎒 {wer}: {name} ({b['ort']})"


def benutzbar(c: dict) -> dict[str, list[bool]]:
    """Welche Inventarzeilen sich benutzen lassen – "med" (💊, mit Wirkung), "verbrauch" (zählt nur herunter) oder
    "" – für den Knopf im Bogen."""
    def art(name: str) -> str:
        k = regelwerk.finden(name) if name else None
        return "med" if k and k["typ"] == "medikament" else "verbrauch" if name and verbrauchbar(name) else ""
    return {ort: [art(x["name"]) for x in c[ort]] for ort in ("griffbereit", "verstaut")}


def wirkung_zeile(k: dict) -> dict:
    w = k["wirkung"]
    runden = w["dauer"] if isinstance(w["dauer"], int) else 0
    return {"rid": secrets.token_hex(4), "name": k["name"], "solange": w.get("solange", ""),
            "dauer": "runden" if runden else w["dauer"], "rest": runden, "ende_lp": w.get("ende_lp", 0),
            "ende_belastung": w.get("ende_belastung", 0), "je_runde": w.get("je_runde", "")}


def dauer_text(x: dict) -> str:
    return {"szene": "bis Szenenende", "runden": f"noch {x['rest']} Runde{'n' if x['rest'] != 1 else ''}"}.get(
        x["dauer"], "bis sie beendet wird")


def folgen_text(x: dict) -> str:
    teile = ([f"{x['ende_lp']:+} LP"] if x["ende_lp"] else []) + (
        [f"Systembelastung +{x['ende_belastung']:g}"] if x["ende_belastung"] else [])
    return ", ".join(teile)


def wirkung_anzeige(x: dict) -> dict:
    """Wie Bogen und Figurenliste eine laufende Wirkung zeigen – eine Quelle für alle."""
    return {"dauer": dauer_text(x), "folgen": folgen_text(x), "gefahr": x["ende_lp"] < 0 or bool(x["je_runde"])}


def wirkung_beenden(c: dict, x: dict, felder: dict) -> str:
    """Wirkung `x` endet: Zeile raus, Folgen (LP, Systembelastung) in `felder` (auf dem Stand von c+felder)."""
    jetzt = {**c, **felder}
    felder["wirkungen"] = [y for y in jetzt["wirkungen"] if y["rid"] != x["rid"]]
    if x["ende_lp"]:  # Verlust wie Schaden: höchstens bis 0
        alt, aenderung = jetzt["lp"]["aktuell"], int(x["ende_lp"])
        felder["lp"] = {**jetzt["lp"], "aktuell": regeln.lp_minus(alt, -aenderung) if aenderung < 0 else alt + aenderung}
    if x["ende_belastung"]:
        felder["belastung"] = min(99, jetzt["belastung"] + x["ende_belastung"])
    folgen = folgen_text(x)
    lp = felder.get("lp", jetzt["lp"])
    warnung = " – kampfunfähig!" if x["ende_lp"] and lp["aktuell"] <= 0 else ""
    return f"⏳ {x['name']} bei {c['name']} lässt nach" + (f": {folgen} (jetzt {lp['aktuell']}/{lp['max']} LP)"
                                                            if x["ende_lp"] else f": {folgen}" if folgen else "") + warnung


def wirkungen_ticken(c: dict, art: str) -> tuple[dict, list[str], list[str]]:
    """Zeit vergeht für Figur c: art "runde" (neue Kampfrunde: Runden zählen herunter) oder "szene" (Szenenwechsel:
    alles mit Szenen- oder Rundendauer endet). → (geänderte Felder, Zeilen für den Verlauf, Schadensformeln dieser
    Runde – die würfelt app.py offen aus)."""
    felder, texte, schaden = {}, [], []
    for x in list(c["wirkungen"]):
        if art == "runde" and x["je_runde"]:
            schaden.append(x["je_runde"])
        endet = x["dauer"] in ("szene", "runden") if art == "szene" else (x["dauer"] == "runden" and x["rest"] <= 1)
        if endet:
            texte.append(wirkung_beenden(c, x, felder))
        elif art == "runde" and x["dauer"] == "runden":
            felder["wirkungen"] = [{**y, "rest": y["rest"] - 1} if y["rid"] == x["rid"] else y
                                   for y in felder.get("wirkungen", c["wirkungen"])]
    return felder, texte, schaden


def verbrauchbar(name: str) -> bool:
    """Geht beim Benutzen weg (oder zählt herunter): Medikamente, Munition, Rationen, Granaten – und alles, was eine
    Anzahl im Namen trägt („Medkit (3 Ladungen)“). Geräte wie Fernglas oder Pistole bleiben."""
    k = regelwerk.finden(name)
    return bool(ANZAHL.search(name)) or (k is not None and (stapelbar(k) or k.get("art") == "granate"))


def stapelbar(k: dict) -> bool:
    """Verbrauchsgüter werden zusammengezählt (Traumapflaster (3 Stück)), Geräte wie ein Medkit bleiben einzeln."""
    return k["typ"] == "medikament" or k.get("stapel", False)


def fund_ort(name: str) -> str:
    """Wohin ein Fundstück kommt, wenn niemand etwas sagt: Medikamente griffbereit, alles andere in den Rucksack
    (Waffen und Rüstung sortiert nehmen() ohnehin selbst ein)."""
    k = regelwerk.finden(name)
    return "griffbereit" if k and k["typ"] == "medikament" else "verstaut"


def benutzen(nutzer: dict, ziel: dict, name: str, rng=None) -> tuple[dict[str, dict], str]:
    """Medikament/Pflaster aus dem Inventar von `nutzer` bei `ziel` (auch sich selbst) anwenden: eins weniger im
    Inventar, Wirkung laut Regelwerk direkt in den Bogen (LP, Systembelastung). Ergebnis: geänderte Felder je
    Figur-Kennung und eine Zeile für den Verlauf. Passt etwas nicht, gibt es Ungueltig – dann wird nichts verbraucht."""
    ort, i = gegenstand_finden(nutzer, name)
    if ort not in ("griffbereit", "verstaut", "waffen"):
        raise Ungueltig(f"{nutzer['name']} hat kein „{name}“ dabei.")
    zeile = nutzer[ort][i]["name"]
    k = regelwerk.finden(zeile)
    if not k or k["typ"] != "medikament":  # kein Medikament: nur Verbrauchsgüter, dann eins weniger
        if not verbrauchbar(zeile):
            raise Ungueltig(f"„{zeile}“ ist kein Verbrauchsgegenstand – es bleibt im Inventar.")
        zeilen, rest = _eins_weniger(nutzer, ort, i)
        return {nutzer["id"]: {ort: zeilen}}, f"🎒 {nutzer['name']} verbraucht {zeile}" + (f" → {rest}" if rest else "")
    stufe = nutzer["fertigkeiten"].get("heilen")
    if k["heilen"] is not None and (stufe is None or stufe < k["heilen"]):
        raise Ungueltig(f"{k['name']} verabreichen braucht Heilen-{k['heilen']} – {nutzer['name']} kann das nicht.")
    w, lp = k["wirkung"], dict(ziel["lp"])
    if w.get("stabil") and lp["aktuell"] > 0:
        raise Ungueltig(f"{k['name']} hilft nur Sterbenden – {ziel['name']} hat noch {lp['aktuell']} LP.")
    if w.get("nur_wach") and lp["aktuell"] <= 0:
        raise Ungueltig(f"{k['name']} wirkt nur bei Wachen – {ziel['name']} erst stabilisieren (z. B. Traumapflaster).")
    folgen, felder_ziel = [], {}
    if w.get("stabil"):
        lp["aktuell"] = 1
        folgen.append("stabilisiert")
    if w.get("heilen"):
        wurf = regeln.wurf_frei(w["heilen"], k["name"], rng=rng)
        menge = wurf["summe"] + (stufe or 0)
        neu = max(lp["aktuell"], min(lp["max"], lp["aktuell"] + menge))
        folgen.append(f"+{neu - lp['aktuell']} LP ({w['heilen']}: {wurf['summe']}" + (f" + Heilen {stufe}" if stufe else "") + ")")
        lp["aktuell"] = neu
    if w.get("lp"):
        lp["aktuell"] += w["lp"]
        folgen.append(f"+{w['lp']} LP (auch über das Maximum)")
    if lp != ziel["lp"]:
        felder_ziel["lp"] = lp
        folgen.append(f"jetzt {lp['aktuell']}/{lp['max']} LP")
    if w.get("belastung"):
        felder_ziel["belastung"] = min(99, ziel["belastung"] + w["belastung"])
        folgen.append(f"Systembelastung +{w['belastung']}")
    if w.get("dauer"):  # hält an: als laufende Wirkung in den Bogen (gleiche Wirkung neu = Dauer von vorn)
        felder_ziel["wirkungen"] = [x for x in ziel["wirkungen"] if x["name"] != k["name"]][-11:] + [wirkung_zeile(k)]
        folgen.append(f"wirkt {dauer_text(felder_ziel['wirkungen'][-1])}")
    aenderungen = {nutzer["id"]: {ort: _eins_weniger(nutzer, ort, i)[0]}}
    aenderungen.setdefault(ziel["id"], {}).update(felder_ziel)
    bei = "" if ziel["id"] == nutzer["id"] else f" bei {ziel['name']}"
    return aenderungen, f"💊 {nutzer['name']} benutzt {k['name']}{bei}" + (f": {', '.join(folgen)}" if folgen else "")
