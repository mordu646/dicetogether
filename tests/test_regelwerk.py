"""Regelkatalog: vollständig, in sich stimmig, Namen auffindbar."""
import pytest

from dicetogether import regeln, regelwerk, regelwerk as rw

SONDER = {"stat1", "koerper2", "geist2", "kampf", "fertigkeit"}


def test_hintergruende_vollstaendig():
    assert len(rw.HINTERGRUENDE) == 20
    for h in rw.HINTERGRUENDE:
        assert len(h["wachstum"]) == 6 and len(h["lernen"]) == 8 and len(h["schnell"]) == 2, h["key"]
        for t in [h["frei"], *h["schnell"], *h["wachstum"], *h["lernen"]]:
            assert t in regeln.FERTIGKEIT_NAMEN or t in SONDER, (h["key"], t)


def test_vorzuege_und_schwerpunkte():
    assert len(rw.VORZUEGE) == 14 and len(rw.SCHWERPUNKTE) == 26
    for v in rw.VORZUEGE:
        assert v.get("fertigkeit") in (None, *SONDER, *regeln.FERTIGKEIT_NAMEN), v["key"]
    for s in rw.SCHWERPUNKTE:
        assert len(s["fertigkeiten"]) == len(s["stufen"]) in (1, 2), s["key"]
        for stufe in s["fertigkeiten"]:
            for f in stufe:
                for teil in f.split("|"):
                    assert teil in regeln.FERTIGKEIT_NAMEN or teil in SONDER, (s["key"], f)


def test_katalog_werte_gueltig():
    for w in rw.WAFFEN:
        for formel in (w["schaden"], w["trauma_wuerfel"]):
            if formel and formel != "Granate":
                regeln.formel_lesen(formel)
        assert w["fertigkeit"] in regeln.KAMPF_FERTIGKEITEN
    for p in rw.STARTPAKETE:
        assert all(k in rw.NACH_KEY for k, _ in p["inhalt"]), p["key"]


def test_finden_deutsch_englisch_und_im_satz():
    assert rw.finden("Schwere Pistole")["key"] == "schwere_pistole"
    assert rw.finden("heavy pistol")["key"] == "schwere_pistole"
    assert rw.finden("eine schwere Pistole von Mama Vargas")["key"] == "schwere_pistole"
    assert rw.finden("Hightech-Schwert")["key"] == "hightech_schwert"
    assert rw.finden("Datenchip") is None and rw.finden("—") is None


def test_waffen_zeile_nimmt_besseres_attribut():
    c = {"attribute": {"str": 16, "ges": 9, "kon": 10, "int": 10, "wei": 10, "cha": 10}}
    assert rw.waffen_zeile(rw.NACH_KEY["messer"], c)["attribut"] == "str"
    # Naturbelassen auf GES: GES 14 (+1) wird +2 und schlägt STÄ 16 (+1)
    natur = {**c, "stufe": 1, "schwerpunkte": [{"name": "Naturbelassen", "stufe": 1, "wahl": "GES"}]}
    natur["attribute"] = {**c["attribute"], "ges": 14}
    assert rw.waffen_zeile(rw.NACH_KEY["messer"], natur)["attribut"] == "ges"
    assert rw.waffen_zeile(rw.NACH_KEY["leichte_pistole"], c)["attribut"] == "ges"
    assert rw.ruestung_wert(rw.NACH_KEY["panzerkleidung"])["trauma_schwelle"] == 7


def test_preisliste_kompakt():
    text = rw.preisliste()
    assert "Schwere Pistole 200 $ 1W8" in text and "Mittelschicht 1.000 $" in text
    assert len(text) < 6000


def test_katalog_beim_nehmen():
    from dicetogether import inventar
    from dicetogether.speicher import neuer_charakter
    c = neuer_charakter("Kira")
    c["attribute"]["ges"] = 14
    felder, text = inventar.anwenden(c, {"befehl": "nehmen", "figur": "Kira", "name": "Schwere Pistole",
                                          "ort": "griffbereit"})
    assert [w["name"] for w in felder["waffen"]] == ["Schwere Pistole"]  # leere Vorlagezeile ersetzt
    assert felder["waffen"][0]["schaden"] == "1W8" and felder["waffen"][0]["trauma_faktor"] == "x3"
    assert text == "🎒 Kira: Schwere Pistole (Waffe, 1W8)"
    c["ruestung"]["name"] = "Straßenleder"
    felder, text = inventar.anwenden(c, {"befehl": "nehmen", "figur": "Kira", "name": "Panzerkleidung",
                                          "ort": "verstaut"})
    assert felder["ruestung"]["rk_fern"] == 16 and felder["verstaut"][-1]["name"] == "Straßenleder"
    assert "angezogen" in text
    felder, _ = inventar.anwenden(c, {"befehl": "nehmen", "figur": "Kira", "name": "Kletterausrüstung",
                                       "ort": "verstaut"})
    assert felder["verstaut"][-1] == {"name": "Kletterausrüstung", "last": 2}
    c["ruestung"]["name"] = "Panzerkleidung"
    felder, _ = inventar.anwenden(c, {"befehl": "abgeben", "figur": "Kira", "name": "Panzerkleidung"})
    assert felder["ruestung"]["name"] == "" and felder["ruestung"]["rk_fern"] == 10


