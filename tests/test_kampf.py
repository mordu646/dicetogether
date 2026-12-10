"""Tests für den Kampf-Tracker: Initiative, Runden, Treffer, KI-Steuerzeilen."""
import random

import pytest
from starlette.testclient import TestClient

from dicetogether import regeln, spielleiter as sl
from dicetogether.kampf import Kampf, kampf_text
from dicetogether.speicher import Ungueltig, neuer_charakter

from conftest import SPIELER, anmelden
from test_spielleiter import ScheinModell, bis_bereit


class FesteWuerfel(random.Random):
    """Würfelt der Reihe nach die vorgegebenen Zahlen."""

    def __init__(self, *zahlen):
        super().__init__()
        self.zahlen = list(zahlen)

    def randint(self, a, b):
        return self.zahlen.pop(0)


def test_initiative_runden_und_gleichstand(tmp_path):
    k = Kampf(tmp_path)
    k.gegner_hinzu(name="Ganger", lp=4, rk=10, angriff=1, schaden="1W6", ini=1)
    kira = neuer_charakter("Kira")
    kira["attribute"]["ges"] = 14  # Mod +1
    wuerfe = k.beginnen([kira], FesteWuerfel(5, 5))  # 6 gegen 6 → Gruppe gewinnt Gleichstand
    assert [w["summe"] for w in wuerfe] == [6, 6] and k.stand()["am_zug"] == "gruppe" and k.stand()["runde"] == 1
    k.weiter()
    assert (k.stand()["am_zug"], k.stand()["runde"]) == ("gegner", 1)
    k.weiter()
    assert (k.stand()["am_zug"], k.stand()["runde"]) == ("gruppe", 2)
    assert Kampf(tmp_path).stand()["runde"] == 2  # gespeichert
    k.beenden()
    assert k.stand() == {"aktiv": False, "runde": 0, "am_zug": None, "erster": None, "ini": {}, "gegner": [], "haupt": {}}
    with pytest.raises(Ungueltig):
        k.weiter()


def test_hauptaktion_einmal_je_runde(tmp_path):
    k = Kampf(tmp_path)
    kira = neuer_charakter("Kira")
    kira["id"] = "kira"
    k.hauptaktion_pruefen(kira)  # ohne Kampf keine Runden
    k.hauptaktion_buchen(kira)
    assert k.stand()["haupt"] == {}
    with pytest.raises(Ungueltig, match="kampfunfähig"):
        k.hauptaktion_pruefen({**kira, "lp": {"aktuell": 0, "max": 4}})
    k.gegner_hinzu(name="Ganger", lp=4, rk=10, angriff=1, schaden="1W6")
    k.beginnen([kira], FesteWuerfel(8, 1))  # Gruppe beginnt
    k.hauptaktion_pruefen(kira)
    k.hauptaktion_buchen(kira)
    with pytest.raises(Ungueltig, match="Hauptaktion"):
        k.hauptaktion_pruefen(kira)
    k.hauptaktion_pruefen({**kira, "id": "rex", "name": "Rex"})  # jede Figur hat ihre eigene
    assert Kampf(tmp_path).stand()["haupt"] == {"kira": 1}  # gespeichert
    k.weiter()
    rex = {**kira, "id": "rex", "name": "Rex"}
    with pytest.raises(Ungueltig, match="Gegner sind gerade am Zug"):
        k.hauptaktion_pruefen(rex)
    k.hauptaktion_pruefen(rex, nachtrag=True)  # die KI erzählt Rex' Zug der Runde nach
    with pytest.raises(Ungueltig, match="Hauptaktion"):
        k.hauptaktion_pruefen(kira, nachtrag=True)  # einmal je Runde gilt auch dann
    k.weiter()  # Runde 2: wieder frei
    k.hauptaktion_pruefen(kira)
    k.beenden()
    assert k.stand()["haupt"] == {}


