"""Tests für Regeln, Speicher, API, Live-Verbindung und PDF."""
import io
import random

import pytest
from starlette.testclient import TestClient

from dicetogether import pdf, regeln
from dicetogether.speicher import Speicher, Ungueltig, feld_setzen, neuer_charakter

from conftest import SPIELER, anmelden


# ---------------------------------------------------------------- Regeln

@pytest.mark.parametrize("wert,mod", [(3, -2), (4, -1), (7, -1), (8, 0), (13, 0), (14, 1), (17, 1), (18, 2)])
def test_modifikator(wert, mod):
    assert regeln.modifikator(wert) == mod


def test_ep_grenzen():
    assert [regeln.ep_fuer_stufe(s) for s in (1, 2, 5, 10, 11, 12)] == [0, 3, 18, 93, 117, 141]


def test_abgeleitete_werte():
    c = neuer_charakter()
    c["stufe"] = 3
    c["attribute"].update(str=14, kon=8, ges=18, int=3, wei=10, cha=16)
    c["cyberware"] = [{"name": "A", "kosten": 10000, "typ": "", "tarnung": "", "belastung": 1.5, "wirkung": ""},
                      {"name": "B", "kosten": 30000, "typ": "", "tarnung": "", "belastung": 0.25, "wirkung": ""}]
    w = regeln.abgeleitet(c)
    assert w["rettung"] == {"koerper": 16 - 3 - 1, "ausweichen": 16 - 3 - 2, "geist": 16 - 3 - 1, "glueck": 13}
    assert w["angriffsbonus"] == 1
    c["auf_ziel"] = True
    assert regeln.abgeleitet(c)["angriffsbonus"] == 3
    assert w["rk_nah"] == 12 and w["rk_fern"] == 12  # Grund 10 + GES-Mod. 2
    assert w["belastung_dauerhaft"] == 1.75 and w["belastung_max"] == 8
    assert w["max_griffbereit"] == 7 and w["cyber_wartung"] == 2000


def test_probe_ungeuebt_und_geuebt():
    c = neuer_charakter()
    c["attribute"]["ges"] = 14
    rng = random.Random(1)
    e = regeln.wurf_probe(c, "ges", "schiessen", bonus=1, schwierigkeit=8, rng=rng)
    assert len(e["wuerfel"]) == 2 and e["summe"] == sum(e["wuerfel"]) + 1 - 1 + 1
    assert e["erfolg"] == (e["summe"] >= 8)
    c["fertigkeiten"]["schiessen"] = 2
    e = regeln.wurf_probe(c, "ges", "schiessen", rng=rng)
    assert e["summe"] == sum(e["wuerfel"]) + 1 + 2


def test_angriff_mit_schaden_und_trauma():
    c = neuer_charakter()
    c["stufe"] = 4
    c["waffen"] = [{**c["waffen"][0], "name": "Pistole", "schaden": "1W6+1", "trauma_wuerfel": "1W8",
                    "trauma_faktor": "2", "fertigkeit": "schiessen", "attribut": "ges"}]
    e = regeln.wurf_angriff(c, 0, rk=15, rng=random.Random(3))
    assert e["summe"] == e["wuerfel"][0] + 2 - 2  # Angriffsbonus 2, ungeübt −2
    assert 2 <= e["schaden"]["summe"] <= 7 and 1 <= e["trauma"]["summe"] <= 8
    with pytest.raises(ValueError):
        regeln.wurf_angriff(c, 5)


def test_natuerliche_1_und_20():
    c = neuer_charakter()
    for seed in range(200):
        e = regeln.wurf_rettung(c, "glueck", bonus=20, rng=random.Random(seed))
        if e["wuerfel"][0] == 1:
            assert e["erfolg"] is False
        if e["wuerfel"][0] == 20:
            assert e["erfolg"] is True


@pytest.mark.parametrize("formel,erwartet", [("2W6+1", (2, 6, 1)), ("w20", (1, 20, 0)), ("3d8-2", (3, 8, -2))])
def test_formel(formel, erwartet):
    assert regeln.formel_lesen(formel) == erwartet


