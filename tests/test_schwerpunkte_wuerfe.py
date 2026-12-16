"""Schwerpunkte, Vorzüge und Cyberware, die Würfe ändern – nach dem CWN-Regelwerk (Deluxe, S. 18–25 und 72)."""
import random

import pytest

from dicetogether import regeln, regelwerk as rw
from dicetogether.kampf import Kampf
from dicetogether.speicher import bereinigter_charakter, neuer_charakter

from test_kampf import FesteWuerfel


def figur(**mehr):
    c = neuer_charakter("Nova")
    c["schwerpunkte"] = []
    c.update(mehr)
    return bereinigter_charakter(c)


def sp(name, stufe=1, wahl=""):
    return {"name": name, "stufe": stufe, "wahl": wahl}


def waffe(c, **w):
    return [{**c["waffen"][0], "name": "Waffe", "trauma_wuerfel": "", "trauma_faktor": "", **w}]


# ---------------------------------------------------------------- Proben mit 3W6/4W6

def test_spezialist_stufe_1_und_2_nimmt_die_zwei_besten():
    c = figur(schwerpunkte=[sp("Spezialist", 1, "Programmieren")])
    c["fertigkeiten"]["programmieren"] = 2
    c["attribute"]["int"] = 18  # +2
    e = regeln.wurf_probe(c, "int", "programmieren", rng=FesteWuerfel(2, 6, 5))
    assert e["wuerfel"] == [6, 5] and e["weg"] == [2] and e["summe"] == 11 + 2 + 2
    assert "3W6" in e["hinweis"] and "Spezialist" in e["hinweis"]
    c["schwerpunkte"][0]["stufe"] = 2
    e = regeln.wurf_probe(c, "int", "programmieren", rng=FesteWuerfel(1, 6, 3, 4))
    assert e["wuerfel"] == [6, 4] and e["weg"] == [1, 3] and e["summe"] == 10 + 4
    # andere Fertigkeiten bleiben bei 2W6
    e = regeln.wurf_probe(c, "int", "reparieren", rng=FesteWuerfel(1, 2))
    assert e["wuerfel"] == [1, 2] and "weg" not in e and "hinweis" not in e


def test_spezialist_ohne_wahl_wuerfelt_2w6_und_der_bogen_mahnt():
    c = figur(schwerpunkte=[sp("Spezialist")])
    assert len(regeln.wurf_probe(c, "int", "programmieren", rng=random.Random(1))["wuerfel"]) == 2
    assert any("Spezialist" in h for h in regeln.abgeleitet(c)["bogen_hinweise"])


def test_spezialist_zweimal_fuer_verschiedene_fertigkeiten():
    c = figur(schwerpunkte=[sp("Spezialist", 1, "schleichen"), sp("Specialist", 2, "programmieren")])
    assert regeln.probe_wuerfel(c, "schleichen")[0] == 3
    assert regeln.probe_wuerfel(c, "programmieren")[0] == 4
    assert regeln.probe_wuerfel(c, "reden")[0] == 2


def test_heiler_nur_bei_heilen_und_scharfes_auge_nur_bei_schiessen():
    c = figur(schwerpunkte=[sp("Heiler"), sp("Scharfes Auge")])
    assert regeln.probe_wuerfel(c, "heilen") == (3, "Heiler")
    assert regeln.probe_wuerfel(c, "schiessen")[0] == 2  # Scharfes Auge nur bei Hinrichtungsschuss/Zielschießen
    assert regeln.probe_wuerfel(c, "schiessen", zielschuss=True) == (3, "Scharfes Auge")
    assert regeln.probe_wuerfel(c, "reden", zielschuss=True)[0] == 2
    assert regeln.wurf_probe(c, "ges", "schiessen", rng=FesteWuerfel(1, 6, 6), zielschuss=True)["wuerfel"] == [6, 6]
    assert regeln.probe_wuerfel(c, "reden")[0] == 2
    e = regeln.wurf_probe(c, "int", "heilen", schwierigkeit=10, rng=FesteWuerfel(5, 1, 5))
    assert e["wuerfel"] == [5, 5] and e["erfolg"] is False  # ungeübt −1 → 9 gegen 10


