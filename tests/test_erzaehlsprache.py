"""Erzählsprache je Kampagne: Die KI erzählt auf Deutsch oder Englisch, Tisch-Meldungen sieht jeder in seiner Sprache."""
import re

import pytest
from starlette.testclient import TestClient

from dicetogether import gedaechtnis, inventar, meldungen_en, regelwerk, sitzung, spielleiter as sl
from dicetogether.speicher import neuer_charakter
from dicetogether.stimme import Stimme, Stimmen

from conftest import anmelden

DEUTSCH = re.compile(r"[äöüßÄÖÜ„]|\b(jetzt|verstaut|griffbereit|Waffe|abgegeben|angezogen|RK|EP|Stufe|Stück|Ladungen|Dosen|Schuss|Sitzung|Runde)\b")


def test_tisch_meldungen_haben_einen_englischen_text():
    c = neuer_charakter("Kira") | {"id": "k", "ep": 5}
    texte = ["Runde 2: Die Gegner sind am Zug.", "🏁 Sitzung 3 beendet.\n⭐ " + sitzung.ep_text(c, 1) + " – saved Mo",
             "⭐ " + sitzung.ep_text({**c, "ep": 0}, 1), "⭐ " + sitzung.ep_text(c, 3),
             "⚠ Kira hat kein „Seil“ dabei.", "⚠ „Rex“ ist keine Spielerfigur – nichts verbraucht."]
    for k in regelwerk.KATALOG:
        for name in (k["name"], f"3 {k['name']}"):
            felder, text = inventar.nehmen(c, {"befehl": "nehmen", "name": name, "ort": "verstaut"})
            texte.append(text)
            da = c | felder
            texte.append(inventar.nehmen(da, {"befehl": "nehmen", "name": name, "ort": "griffbereit"})[1])
            if weg := inventar.anwenden(da, {"befehl": "abgeben", "name": k["name"]}):
                texte.append(weg[1])
    texte.append(inventar.anwenden(c, {"befehl": "geld", "betrag": -150})[1])
    assert not {t: en for t in texte if DEUTSCH.search(en := meldungen_en.englisch_zeilen(t))}


@pytest.mark.parametrize("de,en", [
    ("🎒 Kira: Traumapflaster (2 Stück) → jetzt Traumapflaster (5 Stück) (verstaut)", "🎒 Kira: Trauma Patch (2 pcs) → now Trauma Patch (5 pcs) (stowed)"),
    ("🎒 Kira: Chip für Vargas (verstaut)", "🎒 Kira: Chip für Vargas (stowed)"),  # eigene Namen bleiben
    ("🏁 Sitzung 3 beendet.\n⭐ Kira +3 EP (jetzt 7) – ⬆ Stufe 3 möglich! – saved Mo",
     "🏁 Session 3 has ended.\n⭐ Kira +3 XP (now 7) – ⬆ level 3 available! – saved Mo"),
])
def test_tisch_meldung(de, en):
    assert meldungen_en.englisch_zeilen(de) == en


def test_englische_antwort_wird_verstanden():
    kira = neuer_charakter("Kira") | {"id": "k"}
    roh = """Rain hits the docks. “Took you long enough,” Vargas says.

[SCENE Pier 9 | midnight]
[NPC Mama Vargas | fixer, owes the group]
[SAVE Kira | Evasion | -1 | the crane falls]
[CHECK Kira | Sneak | 10 | 0 | past the guards]
[STATUS Kira | back to normal]
[MONEY Kira | +$2,000]
[GELD Kira | -1.500]
[ITEM Kira | Trauma Patch (2 pcs) | readied]
[LOOT 3 Trauma Patch]
[COMBAT END]"""
    e = sl.auswerten(roh, [kira])
    assert e["text"] == "Rain hits the docks. “Took you long enough,” Vargas says."
    assert e["szene"] == {"titel": "Pier 9", "untertitel": "midnight"}
    assert e["gedaechtnis"][0]["typ"] == "nsc" and e["kampf"] == [{"befehl": "ende"}]
    assert [(p["art"], p["titel"], p["ziel"]) for p in e["proben"] if p["art"] == "probe"] == [("probe", "Schleichen", 10)]
    assert e["proben"][0]["rettung"] == "ausweichen"
    assert [b["betrag"] for b in e["inventar"] if b["befehl"] == "geld"] == [2000, -1500]
    assert inventar.nehmen(kira, next(b for b in e["inventar"] if b["befehl"] == "nehmen"))[1] == "🎒 Kira: Traumapflaster (2 Stück) (griffbereit)"
    assert e["funde"][0]["name"] == "Traumapflaster (3 Stück)"
    assert sl._norm(e["status"][0]["zustand"]) in sl.STATUS_ENDE
    assert sl.aufforderung(e["proben"], "en") == "Kira, make a saving throw: Evasion. Kira, roll Sneak against 10."


