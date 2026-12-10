"""Sitzungen (Ende mit EP-Vorschlag, Neubeginn mit Rückblick), laufende Wirkungen und Verbrauchsgüter."""
from starlette.testclient import TestClient

from dicetogether import inventar, sitzung
from dicetogether.speicher import neuer_charakter

from conftest import SPIELER, anmelden
from test_spielleiter import ScheinModell, bis_bereit


def figur(name, **mehr):
    c = neuer_charakter(name)
    c["id"] = name.lower()
    c.update(mehr)
    return c


def test_sitzung_auswerten():
    figuren = [figur("Kira"), figur("Rex Vargas"), figur("Mo")]
    roh = ("**RÜCKBLICK:**\nKira und Rex stahlen den Chip aus dem Lagerhaus.\nDoch wer hat sie verraten?\n\n"
           "**EP:**\n- Kira | 3 | hat ihr Ziel vorangebracht\n- Rex | 12 | Heldentat\nUnbekannt | 4 | x\n")
    erg = sitzung.auswerten(roh, figuren)
    assert erg["rueckblick"] == "Kira und Rex stahlen den Chip aus dem Lagerhaus.\nDoch wer hat sie verraten?"
    assert [(x["name"], x["ep"], x["grund"]) for x in erg["ep"]] == [
        ("Kira", 3, "hat ihr Ziel vorangebracht"), ("Rex Vargas", sitzung.MAX_EP, "Heldentat"),
        ("Mo", sitzung.STANDARD_EP, "dabei gewesen")]  # vergessen → Standard
    assert sitzung.ep_text({"name": "Kira", "ep": 1, "stufe": 1}, 2) == "Kira +2 EP (jetzt 3) – ⬆ Stufe 2 möglich!"


def test_sitzung_beenden_und_mit_rueckblick_weiter(app_bauen):
    modell = ScheinModell("Die Nacht beginnt.",
                          "RÜCKBLICK:\nKira floh über die Dächer.\nEP:\nKira | 3 | mutig",
                          "[NSC Mama Vargas | Fixerin im Hafen]\n[NSC Kira | Spielerfigur]",  # Gedächtnis-Vorschlag
                          "Es geht weiter.")
    with TestClient(app_bauen(pdf_pause=60, llm=modell)) as c:
        anmelden(c, "Mira", "spieler", "spielen123")
        kira = c.post("/api/charaktere", json={"name": "Kira"}, headers=SPIELER).json()
        assert c.post("/api/sitzung/vorschlag").status_code == 403  # nur die Spielleitung
        anmelden(c)
        c.put("/api/einstellungen", json={"runde": False})
        with c.websocket_connect("/live") as ws:
            assert ws.receive_json()["sitzung"] == {"offen": True, "nr": 1, "letzte": None}
            c.post("/api/spielleitung")
            bis_bereit(ws)
            v = c.post("/api/sitzung/vorschlag").json()
            assert v == {"rueckblick": "Kira floh über die Dächer.",
                         "ep": [{"charakter_id": kira["id"], "name": "Kira", "ep": 3, "grund": "mutig"}],
                         "gedaechtnis": [{"art": "eintrag", "typ": "nsc", "name": "Mama Vargas", "text": "Fixerin im Hafen",
                                          "bekannt": False, "an": True}]}  # Kira ist Spielerfigur: nicht notieren
            assert modell.formate[1:3] == [None, sitzung.GEDAECHTNIS_SCHEMA]  # nur der Gedächtnis-Vorschlag als JSON
            assert "Kira" in modell.anfragen[1][1]["content"] and "Die Nacht beginnt." in modell.anfragen[1][1]["content"]
            assert "Spielerfiguren (nicht notieren): Kira" in modell.anfragen[2][1]["content"]
            # die Spielleitung ändert die Zahl, den Text und bucht
            r = c.post("/api/sitzung/ende", json={"rueckblick": v["rueckblick"],
                                                  "ep": [{"charakter_id": kira["id"], "ep": 4, "grund": "sehr mutig"}],
                                                  "gedaechtnis": [v["gedaechtnis"][0] | {"text": "Fixerin, schuldet Kira"}]})
            assert r.status_code == 200 and r.json()["nr"] == 1
            assert [(e["name"], e["beschreibung"], e["zuerst"]) for e in c.app.state.spielleiter.kampagne.gedaechtnis_liste()] == [
                ("Mama Vargas", "Fixerin, schuldet Kira", 1)]
            assert c.app.state.speicher.holen(kira["id"])["ep"] == kira["ep"] + 4
            letzte = c.get("/api/kampagne").json()["verlauf"][-1]
            assert letzte["text"].startswith("🏁 Sitzung 1 beendet.\n⭐ Kira +4 EP") and "sehr mutig" in letzte["text"]
            # weiter nach der Pause: erst der Rückblick, dann die KI
            c.post("/api/spielleitung")
            bis_bereit(ws)
            verlauf = c.get("/api/kampagne").json()["verlauf"]
            assert verlauf[-2]["name"] == "Rückblick" and "Kira floh über die Dächer." in verlauf[-2]["text"]
            assert "Kira floh über die Dächer." in modell.anfragen[3][-1]["content"]
            assert c.post("/api/sitzung/beginnen").status_code == 400  # läuft schon
            # nächste Sitzung liest nur das Neue
            c.post("/api/sitzung/vorschlag")
            neu = modell.anfragen[4][1]["content"].split("Diese Sitzung:")[1]
            assert "Die Nacht beginnt." not in neu and "Es geht weiter." in neu