def test_nachtrag_bei_gegner_initiative_zaehlt_zur_vorigen_runde(tmp_path):
    k = Kampf(tmp_path)
    kira = {**neuer_charakter("Kira"), "id": "kira"}
    k.gegner_hinzu(name="Ganger", lp=4, rk=10, angriff=1, schaden="1W6")
    k.beginnen([kira], FesteWuerfel(1, 8))  # Gegner beginnen
    k.weiter()  # Runde 1, Gruppe
    with k.hauptaktion(kira):
        pass
    k.weiter()  # Runde 2 beginnt mit den Gegnern – die KI erzählt den Zug der Gruppe nach
    with pytest.raises(Ungueltig, match="Hauptaktion"):
        k.hauptaktion_pruefen(kira, nachtrag=True)  # Runde 1 ist schon genutzt
    rex = {**kira, "id": "rex", "name": "Rex"}
    with k.hauptaktion(rex, nachtrag=True):
        pass
    assert k.stand()["haupt"] == {"kira": 1, "rex": 1}
    k.weiter()
    k.hauptaktion_pruefen(rex)  # Runde 2 der Gruppe ist frei


def test_gegner_namen_treffer_und_text(tmp_path):
    k = Kampf(tmp_path)
    a = k.gegner_hinzu(name="Ganger", lp=4, rk=10, angriff=1, schaden="1W6")
    b = k.gegner_hinzu(name="Ganger", lp=4, rk=10, angriff=1, schaden="1W6")
    assert b["name"] == "Ganger 2"
    assert k.treffer(a["id"], 9)["lp"] == 0
    assert k.gegner_nach_name("ganger")["id"] == b["id"]  # der Ausgeschaltete zählt nicht mehr
    assert k.gegner_nach_name("Drohne") is None
    assert "Ganger: LP 0/4" in kampf_text(k.stand()) and "AUSGESCHALTET" in kampf_text(k.stand())
    g = k.gegner_aendern(b["id"], lp=7, art="nah", id="boese")
    assert (g["id"], g["lp"], g["lp_max"], g["art"]) == (b["id"], 7, 7, "nah")


def test_gegner_angriff_wurf():
    kira = neuer_charakter("Kira")
    kira["ruestung"]["rk_fern"] = 13
    g = {"id": "g", "name": "Ganger", "angriff": 2, "schaden": "1W6+1", "art": "fern"}
    w = regeln.wurf_gegner_angriff(g, kira, FesteWuerfel(11, 4))
    assert (w["summe"], w["ziel"], w["erfolg"], w["schaden"]["summe"], w["charakter_name"]) == (13, 13, True, 5, "Ganger")
    assert regeln.wurf_gegner_angriff(g, kira, FesteWuerfel(1, 4))["erfolg"] is False


def test_steuerzeilen_fuer_den_kampf():
    e = sl.auswerten("Drei Ganger springen hervor.\n[GEGNER Ganger | 4 | 10 | +1 | 1W6]\n[ANGRIFF Ganger | Kira]\n"
                     "[SCHADEN Rex | 2W6]\n[KAMPF ENDE]", [])
    assert e["text"] == "Drei Ganger springen hervor."
    assert e["kampf"] == [{"befehl": "gegner", "name": "Ganger", "lp": 4, "rk": 10, "angriff": 1, "schaden": "1W6"},
                          {"befehl": "angriff", "gegner": "Ganger", "figur": "Kira"},
                          {"befehl": "schaden", "figur": "Rex", "formel": "2W6"}, {"befehl": "ende"}]


@pytest.fixture
def runde(app_bauen):
    modell = ScheinModell("Zwei Ganger versperren den Weg!\n[GEGNER Ganger | 4 | 10 | 1 | 1W6]\n"
                          "[GEGNER Ganger | 4 | 10 | 1 | 1W6]\n[ANGRIFF Ganger | Kira]")
    with TestClient(app_bauen(pdf_pause=60, llm=modell)) as sl_client, TestClient(sl_client.app) as mira:
        anmelden(sl_client)
        sl_client.post("/api/konten", json={"name": "Mira", "passwort": "spielen123"})
        anmelden(mira, "Mira", passwort="spielen123")
        kira = mira.post("/api/charaktere", json={"name": "Kira"}, headers=SPIELER).json()
        mira.patch(f"/api/charaktere/{kira['id']}", json={"pfad": "lp", "wert": {"aktuell": 20, "max": 20}})
        mira.patch(f"/api/charaktere/{kira['id']}", json={"pfad": "waffen.0.schaden", "wert": "1W6+20"})
        yield sl_client, mira, kira


