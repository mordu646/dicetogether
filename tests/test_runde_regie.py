"""Gruppenrunde (KI wartet auf alle), Regie der Spielleitung (Anweisung, Plan, Freigabe, Korrektur) und Diktat."""
import asyncio
import os
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from dicetogether.app import COOKIE
from dicetogether.diktat import Diktat
from dicetogether.runde import Runde

from conftest import SPIELER, anmelden
from test_spielleiter import ScheinModell, bis_bereit


def bis(ws, typ, bedingung=lambda n: True):
    """Nachrichten lesen, bis eine vom Typ `typ` kommt, die `bedingung` erfüllt; Ergebnis: alle gelesenen."""
    gelesen = []
    while True:
        n = ws.receive_json()
        gelesen.append(n)
        if n["typ"] == typ and bedingung(n):
            return gelesen


class Tisch:
    """Ein Client, mehrere Konten: vor jeder Anfrage das passende Sitzungs-Cookie setzen (eine Ereignisschleife)."""

    def __init__(self, client):
        self.c = client
        self.keks = {}
        for name, rolle, pw in (("Mira", "spieler", "spielen123"), ("Tom", "spieler", "spielen456"),
                                ("Alex", "sl", "geheim123")):
            anmelden(client, name, rolle, pw)
            self.keks[name] = client.cookies.get(COOKIE)

    def als(self, name):
        self.c.cookies.set(COOKIE, self.keks[name])
        return self.c


def verlauf_rollen(client):
    return [v["rolle"] for v in client.get("/api/kampagne").json()["verlauf"]]


@pytest.fixture
def runde_tisch(app_bauen):
    def bauen(*antworten, **mehr):
        modell = ScheinModell(*antworten)
        mehr.setdefault("trennen_pause", 0.1)
        client = TestClient(app_bauen(pdf_pause=60, llm=modell, **mehr))
        return Tisch(client), modell
    return bauen


def test_runde_logik():
    r = Runde()
    dabei = Runde.dabei([{"id": "m", "name": "Mira", "rolle": "spieler"}, {"id": "t", "name": "Tom", "rolle": "spieler"},
                         {"id": "s", "name": "SL", "rolle": "sl"}, {"id": None, "name": "Overlay", "rolle": "overlay"},
                         {"id": "x", "name": "Ohne Figur", "rolle": "spieler"}],
                        [{"besitzer": "m"}, {"besitzer": "t"}, {"besitzer": "s"}])
    assert dabei == {"m": "Mira", "t": "Tom"}  # Spielleitung, Gäste und Spieler ohne Figur zählen nicht
    assert not r.alle_fertig({}) and not r.alle_fertig(dabei)
    r.setzen("m", True)
    assert not r.alle_fertig(dabei) and r.alle_fertig({"m": "Mira"})
    r.setzen("t", True)
    assert r.alle_fertig(dabei)
    r.setzen("t", False)
    assert r.stand(dabei, True) == {"an": True, "dabei": [{"id": "m", "name": "Mira", "fertig": True},
                                                          {"id": "t", "name": "Tom", "fertig": False}]}
    r.zuruecksetzen()
    assert r.fertig == set()


