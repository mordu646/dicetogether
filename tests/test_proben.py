"""Proben nach Regelwerk: Die KI prüft alle Aktionen zusammen, gewürfelt wird nur das Verlangte, dann erst erzählt."""
import pytest

from dicetogether import regeln, spielleiter as sl

from conftest import SPIELER
from test_runde_regie import Tisch, bis, runde_tisch, verlauf_rollen  # noqa: F401 – runde_tisch ist ein Fixture
from test_spielleiter import bis_bereit, figur


def aktion(wer, wurf="probe", **mehr):
    return {"figur": wer, "aktion": "tut etwas", "wurf": wurf, "fertigkeit": "", "attribut": "", "rettung": "",
            "schwierigkeit": 8, "umstaende": 0, "zielschuss": False, "grund": "", **mehr}


@pytest.fixture
def am_tisch(runde_tisch):  # noqa: F811
    """Mira spielt Kira, Tom spielt Rex, Alex leitet; alle verbunden. yield (tisch, modell, kira, rex, ws der Leitung)"""
    t, modell = runde_tisch()
    with t.c:
        kira = t.als("Mira").post("/api/charaktere", json={"name": "Kira"}, headers=SPIELER).json()
        rex = t.als("Tom").post("/api/charaktere", json={"name": "Rex"}, headers=SPIELER).json()
        with t.als("Mira").websocket_connect("/live"), t.als("Tom").websocket_connect("/live"), \
                t.als("Alex").websocket_connect("/live") as ws:
            assert ws.receive_json()["proben"] == []
            yield t, modell, kira, rex, ws


def schreiben(t, wer, c, text):
    assert t.als(wer).post("/api/erzaehlung", json={"charakter_id": c["id"], "text": text}, headers=SPIELER).status_code == 201


def fertig(t, *wer):
    for name in wer:
        assert t.als(name).post("/api/runde", json={"fertig": True}).status_code == 204


def wuerfeln(t, wer, pid, **body):
    return t.als(wer).post(f"/api/proben/{pid}", json=body, headers=SPIELER)


def proben(t):
    return t.als("Alex").get("/api/zustand").json()["proben"]


# ---------------------------------------------------------------- Steuerzeilen

def test_steuerzeile_mit_angehaengter_erklaerung():
    """So schrieb das Modell am Spielabend jede Probe – damals blieb sie als Text stehen und es gab keinen Knopf."""
    kira = figur("Kira")
    e = sl.auswerten("Der Posten dreht sich um.\n[PROBE Kira | Schleichen | 10] (Um unbemerkt vorbeizukommen)\n"
                     "[STATUS Kira | Getarnt | hinter den Kisten]\n[STATUS Jonas | bewusstlos] (Schlag auf den Kopf)", [kira])
    assert e["text"] == "Der Posten dreht sich um."
    p, = e["proben"]
    assert (p["fertigkeit"], p["ziel"], p["grund"]) == ("schleichen", 10, "Um unbemerkt vorbeizukommen")
    assert e["status"] == [{"name": "Kira", "zustand": "Getarnt", "text": "hinter den Kisten"},
                           {"name": "Jonas", "zustand": "bewusstlos", "text": "Schlag auf den Kopf"}]


def test_ausweichen_als_probe_wird_rettungswurf():
    kira = figur("Kira")
    p, = sl.auswerten("[PROBE Kira | Ausweichen | 8 | -1 | Splitter]", [kira])["proben"]
    assert (p["art"], p["rettung"], p["umstaende"], p["grund"]) == ("rettung", "ausweichen", -1, "Splitter")
    assert p["ziel"] == regeln.abgeleitet(kira)["rettung"]["ausweichen"]


def test_probe_zeigt_plus_und_minus_aus_dem_bogen():
    kira = figur("Kira")
    kira["attribute"]["ges"], kira["fertigkeiten"]["schleichen"] = 14, 2
    p = sl.probe_bauen("probe", kira, "Schleichen", 10, umstaende=9)
    assert p["zuschlaege"] == [{"name": "Geschick", "wert": 1}, {"name": "Schleichen", "wert": 2}, {"name": "Umstände", "wert": 2}]
    assert p["attribut"] == "ges" and sl.probe_bauen("probe", kira, "Schleichen (INT)", 10)["attribut"] == "int"
    assert sl.probe_bauen("probe", kira, "Schleichen", 99)["ziel"] == 16 and sl.probe_bauen("probe", kira, "Tanzen") is None
    assert sl.probe_bauen("frei", kira, formel="viel") is None