def test_wirkungen_laufen_mit_szene_und_runde_ab(app_bauen):
    with TestClient(app_bauen(pdf_pause=60, llm=ScheinModell())) as c:
        anmelden(c)
        kira = c.post("/api/charaktere", json={"name": "Kira"}, headers=SPIELER).json()
        c.app.state.speicher.aendern_mehrere(kira["id"], {"fertigkeiten": {**kira["fertigkeiten"], "heilen": 0}})  # gesperrt per PATCH
        c.patch(f"/api/charaktere/{kira['id']}", json={"pfad": "griffbereit", "wert": [
            {"name": "Avalanche", "last": 1}, {"name": "Hellbender", "last": 1}, {"name": "Splittergranate", "last": 1}]})
        c.patch(f"/api/charaktere/{kira['id']}", json={"pfad": "lp", "wert": {"aktuell": 4, "max": 8}})
        assert c.post(f"/api/charaktere/{kira['id']}/benutzen", json={"name": "Avalanche"}, headers=SPIELER).status_code == 200
        k = c.app.state.speicher.holen(kira["id"])
        assert k["lp"]["aktuell"] == 14 and [x["name"] for x in k["wirkungen"]] == ["Avalanche"]
        assert k["wirkungen"][0]["ende_lp"] == -10 and k["wirkungen"][0]["dauer"] == "szene"
        # Granate: Verbrauchsgut – weg aus dem Inventar
        r = c.post(f"/api/charaktere/{kira['id']}/benutzen", json={"name": "Splittergranate"}, headers=SPIELER)
        assert r.json()["text"] == "🎒 Kira verbraucht Splittergranate"
        # Szenenwechsel: Avalanche klingt ab
        c.put("/api/szene", json={"titel": "Dach", "untertitel": "Mitternacht"})
        k = c.app.state.speicher.holen(kira["id"])
        assert k["lp"]["aktuell"] == 4 and k["wirkungen"] == []
        assert [x["name"] for x in k["griffbereit"]] == ["Hellbender"]
        assert c.get("/api/kampagne").json()["verlauf"][-1]["text"].startswith("⏳ Avalanche bei Kira lässt nach: -10 LP")
        # Gift: Schaden zu Beginn jeder Kampfrunde
        c.post(f"/api/charaktere/{kira['id']}/benutzen", json={"name": "Hellbender"}, headers=SPIELER)
        k = c.app.state.speicher.holen(kira["id"])
        rid = k["wirkungen"][0]["rid"]
        c.post("/api/kampf/gegner", json={"name": "Ganger", "lp": 4, "rk": 10, "angriff": 1, "schaden": "1W6"})
        c.post("/api/kampf", json={"aktion": "beginnen"})
        vorher = c.app.state.speicher.holen(kira["id"])["lp"]["aktuell"]
        c.post("/api/kampf", json={"aktion": "weiter"})
        c.post("/api/kampf", json={"aktion": "weiter"})  # zweimal: einmal kommt die neue Runde
        assert c.app.state.speicher.holen(kira["id"])["lp"]["aktuell"] < vorher
        # von Hand beenden
        r = c.post(f"/api/charaktere/{kira['id']}/wirkung_ende", json={"rid": rid})
        assert r.status_code == 200 and c.app.state.speicher.holen(kira["id"])["wirkungen"] == []


