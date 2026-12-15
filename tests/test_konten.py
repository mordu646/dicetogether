"""Tests für Anmeldung, Rollen und Rechte."""
import time

import pytest
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from dicetogether.konten import Konten
from dicetogether.speicher import Ungueltig

from conftest import SPIELER, anmelden


@pytest.fixture
def app(app_bauen):
    return app_bauen(pdf_pause=60)


# ---------------------------------------------------------------- Konten (ohne Server)

def test_konten_passwort_sitzung_und_version(tmp_path):
    k = Konten(tmp_path)
    assert k.einrichtungscode and (tmp_path / "einrichtung.txt").read_text().strip() == k.einrichtungscode
    with pytest.raises(Ungueltig):
        k.einrichten("falsch", "Alex", "geheim123")
    sl = k.einrichten(k.einrichtungscode, "Alex", "geheim123")
    assert sl["rolle"] == "sl" and not (tmp_path / "einrichtung.txt").exists()
    with pytest.raises(Ungueltig):
        k.einrichten("egal", "Zweiter", "geheim123")  # nur einmal
    with pytest.raises(Ungueltig):
        k.anlegen("alex", "geheim123")  # Name schon vergeben (Groß/klein egal)
    with pytest.raises(Ungueltig):
        k.anlegen("Mira", "kurz")
    mira = k.anlegen("Mira", "spielen123")
    assert k.pruefen(" mira ", "spielen123") == mira and k.pruefen("Mira", "falsch!!") is None
    assert k.pruefen("Niemand", "spielen123") is None
    sitzung = k.sitzung_ausstellen(mira["id"])
    assert k.sitzung_pruefen(sitzung) == mira
    assert k.sitzung_pruefen(sitzung[:-1] + ("0" if sitzung[-1] != "0" else "1")) is None  # Signatur kaputt
    k.passwort_setzen(mira["id"], "neuespasswort")
    assert k.sitzung_pruefen(sitzung) is None  # alte Sitzungen sind abgemeldet
    neu = Konten(tmp_path)  # von Platte: Geheimnis und Konten bleiben
    assert neu.einrichtungscode is None and neu.pruefen("Mira", "neuespasswort")
    with pytest.raises(Ungueltig):
        neu.loeschen(sl["id"])  # der Inhaber (und damit die letzte Spielleitung) bleibt


def test_abgelaufene_sitzung(tmp_path, monkeypatch):
    k = Konten(tmp_path)
    sl = k.einrichten(k.einrichtungscode, "Alex", "geheim123")
    sitzung = k.sitzung_ausstellen(sl["id"])
    monkeypatch.setattr(time, "time", lambda: 10**11)
    assert k.sitzung_pruefen(sitzung) is None


# ---------------------------------------------------------------- Anmeldung über den Server