def test_probe_als_zeile_kommt_unveraendert_zurueck():
    kira = figur("Kira")
    for p in (sl.probe_bauen("probe", kira, "Schießen", 10, 1, "Scheibe treffen", "ges", True),
              sl.probe_bauen("rettung", kira, "Geist", umstaende=-2, grund="Panik"), sl.probe_bauen("frei", kira, formel="1W6", grund="Patronen")):
        q, = sl.auswerten(sl.probe_als_zeile(p), [kira])["proben"]
        assert {**p, "id": ""} == {**q, "id": ""}


def test_pruefung_auswerten():
    kira, rex = figur("Kira"), figur("Rex")
    roh = sl.json.dumps({"aktionen": [
        aktion("Kira", fertigkeit="schleichen", schwierigkeit=0), aktion("Kira", fertigkeit="reden"),  # nur eine je Figur
        aktion("Rex", "keiner", fertigkeit="reden"), aktion("Jonas", fertigkeit="fuehren", schwierigkeit=10)]})
    p = sl.pruefung_auswerten(roh, [kira, rex])
    assert [(x["charakter_name"], x["fertigkeit"], x["ziel"]) for x in p] == [("Kira", "schleichen", 8), ("Jonas", "fuehren", 10)]
    assert [x["charakter_name"] for x in sl.pruefung_auswerten(roh, [kira, rex], nur={rex["id"]})] == ["Jonas"]
    for unsinn in ("", "Klar!", "[]", '{"aktionen": 3}'):
        with pytest.raises(ValueError):
            sl.pruefung_auswerten(unsinn, [kira])


# ---------------------------------------------------------------- Ablauf

def test_erst_pruefen_dann_wuerfeln_dann_erzaehlen(am_tisch):
    t, modell, kira, rex, ws = am_tisch
    modell.antworten = ["Beide schaffen es."]
    modell.pruefungen = [[aktion("Kira", fertigkeit="schleichen", schwierigkeit=10, umstaende=1, grund="am Posten vorbei"),
                          aktion("Rex", fertigkeit="reden", schwierigkeit=8)]]
    schreiben(t, "Mira", kira, "Ich schleiche am Posten vorbei.")
    fertig(t, "Mira")
    assert modell.pruef_anfragen == []  # erst wenn alle geschrieben haben
    schreiben(t, "Tom", rex, "Ich lenke ihn ab.")
    fertig(t, "Tom")
    n = bis_bereit(ws)
    ruf = next(x for x in n if x["typ"] == "sl_nachricht")["nachricht"]
    assert ruf["text"] == "Kira, würfle auf Schleichen gegen 10. Rex, würfle auf Reden gegen 8."
    assert len(modell.pruef_anfragen) == 1 and modell.anfragen == []  # noch keine Erzählung
    frage = modell.pruef_anfragen[0][-1]["content"]
    assert "Kira: Ich schleiche am Posten vorbei.\nRex: Ich lenke ihn ab." in frage and "Proben prüfen" in frage
    p1, p2 = proben(t)
    # nur die eigene Probe, nur einmal, mit den Werten des Servers
    assert wuerfeln(t, "Tom", p1["id"]).status_code == 403
    assert t.als("Alex").post(f"/api/proben/{p1['id']}", json={}).status_code == 403
    w = wuerfeln(t, "Mira", p1["id"], ziel=2, bonus=20).json()
    assert w["ziel"] == 10 and {"name": "Umstände", "wert": 1} in w["zuschlaege"] and "Bonus" not in str(w)
    assert wuerfeln(t, "Mira", p1["id"]).status_code == 400
    assert modell.anfragen == []  # Rex fehlt noch
    assert wuerfeln(t, "Tom", p2["id"]).status_code == 201
    bis_bereit(ws)
    assert len(modell.anfragen) == 1 and len(modell.pruef_anfragen) == 1
    assert verlauf_rollen(t.c) == ["spieler", "spieler", "spielleitung", "wurf", "wurf", "spielleitung"]
    text = modell.anfragen[0][-1]["content"]
    assert "Würfelergebnis – Kira, Schleichen" in text and "es ging um: am Posten vorbei" in text
    assert "würfle auf" not in text and proben(t) == []
    assert "würfle auf" not in str(t.c.app.state.kampagne.protokoll_zeilen())  # auch nicht fürs Gedächtnis
    assert wuerfeln(t, "Tom", p2["id"]).status_code == 400