def test_ki_wartet_bis_alle_fertig_sind(runde_tisch):
    t, modell = runde_tisch("Die Nacht beginnt.", "Ihr seid beide bereit.", "Die Spielleitung drängt.", "Tom ist weg.")
    with t.c:
        mira = t.als("Mira").post("/api/charaktere", json={"name": "Kira"}, headers=SPIELER).json()
        t.als("Tom").post("/api/charaktere", json={"name": "Rex"}, headers=SPIELER)
        with t.als("Alex").websocket_connect("/live") as sl_ws:
            sl_ws.receive_json()
            t.c.post("/api/spielleitung")
            bis_bereit(sl_ws)
            with t.als("Mira").websocket_connect("/live") as mira_ws, t.als("Tom").websocket_connect("/live") as tom_ws:
                assert mira_ws.receive_json()["runde"]["an"] is True
                tom_ws.receive_json()
                # Text mit „antworten“ löst in der Gruppenrunde nichts aus – erst „fertig“ von allen
                t.als("Mira").post("/api/erzaehlung", json={"charakter_id": mira["id"], "text": "Ich warte.", "antworten": True}, headers=SPIELER)
                r = t.c.post("/api/runde", json={"fertig": True})
                assert r.status_code == 204
                n = bis(sl_ws, "runde", lambda n: any(d["fertig"] for d in n["runde"]["dabei"]))[-1]
                assert {d["name"]: d["fertig"] for d in n["runde"]["dabei"]} == {"Mira": True, "Tom": False}
                assert verlauf_rollen(t.c) == ["spielleitung", "spieler"] and len(modell.anfragen) == 1
                assert t.als("Alex").post("/api/runde", json={"fertig": True}).status_code == 400
                t.als("Tom").post("/api/runde", json={"fertig": True})
                gelesen = bis_bereit(sl_ws)
                assert len(modell.anfragen) == 2 and verlauf_rollen(t.c)[-1] == "spielleitung"
                neu = [n for n in gelesen if n["typ"] == "runde"][-1]["runde"]
                assert not any(d["fertig"] for d in neu["dabei"])  # neue Antwort = neue Runde
                # Die Spielleitung wartet nicht
                t.als("Alex").post("/api/spielleitung")
                bis_bereit(sl_ws)
                assert len(modell.anfragen) == 3
                # Wer geht, hält die Runde nicht auf: Mira fertig, Tom schließt die Seite → weiter
                t.als("Mira").post("/api/runde", json={"fertig": True})
                bis(sl_ws, "runde")
                tom_ws.close()
                bis_bereit(sl_ws)  # nach der Gnadenfrist – Mira ist noch da
        assert len(modell.anfragen) == 4


def test_zug_beenden_im_kampf_gibt_an_die_gegner(runde_tisch, monkeypatch):
    from dicetogether import regeln
    from test_kampf import FesteWuerfel
    t, modell = runde_tisch("Die Nacht beginnt.", "Der Ganger feuert!\n[ANGRIFF Ganger | Kira]")
    with t.c:
        kira = t.als("Mira").post("/api/charaktere", json={"name": "Kira"}, headers=SPIELER).json()
        with t.als("Alex").websocket_connect("/live") as sl_ws:
            sl_ws.receive_json()
            t.c.post("/api/spielleitung")
            bis_bereit(sl_ws)
            monkeypatch.setattr(regeln.random, "SystemRandom", lambda: FesteWuerfel(8, 1, 10, 3))  # Gruppe beginnt
            t.c.post("/api/kampf/gegner", json={"name": "Ganger", "lp": 4, "rk": 10, "angriff": 1})
            assert t.c.post("/api/kampf", json={"aktion": "beginnen"}).status_code == 204
            k = t.c.app.state.kampf
            assert k.stand()["am_zug"] == "gruppe"
            with t.als("Mira").websocket_connect("/live") as mira_ws:
                mira_ws.receive_json()
                assert t.c.post("/api/runde", json={"fertig": True}).status_code == 204  # Mira ist die einzige
                bis_bereit(sl_ws)
        verlauf = [v["text"] for v in t.c.get("/api/kampagne").json()["verlauf"]]
        assert "Runde 1: Die Gegner sind am Zug." in verlauf and "Der Ganger feuert!" in verlauf
        assert any(v.startswith("Würfelergebnis – Ganger, Angriff auf Kira") for v in verlauf)
        assert (k.stand()["am_zug"], k.stand()["runde"]) == ("gruppe", 2)  # Angriff erledigt → wieder die Gruppe
        assert t.c.app.state.speicher.holen(kira["id"])  # Figur unversehrt vorhanden


