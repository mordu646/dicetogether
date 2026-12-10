from dicetogether import pruefung
from dicetogether.speicher import neuer_charakter


def raven():
    c = neuer_charakter("Raven")
    c.update(stufe=2, attribute={**c["attribute"], "kon": 16}, lp={"aktuell": 16, "max": 16})
    c["fertigkeiten"].update(programmieren=2, schleichen=1)
    c["waffen"] = [{"rid": "w1", "name": "Leichte Pistole", "schaden": "3W6", "trauma_wuerfel": "3W8", "mods": "", "schock": "", "trauma_faktor": "x2", "reichweite": "10/80", "munition": "15", "attribut": "ges", "fertigkeit": "schiessen"}]
    c["cyberware"] = [{"rid": "c1", "name": "Neuralpuffer", "belastung": 0.5, "kosten": 40000, "typ": "Kopf", "tarnung": "", "wirkung": ""}]
    return c


def test_regelcheck_findet_und_korrigiert():
    c = raven()
    befunde = pruefung.pruefen(c)
    assert {b["key"] for b in befunde} == {"fertigkeit.programmieren", "lp", "waffe.w1", "cyber.c1"}
    assert all(b["seite"] and b["warum"] for b in befunde)
    felder = pruefung.anwenden(c, befunde)
    c.update(felder)
    assert c["lp"] == {"aktuell": 14, "max": 14} and c["fertigkeiten"]["programmieren"] == 1
    assert c["waffen"][0]["schaden"] == "1W6" and c["cyberware"][0]["belastung"] == 1
    assert pruefung.pruefen(c) == []