def test_ki_kennt_regeln_und_preise():
    from dicetogether import spielleiter as sl
    text = sl.system_bauen({"hintergrund": "", "zusammenfassung": ""})
    assert "Regelwerk: Cities Without Number" in text and "Schwere Pistole 200 $" in text


GANGER = {"name": "Kira", "ziele": "Rache an Ashcorp", "hintergrund": "ganger", "hintergrund_art": "schnell",
          "methode": "verteilen", "grundwerte": {"str": 10, "ges": 14, "kon": 12, "int": 11, "wei": 9, "cha": 7},
          "fertigkeiten": {"schiessen": 1, "kontakte": 0, "ueberleben": 0, "schleichen": 0},
          "vorzuege": ["treffsicher", "zaeh"], "schwerpunkte": [{"key": "scharfschuetze"}],
          "ausruestung": {"einkauf": ["schwere_pistole", "strassenleder"], "startteil": "gewehr"}}


def test_gefuehrte_erstellung(app_bauen):
    from starlette.testclient import TestClient
    from conftest import SPIELER, anmelden
    with TestClient(app_bauen(pdf_pause=60)) as c:
        anmelden(c, "Mira", rolle="spieler")
        assert c.get("/api/regelwerk").json()["hintergruende"][0]["key"] == "streuner"
        r = c.post("/api/charaktere/erschaffen", json=GANGER, headers=SPIELER)
        assert r.status_code == 201, r.text
        k = r.json()
        assert k["hintergrund"] == "Ganger" and k["auf_ziel"] and k["vorzuege"][:2] == ["Treffsicher", "Zäh"]
        assert k["schwerpunkte"][0]["name"] == "Kunstschütze" and k["fertigkeiten"]["schiessen"] == 1
        assert [w["name"] for w in k["waffen"]] == ["Schwere Pistole", "Gewehr"]
        assert k["ruestung"]["name"] == "Straßenleder" and k["ruestung"]["trauma_schwelle"] == 7  # Zäh
        assert k["geld"] == 500 - 200 - 250 and 3 <= k["lp"]["max"] <= 8  # 1W6+2 (Zäh) +0 KON
        assert k["besitzer"] == c.app.state.konten.liste()[-1]["id"]
        assert k["spieler"] == "Mira" and "Mittelschicht" in k["notizen"] and k["ziele"] == "Rache an Ashcorp"
        anzahl = len(c.app.state.speicher.liste())
        # Regeln werden geprüft – und ein abgelehnter Versuch hinterlässt keinen halben Bogen
        for falsch, meldung in ((dict(GANGER, vorzuege=["zaeh"]), "genau 2 Vorzüge"),
                                (dict(GANGER, fertigkeiten={"schiessen": 2}), "höchstens Stufe 1"),
                                (dict(GANGER, fertigkeiten={f: 1 for f in ("schiessen", "kontakte", "reden", "heilen")}),
                                 "Zu viele Fertigkeiten"),
                                (dict(GANGER, grundwerte={a: 18 for a in GANGER["grundwerte"]}), "14, 12, 11"),
                                (dict(GANGER, methode="wuerfeln"), "zuerst die Attribute würfeln"),
                                (dict(GANGER, steigerungen={"ges": 2}), "0 Punkte erlaubt"),
                                (dict(GANGER, ausruestung={"einkauf": ["gewehr"]}), "zum Start gibt es 500"),
                                (dict(GANGER, ausruestung={"einkauf": [], "startteil": "splittergranate"}), "nur über Kontakt"),
                                (dict(GANGER, schwerpunkte=[]), "genau 1 Schwerpunkt"),
                                (dict(GANGER, grundwerte=[1, 2]), "Grundwerte: ungültig"),
                                (dict(GANGER, ausruestung="x"), "Ausrüstung: ungültig"),
                                (dict(GANGER, ausruestung={"einkauf": [[1]]}), "Einkaufsliste ungültig")):
            r = c.post("/api/charaktere/erschaffen", json=falsch, headers=SPIELER)
            assert r.status_code == 400 and meldung in r.json()["fehler"], (meldung, r.text)
        assert len(c.app.state.speicher.liste()) == anzahl
        # Würfe merkt sich der Server: Attribute dem Wurf entsprechend (eins auf 14), drei Hintergrund-Würfe
        gewuerfelt = c.post("/api/erschaffung/wurf", json={"art": "attribute"}, headers=SPIELER).json()["attribute"]
        assert all(3 <= w <= 18 for w in gewuerfelt.values())
        assert c.post("/api/erschaffung/wurf", json={"art": "frei"}, headers=SPIELER).status_code == 400
        for _ in range(3):
            assert c.post("/api/erschaffung/wurf", json={"art": "tabelle", "hintergrund": "ganger", "tabelle": "lernen"}, headers=SPIELER).status_code == 201
        r = c.post("/api/erschaffung/wurf", json={"art": "tabelle", "hintergrund": "ganger", "tabelle": "lernen"}, headers=SPIELER)
        assert r.status_code == 400 and "dreimal" in r.json()["fehler"]
        geschummelt = dict(GANGER, methode="wuerfeln", grundwerte={a: 17 if w == 18 else 18 for a, w in gewuerfelt.items()})
        r = c.post("/api/charaktere/erschaffen", json=geschummelt, headers=SPIELER)
        assert r.status_code == 400 and "dem Wurf entsprechen" in r.json()["fehler"]
        # Gegenstand aus dem Regelwerk kaufen (50 $ übrig)
        assert c.post(f"/api/charaktere/{k['id']}/gegenstand", json={"key": "messer", "kaufen": True}, headers=SPIELER).status_code == 204
        neu = c.app.state.speicher.holen(k["id"])
        assert neu["geld"] == 30 and neu["waffen"][-1]["name"] == "Messer"
        r = c.post(f"/api/charaktere/{k['id']}/gegenstand", json={"key": "medkit", "kaufen": True}, headers=SPIELER)
        assert r.status_code == 400 and "Zu wenig Geld" in r.json()["fehler"]
        assert c.post(f"/api/charaktere/{k['id']}/gegenstand", json={"key": "medkit"}).status_code == 204  # geschenkt
        assert c.app.state.speicher.holen(k["id"])["verstaut"][-1]["name"] == "Medkit"
        # Zäh bleibt bei neuer Rüstung erhalten
        assert c.post(f"/api/charaktere/{k['id']}/gegenstand", json={"key": "panzerkleidung"}).status_code == 204
        r = c.app.state.speicher.holen(k["id"])["ruestung"]
        assert r["name"] == "Panzerkleidung" and r["trauma_schwelle"] == regelwerk.ruestung_wert(regelwerk.NACH_KEY["panzerkleidung"])["trauma_schwelle"] + 1
        # volle Liste: Fehler statt Geld weg und Gegenstand verschluckt
        c.app.state.speicher.aendern(k["id"], "verstaut", [{"name": f"Kram {i}", "last": 0} for i in range(30)])
        r = c.post(f"/api/charaktere/{k['id']}/gegenstand", json={"key": "medkit", "kaufen": True}, headers=SPIELER)
        assert r.status_code == 400 and "keinen Platz" in r.json()["fehler"]
        assert c.app.state.speicher.holen(k["id"])["geld"] == 30
        assert c.get("/api/regelwerk.pdf").status_code == 404
        # Cyberware im Spiel: nur einmal (außer Gliedmaßen/Prothesen), Wirkung stapelt sich nicht
        assert c.post(f"/api/charaktere/{k['id']}/gegenstand", json={"key": "muskel_1"}).status_code == 204
        r = c.post(f"/api/charaktere/{k['id']}/gegenstand", json={"key": "muskel_1"})
        assert r.status_code == 400 and "nur einmal" in r.json()["fehler"]
        assert c.app.state.speicher.holen(k["id"])["attribute"]["str"] == 14
        for _ in range(2):
            assert c.post(f"/api/charaktere/{k['id']}/gegenstand", json={"key": "cyberglied"}).status_code == 204
        # eine doppelte Zeile im Bogen (von Hand) blockiert keine anderen Käufe
        cw = c.app.state.speicher.holen(k["id"])["cyberware"]
        c.app.state.speicher.aendern_mehrere(k["id"], {"cyberware": cw + [cw[0]]})
        assert c.post(f"/api/charaktere/{k['id']}/gegenstand", json={"key": "headcomm"}).status_code == 204