def test_verbrauchsgueter_und_schreibweisen():
    c = figur("Kira", griffbereit=[{"name": "Traumapflaster (2 Stück)", "last": 1}, {"name": "Fernglas", "last": 1}],
              verstaut=[{"name": "Militärration (1 Tag)", "last": 1}, {"name": "Medkit (2 Ladungen)", "last": 1}])
    assert inventar.gegenstand_finden(c, "Trauma-Pflaster") == ("griffbereit", 0)
    assert inventar.verbrauchbar("Splittergranate") and inventar.verbrauchbar("Medkit (2 Ladungen)")
    assert not inventar.verbrauchbar("Fernglas") and not inventar.verbrauchbar("Schwere Pistole")
    aend, _ = inventar.benutzen(c, c, "Militärration")
    assert aend["kira"]["verstaut"][0]["name"] == "Medkit (2 Ladungen)"  # Ration (1 Tag) aufgegessen
    aend, text = inventar.benutzen(c, c, "Medkit")
    assert aend["kira"]["verstaut"][1]["name"] == "Medkit (1 Ladungen)" and "→ Medkit (1 Ladungen)" in text
    assert inventar.benutzbar(c) == {"griffbereit": ["med", ""], "verstaut": ["verbrauch", "verbrauch"]}


def test_mengen_mit_klammern_im_katalognamen():
    c = figur("Kira", verstaut=[{"name": "Militärration (1 Tag)", "last": 1}])
    felder, _ = inventar.nehmen(c, {"befehl": "nehmen", "figur": "Kira", "name": "2 Rationen", "ort": "verstaut"})
    assert felder["verstaut"][0]["name"] == "Militärration (1 Tag) (3 Stück)"
    assert inventar.weniger("Militärration (1 Tag) (3 Stück)") == "Militärration (1 Tag) (2 Stück)"
    assert inventar.weniger("Militärration (1 Tag)") is None
    assert inventar.menge("9mm Pistole")[0] == 1
    from dicetogether import regelwerk
    k = regelwerk.finden("20 Patronen")
    assert k["key"] == "patrone" and inventar.katalog_name(k, "20 Patronen") == "Patrone (20 Stück)"


def test_ki_benutzen_abgelehnt_oder_fremdes_ziel(app_bauen):
    modell = ScheinModell("Kira klebt Rex ein Pflaster auf.\n[BENUTZEN Kira | Traumapflaster | Rex]\n"
                          "[BENUTZEN Kira | Lurch | Mama Vargas]",
                          "Noch einmal.\n[BENUTZEN Kira | Traumapflaster | Rex]")
    with TestClient(app_bauen(pdf_pause=60, llm=modell)) as c:
        anmelden(c)
        c.put("/api/einstellungen", json={"runde": False})
        kira = c.post("/api/charaktere", json={"name": "Kira"}, headers=SPIELER).json()
        rex = c.post("/api/charaktere", json={"name": "Rex"}, headers=SPIELER).json()
        c.patch(f"/api/charaktere/{kira['id']}", json={"pfad": "griffbereit", "wert": [
            {"name": "Traumapflaster (2 Stück)", "last": 1}, {"name": "Lurch", "last": 1}]})
        with c.websocket_connect("/live") as ws:
            ws.receive_json()
            c.post("/api/spielleitung")
            bis_bereit(ws)
            letzte = c.get("/api/kampagne").json()["verlauf"][-1]
            assert "nur Sterbenden" in letzte["text"] and "Mama Vargas" in letzte["text"] and not letzte.get("eingetragen")
            assert [x["name"] for x in c.app.state.speicher.holen(kira["id"])["griffbereit"]] == [
                "Traumapflaster (2 Stück)", "Lurch"]  # nichts verbraucht, Lurch nicht bei Kira selbst gelandet
            # Rex liegt jetzt am Boden – derselbe Befehl gilt nicht als „schon gebucht“
            c.patch(f"/api/charaktere/{rex['id']}", json={"pfad": "lp.aktuell", "wert": 0})
            c.post("/api/spielleitung")
            bis_bereit(ws)
        assert c.app.state.speicher.holen(rex["id"])["lp"]["aktuell"] == 1