@pytest.mark.parametrize("formel", ["", "W1", "50W6", "2W6+x", "abc", "1W1000"])
def test_formel_unsinn(formel):
    with pytest.raises(ValueError):
        regeln.formel_lesen(formel)


# ---------------------------------------------------------------- Speicher

def test_feld_setzen_prueft_typen_und_grenzen():
    c = neuer_charakter()
    assert feld_setzen(c, "attribute.str", 25)["attribute"]["str"] == 18
    assert feld_setzen(c, "fertigkeiten.reden", "")["fertigkeiten"]["reden"] is None
    assert feld_setzen(c, "fertigkeiten.reden", "3")["fertigkeiten"]["reden"] == 3
    assert len(feld_setzen(c, "name", "x" * 500)["name"]) == 120
    w = feld_setzen(c, "waffen", [{"name": "Messer", "fremd": "weg", "schaden": "1W4"}] * 50)["waffen"]
    assert feld_setzen(c, "vorzuege", ["a"])["vorzuege"] == ["a", "", ""]
    assert len(w) == 30 and "fremd" not in w[0] and w[0]["fertigkeit"] == "schiessen"
    for pfad, wert in [("id", "x"), ("gibtsnicht", 1), ("lp.gibtsnicht", 1), ("name.x", 1), ("lp", 5),
                       ("waffen", "keine Liste"), ("attribute.str", "viel"), ("auf_ziel.x", 1), ("__class__", 1),
                       ("waffen.0.name.x", 1), ("", 1), ("name", ["Liste"]), ("auf_ziel.0", 1)]:
        with pytest.raises(Ungueltig):
            feld_setzen(c, pfad, wert)
    assert c["attribute"]["str"] == 10  # Original unverändert


def test_speicher_ueberlebt_neustart(tmp_path):
    s = Speicher(tmp_path)
    c = s.anlegen("Nova")
    s.aendern(c["id"], "lp.aktuell", 2)
    s.szene_setzen("Kapitel 1", "Hafen")
    s.wurf_merken({"id": "1", "summe": 7})
    (tmp_path / "charaktere" / "kaputt.json").write_text("{nicht json")
    s2 = Speicher(tmp_path)
    assert s2.holen(c["id"])["lp"]["aktuell"] == 2 and s2.szene["titel"] == "Kapitel 1" and len(s2.protokoll) == 1
    assert s2.loeschen(c["id"]) and not (tmp_path / "charaktere" / f"{c['id']}.json").exists()


# ---------------------------------------------------------------- API + Live

@pytest.fixture
def client(tmp_path, app_bauen):
    app = app_bauen(export=tmp_path / "export", pdf_pause=0.05)
    with TestClient(app) as c:
        anmelden(c)
        c.app_state = app.state
        yield c


def test_ablauf_mit_live_verbindung(client):
    with client.websocket_connect("/live") as ws:
        assert ws.receive_json()["typ"] == "zustand"
        c = client.post("/api/charaktere", json={"name": "Nova"}, headers=SPIELER).json()
        assert ws.receive_json()["charakter"]["name"] == "Nova"
        # Attribute ändern sich für Spieler nur über Erstellung und Aufstieg – die Spielleitung darf berichtigen
        assert client.patch(f"/api/charaktere/{c['id']}", json={"pfad": "attribute.ges", "wert": 14}, headers=SPIELER).status_code == 403
        assert client.patch(f"/api/charaktere/{c['id']}", json={"pfad": "attribute.ges", "wert": 14}).status_code == 204
        assert ws.receive_json()["charakter"]["attribute"]["ges"] == 14
        r = client.patch(f"/api/charaktere/{c['id']}", json={"pfad": "geld", "wert": 500})
        assert r.status_code == 204
        n = ws.receive_json()["charakter"]
        assert n["geld"] == 500 and "mods" in n["werte"]
        wurf = client.post("/api/wuerfe", json={"art": "probe", "charakter_id": c["id"], "attribut": "ges",
                                                "fertigkeit": "schiessen", "ziel": "8"}, headers=SPIELER).json()
        n = ws.receive_json()
        assert n["typ"] == "wurf" and n["wurf"]["id"] == wurf["id"] and "erfolg" in wurf
        client.put("/api/szene", json={"titel": "Neonregen", "untertitel": "Hafen"})
        assert ws.receive_json()["szene"]["titel"] == "Neonregen"
        assert client.delete(f"/api/charaktere/{c['id']}").status_code == 204
        assert ws.receive_json() == {"typ": "geloescht", "id": c["id"]}