def test_ohne_probe_kommt_die_geschichte_sofort(am_tisch):
    t, modell, kira, _, ws = am_tisch
    modell.antworten = ["Der Kaffee schmeckt."]
    modell.pruefungen = ["kein JSON", [aktion("Kira", "keiner")]]  # einmal unbrauchbar: noch einmal fragen
    schreiben(t, "Mira", kira, "Ich trinke Kaffee.")
    fertig(t, "Mira", "Tom")
    bis_bereit(ws)
    assert verlauf_rollen(t.c) == ["spieler", "spielleitung"] and len(modell.pruef_anfragen) == 2


def test_tisch_wuerfelt_fuer_nebenfiguren(am_tisch):
    t, modell, kira, _, ws = am_tisch
    modell.pruefungen = [[aktion("Jonas", fertigkeit="bemerken", schwierigkeit=10)]]
    schreiben(t, "Mira", kira, "Ich beobachte Jonas.")
    fertig(t, "Mira", "Tom")
    bis_bereit(ws)
    assert verlauf_rollen(t.c) == ["spieler", "wurf", "spielleitung"]
    assert "Würfelergebnis – Jonas, Bemerken" in modell.anfragen[0][-1]["content"]


def test_wer_geht_haelt_die_proben_nicht_auf(runde_tisch):  # noqa: F811
    t, modell = runde_tisch("Weiter geht's.")
    modell.pruefungen = [[aktion("Kira", fertigkeit="reden"), aktion("Rex", fertigkeit="reden")]]
    with t.c:
        kira = t.als("Mira").post("/api/charaktere", json={"name": "Kira"}, headers=SPIELER).json()
        t.als("Tom").post("/api/charaktere", json={"name": "Rex"}, headers=SPIELER)
        with t.als("Alex").websocket_connect("/live") as ws, t.als("Mira").websocket_connect("/live"):
            ws.receive_json()
            with t.als("Tom").websocket_connect("/live"):
                schreiben(t, "Mira", kira, "Wir reden mit ihm.")
                fertig(t, "Mira", "Tom")
                bis_bereit(ws)
                assert wuerfeln(t, "Mira", proben(t)[0]["id"]).status_code == 201
                assert modell.anfragen == []
            bis_bereit(ws)  # Tom ist weg: nach der Gnadenfrist geht es weiter
        assert "Verlangt, aber nicht gewürfelt: Rex, Reden" in modell.anfragen[0][-1]["content"]


def test_weiter_nicht_warten_und_erlassen(am_tisch):
    t, modell, kira, _, ws = am_tisch
    modell.pruefungen = [[aktion("Kira", fertigkeit="reden")], [aktion("Kira", fertigkeit="heilen")]]
    schreiben(t, "Mira", kira, "Ich rede.")
    fertig(t, "Mira", "Tom")
    bis_bereit(ws)
    assert t.als("Alex").post("/api/spielleitung", json={"zug_ende": True}).status_code == 202
    bis_bereit(ws)
    assert len(modell.anfragen) == 1 and len(modell.pruef_anfragen) == 1 and proben(t) == []
    schreiben(t, "Mira", kira, "Ich verbinde mich.")
    fertig(t, "Mira", "Tom")
    bis_bereit(ws)
    pid = proben(t)[0]["id"]
    assert t.als("Mira").delete(f"/api/proben/{pid}", headers=SPIELER).status_code == 403
    assert t.als("Alex").delete(f"/api/proben/{pid}").status_code == 204
    bis_bereit(ws)
    assert "Keine Probe nötig: Kira, Heilen" in modell.anfragen[1][-1]["content"]