def test_spezialist_und_heiler_zusammen_zaehlt_der_bessere():
    c = figur(schwerpunkte=[sp("Heiler"), sp("Spezialist", 2, "heilen")])
    assert regeln.probe_wuerfel(c, "heilen") == (4, "Spezialist")


def test_spezialist_nie_fuer_kampffertigkeiten():
    c = figur(schwerpunkte=[sp("Spezialist", 2, "Schießen")])
    assert regeln.probe_wuerfel(c, "schiessen")[0] == 2
    assert any("Nicht-Kampffertigkeit" in h for h in regeln.abgeleitet(c)["bogen_hinweise"])


def test_wahl_auch_auf_englisch():
    c = figur(schwerpunkte=[sp("Specialist", 1, "Program"), sp("All Natural", 1, "WIS")])
    assert regeln.probe_wuerfel(c, "programmieren")[0] == 3 and regeln.natur_wahl(c) == (["wei"], 1)
    assert regeln.attribute_aus("DEX Wisdom") == ["ges", "wei"]


def test_aufstieg_mit_naturbelassen_auf_kon():
    from dicetogether import stufe
    c = figur(schwerpunkte=[sp("Naturbelassen", 1, "KON")], vorzuege=["Gebildet", "", ""], ep=3)
    c["attribute"]["kon"] = 14  # +1, mit Naturbelassen +2
    felder, text = stufe.aufsteigen(c, rng=FesteWuerfel(3))
    assert felder["lp"]["max"] == c["lp"]["max"] + 5 and "KON +2" in text
    assert felder["fertigkeitspunkte"] == regeln.PUNKTE_JE_STUFE + 1  # Gebildet


def test_frei_getippte_schwerpunkte_aendern_nichts():
    c = figur(schwerpunkte=[sp("Programmieren", 2), sp("Hacken", 2)])
    assert regeln.probe_wuerfel(c, "programmieren")[0] == 2 and regeln.abgeleitet(c)["bogen_hinweise"] == []


# ---------------------------------------------------------------- Attributmodifikatoren

def test_wunderkind_gibt_plus_3():
    c = figur(vorzuege=["Wunderkind", "Gebildet", ""], wunderkind="wei")
    c["attribute"]["wei"] = 18
    assert regeln.abgeleitet(c)["mods"]["wei"] == 3
    assert regeln.abgeleitet(c)["rettung"]["geist"] == 16 - 1 - 3
    c["attribute"]["wei"] = 17  # nicht mehr 18 → normaler Modifikator
    assert regeln.abgeleitet(c)["mods"]["wei"] == 1


def test_wunderkind_alter_bogen_einziges_18er_und_mehrdeutig():
    c = figur(vorzuege=["Wunderkind", "", ""])
    c["attribute"].update(wei=18, kon=18)  # KON zählt nicht
    assert regeln.wunderkind_attribut(c) == "wei" and regeln.abgeleitet(c)["mods"]["wei"] == 3
    c["attribute"]["int"] = 18
    assert regeln.wunderkind_attribut(c) is None
    assert regeln.abgeleitet(c)["mods"]["wei"] == 2
    assert any("Wunderkind" in h for h in regeln.abgeleitet(c)["bogen_hinweise"])
    assert figur(wunderkind="wei")["wunderkind"] == "wei" and regeln.wunderkind_attribut(figur(wunderkind="wei")) is None


def test_naturbelassen_plus_1_je_wahl_hoechstens_plus_3():
    c = figur(schwerpunkte=[sp("Naturbelassen", 1, "WEI, int")])
    c["attribute"].update(wei=14, int=10)
    assert regeln.abgeleitet(c)["mods"]["wei"] == 2 and regeln.abgeleitet(c)["mods"]["int"] == 0  # Stufe 1: nur eine Wahl
    c["stufe"] = 3
    assert regeln.abgeleitet(c)["mods"]["int"] == 1
    c["schwerpunkte"][0]["wahl"] = "wei wei wei"
    c["stufe"] = 5
    c["attribute"]["wei"] = 18
    assert regeln.abgeleitet(c)["mods"]["wei"] == 3  # Deckel +3