def test_ki_legt_gegner_an_und_greift_an(runde):
    sl_client, _, kira = runde
    with sl_client.websocket_connect("/live") as ws:
        ws.receive_json()
        sl_client.post("/api/spielleitung")
        bis_bereit(ws)
    k = sl_client.app.state.kampf.stand()
    assert k["aktiv"] and [g["name"] for g in k["gegner"]] == ["Ganger", "Ganger 2"]
    verlauf = [v["text"] for v in sl_client.get("/api/kampagne").json()["verlauf"]]
    assert verlauf[0] == "Zwei Ganger versperren den Weg!"
    assert verlauf[1].startswith("Würfelergebnis – Tisch, Initiative: Gruppe") and "Initiative: Gegner" in verlauf[2]
    if k["erster"] == "gegner":  # Gegner haben die Initiative → Angriff zählt, danach ist die Gruppe dran
        assert verlauf[3].startswith("Würfelergebnis – Ganger, Angriff auf Kira") and k["am_zug"] == "gruppe"
        wurf = sl_client.app.state.speicher.protokoll[-1]
        lp = sl_client.app.state.speicher.holen(kira["id"])["lp"]["aktuell"]
        assert lp == (20 - wurf["schaden"]["summe"] if wurf["erfolg"] else 20)
    else:  # Gruppe hat die Initiative → Angriff wird zurückgehalten, die KI bekommt einen Hinweis (nicht im Verlauf)
        assert len(verlauf) == 3
        modell = sl_client.app.state.spielleiter.llm
        with sl_client.websocket_connect("/live") as ws:
            ws.receive_json()
            assert sl_client.post("/api/spielleitung").status_code == 202
            bis_bereit(ws)
        assert "nicht gewürfelt" in " ".join(m["content"] for m in modell.anfragen[-1])
        assert "nicht gewürfelt" not in " ".join(m["content"] for m in modell.anfragen[0])


def test_ki_wiederholt_gegner_und_neuer_kampf_nach_ende(runde):
    sl_client, _, _ = runde
    modell = sl_client.app.state.spielleiter.llm
    modell.antworten = ["Zwei Ganger!\n[GEGNER Ganger | 4 | 10 | 1 | 1W6]\n[GEGNER Ganger | 4 | 10 | 1 | 1W6]",
                        "Sie kommen näher.\n[GEGNER Ganger | 4 | 10 | 1 | 1W6]\n[GEGNER Ganger 3 | 4 | 10 | 1 | 1W6]",
                        "Die Ganger fliehen – eine Drohne!\n[KAMPF ENDE]\n[GEGNER Drohne | 9 | 13 | 3 | 1W8]"]
    k = sl_client.app.state.kampf
    with sl_client.websocket_connect("/live") as ws:
        ws.receive_json()
        sl_client.post("/api/spielleitung")
        bis_bereit(ws)
        sl_client.post("/api/spielleitung")
        bis_bereit(ws)
        assert [g["name"] for g in k.stand()["gegner"]] == ["Ganger", "Ganger 2", "Ganger 3"]  # kein Doppelgänger
        sl_client.post("/api/spielleitung")
        bis_bereit(ws)
    assert [g["name"] for g in k.stand()["gegner"]] == ["Drohne"] and k.stand()["aktiv"]