def test_untertitel_korrigieren_ist_kein_szenenwechsel_und_ep_nur_einmal(app_bauen):
    with TestClient(app_bauen(pdf_pause=60, llm=ScheinModell("RÜCKBLICK:\nx\nEP:\nKira | 2 | da"))) as c:
        anmelden(c)
        kira = c.post("/api/charaktere", json={"name": "Kira"}, headers=SPIELER).json()
        c.put("/api/szene", json={"titel": "Dach", "untertitel": "Mitternach"})
        c.app.state.speicher.aendern_mehrere(kira["id"], {"fertigkeiten": {**kira["fertigkeiten"], "heilen": 0}})  # gesperrt per PATCH
        c.patch(f"/api/charaktere/{kira['id']}", json={"pfad": "griffbereit", "wert": [{"name": "Avalanche", "last": 1}]})
        c.post(f"/api/charaktere/{kira['id']}/benutzen", json={"name": "Avalanche"}, headers=SPIELER)
        c.put("/api/szene", json={"titel": "Dach", "untertitel": "Mitternacht"})  # nur Tippfehler korrigiert
        assert [x["name"] for x in c.app.state.speicher.holen(kira["id"])["wirkungen"]] == ["Avalanche"]
        # ungültige EP: nichts gebucht, Sitzung bleibt offen
        r = c.post("/api/sitzung/ende", json={"ep": [{"charakter_id": kira["id"], "ep": 3}, {"charakter_id": kira["id"], "ep": "x"}]})
        assert r.status_code == 400 and c.app.state.speicher.holen(kira["id"])["ep"] == 0
        body = {"rueckblick": "x", "ep": [{"charakter_id": kira["id"], "ep": 3}, {"charakter_id": kira["id"], "ep": 3}]}
        assert c.post("/api/sitzung/ende", json=body).status_code == 200
        assert c.post("/api/sitzung/ende", json=body).status_code == 400  # Doppelklick
        assert c.app.state.speicher.holen(kira["id"])["ep"] == 3  # doppelte Zeile zählt einmal


def test_gedaechtnis_vorschlaege_am_sitzungsende():
    eintraege = [
        {"id": 1, "typ": "nsc", "name": "Mama Vargas", "schluessel": "mama vargas", "aliase": ["Die Alte"],
         "beschreibung": "Fixerin im Hafen", "status": "aktiv", "zuerst": 1, "zuletzt": 1},
        {"id": 2, "typ": "nsc", "name": "Vargas", "schluessel": "vargas", "aliase": [], "beschreibung": "", "status": "aktiv",
         "zuerst": 1, "zuletzt": 1},
        {"id": 3, "typ": "faden", "name": "Chip liefern", "schluessel": "chip liefern", "aliase": [], "beschreibung": "",
         "status": "aktiv", "zuerst": 1, "zuletzt": 1}]
    roh = ("[NSC Die Alte | Fixerin im Hafen]\n[NSC Mama Vargas | hat Kira verraten]\n[NSC Kira | Runnerin]\n"
           "[NSC Nova | Netrunnerin]\n[NSC Kira Tanaka | Runnerin]\n[NSC Mama Kira | Kiras Mutter]\n[FADEN Kiras Schulden | 500 Eddies]\n"
           "[ORT Lagerhaus 7 | am Hafen]\n[ORT lagerhaus 7 | doppelt]\n[ERLEDIGT Chip]\n[ERLEDIGT Gibt es nicht]\nKEINE")
    v = sitzung.gedaechtnis_vorschlaege(roh, eintraege, [figur("Kira"), figur("Nova Reyes")])
    assert v == [
        {"art": "eintrag", "typ": "nsc", "name": "Mama Vargas", "text": "hat Kira verraten", "bekannt": True, "an": True},
        {"art": "eintrag", "typ": "nsc", "name": "Mama Kira", "text": "Kiras Mutter", "bekannt": False, "an": True},
        {"art": "eintrag", "typ": "faden", "name": "Kiras Schulden", "text": "500 Eddies", "bekannt": False, "an": True},
        {"art": "eintrag", "typ": "ort", "name": "Lagerhaus 7", "text": "am Hafen", "bekannt": False, "an": True},
        {"art": "erledigt", "id": 3, "typ": "faden", "name": "Chip liefern", "an": True}]
    assert sitzung.doppelte_vorschlaege(eintraege) == [
        {"art": "gleich", "behalten": 1, "weg": 2, "name": "Mama Vargas", "weg_name": "Vargas", "an": True}]
    assert sitzung.gedaechtnis_vorschlaege("", [], []) == []