def test_api_fehler(client):
    c = client.post("/api/charaktere", json={}, headers=SPIELER).json()
    assert client.patch("/api/charaktere/gibtsnicht", json={"pfad": "name", "wert": "x"}).status_code == 404
    assert client.patch(f"/api/charaktere/{c['id']}", json={"pfad": "id", "wert": "x"}).status_code == 400
    assert client.patch(f"/api/charaktere/{c['id']}", content=b"[1,2]",
                        headers={"content-type": "application/json"}).status_code == 400
    for daten in ({"art": "probe"}, {"art": "frei", "formel": "99W6"}, {"art": "zauber", "charakter_id": c["id"]},
                  {"art": "probe", "charakter_id": c["id"], "attribut": "x", "fertigkeit": "reden"},
                  {"art": "frei", "formel": "W6", "bonus": "viel"}, {"art": "frei", "formel": "W6", "bonus": 99}):
        r = client.post("/api/wuerfe", json=daten, headers=SPIELER)
        assert r.status_code == 400 and r.json()["fehler"], daten
    assert client.post("/api/wuerfe", json={"art": "frei", "formel": "W6", "charakter_id": "weg"}, headers=SPIELER).status_code == 404
    assert client.post("/api/wuerfe", json={"art": "frei", "formel": "W6"}, headers=SPIELER).status_code == 201


def test_seiten_und_sicherheitskopf(client):
    for pfad in ("/", "/statisch/tisch.js", "/statisch/tisch.css"):
        r = client.get(pfad)
        assert r.status_code == 200, pfad
        assert "script-src" not in r.headers["content-security-policy"]  # nur default-src 'self'
        assert r.headers["x-content-type-options"] == "nosniff"


# ---------------------------------------------------------------- PDF

def test_pdf_download_und_hintergrund_export(client, tmp_path):
    from pypdf import PdfReader
    import time

    c = client.post("/api/charaktere", json={"name": "Nova <script>"}, headers=SPIELER).json()
    client.patch(f"/api/charaktere/{c['id']}", json={"pfad": "waffen", "wert": [
        {"name": "Pistole", "schaden": "1W6", "trauma_wuerfel": "1W8", "trauma_faktor": "2"}]})
    r = client.get(f"/api/charaktere/{c['id']}/pdf")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    text = "".join(p.extract_text() for p in PdfReader(io.BytesIO(r.content)).pages)
    text = text.lower()  # Überschriften stehen in Großbuchstaben
    assert "nova <script>" in text and "pistole" in text and "rettungswürfe" in text
    for _ in range(100):  # Hintergrund-PDF nach kurzer Pause (im Test 0,05 s)
        if list((tmp_path / "export").glob(f"*-{c['id']}.pdf")):
            break
        time.sleep(0.1)
    assert list((tmp_path / "pdf").glob(f"*-{c['id']}.pdf"))
    assert list((tmp_path / "export").glob(f"*-{c['id']}.pdf"))
    # Umbenennen räumt die alte Datei weg, Löschen entfernt alle
    client.patch(f"/api/charaktere/{c['id']}", json={"pfad": "name", "wert": "Kira"})
    for _ in range(100):
        dateien = [p.name for p in (tmp_path / "export").glob(f"*-{c['id']}.pdf")]
        if dateien == [f"Kira-{c['id']}.pdf"]:
            break
        time.sleep(0.1)
    assert dateien == [f"Kira-{c['id']}.pdf"]
    client.delete(f"/api/charaktere/{c['id']}")
    assert not list((tmp_path / "export").glob(f"*-{c['id']}.pdf"))


def test_pdf_laedt_nichts_nach():
    with pytest.raises(ValueError):
        pdf._nur_lokal("http://example.com/bild.png")


# ---------------------------------------------------------------- Nachbesserungen aus dem Review

def test_nan_und_unendlich_abgelehnt():
    c = neuer_charakter()
    for pfad, wert in [("belastung", float("nan")), ("belastung", float("inf")), ("ep", 1e400), ("ep", float("-inf"))]:
        with pytest.raises(Ungueltig):
            feld_setzen(c, pfad, wert)