def test_zug_weiter_laesst_gegner_handeln(runde, monkeypatch):
    sl_client, _, kira = runde
    k = sl_client.app.state.kampf
    k.gegner_hinzu(name="Ganger", lp=4, rk=10, angriff=1, schaden="1W6")
    monkeypatch.setattr(regeln.random, "SystemRandom", lambda: FesteWuerfel(8, 1))  # Gruppe 8+, Gegner 1
    sl_client.post("/api/kampf", json={"aktion": "beginnen"})
    assert k.stand()["am_zug"] == "gruppe"
    modell = sl_client.app.state.spielleiter.llm
    modell.antworten = ["Der Ganger feuert!\n[ANGRIFF Ganger | Kira]"]
    with sl_client.websocket_connect("/live") as ws:
        ws.receive_json()
        assert sl_client.post("/api/kampf", json={"aktion": "weiter"}).status_code == 204
        bis_bereit(ws)
    verlauf = [v["text"] for v in sl_client.get("/api/kampagne").json()["verlauf"]]
    assert verlauf[-3] == "Runde 1: Die Gegner sind am Zug." and verlauf[-2] == "Der Ganger feuert!"
    assert verlauf[-1].startswith("Würfelergebnis – Ganger, Angriff auf Kira")
    assert (k.stand()["am_zug"], k.stand()["runde"]) == ("gruppe", 2)


def test_gegnerzug_ohne_angriff_gibt_an_die_gruppe(runde, monkeypatch):
    sl_client, _, _ = runde
    k = sl_client.app.state.kampf
    k.gegner_hinzu(name="Ganger", lp=4, rk=10, angriff=1, schaden="1W6")
    monkeypatch.setattr(regeln.random, "SystemRandom", lambda: FesteWuerfel(8, 1))
    sl_client.post("/api/kampf", json={"aktion": "beginnen"})
    sl_client.app.state.spielleiter.llm.antworten = ["Der Ganger hechtet hinter einen Container."]  # keine Kampfzeile
    with sl_client.websocket_connect("/live") as ws:
        ws.receive_json()
        assert sl_client.post("/api/kampf", json={"aktion": "weiter"}).status_code == 204
        bis_bereit(ws)
    assert (k.stand()["am_zug"], k.stand()["runde"]) == ("gruppe", 2)


def test_ki_eroeffnet_kampf_gegner_zuerst_ohne_angriff(runde, monkeypatch):
    sl_client, _, _ = runde
    k = sl_client.app.state.kampf
    monkeypatch.setattr(regeln.random, "SystemRandom", lambda: FesteWuerfel(1, 8))  # Gegner gewinnen die Initiative
    sl_client.app.state.spielleiter.llm.antworten = ["Ein Ganger tritt aus dem Schatten.\n[GEGNER Ganger | 4 | 10 | 1 | 1W6]"]
    with sl_client.websocket_connect("/live") as ws:
        ws.receive_json()
        sl_client.post("/api/spielleitung")
        bis_bereit(ws)
    assert (k.stand()["am_zug"], k.stand()["runde"]) == ("gegner", 1)  # ihr Zug ist noch nicht erzählt