def test_zug_beenden_waehrend_gegner_am_zug_laesst_sie_handeln(runde_tisch, monkeypatch):
    from dicetogether import regeln
    from test_kampf import FesteWuerfel
    t, modell = runde_tisch("Die Nacht beginnt.", "Der Ganger lauert hinter dem Container.")
    with t.c:
        t.als("Mira").post("/api/charaktere", json={"name": "Kira"}, headers=SPIELER)
        with t.als("Alex").websocket_connect("/live") as sl_ws:
            sl_ws.receive_json()
            t.c.post("/api/spielleitung")
            bis_bereit(sl_ws)
            monkeypatch.setattr(regeln.random, "SystemRandom", lambda: FesteWuerfel(1, 8))  # Gegner beginnen
            t.c.post("/api/kampf/gegner", json={"name": "Ganger", "lp": 4, "rk": 10, "angriff": 1})
            t.c.post("/api/kampf", json={"aktion": "beginnen"})
            k = t.c.app.state.kampf
            assert k.stand()["am_zug"] == "gegner"
            with t.als("Mira").websocket_connect("/live") as mira_ws:
                mira_ws.receive_json()
                assert t.c.post("/api/runde", json={"fertig": True}).status_code == 204
                bis_bereit(sl_ws)
        assert len(modell.anfragen) == 2
        assert (k.stand()["am_zug"], k.stand()["runde"]) == ("gruppe", 1)  # Gegnerzug erzählt (ohne Angriff)


def test_kampfbeginn_setzt_zug_beenden_zurueck_und_weiter_gibt_an_gegner(runde_tisch, monkeypatch):
    from dicetogether import regeln
    from test_kampf import FesteWuerfel
    t, modell = runde_tisch("Die Nacht beginnt.", "Der Ganger duckt sich weg.")
    with t.c:
        t.als("Mira").post("/api/charaktere", json={"name": "Kira"}, headers=SPIELER)
        t.als("Tom").post("/api/charaktere", json={"name": "Rex"}, headers=SPIELER)
        with t.als("Alex").websocket_connect("/live") as sl_ws:
            sl_ws.receive_json()
            t.c.post("/api/spielleitung")
            bis_bereit(sl_ws)
            with t.als("Mira").websocket_connect("/live") as mira_ws, t.als("Tom").websocket_connect("/live") as tom_ws:
                mira_ws.receive_json()
                tom_ws.receive_json()
                t.als("Mira").post("/api/runde", json={"fertig": True})  # noch vor dem Kampf
                monkeypatch.setattr(regeln.random, "SystemRandom", lambda: FesteWuerfel(8, 1))  # Gruppe beginnt
                t.als("Alex").post("/api/kampf/gegner", json={"name": "Ganger", "lp": 4, "rk": 10, "angriff": 1})
                t.c.post("/api/kampf", json={"aktion": "beginnen"})
                k = t.c.app.state.kampf
                t.als("Tom").post("/api/runde", json={"fertig": True})  # Mira zählt nicht mehr → niemand zieht weiter
                assert k.stand()["am_zug"] == "gruppe" and len(modell.anfragen) == 1
                assert t.als("Alex").post("/api/spielleitung", json={"zug_ende": True}).status_code == 202
                bis_bereit(sl_ws)
        assert len(modell.anfragen) == 2
        assert (k.stand()["am_zug"], k.stand()["runde"]) == ("gruppe", 2)  # Gegnerzug erzählt


def test_weiter_nicht_warten_wartet_auf_die_laufende_antwort(runde_tisch, monkeypatch):
    """Schreibt die KI noch, gibt „Weiter – nicht warten“ den Zug nicht mitten in der Antwort an die Gegner."""
    from dicetogether import regeln
    from dicetogether.spielleiter import Spielleiter
    from test_kampf import FesteWuerfel
    t, modell = runde_tisch("Die Nacht beginnt.")
    with t.c:
        t.als("Tom").post("/api/charaktere", json={"name": "Rex"}, headers=SPIELER)
        monkeypatch.setattr(regeln.random, "SystemRandom", lambda: FesteWuerfel(8, 1))  # Gruppe beginnt
        t.als("Alex").post("/api/kampf/gegner", json={"name": "Ganger", "lp": 4, "rk": 10, "angriff": 1})
        t.c.post("/api/kampf", json={"aktion": "beginnen"})
        k = t.c.app.state.kampf
        assert k.stand()["am_zug"] == "gruppe"
        monkeypatch.setattr(Spielleiter, "beschaeftigt", property(lambda self: True))
        assert t.c.post("/api/spielleitung", json={"zug_ende": True}).status_code == 409
        assert k.stand()["am_zug"] == "gruppe" and not modell.anfragen