def test_erstellung_wuerfeln_aussenseiter():
    from dicetogether import erschaffung, stufe
    stand = {"attribute": {"str": 5, "ges": 9, "kon": 9, "int": 9, "wei": 9, "cha": 9}, "hintergrund": "techniker",
             "tabelle": ["stat1", "reparieren", "kontakte"]}
    daten = dict(GANGER, hintergrund="techniker", hintergrund_art="wuerfeln", methode="wuerfeln",
                 grundwerte=dict(stand["attribute"]), steigerungen={"int": 1},
                 fertigkeiten={"reparieren": 1, "kontakte": 0, "bemerken": 0},
                 vorzuege=["zaeh", "glueckspilz", "fokussiert"],
                 schwerpunkte=[{"key": "wachsam"}, {"key": "wachsam"}], ausruestung={"paket": "revolverheld"})
    c = erschaffung.bauen(daten, stand)  # Außenseiter (−1) → drei Vorzüge
    assert c["aussenseiter"] and c["attribute"]["int"] == 10 and c["vorzuege"][1] == "Glückspilz"
    assert c["ruestung"]["name"] == "Panzerkleidung" and c["waffen"][0]["name"] == "Schwere Pistole"
    with pytest.raises(Exception, match="1 Punkte erlaubt"):
        erschaffung.bauen(dict(daten, steigerungen={"int": 2}), stand)
    # Regelwerk: Wunderkind nicht mit der Außenseiter-Regel
    with pytest.raises(Exception, match="Außenseiter"):
        erschaffung.bauen(dict(daten, vorzuege=["zaeh", "wunderkind", "fokussiert"], wunderkind="int"), stand)
    # … und Attribute nie mit Fertigkeitspunkten steigern
    with pytest.raises(Exception, match="Außenseiter"):
        stufe.punkte_ausgeben({**c, "fertigkeitspunkte": 5}, "attribut", "str")
    assert stufe.punkte_ausgeben({**c, "fertigkeitspunkte": 5}, "fertigkeit", "bemerken")[0]["fertigkeiten"]["bemerken"] == 1
    ohne = erschaffung.bauen(dict(daten, vorzuege=["zaeh", "glueckspilz", "meisterhaft"], schwerpunkte=[{"key": "wachsam"}],
                                  ausruestung={"einkauf": []}), stand)
    assert ohne["ruestung"]["name"] == "" and ohne["ruestung"]["trauma_schwelle"] == 7  # Zäh auch ohne Rüstung