def test_ohne_anmeldung_kein_zugang_und_einrichtung(app, tmp_path):
    with TestClient(app) as c:
        r = c.get("/", follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"] == "/einrichten"
        assert c.get("/api/zustand").status_code == 401
        r = c.get("/statisch/tisch.css")
        assert r.status_code == 200 and r.headers["cache-control"] == "no-cache"  # nach Updates sofort neuer Stand
        with pytest.raises(WebSocketDisconnect):
            with c.websocket_connect("/live") as ws:
                ws.receive_json()
        assert c.get("/api/anmeldung").json() == {"eingerichtet": False, "ich": None}
        code = (tmp_path / "einrichtung.txt").read_text().strip()
        assert c.post("/api/anmeldung/einrichten", json={"code": "falsch", "name": "L", "passwort": "geheim123"}).status_code == 400
        r = c.post("/api/anmeldung/einrichten", json={"code": code, "name": "Alex", "passwort": "geheim123"})
        assert r.status_code == 201 and r.json()["rolle"] == "sl"
        assert c.get("/").status_code == 200 and c.get("/api/zustand").json()["ich"]["name"] == "Alex"
        assert c.post("/api/anmeldung/einrichten", json={"code": code, "name": "X", "passwort": "geheim123"}).status_code == 400
        assert c.delete("/api/anmeldung").status_code == 204
        r = c.get("/", follow_redirects=False)
        assert r.headers["location"] == "/anmelden"


def test_fehlversuche_werden_gebremst(app):
    with TestClient(app) as c:
        anmelden(c)
        c.delete("/api/anmeldung")
        for _ in range(5):
            assert c.post("/api/anmeldung", json={"name": "Alex", "passwort": "falsch123"}).status_code == 401
        assert c.post("/api/anmeldung", json={"name": "Alex", "passwort": "geheim123"}).status_code == 429
        # andere Namen hinter derselben Adresse (Reverse-Vex) sind nicht mitgesperrt; Erfolg setzt zurück
        c.app.state.konten.anlegen("Mira", "spielen123")
        assert c.post("/api/anmeldung", json={"name": "Mira", "passwort": "falsch123"}).status_code == 401
        assert c.post("/api/anmeldung", json={"name": "mira", "passwort": "spielen123"}).status_code == 200
        for _ in range(4):
            c.post("/api/anmeldung", json={"name": "Mira", "passwort": "falsch123"})
        assert c.post("/api/anmeldung", json={"name": "Mira", "passwort": "spielen123"}).status_code == 200


def test_json_pflicht_und_fremde_seiten(app):
    with TestClient(app) as c:
        anmelden(c)
        r = c.post("/api/charaktere", content=b'{"name": "x"}', headers={"content-type": "text/plain", **SPIELER})
        assert r.status_code == 400  # Formular einer fremden Seite
        for herkunft in ("same-site", "cross-site"):  # auch ohne Inhalt, z. B. die Erzählung leeren
            assert c.delete("/api/erzaehlung", headers={"sec-fetch-site": herkunft}).status_code == 403
        assert c.get("/api/zustand", headers={"sec-fetch-site": "cross-site"}).status_code == 200
        assert c.delete("/api/erzaehlung", headers={"sec-fetch-site": "same-origin"}).status_code != 403


@pytest.fixture
def runde(app):
    """Spielleitung + Spielerin Mira, jede in ihrem eigenen Browser."""
    with TestClient(app) as sl, TestClient(app) as mira:
        anmelden(sl)
        r = sl.post("/api/konten", json={"name": "Mira", "passwort": "spielen123"})
        assert r.status_code == 201
        anmelden(mira, "Mira", passwort="spielen123")
        yield sl, mira, r.json()


def test_spieler_bearbeitet_nur_eigene_figuren(runde):
    sl, mira, mira_konto = runde
    npc = sl.post("/api/charaktere", json={"name": "Mama Vargas"}, headers=SPIELER).json()
    eigene = mira.post("/api/charaktere", json={"name": "Mira"}, headers=SPIELER).json()
    assert eigene["besitzer"] == mira_konto["id"]
    assert mira.patch(f"/api/charaktere/{eigene['id']}", json={"pfad": "lp.aktuell", "wert": 2}).status_code == 204
    assert mira.patch(f"/api/charaktere/{npc['id']}", json={"pfad": "lp.aktuell", "wert": 0}).status_code == 403
    assert mira.patch(f"/api/charaktere/{eigene['id']}", json={"pfad": "besitzer", "wert": "x"}).status_code == 400
    assert mira.delete(f"/api/charaktere/{npc['id']}").status_code == 403
    assert mira.get(f"/api/charaktere/{npc['id']}/pdf").status_code == 403
    assert mira.patch(f"/api/charaktere/{eigene['id']}", json={"pfad": "waffen.0.name", "wert": "Messer"}).status_code == 204
    angriff = {"art": "angriff", "waffe": 0, "charakter_id": npc["id"]}
    assert mira.post("/api/wuerfe", json=angriff, headers=SPIELER).status_code == 403
    assert mira.post("/api/wuerfe", json=angriff | {"charakter_id": eigene["id"]}, headers=SPIELER).status_code == 201
    # Spielleitung darf alles und weist zu
    assert sl.patch(f"/api/charaktere/{eigene['id']}", json={"pfad": "lp.aktuell", "wert": 3}).status_code == 204
    assert mira.put(f"/api/charaktere/{npc['id']}/besitzer", json={"konto_id": mira_konto["id"]}).status_code == 403
    assert sl.put(f"/api/charaktere/{npc['id']}/besitzer", json={"konto_id": mira_konto["id"]}).status_code == 204
    assert mira.patch(f"/api/charaktere/{npc['id']}", json={"pfad": "name", "wert": "Vargas"}).status_code == 204


def test_spieler_ohne_spielleitungs_rechte(runde):
    sl, mira, _ = runde
    figur = mira.post("/api/charaktere", json={"name": "Mira"}, headers=SPIELER).json()
    sl.put("/api/kampagne", json={"hintergrund": "Kessler ist der Verräter", "fakten": ["Geheim"]})
    for methode, pfad, daten in (("PUT", "/api/szene", {"titel": "x"}), ("DELETE", "/api/wuerfe", None),
                                 ("PUT", "/api/kampagne", {"hintergrund": "x"}), ("POST", "/api/spielleitung", {}),
                                 ("DELETE", "/api/erzaehlung", None), ("GET", "/api/konten", None),
                                 ("POST", "/api/konten", {"name": "Neu", "passwort": "12345678"})):
        assert mira.request(methode, pfad, json=daten).status_code == 403, pfad
    assert mira.get("/api/kampagne").json() == {"verlauf": []}  # Gedächtnis bleibt geheim
    assert "hintergrund" not in mira.get("/api/zustand").json()["kampagne"]
    assert mira.post("/api/erzaehlung", json={"text": "Hallo"}).status_code == 400  # nicht als „Tisch“
    r = mira.post("/api/erzaehlung", json={"text": "Ich ducke mich.", "charakter_id": figur["id"]}, headers=SPIELER)
    assert r.status_code == 201 and r.json()["name"] == "Mira"
    with mira.websocket_connect("/live") as ws_mira, sl.websocket_connect("/live") as ws_sl:
        ws_mira.receive_json()
        ws_sl.receive_json()
        sl.put("/api/kampagne", json={"fakten": ["Noch geheimer"]})
        assert ws_sl.receive_json()["typ"] == "kampagne"
        sl.put("/api/szene", json={"titel": "Hafen"})
        n = ws_mira.receive_json()
        while n["typ"] == "runde":  # Stand der Gruppenrunde (Mira ist dazugekommen)
            n = ws_mira.receive_json()
        assert n["typ"] == "szene"  # die Kampagnen-Nachricht kam bei Mira nie an


def test_konto_loeschen_und_passwort(runde):
    sl, mira, mira_konto = runde
    figur = mira.post("/api/charaktere", json={"name": "Mira"}, headers=SPIELER).json()
    sl_id = sl.get("/api/zustand").json()["ich"]["id"]
    assert sl.delete(f"/api/konten/{sl_id}").status_code == 400
    # Passwort durch die Spielleitung neu gesetzt → Mira ist abgemeldet
    assert sl.patch(f"/api/konten/{mira_konto['id']}", json={"passwort": "neuespasswort"}).status_code == 204
    assert mira.get("/api/zustand").status_code == 401
    anmelden(mira, "Mira", passwort="neuespasswort")
    # eigenes Passwort ändern: dieses Gerät bleibt angemeldet
    assert mira.post("/api/ich/passwort", json={"alt": "falsch", "neu": "nochneuer1"}).status_code == 403
    assert mira.post("/api/ich/passwort", json={"alt": "neuespasswort", "neu": "nochneuer1"}).status_code == 204
    assert mira.get("/api/zustand").status_code == 200
    # Konto löschen: Figuren gehen an die Spielleitung, Mira kommt nicht mehr rein
    assert sl.delete(f"/api/konten/{mira_konto['id']}").status_code == 204
    assert mira.get("/api/zustand").status_code == 401
    assert sl.app.state.speicher.holen(figur["id"])["besitzer"] == sl_id


def test_cookie_hinter_https_proxy_ist_secure(app_bauen):
    """Hinter CloudGate: Uvicorn übernimmt X-Forwarded-Proto vom vertrauten Vex (FORWARDED_ALLOW_IPS) → secure."""
    from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware
    app = app_bauen(pdf_pause=60)
    app.state.konten.anlegen("Alex", "geheim123", "sl")
    with TestClient(ProxyHeadersMiddleware(app, trusted_hosts="*")) as c:
        anmeldung = {"name": "Alex", "passwort": "geheim123"}
        r = c.post("/api/anmeldung", json=anmeldung, headers={"X-Forwarded-Proto": "https"})
        assert "secure" in r.headers["set-cookie"].lower()
        r = c.post("/api/anmeldung", json=anmeldung)
        assert "secure" not in r.headers["set-cookie"].lower()  # im LAN per http bleibt es benutzbar


def test_mehrere_spielleitungen(runde, app):
    sl, mira, mira_konto = runde
    sl_id = sl.get("/api/zustand").json()["ich"]["id"]
    # zweite Spielleitung direkt anlegen
    r = sl.post("/api/konten", json={"name": "Jan", "passwort": "leiten123", "rolle": "sl"})
    assert r.status_code == 201 and r.json()["rolle"] == "sl"
    assert sl.post("/api/konten", json={"name": "X", "passwort": "leiten123", "rolle": "chef"}).status_code == 400
    with TestClient(app) as jan:
        anmelden(jan, "Jan", passwort="leiten123")
        assert jan.get("/api/konten").status_code == 200  # darf alles, was die Spielleitung darf
        # Spielerin hochstufen: offene Verbindungen fliegen raus, danach hat Mira SL-Rechte
        with mira.websocket_connect("/live") as ws:
            ws.receive_json()
            assert sl.patch(f"/api/konten/{mira_konto['id']}", json={"rolle": "sl"}).status_code == 204
            with pytest.raises(WebSocketDisconnect):
                while True:
                    ws.receive_json()
        assert mira.get("/api/konten").status_code == 200
        # die eigene Rolle nicht, eine unbekannte schon gar nicht
        assert sl.patch(f"/api/konten/{sl_id}", json={"rolle": "spieler"}).status_code == 400
        assert sl.patch(f"/api/konten/{mira_konto['id']}", json={"rolle": "chef"}).status_code == 400
        # zurückstufen
        assert jan.patch(f"/api/konten/{mira_konto['id']}", json={"rolle": "spieler"}).status_code == 204
        assert mira.get("/api/konten").status_code == 403
        # die ursprüngliche SL ist Inhaberin des Tischs: keine andere Spielleitung stuft sie zurück oder löscht sie
        for aenderung in ({"rolle": "spieler"}, {"passwort": "uebernommen1"}, {"name": "Jan2"}):
            assert jan.patch(f"/api/konten/{sl_id}", json=aenderung).status_code == 403, aenderung
        assert jan.delete(f"/api/konten/{sl_id}").status_code == 403
        assert sl.patch(f"/api/konten/{sl_id}", json={"name": "Alex"}).status_code == 204  # sich selbst schon
        assert sl.get("/api/konten").status_code == 200


def test_inhaber_bleibt_spielleitung(tmp_path):
    k = Konten(tmp_path)
    a = k.anlegen("A", "geheim123", "sl")  # die erste Spielleitung ist Inhaber des Tischs
    b = k.anlegen("B", "geheim123", "spieler")
    assert a["inhaber"] and not b["inhaber"]
    with pytest.raises(Ungueltig, match="Inhaber"):  # so gibt es immer eine Spielleitung
        k.rolle_setzen(a["id"], "spieler")
    assert k.rolle_setzen(b["id"], "sl")["rolle"] == "sl"
    with pytest.raises(Ungueltig, match="Inhaber"):
        k.rolle_setzen(a["id"], "spieler")  # auch mit einer zweiten Spielleitung nicht
    with pytest.raises(Ungueltig, match="Inhaber"):
        k.loeschen(a["id"])
    assert k.rolle_setzen(b["id"], "spieler")["rolle"] == "spieler"
    k.loeschen(b["id"])


def test_inhaber_bei_einrichtung_und_aelteren_tischen(tmp_path):
    import json
    k = Konten(tmp_path)
    assert k.einrichten(k.einrichtungscode, "Woitzi", "geheim123")["inhaber"]
    jan = k.anlegen("Jan", "geheim123", "sl")
    assert not jan["inhaber"] and [x["name"] for x in k.liste() if x["inhaber"]] == ["Woitzi"]
    # älterer Tisch ohne Inhaber: die älteste Spielleitung (nicht der älteste Spieler)
    d = json.loads((tmp_path / "konten.json").read_text())
    del d["inhaber"]
    d["konten"][jan["id"]]["erstellt"] = 1
    spieler = next(kid for kid, x in d["konten"].items() if x["name"] == "Woitzi")
    d["konten"][spieler].update(rolle="spieler", erstellt=0)
    (tmp_path / "konten.json").write_text(json.dumps(d))
    assert [x["name"] for x in Konten(tmp_path).liste() if x["inhaber"]] == ["Jan"]
    assert json.loads((tmp_path / "konten.json").read_text())["inhaber"] == jan["id"]  # gleich gespeichert


def test_was_ist_neu_erscheint_einmal(tmp_path, app_bauen):
    """Bestehende Konten sehen „Was ist neu“ bis zum Schließen, neue gar nicht erst."""
    from dicetogether.app import STATISCH
    from dicetogether.konten import NEUES_STAND
    assert f'id="dlg-neues" class="neues" data-stand="{NEUES_STAND}"' in (STATISCH / "tisch.html").read_text(encoding="utf-8")
    with TestClient(app_bauen(pdf_pause=60)) as c:
        assert c.put("/api/ich/neues").status_code == 401
        ich = anmelden(c)
        assert ich["neues"] is None
        k = c.app.state.konten
        del k.d["konten"][ich["id"]]["neues"]  # ein Konto von früher
        assert c.get("/api/anmeldung").json()["ich"]["neues"] == NEUES_STAND
        assert c.put("/api/ich/neues").status_code == 204
        assert c.get("/api/anmeldung").json()["ich"]["neues"] is None
        assert k.d["konten"][ich["id"]]["neues"] == NEUES_STAND
