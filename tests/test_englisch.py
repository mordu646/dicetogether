"""Tests für die Sprachwahl je Konto und den englischen Katalog der Charaktererstellung."""
import re

import pytest
from starlette.testclient import TestClient

from dicetogether import englisch, regeln, regelwerk
from dicetogether.konten import Konten
from dicetogether.speicher import Ungueltig

from conftest import anmelden


# ---------------------------------------------------------------- Vollständigkeit der englischen Texte

def test_jeder_katalogeintrag_hat_einen_englischen_text():
    for liste, texte in ((regelwerk.HINTERGRUENDE, englisch.HINTERGRUENDE), (regelwerk.VORZUEGE, englisch.VORZUEGE),
                         (regelwerk.CYBERWARE, englisch.CYBERWARE), (regelwerk.CYBER_PAKETE, englisch.CYBER_PAKETE)):
        assert {x["key"] for x in liste} == set(texte)
    for s in regelwerk.SCHWERPUNKTE:
        assert len(englisch.SCHWERPUNKTE[s["key"]]) == len(s["stufen"]), s["key"]
    assert set(englisch.SCHWERPUNKTE) == {s["key"] for s in regelwerk.SCHWERPUNKTE}
    assert {c["art"] for c in regelwerk.CYBERWARE} <= set(englisch.CYBER_ARTEN)
    assert {t for p in regelwerk.STARTPAKETE for t, _ in p["extra"]} <= set(englisch.STARTPAKET_EXTRA)
    assert set(englisch.ATTRIBUTE) == {k for k, _, _ in regeln.ATTRIBUTE}
    assert set(englisch.FERTIGKEITEN) == {k for k, _, _ in regeln.FERTIGKEITEN}
    # eigene Kurzfassungen, keine Würfel in deutscher Schreibweise
    alle = [*englisch.HINTERGRUENDE.values(), *englisch.VORZUEGE.values(), *englisch.CYBERWARE.values(),
            *(t for st in englisch.SCHWERPUNKTE.values() for t in st)]
    assert not [t for t in alle if re.search(r"\dW\d", t)]


def test_englischer_katalog_aendert_den_deutschen_nicht():
    deutsch = regelwerk.katalog_json()
    en = englisch.katalog(deutsch)
    assert deutsch["vorzuege"][0]["name"] == "Gebildet" and en["vorzuege"][0]["name"] == "Educated"
    assert en["hintergruende"][0]["kurz"] == englisch.HINTERGRUENDE["streuner"]
    assert en["schwerpunkte"][0]["stufen"] == englisch.SCHWERPUNKTE["fahrass"]
    assert next(w for w in en["waffen"] if w["key"] == "leichte_pistole")["schaden"] == "1d6"
    assert next(w for w in en["waffen"] if w["key"] == "messer")["schock"] == "1/AC 15"
    assert next(w for w in deutsch["waffen"] if w["key"] == "leichte_pistole")["schaden"] == "1W6"
    assert next(w for w in deutsch["waffen"] if w["key"] == "messer")["schock"] == "1/RK 15"


def test_unbekannte_eintraege_bleiben_deutsch():
    """Zusatzregeln können eigene Einträge mitbringen – ohne englischen Text bleibt der deutsche stehen."""
    deutsch = regelwerk.katalog_json()
    deutsch["vorzuege"] = [*deutsch["vorzuege"], {"key": "neu", "name": "Neu", "kurz": "Nur deutsch."}]
    neu = englisch.katalog(deutsch)["vorzuege"][-1]
    assert neu["name"] == "Neu" and neu["kurz"] == "Nur deutsch."


# ---------------------------------------------------------------- Sprache je Konto

def test_sprache_am_konto(tmp_path):
    k = Konten(tmp_path)
    mira = k.anlegen("Mira", "spielen123")
    assert mira["sprache"] is None  # noch nicht gewählt → die Anmeldung fragt
    with pytest.raises(Ungueltig):
        k.sprache_setzen(mira["id"], "fr")
    assert k.sprache_setzen(mira["id"], "en")["sprache"] == "en"
    assert Konten(tmp_path).holen(mira["id"])["sprache"] == "en"  # bleibt nach Neustart


def test_sprache_ueber_die_api(app_bauen):
    with TestClient(app_bauen()) as client:
        assert client.put("/api/ich/sprache", json={"sprache": "en"}).status_code == 401
        ich = anmelden(client, "Mira", "spieler", "spielen123")
        assert ich["sprache"] is None
        assert client.put("/api/ich/sprache", json={"sprache": "xx"}).status_code == 400
        assert client.put("/api/ich/sprache", json={"sprache": "en"}).json() == {"sprache": "en"}
        assert client.get("/api/anmeldung").json()["ich"]["sprache"] == "en"
        assert client.post("/api/anmeldung", json={"name": "Mira", "passwort": "spielen123"}).json()["sprache"] == "en"
        en = client.get("/api/regelwerk?sprache=en").json()
        de = client.get("/api/regelwerk").json()
        assert en["hintergruende"][0]["name"] == "Bum" and de["hintergruende"][0]["name"] == "Straßenstreuner"