def test_nan_ueber_api(client):
    c = client.post("/api/charaktere", json={}, headers=SPIELER).json()
    r = client.patch(f"/api/charaktere/{c['id']}", content=b'{"pfad": "belastung", "wert": NaN}',
                     headers={"content-type": "application/json"})
    assert r.status_code == 400
    r = client.patch(f"/api/charaktere/{c['id']}", content=b'{"pfad": "ep", "wert": 1e400}',
                     headers={"content-type": "application/json"})
    assert r.status_code == 400


def test_lp_grenzen():
    c = neuer_charakter()
    assert feld_setzen(c, "lp.max", 99999999)["lp"]["max"] == 999
    assert feld_setzen(c, "lp.aktuell", -500)["lp"]["aktuell"] == -99
    assert feld_setzen(c, "lp", {"aktuell": 5000, "max": 3})["lp"] == {"aktuell": 999, "max": 3}


def test_zeilen_einzeln_aendern():
    c = neuer_charakter()
    c = feld_setzen(c, "waffen", [{"name": "A"}, {"name": "B"}])
    c = feld_setzen(c, "waffen.1.name", "Messer")
    c = feld_setzen(c, "waffen.0.schaden", "1W6")
    assert [(w["name"], w["schaden"]) for w in c["waffen"]] == [("A", "1W6"), ("Messer", "")]
    c = feld_setzen(c, "waffen.0", {"name": "Neu"})
    assert c["waffen"][0]["name"] == "Neu" and c["waffen"][0]["fertigkeit"] == "schiessen"
    assert feld_setzen(c, "vorzuege.2", "Hacker")["vorzuege"] == ["", "", "Hacker"]
    assert feld_setzen(c, "cyberware", [{"name": "X", "belastung": 0.5}])["cyberware"][0]["belastung"] == 0.5
    for pfad in ("waffen.5.name", "waffen.0.gibtsnicht", "name.0", "lp.0", "vorzuege.3", "vorzuege.0.x", "waffen.-1"):
        with pytest.raises(Ungueltig):
            feld_setzen(c, pfad, "x")


def test_zeilen_anhaengen_und_entfernen():
    c = feld_setzen(neuer_charakter(), "waffen", [{"name": "A"}, {"name": "B"}, {"name": "C"}])
    c = feld_setzen(c, "waffen.1", op="entfernen")
    assert [w["name"] for w in c["waffen"]] == ["A", "C"]
    c = feld_setzen(c, "waffen", op="anhaengen")
    assert c["waffen"][-1]["name"] == "" and c["waffen"][-1]["fertigkeit"] == "schiessen" and len(c["waffen"]) == 3
    for pfad, op in [("vorzuege", "anhaengen"), ("vorzuege.0", "entfernen"), ("name", "anhaengen"),
                     ("waffen.0.name", "entfernen"), ("waffen", "zaubern"), ("lp.max", "entfernen")]:
        with pytest.raises(Ungueltig):
            feld_setzen(c, pfad, op=op)
    voll = feld_setzen(c, "griffbereit", [{}] * 30)
    with pytest.raises(Ungueltig):
        feld_setzen(voll, "griffbereit", op="anhaengen")


def test_zeilen_ueber_api(client):
    c = client.post("/api/charaktere", json={}, headers=SPIELER).json()
    assert client.patch(f"/api/charaktere/{c['id']}", json={"pfad": "cyberware", "op": "anhaengen"}).status_code == 204
    assert client.patch(f"/api/charaktere/{c['id']}", json={"pfad": "cyberware.0.name", "wert": "Augen"}).status_code == 204
    assert client.get("/api/zustand").json()["charaktere"][0]["cyberware"][0]["name"] == "Augen"
    assert client.patch(f"/api/charaktere/{c['id']}", json={"pfad": "cyberware.0", "op": "entfernen"}).status_code == 204
    assert client.get("/api/zustand").json()["charaktere"][0]["cyberware"] == []