def test_spielleitung_spielt_mit_eigenem_spielerkonto_mit(runde_tisch):
    """Wer leitet und mitspielt, nimmt ein zweites Konto: dessen Figur zählt in der Runde, die Spielleitung nicht."""
    t, modell = runde_tisch("Die Nacht beginnt.", "Alle bereit.")
    with t.c:
        t.als("Alex").post("/api/charaktere", json={"name": "NSC Wache"}, headers=SPIELER)  # Bögen der Spielleitung zählen nicht
        t.als("Tom").post("/api/charaktere", json={"name": "Vex"}, headers=SPIELER)
        with t.als("Alex").websocket_connect("/live") as sl_ws, t.als("Tom").websocket_connect("/live") as tom_ws:
            sl_ws.receive_json()
            assert [d["name"] for d in tom_ws.receive_json()["runde"]["dabei"]] == ["Tom"]
            t.als("Alex").post("/api/spielleitung")
            bis_bereit(sl_ws)
            t.als("Tom").post("/api/runde", json={"fertig": True})
            bis_bereit(sl_ws)
        assert len(modell.anfragen) == 2


def test_ohne_gruppenrunde_antwortet_die_ki_sofort(runde_tisch):
    t, modell = runde_tisch("Los geht's.", "Sofort.")
    with t.c:
        kira = t.als("Mira").post("/api/charaktere", json={"name": "Kira"}, headers=SPIELER).json()
        t.als("Alex").put("/api/einstellungen", json={"runde": False})
        with t.c.websocket_connect("/live") as ws:
            ws.receive_json()
            t.c.post("/api/spielleitung")
            bis_bereit(ws)
            t.als("Mira").post("/api/erzaehlung", json={"charakter_id": kira["id"], "text": "Ich renne.", "antworten": True}, headers=SPIELER)
            bis_bereit(ws)
        assert len(modell.anfragen) == 2


def test_regieanweisung_und_geheimer_plan(runde_tisch):
    t, modell = runde_tisch("Ein Drache aus Chrom landet.")
    with t.c:
        sl = t.als("Alex")
        kopf = sl.put("/api/kampagne", json={"regie": "Lass einen Chromdrachen auftauchen.",
                                             "plan": "Yuki Tanaka steckt hinter allem."}).json()
        assert kopf["regie"] and kopf["plan"]
        with sl.websocket_connect("/live") as ws:
            ws.receive_json()
            sl.post("/api/spielleitung")
            gelesen = bis_bereit(ws)
        system, letzte = modell.anfragen[0][0]["content"], modell.anfragen[0][-1]["content"]
        assert "Geheimer Plan" in system and "Yuki Tanaka" in system
        assert "Regieanweisung" in letzte and "Chromdrachen" in letzte
        # nach der Antwort ist die einmalige Anweisung verbraucht, der Plan bleibt
        assert sl.get("/api/kampagne").json()["regie"] == "" and sl.get("/api/kampagne").json()["plan"]
        assert any(n["typ"] == "kampagne" and n["kampagne"]["regie"] == "" for n in gelesen)
        # Spieler sehen weder Plan noch Anweisung
        zustand = t.als("Mira").get("/api/zustand").json()
        assert "plan" not in zustand["kampagne"] and "regie" not in zustand["kampagne"]