def test_erstellung_wunderkind_ohne_aussenseiter():
    from dicetogether import erschaffung, stufe
    stand = {"attribute": {"str": 10, "ges": 9, "kon": 9, "int": 9, "wei": 9, "cha": 9}, "hintergrund": "techniker",
             "tabelle": ["stat1", "reparieren", "kontakte"]}
    daten = dict(GANGER, hintergrund="techniker", hintergrund_art="wuerfeln", methode="wuerfeln",
                 grundwerte=dict(stand["attribute"]), steigerungen={"int": 1},
                 fertigkeiten={"reparieren": 1, "kontakte": 0, "bemerken": 0},
                 vorzuege=["wunderkind", "fokussiert"], wunderkind="int",
                 schwerpunkte=[{"key": "wachsam"}, {"key": "wachsam"}], ausruestung={"einkauf": []})
    c = erschaffung.bauen(daten, stand)  # Summe 0 → zwei Vorzüge, Wunderkind erlaubt
    assert not c["aussenseiter"] and c["attribute"]["int"] == 18 and c["vorzuege"][0] == "Wunderkind"
    with pytest.raises(Exception, match="Konstitution"):
        erschaffung.bauen(dict(daten, wunderkind="kon"), stand)
    assert stufe.punkte_ausgeben({**c, "fertigkeitspunkte": 5}, "attribut", "str")[0]["attribute"]["str"] == 11


def test_cyberware_katalog():
    assert len(rw.CYBERWARE) >= 75 and all(x["tarnung"] in rw.TARNUNG for x in rw.CYBERWARE)
    assert all(set(p["inhalt"]) <= set(rw.CYBER_NACH_KEY) for p in rw.CYBER_PAKETE)
    assert rw.CYBER_NACH_KEY["dermal_1"]["preis"] == 40_000 and rw.CYBER_NACH_KEY["reflexe_1"]["belastung"] == 2
    assert "Gunlink 25.000 $ SB 1" in rw.preisliste()
    assert rw.katalog_json()["cyberware"][0]["key"] == "aesthetik"