def test_probe_ohne_attribut_nimmt_naheliegendes():
    c = neuer_charakter()
    c["attribute"]["int"] = 18
    e = regeln.wurf_probe(c, "", "programmieren", rng=random.Random(2))
    assert "Intelligenz" in e["titel"] and e["summe"] == sum(e["wuerfel"]) + 2 - 1


def test_angriff_ohne_gueltige_waffe(client):
    c = client.post("/api/charaktere", json={}, headers=SPIELER).json()
    for daten in ({}, {"waffe": -1}, {"waffe": 9}):
        r = client.post("/api/wuerfe", json={"art": "angriff", "charakter_id": c["id"], **daten}, headers=SPIELER)
        assert r.status_code == 400, daten


def test_protokoll_leeren_schickt_kein_vollbild(client):
    with client.websocket_connect("/live") as ws:
        ws.receive_json()
        assert client.delete("/api/wuerfe").status_code == 204
        assert ws.receive_json() == {"typ": "protokoll_geleert"}


def test_pdf_kommt_nach_loeschen_nicht_zurueck(tmp_path, monkeypatch):
    import threading

    gestartet, weiter = threading.Event(), threading.Event()
    echt = pdf.pdf_aus_html

    def langsam(html):
        gestartet.set()
        weiter.wait(5)
        return echt(html)

    monkeypatch.setattr(pdf, "pdf_aus_html", langsam)
    dienst = pdf.PdfDienst(tmp_path / "pdf", tmp_path / "export", pause=0)
    c = neuer_charakter("Nova")
    dienst.vormerken(c)
    assert gestartet.wait(5)
    dienst.entfernen(c["id"])  # während das PDF noch gerendert wird
    weiter.set()
    for t in list(threading.enumerate()):
        if isinstance(t, threading.Timer):
            t.join(10)
    assert not list(tmp_path.rglob("*.pdf"))


def test_aelteres_pdf_ueberschreibt_kein_neueres(tmp_path):
    dienst = pdf.PdfDienst(tmp_path / "pdf", pause=60)
    alt = neuer_charakter("Alt")
    dienst.vormerken(alt)
    neu = {**alt, "name": "Neu"}
    dienst.vormerken(neu)
    assert dienst.schreiben(alt, generation=1) is None  # veraltete Generation wird verworfen
    ziel = dienst.schreiben(neu, generation=2)
    assert ziel.name.startswith("Neu-")
    # gleiches HTML → kein neues Rendern, Datei bleibt unangetastet
    stand = ziel.stat().st_mtime_ns
    dienst.vormerken(neu)
    assert dienst.schreiben(neu, generation=3) == ziel and ziel.stat().st_mtime_ns == stand
    dienst.entfernen(alt["id"])


def test_zeilen_ueber_feste_kennung():
    c = feld_setzen(neuer_charakter(), "waffen", [{"name": "A"}, {"name": "B"}, {"name": "C"}])
    rids = [w["rid"] for w in c["waffen"]]
    assert len(set(rids)) == 3 and all(rids)
    c = feld_setzen(c, "waffen.0", op="entfernen")  # jemand anderes löscht die erste Zeile …
    c = feld_setzen(c, f"waffen.{rids[2]}.name", "Neu")  # … die Eingabe trifft trotzdem „C“
    assert [w["name"] for w in c["waffen"]] == ["B", "Neu"]
    for pfad, wert in [(f"waffen.{rids[0]}.name", "x"), (f"waffen.{rids[1]}.rid", "ffff")]:
        with pytest.raises(Ungueltig):
            feld_setzen(c, pfad, wert)
    doppelt = feld_setzen(c, "waffen", [{"rid": "abc", "name": "X"}, {"rid": "abc", "name": "Y"}, {"name": "Z"}])
    assert len({w["rid"] for w in doppelt["waffen"]}) == 3
    assert feld_setzen(c, "waffen", op="anhaengen")["waffen"][-1]["rid"]


def test_pdf_fehler_in_vorlage_wird_abgefangen(tmp_path, monkeypatch):
    dienst = pdf.PdfDienst(tmp_path, pause=60)
    c = neuer_charakter()
    dienst.vormerken(c)
    monkeypatch.setattr(pdf, "html_fuer", lambda *_: 1 / 0)
    assert dienst.schreiben(c, generation=1) is None
    dienst.entfernen(c["id"])