def test_freigabe_entwurf_senden_aendern_verwerfen(runde_tisch):
    t, modell = runde_tisch("Entwurf eins.\n[FAKT Alt]", "Entwurf zwei.", "Entwurf drei.")
    with t.c:
        t.als("Mira").post("/api/charaktere", json={"name": "Kira"}, headers=SPIELER)
        sl = t.als("Alex")
        sl.put("/api/einstellungen", json={"freigabe": True})
        with t.als("Mira").websocket_connect("/live") as mira_ws, t.als("Alex").websocket_connect("/live") as ws:
            mira_ws.receive_json()
            ws.receive_json()
            sl.post("/api/spielleitung")
            entwurf = bis(ws, "sl_entwurf", lambda n: n["fertig"])[-1]
            assert entwurf["roh"] == "Entwurf eins.\n[FAKT Alt]"
            assert sl.get("/api/zustand").json()["entwurf"]["roh"] == entwurf["roh"]
            assert t.als("Mira").get("/api/zustand").json()["entwurf"] is None
            assert verlauf_rollen(sl) == ["spielleitung"]  # nur der Platzhalter „…“
            # die Spielleitung ändert den Text und die Steuerzeile
            r = t.als("Alex").post("/api/spielleitung/entwurf", json={"aktion": "senden", "roh": "Geändert.\n[FAKT Neu]"})
            assert r.status_code == 204
            bis_bereit(ws)
            k = sl.get("/api/kampagne").json()
            assert k["verlauf"][-1]["text"] == "Geändert." and k["fakten"] == ["Neu"]
            # „neu“ schreibt sofort eine neue Fassung, „verwerfen“ lässt alles beim Alten
            sl.post("/api/spielleitung")
            bis(ws, "sl_entwurf", lambda n: n["fertig"])
            sl.post("/api/spielleitung/entwurf", json={"aktion": "neu"})
            assert bis(ws, "sl_entwurf", lambda n: n["fertig"])[-1]["roh"] == "Entwurf drei."
            sl.post("/api/spielleitung/entwurf", json={"aktion": "verwerfen"})
            bis_bereit(ws)
            assert [v["text"] for v in sl.get("/api/kampagne").json()["verlauf"]] == ["Geändert."]
            assert sl.post("/api/spielleitung/entwurf", json={"aktion": "senden"}).status_code == 400  # nichts offen
            sl.put("/api/einstellungen", json={"freigabe": False})
            # die Spieler haben keinen Entwurf gesehen – nur die fertige Antwort
            mira_ws.close()
        assert t.als("Mira").post("/api/spielleitung/entwurf", json={"aktion": "senden"}).status_code == 403


def test_spieler_sieht_keine_entwuerfe(runde_tisch):
    t, _ = runde_tisch("Geheimer Entwurf.")
    with t.c:
        t.als("Alex").put("/api/einstellungen", json={"freigabe": True})
        with t.als("Mira").websocket_connect("/live") as mira_ws, t.als("Alex").websocket_connect("/live") as ws:
            mira_ws.receive_json()
            ws.receive_json()
            t.c.post("/api/spielleitung")
            bis(ws, "sl_entwurf", lambda n: n["fertig"])
            t.c.post("/api/spielleitung/entwurf", json={"aktion": "senden"})
            bis_bereit(ws)
            gesehen = bis(mira_ws, "sl_status", lambda n: n["status"] == "bereit")
        assert not any(n["typ"] in ("sl_entwurf", "sl_text") for n in gesehen)
        assert any(n["typ"] == "sl_nachricht" and n["nachricht"]["text"] == "Geheimer Entwurf." for n in gesehen)


def test_antwort_nachtraeglich_korrigieren(runde_tisch):
    t, _ = runde_tisch("Der Regen fällt auf Neo-Hamburg.")
    with t.c:
        sl = t.als("Alex")
        with sl.websocket_connect("/live") as ws:
            ws.receive_json()
            sl.post("/api/spielleitung")
            bis_bereit(ws)
            nid = sl.get("/api/kampagne").json()["verlauf"][-1]["id"]
            r = sl.put(f"/api/erzaehlung/{nid}", json={"text": "Der Regen fällt auf Night City."})
            assert r.status_code == 200
            assert bis(ws, "erzaehlung")[-1]["nachricht"]["text"] == "Der Regen fällt auf Night City."
        assert sl.put(f"/api/erzaehlung/{nid}", json={"text": " "}).status_code == 400
        assert sl.put("/api/erzaehlung/gibtsnicht", json={"text": "x"}).status_code == 400
        kira = t.als("Mira").post("/api/charaktere", json={"name": "Kira"}, headers=SPIELER).json()
        spieler = t.c.post("/api/erzaehlung", json={"charakter_id": kira["id"], "text": "Ich gehe."}, headers=SPIELER).json()
        assert t.c.put(f"/api/erzaehlung/{nid}", json={"text": "Mein Text"}).status_code == 403
        assert t.als("Alex").put(f"/api/erzaehlung/{spieler['id']}", json={"text": "x"}).status_code == 400