def test_naturbelassen_mit_wunderkind_bleibt_bei_plus_3_und_mahnt_fehlende_wahl():
    c = figur(vorzuege=["Wunderkind", "", ""], wunderkind="wei", schwerpunkte=[sp("Naturbelassen", 1, "Weisheit")])
    c["attribute"]["wei"] = 18
    assert regeln.abgeleitet(c)["mods"]["wei"] == 3
    c["schwerpunkte"][0]["wahl"] = ""
    assert any("Naturbelassen" in h for h in regeln.abgeleitet(c)["bogen_hinweise"])


# ---------------------------------------------------------------- Schaden, Schock, Angriff

def test_waffenmeister_stufe_auf_schaden_und_schock_nur_nahkampf():
    c = figur(schwerpunkte=[sp("Waffenmeister", 2)])
    c["fertigkeiten"]["nahkampf"] = 1
    c["waffen"] = waffe(c, schaden="1W4", schock="1/RK15", fertigkeit="nahkampf", attribut="str")
    e = regeln.wurf_angriff(c, 0, rng=FesteWuerfel(10, 3))
    assert e["schaden"]["summe"] == 3 + 1 and e["schock"] == "2/RK15"
    assert {"name": "Waffenmeister", "wert": 1} in e["zuschlaege"]  # Stufe 2: +1 auf Nahkampfangriffe
    c["waffen"] = waffe(c, schaden="1W6", schock="", fertigkeit="schiessen", attribut="ges")
    e = regeln.wurf_angriff(c, 0, rng=FesteWuerfel(10, 3))
    assert e["schaden"]["summe"] == 3 and "schock" not in e


def test_kunstschuetze_schiessen_stufe_auf_fernkampfschaden():
    c = figur(schwerpunkte=[sp("Kunstschütze")])
    c["fertigkeiten"]["schiessen"] = 2
    c["waffen"] = waffe(c, schaden="1W8", schock="", fertigkeit="schiessen", attribut="ges")
    assert regeln.wurf_angriff(c, 0, rng=FesteWuerfel(10, 5))["schaden"]["summe"] == 5 + 2


def test_todesstoss_schaden_schock_und_trauma():
    c = figur(vorzuege=["Todesstoß", "", ""], stufe=3)  # +2 (eins je zwei Stufen, aufgerundet)
    c["waffen"] = waffe(c, schaden="1W6", schock="1/RK13", trauma_wuerfel="1W6", trauma_faktor="3",
                        fertigkeit="nahkampf", attribut="str")
    e = regeln.wurf_angriff(c, 0, rng=FesteWuerfel(10, 4, 2))
    assert e["schaden"]["summe"] == 6 and e["schock"] == "3/RK13" and e["trauma"]["summe"] == 3


def test_ohne_schwerpunkte_bleibt_der_schaden_gleich():
    c = figur()
    c["fertigkeiten"]["nahkampf"] = 2
    c["waffen"] = waffe(c, schaden="1W4", schock="1/RK15", fertigkeit="nahkampf", attribut="str")
    e = regeln.wurf_angriff(c, 0, rng=FesteWuerfel(10, 3))
    assert e["schaden"]["summe"] == 3 and e["schock"] == "1/RK15" and e["schaden"]["zuschlaege"] == []


# ---------------------------------------------------------------- Initiative

def test_wachsam_gruppe_wuerfelt_zweimal(tmp_path):
    k = Kampf(tmp_path)
    k.gegner_hinzu(name="Ganger", lp=4, rk=10, angriff=1, schaden="1W6", ini=0)
    wache = figur(schwerpunkte=[sp("Wachsam")])
    wuerfe = k.beginnen([figur(), wache], FesteWuerfel(2, 7, 5))
    assert wuerfe[0]["summe"] == 7 and wuerfe[0]["weg"] == [2] and "Wachsam" in wuerfe[0]["hinweis"]
    assert k.stand()["am_zug"] == "gruppe"


def test_wachsam_stufe_2_handelt_immer_zuerst(tmp_path):
    k = Kampf(tmp_path)
    k.gegner_hinzu(name="Ganger", lp=4, rk=10, angriff=1, schaden="1W6", ini=3)
    k.beginnen([figur(schwerpunkte=[sp("Alert", 2)])], FesteWuerfel(1, 1, 8))
    assert k.stand()["am_zug"] == "gruppe"