def test_cyber_einbauen_wirkt_auf_bogen():
    from dicetogether import inventar
    from dicetogether.speicher import neuer_charakter
    c = neuer_charakter("Kira")
    c.update(attribute={**c["attribute"], "str": 15}, vorzuege=["Zäh", "", ""])
    c["ruestung"] = inventar.ruestung_fuer(c)
    felder = inventar.cyber_einbauen(c, rw.CYBER_NACH_KEY["muskel_1"])
    assert felder["attribute"]["str"] == 17  # schon ≥ 14 → +2
    assert felder["cyberware"][0]["name"] == "Muskelfasern I" and felder["cyberware"][0]["kosten"] == 50_000
    c.update(felder)
    felder = inventar.cyber_einbauen(c, rw.CYBER_NACH_KEY["dermal_1"])
    assert felder["ruestung"]["rk_fern"] == 16 and felder["ruestung"]["trauma_schwelle"] == 8  # 6 + Zäh + Dermal
    c.update(felder)
    # Rüstung wechseln: Dermalpanzer und Trauma-Bonus bleiben, die bessere RK zählt
    felder, _ = inventar.anwenden(c, {"befehl": "nehmen", "figur": "Kira", "name": "Straßenleder", "ort": "verstaut"})
    assert felder["ruestung"]["rk_fern"] == 16 and felder["ruestung"]["rk_nah"] == 16 and felder["ruestung"]["trauma_schwelle"] == 8
    felder, _ = inventar.anwenden(c, {"befehl": "nehmen", "figur": "Kira", "name": "Plattenmantel", "ort": "verstaut"})
    assert felder["ruestung"]["rk_fern"] == 17 and felder["ruestung"]["trauma_schwelle"] == 9  # 6+1 Mantel +Zäh +Dermal
    felder = inventar.cyber_einbauen(c, rw.CYBER_NACH_KEY["klingen_2"])
    assert felder["waffen"][-1]["name"] == "Körperklingen II" and felder["waffen"][-1]["schaden"] == "2W6"
    assert felder["waffen"][-1]["attribut"] == "str"  # besseres Attribut der Figur


def test_erstellung_mit_cyberware():
    from dicetogether import erschaffung
    stand = erschaffung.neuer_stand()
    verdrahtet = dict(GANGER, vorzuege=["verdrahtet", "zaeh"], cyberware=["klingen_2", "reflexe_1", "dermal_1"])
    c = erschaffung.bauen(verdrahtet, stand)
    assert [z["name"] for z in c["cyberware"]] == ["Körperklingen II", "Reflexbooster I", "Dermalpanzer I"]
    assert c["ruestung"]["rk_fern"] == 16 and c["ruestung"]["trauma_schwelle"] == 8  # Dermal + Zäh (Straßenleder 13)
    assert "165.000 $ eingebaut" in c["notizen"]
    for falsch, meldung in ((dict(verdrahtet, vorzuege=["treffsicher", "zaeh"]), "nur mit dem Vorzug"),
                            (dict(verdrahtet, cyberware=["dermal_3", "headcomm"]), "kostet 201.000"),
                            (dict(verdrahtet, cyberware=["prothese_1"] * 13), "Grundgerüst"),
                            (dict(verdrahtet, cyberware=["gunlink", "gunlink"]), "nur einmal"),
                            (dict(verdrahtet, cyberware=["gibtsnicht"]), "Unbekannte Cyberware"),
                            (dict(verdrahtet, schwerpunkte=[{"key": "naturbelassen"}]), "Naturbelassen")):
        with pytest.raises(Exception, match=meldung):
            erschaffung.bauen(falsch, stand)
    # bei schwacher KON hebt das Cyber-Grundgerüst die Grenze auf 12
    teile = ["fernsteuerung", "koordination_1"] + ["prothese_1"] * 4  # Systembelastung 8
    schwach = dict(verdrahtet, grundwerte={"str": 10, "ges": 14, "kon": 7, "int": 11, "wei": 12, "cha": 9}, cyberware=teile)
    with pytest.raises(Exception, match="mehr als 7"):
        erschaffung.bauen(schwach, stand)
    c = erschaffung.bauen(dict(schwach, cyberware=teile + ["infrastruktur"]), stand)
    assert len(c["cyberware"]) == 7 and c["attribute"]["ges"] == 16
    # Hacker bringt die Schädelbuchse mit – kein zweites Mal
    with pytest.raises(Exception, match="nur einmal"):
        erschaffung.bauen(dict(verdrahtet, vorzuege=["verdrahtet", "hacker"], cyberware=["schaedelbuchse"]), stand)