def test_spaetere_aktion_wird_auch_geprueft(am_tisch):
    """Wer nach dem Würfelaufruf noch etwas schreibt, kommt nicht ungeprüft durch – die schon Geprüften schon."""
    t, modell, kira, rex, ws = am_tisch
    modell.pruefungen = [[aktion("Kira", fertigkeit="reden")],
                         [aktion("Kira", fertigkeit="reden"), aktion("Rex", fertigkeit="schleichen")]]
    schreiben(t, "Mira", kira, "Ich rede.")
    fertig(t, "Mira", "Tom")
    bis_bereit(ws)
    schreiben(t, "Tom", rex, "Ich schleiche weg.")
    wuerfeln(t, "Mira", proben(t)[0]["id"])
    bis_bereit(ws)
    offen = [p for p in proben(t) if not p.get("erledigt")]
    assert [(p["charakter_name"], p["fertigkeit"]) for p in offen] == [("Rex", "schleichen")] and modell.anfragen == []
    wuerfeln(t, "Tom", offen[0]["id"])
    bis_bereit(ws)
    assert len(modell.anfragen) == 1


def test_pruefung_nennt_nur_die_neuen_taten(am_tisch):
    t, modell, kira, rex, ws = am_tisch
    for k, r in (("Ich durchsuche die Kiste.", "Ich warte."), ("Ich schleiche weiter.", "Ich folge Kira.")):
        schreiben(t, "Mira", kira, k)
        schreiben(t, "Tom", rex, r)
        fertig(t, "Mira", "Tom")
        bis_bereit(ws)
    taten = [m[-1]["content"].split("## Diese Taten prüfst du jetzt")[1] for m in modell.pruef_anfragen]
    assert taten[0].endswith("- Kira: Ich durchsuche die Kiste.\n- Rex: Ich warte.")
    assert taten[1].endswith("- Kira: Ich schleiche weiter.\n- Rex: Ich folge Kira.") and "Kiste" not in taten[1]


def test_neu_beim_wuerfelaufruf_prueft_noch_einmal(am_tisch):
    t, modell, kira, _, ws = am_tisch
    modell.pruefungen = [[aktion("Kira", fertigkeit="reden")], [aktion("Kira", fertigkeit="fuehren")]]
    schreiben(t, "Mira", kira, "Ich drohe ihm.")
    fertig(t, "Mira", "Tom")
    bis_bereit(ws)
    assert t.als("Alex").post("/api/spielleitung", json={"neu": True}).status_code == 202
    bis_bereit(ws)
    assert [p["fertigkeit"] for p in proben(t)] == ["fuehren"] and verlauf_rollen(t.c) == ["spieler", "spielleitung"]


def test_spielleitung_verlangt_selbst(am_tisch):
    t, modell, kira, rex, ws = am_tisch
    sl_ = t.als("Alex")
    verlangt = {"charakter_id": kira["id"], "art": "probe", "was": "bemerken", "ziel": 12, "umstaende": -2, "grund": "Falle"}
    assert t.als("Mira").post("/api/proben", json=verlangt, headers=SPIELER).status_code == 403
    sl_ = t.als("Alex")
    assert sl_.post("/api/proben", json=verlangt | {"was": "Tanzen"}).status_code == 400
    assert sl_.post("/api/proben", json=verlangt | {"art": "frei", "formel": "xyz"}).status_code == 400
    assert sl_.post("/api/proben", json=verlangt).status_code == 201
    assert sl_.post("/api/proben", json={"charakter_id": rex["id"], "art": "frei", "formel": "1W6", "grund": "Patronen"}).status_code == 201
    p1, p2 = proben(t)
    assert p1["ziel"] == 12 and p1["umstaende"] == -2
    w = wuerfeln(t, "Tom", p2["id"]).json()
    assert w["art"] == "frei" and w["titel"] == "Patronen" and 1 <= w["summe"] <= 6
    assert wuerfeln(t, "Mira", p1["id"]).status_code == 201
    assert modell.anfragen == []  # die KI hat nichts verlangt – sie wartet, bis alle fertig sind
    fertig(t, "Mira", "Tom")
    bis_bereit(ws)
    assert "Patronen" in modell.anfragen[0][-1]["content"]


def test_freier_wurf_bleibt_aus_der_erzaehlung(am_tisch):
    t, _, kira, _, _ = am_tisch
    schreiben(t, "Mira", kira, "Hallo.")
    assert t.als("Alex").post("/api/wuerfe", json={"art": "frei", "formel": "2W6"}).status_code == 201
    assert verlauf_rollen(t.c) == ["spieler"]
    assert len(t.c.get("/api/zustand").json()["wuerfe"]) == 1


