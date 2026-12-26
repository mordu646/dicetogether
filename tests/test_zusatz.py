"""Zusatzregeln (module.py): die Grundregel „Hitze“ – Schalter, KI-Text, Steuerzeilen und der Ablauf am Tisch."""
from starlette.testclient import TestClient

from dicetogether import module as zusatz, regelwerk as rw, spielleiter as sl
from dicetogether.speicher import neuer_charakter

from conftest import SPIELER, anmelden
from test_spielleiter import ScheinModell, bis_bereit


def figur(name="Kira", **mehr):
    c = neuer_charakter(name)
    c["id"] = name.lower()
    c.update(mehr)
    return c


def test_module_standard_und_bereinigen():
    assert zusatz.aktiv(None) == {"hitze"}
    assert zusatz.module_bereinigen({"hitze": 0, "quatsch": True}) == {"hitze": False}
    assert zusatz.aktiv({"hitze": False}) == frozenset()


def test_ki_text_und_steuerzeilen():
    kopf = {**sl.leere_kampagne("k", "Test"), "hitze": 5}
    assert "[HITZE +Zahl | Anlass]" in sl.system_bauen(kopf)
    assert "[HITZE" not in sl.system_bauen({**kopf, "module": {"hitze": False}})
    assert "## Hitze der Gruppe\n5" in sl.stand_bauen(kopf, [figur()], {})
    erg = sl.auswerten("Sirenen.\n[HITZE +3 | Polizist getötet]\n[HITZE -1]", [figur()])
    assert erg["inventar"] == [{"befehl": "hitze", "figur": "", "um": 3, "grund": "Polizist getötet"},
                               {"befehl": "hitze", "figur": "", "um": -1, "grund": ""}]


def test_cyberware_kaufen_zum_listenpreis(app_bauen):
    with TestClient(app_bauen(pdf_pause=60)) as c:
        anmelden(c, "Mira", "spieler", "spielen123")
        kira = c.post("/api/charaktere", json={"name": "Kira"}, headers=SPIELER).json()
        c.app.state.speicher.aendern_mehrere(kira["id"], {"geld": 100_000})
        r = c.post(f"/api/charaktere/{kira['id']}/gegenstand", json={"key": "gunlink", "kaufen": True}, headers=SPIELER)
        assert r.status_code == 204, r.text
        k = c.app.state.speicher.holen(kira["id"])
        assert k["geld"] == 100_000 - rw.CYBER_NACH_KEY["gunlink"]["preis"]
        assert k["cyberware"][-1]["name"] == rw.CYBER_NACH_KEY["gunlink"]["name"]


def test_ablauf_am_tisch(app_bauen):
    modell = ScheinModell("Die Polizei rückt an.\n[HITZE +3 | Polizist getötet]", "Weiter.\n[HITZE +3 | Polizist getötet]")
    with TestClient(app_bauen(pdf_pause=60, llm=modell)) as c:
        anmelden(c, "Mira", "spieler", "spielen123")
        kira = c.post("/api/charaktere", json={"name": "Kira"}, headers=SPIELER).json()
        c.app.state.speicher.aendern_mehrere(kira["id"], {"geld": 100_000})  # für die Strafe
        assert c.put("/api/kampagne/module", json={"hitze": False}).status_code == 403  # nur Spielleitung
        anmelden(c)
        # Hitze: Knopf und KI (die Wiederholung in der nächsten Antwort bucht nicht doppelt)
        assert c.post("/api/hitze", json={"um": 2, "grund": "Test"}).json()["text"].startswith("🔥 Hitze 0 → 2")
        with c.websocket_connect("/live") as ws:
            ws.receive_json()
            c.post("/api/spielleitung")
            bis_bereit(ws)
            assert c.app.state.kampagne.hitze == 5
            c.post("/api/spielleitung")
            bis_bereit(ws)
            assert c.app.state.kampagne.hitze == 5
        r = c.post("/api/hitze/strafe", json={"charakter_id": kira["id"]})
        assert r.status_code == 400 and "1 bis 3" in r.json()["fehler"]
        c.post("/api/hitze", json={"um": -3})
        r = c.post("/api/hitze/strafe", json={"charakter_id": kira["id"]})
        assert r.status_code == 200 and c.app.state.kampagne.hitze == 1
        # ausgeschaltet: keine Hitze-Knöpfe mehr
        z = c.put("/api/kampagne/module", json={"hitze": False}).json()
        assert z["module"] == {"hitze": False}
        assert c.post("/api/hitze", json={"um": 1}).status_code == 400
        # neue Kampagne: Schalter bleiben, Hitze beginnt bei 0
        c.post("/api/kampagne/neu", json={"name": "Zwei", "archivieren": False})
        assert c.app.state.kampagne.hitze == 0 and "hitze" not in c.app.state.kampagne.module


def test_hitze_zahl_steht_am_anfang():
    erg = sl.auswerten("[HITZE +100 | Unsinn]\n[HITZE −2 | 3 Zeugen bestochen]", [figur()])
    assert erg["inventar"] == [{"befehl": "hitze", "figur": "", "um": -2, "grund": "3 Zeugen bestochen"}]


def test_neues_abenteuer_meldet_hitze_zurueckgesetzt(app_bauen):
    with TestClient(app_bauen(pdf_pause=60)) as c:
        anmelden(c)
        assert c.post("/api/hitze", json={"um": 7}).status_code == 200
        with c.websocket_connect("/live") as ws:
            assert ws.receive_json()["zusatz"]["hitze"] == 7
            assert c.post("/api/kampagne/neu", json={"name": "Teil 2"}).status_code == 201
            while (n := ws.receive_json())["typ"] != "zusatz":
                assert n["typ"] != "archiv"  # kommt danach – ohne die Meldung hinge der Test sonst
            assert n["zusatz"]["hitze"] == 0
