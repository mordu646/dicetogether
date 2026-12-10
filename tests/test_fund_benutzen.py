"""Fundstücke (KI bietet an, Spieler nehmen per Knopf) und Verbrauchsgegenstände mit automatischer Wirkung."""
import random

import pytest
from starlette.testclient import TestClient

from dicetogether import inventar, regelwerk, spielleiter as sl
from dicetogether.speicher import Ungueltig, neuer_charakter

from conftest import SPIELER, anmelden
from test_spielleiter import ScheinModell, bis_bereit


def figur(name, **mehr):
    c = neuer_charakter(name)
    c["id"] = name.lower()
    c.update(mehr)
    return c


def test_katalogsuche_versteht_schreibweisen():
    for roh, name in (("3 Trauma-Pflaster", "Traumapflaster (3 Stück)"), ("Trauma Pflaster (2 Stück)", "Traumapflaster (2 Stück)"),
                      ("2x Lurch", "Lurch (2 Stück)"), ("Medkit (3 Ladungen)", "Medkit (3 Ladungen)"),
                      ("Traumapflaster", "Traumapflaster")):
        k = regelwerk.finden(roh)
        assert k is not None, roh
        assert inventar.katalog_name(k, roh) == name
    assert regelwerk.finden("Sandsack") is None  # kein Teilwort-Treffer auf „Sand“


def test_verbrauchsgueter_werden_zusammengezaehlt():
    c = figur("Kira", griffbereit=[{"name": "Traumapflaster", "last": 1}], verstaut=[{"name": "Medkit", "last": 1}])
    felder, text = inventar.nehmen(c, {"befehl": "nehmen", "figur": "Kira", "name": "2 Trauma-Pflaster", "ort": "verstaut"})
    assert felder == {"griffbereit": [{"name": "Traumapflaster (3 Stück)", "last": 1}]}
    assert "jetzt Traumapflaster (3 Stück)" in text
    felder, _ = inventar.nehmen(c, {"befehl": "nehmen", "figur": "Kira", "name": "Medkit", "ort": "verstaut"})
    assert [x["name"] for x in felder["verstaut"]] == ["Medkit", "Medkit"]  # Geräte bleiben einzeln
    assert inventar.fund_ort("Lurch") == "griffbereit" and inventar.fund_ort("Fernglas") == "verstaut"


def test_traumapflaster_stabilisiert_und_lurch_heilt():
    kira = figur("Kira", griffbereit=[{"name": "Traumapflaster (2 Stück)", "last": 1}, {"name": "Lurch", "last": 1}])
    kira["fertigkeiten"]["heilen"] = 1
    rex = figur("Rex", lp={"aktuell": -2, "max": 8})
    with pytest.raises(Ungueltig, match="nur bei Wachen"):
        inventar.benutzen(kira, rex, "Lurch")
    aend, text = inventar.benutzen(kira, rex, "Traumapflaster")
    assert aend["rex"] == {"lp": {"aktuell": 1, "max": 8}}
    assert aend["kira"]["griffbereit"][0]["name"] == "Traumapflaster (1 Stück)"
    assert text == "💊 Kira benutzt Traumapflaster bei Rex: stabilisiert, jetzt 1/8 LP"
    rex["lp"] = aend["rex"]["lp"]
    with pytest.raises(Ungueltig, match="nur Sterbenden"):
        inventar.benutzen(kira, rex, "Traumapflaster")
    aend, text = inventar.benutzen(kira, rex, "Lurch", rng=random.Random(1))
    lp = aend["rex"]["lp"]["aktuell"]
    assert 1 < lp <= 8 and aend["rex"]["belastung"] == 1
    assert [x["name"] for x in aend["kira"]["griffbereit"]] == ["Traumapflaster (2 Stück)"]  # Lurch ist weg
    assert "Heilen 1" in text and "Systembelastung +1" in text


def test_benutzen_prueft_heilen_und_inventar():
    kira = figur("Kira", griffbereit=[{"name": "Avalanche", "last": 1}, {"name": "Fernglas", "last": 1}])
    with pytest.raises(Ungueltig, match="Heilen-0"):
        inventar.benutzen(kira, kira, "Avalanche")
    with pytest.raises(Ungueltig, match="kein Verbrauchsgegenstand"):
        inventar.benutzen(kira, kira, "Fernglas")
    with pytest.raises(Ungueltig, match="kein"):
        inventar.benutzen(kira, kira, "Panacea")
    kira["fertigkeiten"]["heilen"] = 0
    aend, _ = inventar.benutzen(kira, kira, "Avalanche")
    assert aend["kira"]["lp"]["aktuell"] == kira["lp"]["aktuell"] + 10  # auch über das Maximum
    assert inventar.benutzbar(kira) == {"griffbereit": ["med", ""], "verstaut": []}