def test_gedaechtnis_vorschlaege_als_json():
    """Strukturierte Ausgabe: die Art kommt aus einer festen Liste (als Steuerzeilen fehlte gemma4 oft das Kennwort)."""
    import json
    roh = json.dumps({"eintraege": [
        {"art": "nsc", "name": "Mama Rosa", "text": "Fixerin"},
        {"art": "entscheidung", "name": "Raven", "text": "verrät die Gruppe"},
        {"art": "erledigt", "name": "Drohnen gehackt", "text": ""},
        {"art": "gott", "name": "Zeus", "text": "gibt es nicht"}, {"art": "ort", "name": " ", "text": "leer"},
        {"art": "ort", "name": 7}, "kaputt", {"art": "ORT", "name": "Tunnel 4", "text": None}]})
    assert sitzung.gedaechtnis_befehle(roh) == [
        {"typ": "nsc", "name": "Mama Rosa", "text": "Fixerin"},
        {"typ": "entscheidung", "name": "Raven", "text": "verrät die Gruppe"},
        {"typ": "erledigt", "name": "Drohnen gehackt"}, {"typ": "ort", "name": "Tunnel 4", "text": ""}]
    assert sitzung.gedaechtnis_befehle(f"```json\n{roh}\n```") == sitzung.gedaechtnis_befehle(roh)
    for leer in ('{"eintraege": []}', '{"eintraege": "x"}', "[1, 2]", "7", "KEINE", ""):
        assert sitzung.gedaechtnis_befehle(leer) == [], leer
    # Modell ohne strukturierte Ausgabe: Steuerzeilen wie bisher
    assert sitzung.gedaechtnis_befehle("[NSC Mama Vargas | Fixerin]") == [{"typ": "nsc", "name": "Mama Vargas", "text": "Fixerin"}]
    viele = json.dumps({"eintraege": [{"art": "ort", "name": f"Ort {i}", "text": ""} for i in range(30)]})
    assert len(sitzung.gedaechtnis_befehle(viele)) == sitzung.MAX_GEDAECHTNIS
    eintraege = [{"id": 5, "typ": "entscheidung", "name": "Drohnen gehackt", "schluessel": "drohnen gehackt", "aliase": [],
                  "beschreibung": "", "status": "aktiv", "zuerst": 1, "zuletzt": 1}]
    v = sitzung.gedaechtnis_vorschlaege(roh, eintraege, [figur("Raven")])
    assert [(x["art"], x.get("typ"), x["name"]) for x in v] == [
        ("eintrag", "nsc", "Mama Rosa"),
        ("eintrag", "entscheidung", "Raven"),  # der Figurenfilter gilt nur für Personen
        ("erledigt", "entscheidung", "Drohnen gehackt"), ("eintrag", "ort", "Tunnel 4")]


def test_sitzungsende_prueft_gedaechtnis_vorschlaege(app_bauen):
    with TestClient(app_bauen(pdf_pause=60, llm=ScheinModell())) as c:
        anmelden(c)
        for falsch in ("x", [{"art": "gleich", "behalten": 1, "weg": 1}], [{"art": "eintrag", "typ": "gott"}],
                       [{"art": "eintrag", "typ": ["nsc"]}], [{"art": "erledigt", "id": None, "name": "  "}],
                       [{"art": "erledigt", "id": True}], [{"art": "loeschen", "id": 1}]):
            assert c.post("/api/sitzung/ende", json={"gedaechtnis": falsch}).status_code == 400, falsch
        assert c.app.state.spielleiter.kampagne.sitzung_stand()["offen"]  # nichts gebucht


def test_zuletzt_gebucht_umfasst_alle_tischzeilen_seit_der_antwort():
    from dicetogether import spielleiter as sl
    geld = {"befehl": "geld", "figur": "Kira", "betrag": 500}
    nehmen = {"befehl": "nehmen", "figur": "Rex", "name": "Lurch", "ort": "griffbereit"}
    offene = [{"rolle": "spielleitung", "text": "…"}, {"rolle": "spieler", "name": "Tisch", "eingetragen": True, "befehle": [geld]},
              {"rolle": "spieler", "name": "Tisch", "eingetragen": True, "befehle": [nehmen]}]
    assert sl.zuletzt_gebucht(offene) == [geld, nehmen]