def test_kurz_weg_haelt_die_runde_nicht_an(runde_tisch):
    """Seite neu laden oder Handy gesperrt: innerhalb der Gnadenfrist zählt der Spieler weiter mit."""
    import time
    t, modell = runde_tisch("Start.", trennen_pause=1.0)
    with t.c:
        t.als("Mira").post("/api/charaktere", json={"name": "Kira"}, headers=SPIELER)
        t.als("Tom").post("/api/charaktere", json={"name": "Rex"}, headers=SPIELER)
        with t.als("Alex").websocket_connect("/live") as sl_ws:
            sl_ws.receive_json()
            t.c.post("/api/spielleitung")
            bis_bereit(sl_ws)
            with t.als("Mira").websocket_connect("/live") as mira_ws:
                mira_ws.receive_json()
                with t.als("Tom").websocket_connect("/live") as tom_ws:
                    tom_ws.receive_json()
                    t.als("Mira").post("/api/runde", json={"fertig": True})
                with t.als("Tom").websocket_connect("/live") as tom_ws:  # gleich wieder da
                    tom_ws.receive_json()
                    time.sleep(1.5)
                    assert len(modell.anfragen) == 1  # die KI hat nicht ohne Tom weitergemacht
                    # Gruppenrunde aus: „fertig“ gibt es dann nicht, und alte Haken verfallen beim Umschalten
                    t.als("Alex").put("/api/einstellungen", json={"runde": False})
                    assert t.als("Mira").post("/api/runde", json={"fertig": True}).status_code == 400
                    t.als("Alex").put("/api/einstellungen", json={"runde": True})
                    zustand = t.als("Mira").get("/api/zustand").json()
                    assert not any(d["fertig"] for d in zustand["runde"]["dabei"])


def test_freigabe_neu_beim_neu_erzaehlen_ersetzt_die_alte_antwort(runde_tisch):
    t, modell = runde_tisch("Alt.", "Entwurf A.", "Entwurf B.", "Ohne Prüfung.")
    with t.c:
        sl = t.als("Alex")
        with sl.websocket_connect("/live") as ws:
            ws.receive_json()
            sl.post("/api/spielleitung")
            bis_bereit(ws)
            sl.put("/api/einstellungen", json={"freigabe": True})
            sl.post("/api/spielleitung", json={"neu": True})
            bis(ws, "sl_entwurf", lambda n: n["fertig"])
            sl.post("/api/spielleitung/entwurf", json={"aktion": "neu"})
            bis(ws, "sl_entwurf", lambda n: n["fertig"] and n["roh"] == "Entwurf B.")
            sl.post("/api/spielleitung/entwurf", json={"aktion": "senden"})
            bis_bereit(ws)
            assert [v["text"] for v in sl.get("/api/kampagne").json()["verlauf"]] == ["Entwurf B."]
            # Prüfen ausschalten gibt einen wartenden Entwurf frei, statt den Tisch zu blockieren
            sl.post("/api/spielleitung")
            bis(ws, "sl_entwurf", lambda n: n["fertig"])
            sl.put("/api/einstellungen", json={"freigabe": False})
            bis_bereit(ws)
            assert [v["text"] for v in sl.get("/api/kampagne").json()["verlauf"]] == ["Entwurf B.", "Ohne Prüfung."]