def test_spieler_trifft_gegner_und_spielleitung_steuert(runde, monkeypatch):
    sl_client, mira, kira = runde
    monkeypatch.setattr(regeln.random, "SystemRandom", lambda: FesteWuerfel(8, 1))  # Gruppe beginnt, Treffer
    g = sl_client.post("/api/kampf/gegner", json={"name": "Drohne", "lp": 5, "rk": 0, "angriff": 2}).json()
    assert mira.post("/api/kampf", json={"aktion": "beginnen"}).status_code == 403
    assert mira.post("/api/kampf/gegner", json={"name": "x"}).status_code == 403
    mehrere = sl_client.post("/api/kampf/gegner", json={"name": "Ganger", "lp": 4, "anzahl": 3}).json()
    assert [x["name"] for x in mehrere] == ["Ganger", "Ganger 2", "Ganger 3"]
    for falsch in (50, True, 2.5):
        assert sl_client.post("/api/kampf/gegner", json={"name": "Ganger", "anzahl": falsch}).status_code == 400
    voll = sl_client.post("/api/kampf/gegner", json={"name": "Masse", "anzahl": 10}).json()
    assert sl_client.post("/api/kampf/gegner", json={"name": "Rest", "anzahl": 10}).status_code == 400  # 1+3+10+10 > 20
    assert len(sl_client.app.state.kampf.stand()["gegner"]) == 14  # nichts halb angelegt
    for x in voll:
        sl_client.delete(f"/api/kampf/gegner/{x['id']}")
    for x in mehrere:
        sl_client.delete(f"/api/kampf/gegner/{x['id']}")
    assert sl_client.post("/api/kampf", json={"aktion": "beginnen"}).status_code == 204
    r = mira.post("/api/wuerfe", json={"art": "angriff", "charakter_id": kira["id"], "waffe": 0, "ziel_gegner": g["id"]}, headers=SPIELER)
    wurf = r.json()
    assert r.status_code == 201 and wurf["ziel"] == 0 and wurf["titel"].endswith("→ Drohne")
    drohne = sl_client.app.state.kampf.gegner(g["id"])
    if wurf["erfolg"]:  # (natürliche 1 verfehlt immer)
        assert drohne["lp"] == 0 and "ausgeschaltet" in wurf["folge"]
    assert sl_client.post(f"/api/kampf/gegner/{g['id']}/angriff", json={"charakter_id": kira["id"]}).status_code \
        == (400 if drohne["lp"] <= 0 else 201)
    angriff = {"art": "angriff", "charakter_id": kira["id"], "waffe": 0, "ziel_gegner": g["id"]}
    assert drohne["lp"] == 0 and mira.post("/api/wuerfe", json=angriff, headers=SPIELER).status_code == 400  # schon ausgeschaltet
    assert sl_client.patch(f"/api/kampf/gegner/{g['id']}", json={"lp": 3}).status_code == 204
    sl_client.app.state.kampf.weiter()  # Gegner am Zug → Spieler warten
    assert mira.post("/api/wuerfe", json=angriff, headers=SPIELER).json()["fehler"] == "Die Gegner sind gerade am Zug."
    sl_client.app.state.kampf.weiter()
    assert sl_client.post(f"/api/kampf/gegner/{g['id']}/angriff", json={"charakter_id": kira["id"]}).status_code == 201
    assert sl_client.post("/api/kampf", json={"aktion": "weiter"}).status_code == 204
    assert sl_client.app.state.kampf.stand()["am_zug"] in ("gruppe", "gegner")
    assert sl_client.delete(f"/api/kampf/gegner/{g['id']}").status_code == 204
    assert sl_client.post("/api/kampf", json={"aktion": "beenden"}).status_code == 204
    assert mira.get("/api/zustand").json()["kampf"]["aktiv"] is False


def test_hauptaktion_im_kampf(runde, monkeypatch):
    sl_client, mira, kira = runde
    sp = sl_client.app.state.speicher
    monkeypatch.setattr(regeln.random, "SystemRandom", lambda: FesteWuerfel(8, 1, 1, 1, 1, 1, 1, 1))  # Gruppe beginnt
    g = sl_client.post("/api/kampf/gegner", json={"name": "Drohne", "lp": 50, "rk": 0, "angriff": 2}).json()
    assert sl_client.post("/api/kampf", json={"aktion": "beginnen"}).status_code == 204
    angriff = {"art": "angriff", "charakter_id": kira["id"], "waffe": 0, "ziel_gegner": g["id"]}
    assert mira.post("/api/wuerfe", json=angriff, headers=SPIELER).status_code == 201
    assert sl_client.app.state.kampf.stand()["haupt"] == {kira["id"]: 1}
    r = mira.post("/api/wuerfe", json=angriff, headers=SPIELER)
    assert r.status_code == 400 and "Hauptaktion" in r.json()["fehler"]
    k = sl_client.app.state.kampf
    k.weiter()  # Gegner am Zug
    r = mira.post("/api/wuerfe", json=angriff, headers=SPIELER)
    assert r.status_code == 400 and r.json()["fehler"] == "Die Gegner sind gerade am Zug."
    k.weiter()  # Runde 2
    assert mira.post("/api/wuerfe", json=angriff, headers=SPIELER).status_code == 201
    assert sl_client.post("/api/kampf", json={"aktion": "beenden"}).status_code == 204
    sp.aendern_mehrere(kira["id"], {"lp.aktuell": 0})
    r = mira.post("/api/wuerfe", json={"art": "angriff", "charakter_id": kira["id"], "waffe": 0}, headers=SPIELER)
    assert r.status_code == 400 and "kampfunfähig" in r.json()["fehler"]