def test_steuerzeilen_fund_und_benutzen():
    erg = sl.auswerten("In der Kiste liegt etwas.\n[FUND 3 Trauma-Pflaster]\n[FUND Ein rostiger Schlüssel]\n"
                       "[BENUTZEN Kira | Traumapflaster | Rex]\n[BENUTZEN Kira | Lurch]", [])
    assert [(f["name"], f["typ"], f["genommen"]) for f in erg["funde"]] == [
        ("Traumapflaster (3 Stück)", "medikament", ""), ("Ein rostiger Schlüssel", "", "")]
    assert erg["inventar"] == [{"befehl": "benutzen", "figur": "Kira", "name": "Traumapflaster", "ziel": "Rex"},
                               {"befehl": "benutzen", "figur": "Kira", "name": "Lurch", "ziel": "Kira"}]
    assert erg["text"] == "In der Kiste liegt etwas."


def test_fund_mitnehmen_am_tisch(app_bauen):
    modell = ScheinModell("Im Spind: Pflaster und ein Fernglas. Wer nimmt was?\n[FUND 2 Trauma-Pflaster]\n[FUND Fernglas]",
                          "Rex flickt sich zusammen.\n[BENUTZEN Rex | Traumapflaster]")
    with TestClient(app_bauen(pdf_pause=60, llm=modell)) as c:
        anmelden(c, "Mira", "spieler", "spielen123")
        kira = c.post("/api/charaktere", json={"name": "Kira"}, headers=SPIELER).json()
        anmelden(c)
        rex = c.post("/api/charaktere", json={"name": "Rex"}, headers=SPIELER).json()
        with c.websocket_connect("/live") as ws:
            ws.receive_json()
            c.post("/api/spielleitung")
            bis_bereit(ws)
            antwort = c.get("/api/kampagne").json()["verlauf"][-1]
            pflaster, fernglas = antwort["funde"]
            assert pflaster["name"] == "Traumapflaster (2 Stück)"
            # Spieler dürfen nur für die eigene Figur nehmen
            anmelden(c, "Mira", "spieler", "spielen123")
            assert c.post(f"/api/fund/{pflaster['id']}", json={"charakter_id": rex["id"]}, headers=SPIELER).status_code == 403
            r = c.post(f"/api/fund/{fernglas['id']}", json={"charakter_id": kira["id"]}, headers=SPIELER)
            assert r.status_code == 200 and r.json()["text"] == "🎒 Kira: Fernglas (verstaut)"
            assert c.post(f"/api/fund/{fernglas['id']}", json={"charakter_id": kira["id"]}, headers=SPIELER).status_code == 400
            anmelden(c)
            assert c.post(f"/api/fund/{pflaster['id']}", json={"charakter_id": rex["id"]}, headers=SPIELER).status_code == 200
            neu = c.app.state.speicher.holen(rex["id"])
            assert [x["name"] for x in neu["griffbereit"]] == ["Traumapflaster (2 Stück)"]
            verlauf = c.get("/api/kampagne").json()["verlauf"]
            assert [f["genommen"] for f in next(e for e in verlauf if e["id"] == antwort["id"])["funde"]] == ["Rex", "Kira"]
            assert [e["text"] for e in verlauf[-2:]] == ["🎒 Kira: Fernglas (verstaut)", "🎒 Rex: Traumapflaster (2 Stück) (griffbereit)"]
            # die KI verbraucht ein Pflaster – Rex ist noch wach → geht nicht, die KI erfährt warum
            c.post("/api/spielleitung")
            bis_bereit(ws)
            letzte = c.get("/api/kampagne").json()["verlauf"][-1]
            assert letzte["name"] == "Tisch" and "nur Sterbenden" in letzte["text"]
            # Wer am Boden liegt, bekommt das Pflaster per Knopf
            c.patch(f"/api/charaktere/{kira['id']}", json={"pfad": "lp.aktuell", "wert": 0})
            r = c.post(f"/api/charaktere/{rex['id']}/benutzen", json={"name": "Traumapflaster", "ziel_id": kira["id"]}, headers=SPIELER)
            assert r.status_code == 200, r.text
            assert c.app.state.speicher.holen(kira["id"])["lp"]["aktuell"] == 1
            assert c.app.state.speicher.holen(rex["id"])["griffbereit"][0]["name"] == "Traumapflaster (1 Stück)"
        system = sl.nachrichten_bauen(c.app.state.spielleiter.kampagne.kopf(), c.app.state.spielleiter.kampagne.offene(), [], {})
        assert any("genommen von Kira" in m["content"] for m in system if m["role"] == "assistant")