@pytest.mark.parametrize("roh", ["(Table, the facts disagree.)\n\nRain.", "(Note: I skipped the roll.)\nRain.",
                                 "Rain.\n(Note to the GM: be careful.)", "Rain.\nDice result – Kira: 9"])
def test_englische_kommentare_fallen_weg(roh):
    assert sl.anzeigetext(roh) == "Rain."


def test_klammern_der_geschichte_bleiben():
    assert sl.anzeigetext("(Tables overturned, they run.)\n[Attacking] Rain.") == "(Tables overturned, they run.)\n[Attacking] Rain."


def test_sitzungsende_auf_englisch():
    kira, mo = ({"id": n, "name": n, "ziele": ""} for n in ("Kira", "Mo"))
    v = sitzung.auswerten("RECAP:\nIt rained.\n\nXP:\nKira | 3 | clever", [kira, mo], "en")
    assert v["rueckblick"] == "It rained." and [(e["ep"], e["grund"]) for e in v["ep"]] == [(3, "clever"), (2, "was there")]
    assert "auf Englisch" in sitzung.anfrage([kira], [], "", "en")[0]["content"]
    assert "auf Deutsch" in sitzung.anfrage([kira], [], "")[0]["content"]


def test_sprache_je_kampagne(app_bauen):
    with TestClient(app_bauen()) as c:
        anmelden(c, "Mira", "spieler", "spielen123")
        assert c.put("/api/einstellungen", json={"sprache": "en"}).status_code == 403
        anmelden(c, "Alex", "sl", "geheim123")
        assert c.put("/api/einstellungen", json={"sprache": "xx"}).status_code == 400
        k = c.app.state.spielleiter.kampagne
        assert k.sprache == "de" and "Language" not in str(sl.nachrichten_bauen(k.kopf(), [], [], {}))
        assert c.put("/api/einstellungen", json={"sprache": "en"}).json()["sprache"] == "en"
        chat = sl.nachrichten_bauen(k.kopf(), [], [], {})
        assert "englischsprachigen" in chat[0]["content"] and chat[-1]["content"].endswith(sl.ERINNERE_ENGLISCH)
        k.neu("Zweites Abenteuer")
        assert k.sprache == "en" == sl.Kampagne(k.datei.parent).sprache  # bleibt, auch nach einem Neustart


@pytest.mark.parametrize("kopf,sprache", [({"X-Sprache": "en"}, "en"), ({}, "de")])
def test_wer_englisch_einrichtet_spielt_englisch(app_bauen, kopf, sprache):
    with TestClient(app_bauen()) as c:
        code = c.app.state.konten.einrichtungscode
        r = c.post("/api/anmeldung/einrichten", json={"code": code, "name": "Alex", "passwort": "geheim123"}, headers=kopf)
        assert r.status_code == 201 and c.app.state.spielleiter.kampagne.sprache == sprache


def test_stimme_folgt_der_erzaehlsprache(tmp_path):
    (tmp_path / "de.onnx").touch()
    sprache = "de"
    s = Stimmen({"de": Stimme(tmp_path / "de.onnx"), "en": Stimme(tmp_path / "en.onnx")}, lambda: sprache)
    assert s.verfuegbar
    sprache = "en"
    assert not s.verfuegbar


def test_wiki_datei_in_der_sprache_des_kontos(app_bauen):
    with TestClient(app_bauen()) as c:
        anmelden(c)
        c.post("/api/gedaechtnis", json={"typ": "faden", "name": "Der Kurier", "beschreibung": "verschwunden"})
        assert "## Offene Fäden" in c.get("/api/gedaechtnis/export").text
        c.put("/api/ich/sprache", json={"sprache": "en"})
        r = c.get("/api/gedaechtnis/export")  # ein Link schickt keine Kopfzeile mit
    assert r.text.startswith("# Campaign wiki – no name\n\n## Open threads\n\n### Der Kurier\n\n*Session 1*")
    assert "Wiki-Campaign.md" in r.headers["content-disposition"]
    assert len(gedaechtnis.GRUPPEN_EN) == len(gedaechtnis.GRUPPEN)


def test_abbruch_des_nachtrags_kennt_der_browser_auf_englisch():
    quelle = (sl.Path(sl.__file__).parent / "app.py").read_text(encoding="utf-8")
    satz = "Die KI hat unterwegs abgebrochen (siehe Server-Log) – bisherige Vorschläge bleiben."
    assert satz in quelle and satz in meldungen_en.ANZEIGE
    viele = "Schon 500 Vorschläge – erst diese übernehmen, dann noch einmal nachtragen (Notiertes schlägt die KI nicht wieder vor)."
    assert meldungen_en.englisch_zeilen(viele).startswith("Already 500 suggestions")