def test_freigabe_zeigt_die_proben_zuerst_der_leitung(am_tisch):
    t, modell, kira, _, ws = am_tisch
    t.als("Alex").put("/api/einstellungen", json={"freigabe": True})
    modell.pruefungen = [[aktion("Kira", fertigkeit="reden")], [aktion("Kira", fertigkeit="reden")]]
    schreiben(t, "Mira", kira, "Ich rede.")
    fertig(t, "Mira", "Tom")
    e = bis(ws, "sl_entwurf", lambda n: n["fertig"])[-1]
    assert e["art"] == "proben" and "[PROBE Kira | Reden (CHA) | 8 | +0 | tut etwas]" in e["roh"] and proben(t) == []
    t.als("Alex").post("/api/spielleitung/entwurf", json={"aktion": "senden", "roh": e["roh"].replace("| 8 |", "| 12 |")})
    bis_bereit(ws)
    p, = proben(t)
    assert p["ziel"] == 12
    t.als("Alex").post("/api/spielleitung", json={"neu": True})
    bis(ws, "sl_entwurf", lambda n: n["fertig"])
    t.als("Alex").post("/api/spielleitung/entwurf", json={"aktion": "verwerfen"})  # ohne Probe weiter
    e = bis(ws, "sl_entwurf", lambda n: n["fertig"])[-1]
    assert "art" not in e and e["roh"] == "Es regnet weiter."
    t.als("Alex").post("/api/spielleitung/entwurf", json={"aktion": "senden"})
    bis_bereit(ws)
    assert proben(t) == []


def test_im_kampf_erst_die_proben_dann_die_gegner(am_tisch):
    t, modell, kira, _, ws = am_tisch
    sl_ = t.als("Alex")
    sl_.post("/api/kampf/gegner", json={"name": "Ganger", "lp": 5, "rk": 10, "angriff": 1, "schaden": "1W6"})
    sl_.post("/api/kampf", json={"aktion": "beginnen"})
    while sl_.get("/api/zustand").json()["kampf"]["am_zug"] != "gruppe":
        sl_.post("/api/kampf", json={"aktion": "weiter"})
    modell.antworten = ["Er schießt.\n[ANGRIFF Ganger | Kira]"]
    modell.pruefungen = [[aktion("Kira", fertigkeit="programmieren")]]
    schreiben(t, "Mira", kira, "Ich hacke die Lampe aus.")
    fertig(t, "Mira", "Tom")
    bis_bereit(ws)
    assert modell.anfragen == [] and [p["fertigkeit"] for p in proben(t)] == ["programmieren"]
    wuerfeln(t, "Mira", proben(t)[0]["id"])
    bis_bereit(ws)
    z = t.als("Alex").get("/api/zustand").json()
    assert len(modell.anfragen) == 1 and z["kampf"]["am_zug"] == "gruppe"  # die Gegner haben gehandelt
    assert any(w["art"] == "gegner_angriff" or "Ganger" in (w.get("charakter_name") or "") for w in z["wuerfe"])


def test_letzter_wurf_waehrend_die_ki_noch_zusammenfasst(am_tisch, monkeypatch):
    """Der Knopf erscheint sofort, die Antwort räumt noch auf: Der Wurf dazwischen darf die Geschichte nicht anhalten."""
    t, modell, kira, _, ws = am_tisch
    modell.antworten = ["Der Wagen rast heran.\n[RETTUNG Kira | Ausweichen]", "Geschafft."]
    leiter = t.c.app.state.spielleiter
    echt, monkey = leiter.kampf_befehle, {"an": True}

    async def waehrenddessen(befehle):
        await echt(befehle)
        if monkey.pop("an", None):  # genau jetzt würfelt Mira
            p = leiter.kampagne.proben_offen()[0]
            await leiter.probe_aendern(p["id"], erledigt="w1", erfolg=True, summe=20)
    monkeypatch.setattr(leiter, "kampf_befehle", waehrenddessen)
    t.als("Alex").post("/api/spielleitung")
    bis_bereit(ws)
    bis_bereit(ws)
    assert len(modell.anfragen) == 2


def test_antwort_gewuenscht_waehrend_gewuerfelt_wird(am_tisch):
    t, modell, kira, rex, ws = am_tisch
    t.als("Alex").put("/api/einstellungen", json={"runde": False})
    t.als("Alex").post("/api/proben", json={"charakter_id": kira["id"], "art": "probe", "was": "bemerken"})
    t.als("Tom").post("/api/erzaehlung", json={"charakter_id": rex["id"], "text": "Was ist da?", "antworten": True}, headers=SPIELER)
    assert modell.anfragen == []
    wuerfeln(t, "Mira", proben(t)[0]["id"])
    bis_bereit(ws)
    assert len(modell.anfragen) == 1


