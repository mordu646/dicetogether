"""Spielleitung und Spieler getrennt: die Spielleitung leitet und berichtigt, handelt aber nie für Figuren; ein
Spielleitungs-Konto spielt in einem eigenen Tab (Modus „spieler“) mit."""
import pytest
from starlette.testclient import TestClient

from conftest import SPIELER, anmelden

NUR_SL = {"X-Modus": "sl"}


@pytest.fixture
def tisch(app_bauen):
    """(Spielleitung Alex, Spielerin Mira mit ihrer Figur Kira)"""
    app = app_bauen(pdf_pause=60)
    with TestClient(app) as sl:
        mira = TestClient(app)  # zweiter Browser (eigene Cookies) – der App-Start läuft schon über `sl`
        anmelden(sl)
        anmelden(mira, "Mira", "spieler", "spielen123")
        kira = mira.post("/api/charaktere", json={"name": "Kira"}).json()
        yield sl, mira, kira


def test_modus_je_tab(tisch):
    sl, mira, _ = tisch
    ich = sl.get("/api/anmeldung").json()["ich"]
    assert (ich["name"], ich["rolle"], ich["sl_konto"]) == ("Alex", "sl", True)
    assert sl.get("/api/anmeldung", headers=SPIELER).json()["ich"]["rolle"] == "spieler"
    assert sl.put("/api/szene", json={"titel": "x"}, headers=SPIELER).status_code == 403  # mitspielen = kein Leiten
    assert sl.put("/api/szene", json={"titel": "x"}, headers=NUR_SL).status_code == 200
    # ein Spielerkonto wird durch die Kopfzeile nicht zur Spielleitung
    assert mira.put("/api/szene", json={"titel": "x"}, headers=NUR_SL).status_code == 403
    assert "sl_konto" not in mira.get("/api/anmeldung", headers=NUR_SL).json()["ich"]


def test_spielleitung_handelt_nicht_fuer_figuren(tisch):
    sl, _, kira = tisch
    cid = kira["id"]
    assert sl.post("/api/charaktere", json={"name": "NSC"}).status_code == 403
    assert sl.post("/api/erschaffung/wurf", json={"art": "attribute"}).status_code == 403
    assert sl.post("/api/wuerfe", json={"art": "probe", "charakter_id": cid, "fertigkeit": "schiessen"}).status_code == 403
    assert sl.post("/api/erzaehlung", json={"charakter_id": cid, "text": "Ich bin Kira."}).status_code == 403
    assert sl.post(f"/api/charaktere/{cid}/benutzen", json={"name": "Medkit"}).status_code == 403
    assert sl.post(f"/api/charaktere/{cid}/gegenstand", json={"key": "schwere_pistole", "kaufen": True}).status_code == 403
    # was sie darf: Würfe ohne Figur (Nebenfiguren), offene Anweisung an die KI, berichtigen und schenken
    assert sl.post("/api/wuerfe", json={"art": "frei", "formel": "1W20", "titel": "Wache"}).status_code == 201
    assert sl.post("/api/erzaehlung", json={"text": "Bitte kürzer erzählen."}).json()["name"] == "Tisch"
    assert sl.patch(f"/api/charaktere/{cid}", json={"pfad": "attribute.ges", "wert": 16}).status_code == 204
    assert sl.post(f"/api/charaktere/{cid}/gegenstand", json={"key": "schwere_pistole"}).status_code == 204
    k = sl.app.state.speicher.holen(cid)
    assert k["attribute"]["ges"] == 16 and any(w["name"] for w in k["waffen"])


def test_spieler_handelt_nur_mit_eigener_figur(tisch):
    sl, mira, kira = tisch
    for daten in ({"art": "probe", "fertigkeit": "schiessen"}, {"art": "rettung", "rettung": "glueck"}, {"art": "frei", "formel": "1W20"}):
        r = mira.post("/api/wuerfe", json={"charakter_id": kira["id"], **daten})  # gewürfelt wird nur, was verlangt ist
        assert r.status_code == 403 and "verlangt" in r.json()["fehler"]
    assert mira.patch(f"/api/charaktere/{kira['id']}", json={"pfad": "attribute.ges", "wert": 18}).status_code == 403
    # das Spielleitungs-Konto spielt im eigenen Tab mit seiner eigenen Figur – nicht mit Kira
    nova = sl.post("/api/charaktere", json={"name": "Nova"}, headers=SPIELER).json()
    assert sl.post("/api/erzaehlung", json={"charakter_id": nova["id"], "text": "Hallo."}, headers=SPIELER).status_code == 201
    assert sl.post("/api/erzaehlung", json={"charakter_id": kira["id"], "text": "x"}, headers=SPIELER).status_code == 403
    assert sl.post("/api/erzaehlung", json={"text": "Tisch?"}, headers=SPIELER).status_code == 400  # Tisch nur als Spielleitung


def test_live_verbindung_im_spieler_tab_ohne_geheimnisse(tisch):
    sl, _, _ = tisch
    with sl.websocket_connect("/live?modus=spieler") as ws:
        z = ws.receive_json()
        assert z["ich"]["rolle"] == "spieler" and z["gedaechtnis"] is None and z["entwurf"] is None
    with sl.websocket_connect("/live") as ws:
        assert ws.receive_json()["ich"]["rolle"] == "sl"