def test_ohne_wachsam_eine_initiative(tmp_path):
    k = Kampf(tmp_path)
    k.gegner_hinzu(name="Ganger", lp=4, rk=10, angriff=1, schaden="1W6", ini=0)
    wuerfe = k.beginnen([figur()], FesteWuerfel(2, 7))
    assert [w["summe"] for w in wuerfe] == [2, 7] and k.stand()["am_zug"] == "gegner"


# ---------------------------------------------------------------- Cyberware

def cyber(*keys):
    return [rw.cyber_zeile(rw.CYBER_NACH_KEY[k]) for k in keys]


def test_sinnesprozessor_bei_bemerken_hoechstens_plus_2():
    c = figur(cyberware=cyber("sinnesprozessor"))
    c["attribute"]["wei"] = 16  # +1 → +2
    e = regeln.wurf_probe(c, "wei", "bemerken", rng=FesteWuerfel(1, 1))
    assert {"name": "Sinnesprozessor", "wert": 1} in e["zuschlaege"]
    c["attribute"]["wei"] = 18  # schon +2 → nichts dazu
    assert all(z["name"] != "Sinnesprozessor" for z in regeln.wurf_probe(c, "wei", "bemerken", rng=FesteWuerfel(1, 1))["zuschlaege"])
    # nur bei Bemerken mit Weisheit
    assert all(z["name"] != "Sinnesprozessor" for z in regeln.wurf_probe(c, "int", "bemerken", rng=FesteWuerfel(1, 1))["zuschlaege"])


def test_probe_hinweise_eigen_und_als_patient():
    c = figur(cyberware=cyber("medanzeige", "ohr_filter"))
    h = regeln.probe_hinweise(c)
    assert [x["fertigkeit"] for x in h["eigen"]] == ["bemerken"]
    assert h["patient"] == [{"fertigkeit": "heilen", "text": "+2 auf Heilen-Würfe an Nova (Med-Anzeige)"}]


def test_erschaffung_speichert_spezialist_und_wunderkind(app_bauen):
    from starlette.testclient import TestClient
    from conftest import SPIELER, anmelden
    from test_regelwerk import GANGER
    daten = dict(GANGER, vorzuege=["treffsicher", "wunderkind"], wunderkind="wei",
                 schwerpunkte=[{"key": "spezialist"}], spezialist="Schleichen")
    with TestClient(app_bauen(pdf_pause=60)) as c:
        anmelden(c, "Mira", rolle="spieler")
        r = c.post("/api/charaktere/erschaffen", json=daten, headers=SPIELER)
        assert r.status_code == 201, r.text
        k = r.json()
        assert k["schwerpunkte"][0]["wahl"] == "schleichen" and k["wunderkind"] == "wei"
        assert k["attribute"]["wei"] == 18 and k["werte"]["mods"]["wei"] == 3 and k["werte"]["bogen_hinweise"] == []
        assert regeln.probe_wuerfel(k, "schleichen") == (3, "Spezialist")
        for falsch in ("Schießen", "Reden"):  # Kampffertigkeit bzw. eine, die die Figur gar nicht hat
            r = c.post("/api/charaktere/erschaffen", json=dict(daten, spezialist=falsch), headers=SPIELER)
            assert r.status_code == 400 and "Nicht-Kampffertigkeit" in r.json()["fehler"]
        # Spezialist erst gewählt, dann wieder entfernt: die alte Wahl stört nicht
        r = c.post("/api/charaktere/erschaffen", json=dict(GANGER, spezialist="Reden"), headers=SPIELER)
        assert r.status_code == 201, r.text
        assert all(s["wahl"] == "" for s in r.json()["schwerpunkte"])