def test_freigabe_neu_nach_spielerbeitrag_antwortet_dahinter(runde_tisch):
    """„Neu schreiben“, nachdem jemand geschrieben hat: die neue Antwort kommt hinter den Beitrag und kennt ihn."""
    t, modell = runde_tisch("Start.", "Entwurf A.", "Frisch.")
    with t.c:
        kira = t.als("Mira").post("/api/charaktere", json={"name": "Kira"}, headers=SPIELER).json()
        sl = t.als("Alex")
        sl.put("/api/einstellungen", json={"runde": False})
        with sl.websocket_connect("/live") as ws:
            ws.receive_json()
            sl.post("/api/spielleitung")
            bis_bereit(ws)
            sl.put("/api/einstellungen", json={"freigabe": True})
            sl.post("/api/spielleitung")
            bis(ws, "sl_entwurf", lambda n: n["fertig"])
            t.als("Mira").post("/api/erzaehlung", json={"charakter_id": kira["id"], "text": "Ich ziehe die Waffe.",
                                                        "antworten": True}, headers=SPIELER)
            t.als("Alex").post("/api/spielleitung/entwurf", json={"aktion": "neu"})
            bis(ws, "sl_entwurf", lambda n: n["fertig"] and n["roh"] == "Frisch.")
            t.c.post("/api/spielleitung/entwurf", json={"aktion": "senden"})
            bis_bereit(ws)
        verlauf = t.c.get("/api/kampagne").json()["verlauf"]
        assert [(v["rolle"], v["text"]) for v in verlauf][-2:] == [("spieler", "Ich ziehe die Waffe."),
                                                                    ("spielleitung", "Frisch.")]
        assert "Ich ziehe die Waffe." in str(modell.anfragen[-1])
        assert len(modell.anfragen) == 3  # Miras Bitte um Antwort ist damit erfüllt – keine zusätzliche Antwort


class ScheinDiktat(Diktat):
    def __init__(self):
        super().__init__(Path("."))
        self.hinweise = []

    def _umschreiben(self, audio, hinweis, sprache):
        self.hinweise.append(hinweis)
        return "Ich schleiche zum Tor."


def test_diktat_api(runde_tisch):
    t, _ = runde_tisch(diktat=ScheinDiktat())
    with t.c:
        t.als("Mira").post("/api/charaktere", json={"name": "Kira"}, headers=SPIELER)
        r = t.c.post("/api/diktat", content=b"x" * 5000, headers={"Content-Type": "audio/webm;codecs=opus"})
        assert r.status_code == 200 and r.json() == {"text": "Ich schleiche zum Tor."}
        assert "Kira" in t.c.app.state.diktat.hinweise[0]  # Namen der Figuren helfen bei der Schreibweise
        assert t.c.post("/api/diktat", content=b"x" * 5000, headers={"Content-Type": "text/plain"}).status_code == 400
        assert t.c.post("/api/diktat", content=b"x" * 10, headers={"Content-Type": "audio/webm"}).status_code == 400
        zu_lang = t.c.post("/api/diktat", content=b"x" * (4 * 1024 * 1024 + 10), headers={"Content-Type": "audio/webm"})
        assert zu_lang.status_code == 413
        assert t.c.get("/api/zustand").json()["einstellungen"]["diktat_verfuegbar"] is True


def test_diktat_aus(runde_tisch):
    t, _ = runde_tisch(diktat=Diktat(None))
    with t.c:
        t.als("Mira")
        r = t.c.post("/api/diktat", content=b"x" * 5000, headers={"Content-Type": "audio/webm"})
        assert r.status_code == 404
        assert t.c.get("/api/zustand").json()["einstellungen"]["diktat_verfuegbar"] is False


@pytest.mark.skipif(not (os.environ.get("DICETOGETHER_DIKTAT") and os.environ.get("DICETOGETHER_STIMME")
                         and Path(os.environ.get("DICETOGETHER_DIKTAT", "-")).is_dir()),
                    reason="Whisper-Modell und Stimme nur im Container")
def test_diktat_echt_mit_piper_stimme():
    """Ende zu Ende ohne Mikrofon: Piper spricht einen Satz, Whisper schreibt ihn wieder auf."""
    from dicetogether.stimme import Stimme
    wav = asyncio.run(Stimme(Path(os.environ["DICETOGETHER_STIMME"])).vertonen("Kira schleicht durch das dunkle Lagerhaus."))
    text = asyncio.run(Diktat(Path(os.environ["DICETOGETHER_DIKTAT"]), threads=4).umschreiben(wav, "Figuren: Kira."))
    # Piper spricht jedes Mal etwas anders (Zufall in der Betonung) – kurze Namen hört Whisper nicht immer gleich
    # („schleicht“ wird manchmal zu „schlägt“ – geprüft wird, dass der Satz ankommt, nicht jedes Wort)
    assert "lagerhaus" in text.lower(), text