def test_nur_abwesende_muessten_wuerfeln(runde_tisch):  # noqa: F811
    t, modell = runde_tisch("Weiter geht's.", "Nicht noch einmal.")
    modell.pruefungen = [[aktion("Rex", fertigkeit="reden")]]
    with t.c:
        t.als("Tom").post("/api/charaktere", json={"name": "Rex"}, headers=SPIELER)
        kira = t.als("Mira").post("/api/charaktere", json={"name": "Kira"}, headers=SPIELER).json()
        with t.als("Alex").websocket_connect("/live") as ws, t.als("Mira").websocket_connect("/live"):
            ws.receive_json()
            schreiben(t, "Mira", kira, "Rex redet mit ihm.")
            fertig(t, "Mira")
            bis_bereit(ws)
            assert len(modell.anfragen) == 1
            assert "Verlangt, aber nicht gewürfelt: Rex, Reden" in modell.anfragen[0][-1]["content"]


def test_freigabe_verraet_keine_verdeckten_proben(am_tisch):
    t, modell, kira, _, ws = am_tisch
    t.als("Alex").put("/api/einstellungen", json={"freigabe": True})
    modell.pruefungen = [[aktion("Kira", fertigkeit="schleichen"), aktion("Wache", fertigkeit="bemerken")]]
    schreiben(t, "Mira", kira, "Ich schleiche.")
    fertig(t, "Mira", "Tom")
    e = bis(ws, "sl_entwurf", lambda n: n["fertig"])[-1]
    assert "[PROBE Wache | Bemerken" in e["roh"]
    t.als("Alex").post("/api/spielleitung/entwurf", json={"aktion": "senden", "roh": e["roh"].replace("| 8 |", "| 10 |")})
    n = bis_bereit(ws)
    ruf = next(x for x in n if x["typ"] == "sl_nachricht")["nachricht"]
    assert ruf["text"] == "Kira, würfle auf Schleichen gegen 10."  # geänderte Schwierigkeit, keine Wache


def test_neu_geprueft_wird_erst_ersetzt_wenn_es_klappt(am_tisch):
    t, modell, kira, _, ws = am_tisch
    modell.pruefungen = [[aktion("Kira", fertigkeit="reden")], sl.SpielleiterFehler("Ollama antwortet nicht")]
    schreiben(t, "Mira", kira, "Ich rede.")
    fertig(t, "Mira", "Tom")
    bis_bereit(ws)
    t.als("Alex").post("/api/spielleitung", json={"neu": True})
    assert any(x["typ"] == "sl_fehler" for x in bis_bereit(ws))
    assert [p["fertigkeit"] for p in proben(t)] == ["reden"]


def test_nebenfigur_wuerfelt_dieselbe_probe_nicht_zweimal(am_tisch):
    t, modell, kira, rex, ws = am_tisch
    wache = aktion("Wache", fertigkeit="bemerken")
    modell.pruefungen = [[aktion("Kira", fertigkeit="schleichen"), wache], [wache]]
    schreiben(t, "Mira", kira, "Ich schleiche.")
    fertig(t, "Mira", "Tom")
    bis_bereit(ws)
    schreiben(t, "Tom", rex, "Ich warte.")
    wuerfeln(t, "Mira", proben(t)[0]["id"])
    bis_bereit(ws)
    assert len(modell.pruef_anfragen) == 2 and verlauf_rollen(t.c).count("wurf") == 2  # Wache und Kira