def test_erschaffung_spezialist_zweimal():
    from dicetogether import erschaffung
    from dicetogether.speicher import Ungueltig
    from test_regelwerk import GANGER
    daten = dict(GANGER, vorzuege=["treffsicher", "fokussiert"], schwerpunkte=[{"key": "spezialist"}] * 2)
    bauen = lambda spezialist, **fert: erschaffung.bauen(
        dict(daten, spezialist=spezialist, fertigkeiten={"schiessen": 1, "kontakte": 0, "ueberleben": 0, "bemerken": 0, **fert}),
        erschaffung.neuer_stand())
    zeilen = lambda c: [(s["wahl"], s["stufe"]) for s in c["schwerpunkte"]]
    # zwei Fertigkeiten: zwei Zeilen auf Stufe 1 und zwei Bonusfertigkeiten
    c = bauen(["schleichen", "reden"], schleichen=0, reden=0)
    assert zeilen(c) == [("schleichen", 1), ("reden", 1)]
    assert [regeln.probe_wuerfel(c, f)[0] for f in ("schleichen", "reden", "kontakte")] == [3, 3, 2]
    # dieselbe noch einmal: Stufe 2 (4W6), aber keine zweite Bonusfertigkeit
    for wahl in (["schleichen", "schleichen"], "schleichen"):  # der einzelne Name kommt von Seiten vor dem Update
        c = bauen(wahl, schleichen=0)
        assert zeilen(c) == [("schleichen", 2)] and regeln.probe_wuerfel(c, "schleichen")[0] == 4
        with pytest.raises(Ungueltig, match="Zu viele Fertigkeiten"):
            bauen(wahl, schleichen=0, reden=0)
    with pytest.raises(Ungueltig, match="für jede Wahl"):
        bauen(["schleichen"], schleichen=0)
    with pytest.raises(Ungueltig, match="Nicht-Kampffertigkeit"):
        bauen(["schleichen", "schiessen"], schleichen=0)
    dreimal = dict(daten, vorzuege=["fokussiert"] * 2, schwerpunkte=[{"key": "spezialist"}] * 3,
                   spezialist=["schleichen"] * 3, fertigkeiten={"schleichen": 0})
    with pytest.raises(Ungueltig, match="nur bis Stufe 2"):
        erschaffung.bauen(dreimal, erschaffung.neuer_stand())


def test_erschaffung_naturbelassen_zaehlt_schon_beim_lp_wurf():
    from dicetogether import erschaffung
    from dicetogether.speicher import Ungueltig
    from test_regelwerk import GANGER
    from test_kampf import FesteWuerfel
    daten = dict(GANGER, vorzuege=["treffsicher", "gebildet"], schwerpunkte=[{"key": "naturbelassen"}])
    for falsch in (None, "", "glueck", ["kon"]):
        with pytest.raises(Ungueltig, match="Attribut wählen"):
            erschaffung.bauen(dict(daten, naturbelassen=falsch), erschaffung.neuer_stand())
    c = erschaffung.bauen(daten, erschaffung.neuer_stand())  # Seite von vor dem Update: kennt die Frage nicht
    assert c["schwerpunkte"][0]["wahl"] == "" and "Naturbelassen" in regeln.bogen_hinweise(c)[0]
    c = erschaffung.bauen(dict(daten, naturbelassen="kon"), erschaffung.neuer_stand())
    assert c["schwerpunkte"][0]["wahl"] == "KON" and regeln.bogen_hinweise(c) == []
    assert erschaffung.lebenspunkte(c, rng=FesteWuerfel(4))["summe"] == 5  # KON 12 (+0) und +1 durch Naturbelassen


def test_zaeh_auch_unter_englischem_namen():
    from dicetogether import inventar, pruefung
    c = figur(vorzuege=["Hard To Kill", "", ""])
    assert inventar.ruestung_fuer(c)["trauma_schwelle"] == 7
    assert pruefung.lp_max_moeglich(c) == 8  # Stufe 1: 6 + 2 (Zäh)


def test_fertigkeit_und_attribute_aus_text():
    assert regeln.fertigkeit_aus("Programmieren") == "programmieren" and regeln.fertigkeit_aus("Quatsch") is None
    assert regeln.attribute_aus("STÄ, Weisheit/int") == ["str", "wei", "int"]


@pytest.mark.parametrize("name", ["Heiler", "Healer", "heiler"])
def test_namen_deutsch_englisch(name):
    assert regeln.schwerpunkt_stufe(figur(schwerpunkte=[sp(name)]), "heiler") == 1