def test_wurf_nach_zugende_bringt_die_gegner_an_den_zug(am_tisch):
    t, modell, kira, _, ws = am_tisch
    sl_ = t.als("Alex")
    sl_.post("/api/kampf/gegner", json={"name": "Ganger", "lp": 5, "rk": 10, "angriff": 1, "schaden": "1W6"})
    sl_.post("/api/kampf", json={"aktion": "beginnen"})
    while sl_.get("/api/zustand").json()["kampf"]["am_zug"] != "gruppe":
        sl_.post("/api/kampf", json={"aktion": "weiter"})
    modell.antworten = ["Eine Granate!\n[RETTUNG Kira | Ausweichen]", "Er schießt."]
    sl_.post("/api/spielleitung")
    bis_bereit(ws)
    fertig(t, "Mira", "Tom")
    assert len(modell.anfragen) == 1
    wuerfeln(t, "Mira", proben(t)[0]["id"])
    bis_bereit(ws)
    texte = [v["text"] for v in t.als("Alex").get("/api/kampagne").json()["verlauf"]]
    assert len(modell.anfragen) == 2 and any("Die Gegner sind am Zug" in x for x in texte)


def test_gleicher_freier_wurf_fuer_etwas_anderes_zaehlt():
    kira = figur("Kira")
    p, = sl.auswerten("[WURF Kira | 1W6 | Patronen in der Kiste]", [kira])["proben"]
    q, = sl.auswerten("[WURF Kira | 1W6 | Credits im Tresor]", [kira])["proben"]
    assert sl.ohne_wiederholung([p, q], [{**p, "erledigt": "w1"}]) == [q]


def test_proben_aus_aelteren_fassungen_bekommen_einen_titel(tmp_path):
    k = sl.Kampagne(tmp_path)
    alt = {"art": "probe", "charakter_id": "c1", "charakter_name": "Kira"}
    k.anhaengen("spielleitung", "Spielleitung", "Text", proben=[
        {**alt, "id": "1", "fertigkeit": "schleichen", "fertigkeit_text": "Schleichen (GES)", "ziel": 8},
        {**alt, "id": "2", "fertigkeit": None, "fertigkeit_text": "Tanzen", "ziel": 8},
        {**alt, "id": "3", "art": "rettung", "rettung": "geist"}])
    p = sl.Kampagne(tmp_path).proben()
    assert [x["titel"] for x in p] == ["Schleichen", "Tanzen", "Geist"] and [bool(x.get("erledigt")) for x in p] == [False, True, False]


# ---------------------------------------------------------------- Wiederholen

def test_wiederholung_gilt_nur_fuer_einen_von_zwei_wuerfen(am_tisch, monkeypatch):
    t, _, kira, _, _ = am_tisch
    t.als("Mira").patch(f"/api/charaktere/{kira['id']}", json={"pfad": "vorzuege.0", "wert": "Meisterhaft"})
    for was in ("reden", "bemerken"):
        t.als("Alex").post("/api/proben", json={"charakter_id": kira["id"], "art": "probe", "was": was, "ziel": 14})
    monkeypatch.setattr(regeln, "_wuerfel", lambda n, seiten, rng: [1] * n)
    p1, p2 = proben(t)
    wuerfeln(t, "Mira", p1["id"])
    wuerfeln(t, "Mira", p2["id"])
    assert all(p.get("wiederholen") for p in proben(t))
    assert wuerfeln(t, "Mira", p1["id"], wiederholen=True).status_code == 201
    assert wuerfeln(t, "Mira", p2["id"], wiederholen=True).status_code == 400
    assert not any(p.get("wiederholen") for p in proben(t))


def test_wiederholung_nur_mit_faehigkeit_und_einmal_je_szene():
    c = figur("Kira")
    daneben = {"art": "probe", "fertigkeit": "reden", "erfolg": False}
    assert regeln.wiederholung(c, daneben) is None
    c["vorzuege"][0] = "Meisterhaft"
    assert regeln.wiederholung(c, daneben) == ("meisterhaft", "Meisterhaft")
    assert regeln.wiederholung(c, daneben | {"erfolg": True}) is None
    assert regeln.wiederholung(c, daneben | {"fertigkeit": "schiessen"}) is None
    c["szene_genutzt"] = ["wiederholen:meisterhaft"]
    assert regeln.wiederholung(c, daneben) is None


def test_misslungener_wurf_wird_mit_faehigkeit_wiederholt(am_tisch, monkeypatch):
    t, modell, kira, _, ws = am_tisch
    t.als("Mira").patch(f"/api/charaktere/{kira['id']}", json={"pfad": "vorzuege.0", "wert": "Meisterhaft"})
    modell.pruefungen = [[aktion("Kira", fertigkeit="reden", schwierigkeit=14)]] * 2
    schreiben(t, "Mira", kira, "Ich rede.")
    fertig(t, "Mira", "Tom")
    bis_bereit(ws)
    pid = proben(t)[0]["id"]
    monkeypatch.setattr(regeln, "_wuerfel", lambda n, seiten, rng: [1] * n)
    wuerfeln(t, "Mira", pid)
    assert proben(t)[0]["wiederholen"]["name"] == "Meisterhaft" and modell.anfragen == []  # erst entscheiden
    assert wuerfeln(t, "Mira", pid).status_code == 400
    w = wuerfeln(t, "Mira", pid, wiederholen=True).json()
    assert "nur dieser Wurf zählt" in w["folge"]
    bis_bereit(ws)
    assert len(modell.anfragen) == 1
    speicher = t.c.app.state.speicher
    assert speicher.holen(kira["id"])["szene_genutzt"] == ["wiederholen:meisterhaft"]
    assert t.als("Mira").patch(f"/api/charaktere/{kira['id']}", json={"pfad": "szene_genutzt", "wert": []}).status_code == 403
    t.als("Alex").put("/api/szene", json={"titel": "Anderswo"})
    assert speicher.holen(kira["id"])["szene_genutzt"] == []


# ---------------------------------------------------------------- Zustände

def test_zustaende_nur_bei_aenderung(tmp_path):
    k = sl.Kampagne(tmp_path)
    neu = [{"name": "Kira", "zustand": "Getarnt", "text": ""}]
    nid = k.anhaengen("spielleitung", "Spielleitung", "Text")["id"]
    assert k.status_setzen(neu, nid) == neu and k.status_setzen([{**neu[0], "zustand": "getarnt", "text": "im Nebel"}]) == []
    assert k.status_liste() == [{"name": "Kira", "zustand": "getarnt", "text": "im Nebel"}]
    assert sl.Kampagne(tmp_path).status_liste() == k.status_liste()
    assert k.status_setzen([{"name": "kira", "zustand": "normal", "text": ""}])[0]["zustand"] == "normal" and k.status_liste() == []
    assert k.status_setzen([{"name": "Kira", "zustand": "normal", "text": ""}]) == []
    k.status_setzen([{"name": "Kira", "zustand": "blind", "text": ""}, {"name": "Jonas", "zustand": "wütend", "text": ""}], nid)
    assert k.status_liste(ohne_antwort=nid) == []
    k.entfernen(nid)  # neu erzählt: ihre Zustände gelten nicht mehr
    assert k.status_liste() == []


def test_status_in_uebersicht_text_und_naechster_anfrage(am_tisch):
    t, modell, kira, _, ws = am_tisch
    modell.antworten = ["Alles dreht sich.\n[STATUS Kira | benommen | Schlag]\n[SZENE Gasse | Nacht]", "Weiter."]
    t.als("Alex").post("/api/spielleitung")
    n = bis_bereit(ws)
    assert next(x for x in n if x["typ"] == "sl_zustaende")["zustaende"][0]["zustand"] == "benommen"
    z = t.c.get("/api/zustand").json()
    assert z["status"] == [{"name": "Kira", "zustand": "benommen", "text": "Schlag"}]
    assert z["kampagne"]["verlauf"][0]["zustaende"] == z["status"]
    t.c.post("/api/spielleitung")
    bis_bereit(ws)
    assert "## Zustand\n- Kira: benommen (Schlag)" in modell.anfragen[1][-1]["content"]
    assert t.c.put("/api/status", json={"name": "Kira", "zustand": ""}).status_code == 204
    assert t.c.get("/api/zustand").json()["status"] == []
    assert t.als("Mira").put("/api/status", json={"name": "Kira", "zustand": "reich"}, headers=SPIELER).status_code == 403


def test_neu_erzaehlt_mit_szenenwechsel_stellt_zustaende_wieder_her(am_tisch):
    t, modell, _, _, ws = am_tisch
    modell.antworten = ["Alle weg.\n[SZENE Gasse | Nacht]", "Doch nicht."]
    t.als("Alex").put("/api/status", json={"name": "Jonas", "zustand": "bewusstlos"})
    t.c.post("/api/spielleitung")
    bis_bereit(ws)
    assert t.c.get("/api/zustand").json()["status"] == []
    t.c.post("/api/spielleitung", json={"neu": True})
    bis_bereit(ws)
    assert [x["name"] for x in t.c.get("/api/zustand").json()["status"]] == ["Jonas"]
