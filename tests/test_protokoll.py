"""Protokoll (dicetogether.db): lückenlos, in Tisch-Reihenfolge, übernimmt Bestehendes, weg nur mit „komplett löschen“."""
import sqlite3

import pytest

from dicetogether import datenbank
from dicetogether import spielleiter as sl
from dicetogether.speicher import Ungueltig, json_schreiben


def wirft(*_):
    raise sqlite3.OperationalError("database or disk is full")


def texte(k, **mehr):
    return [(e["rolle"], e["text"]) for e in k.protokoll.liste(k.kennung[0], **mehr)]


def test_reihenfolge_wie_am_tisch_und_korrekturen(tmp_path):
    k = sl.Kampagne(tmp_path)
    k.anhaengen("spieler", "Kira", "Ich knacke das Schloss.", charakter_id="c1")
    platz = k.anhaengen("spielleitung", "Spielleitung", "", schreibt=True)
    k.anhaengen("spieler", "Rex", "Während sie schrieb")
    assert texte(k) == [("spieler", "Ich knacke das Schloss."), ("spieler", "Während sie schrieb")]  # ohne Platzhalter
    k.ersetzen(platz["id"], text="Das Schloss klickt.", proben=[{"id": "p1"}])
    assert texte(k) == [("spieler", "Ich knacke das Schloss."), ("spielleitung", "Das Schloss klickt."),
                        ("spieler", "Während sie schrieb")]
    eintrag = k.protokoll.liste(k.kennung[0])[1]
    assert eintrag["mehr"] == {"proben": [{"id": "p1"}]} and eintrag["sitzung"] == 1
    assert k.protokoll.liste(k.kennung[0])[0]["charakter_id"] == "c1"
    k.korrigieren(platz["id"], "Das Schloss klickt leise.")
    assert texte(k)[1] == ("spielleitung", "Das Schloss klickt leise.")
    assert k.protokoll.fassungen(eintrag["nr"]) == ["Das Schloss klickt."]


def test_neu_erzaehlt_bleibt_als_entfernt_platzhalter_verschwindet(tmp_path):
    k = sl.Kampagne(tmp_path)
    alt = k.anhaengen("spielleitung", "Spielleitung", "Version eins.")
    platz = k.anhaengen("spielleitung", "Spielleitung", "", schreibt=True)
    assert k.entfernen(alt["id"]) and k.entfernen(platz["id"])
    assert texte(k) == []
    assert texte(k, entfernte=True) == [("spielleitung", "Version eins.")]
    assert k.protokoll.liste(k.kennung[0], entfernte=True)[0]["entfernt"]


def test_kuerzen_und_leeren_lassen_das_protokoll_stehen(tmp_path, monkeypatch):
    monkeypatch.setattr(sl, "MAX_VERLAUF", 3)
    k = sl.Kampagne(tmp_path)
    ids = [k.anhaengen("spieler", "Kira", f"Zeile {i}")["id"] for i in range(5)]
    k.zusammenfassung_setzen("Bisher …", ids[3], vorher="")
    k.anhaengen("spieler", "Kira", "Zeile 5")
    assert len(k.d["verlauf"]) < 6 and len(texte(k)) == 6
    k.verlauf_leeren()
    assert len(texte(k)) == 6


def test_sitzungsnummer(tmp_path):
    k = sl.Kampagne(tmp_path)
    k.anhaengen("spieler", "Kira", "Abend eins")
    k.sitzung_abschliessen("Rückblick", [])
    k.anhaengen("spieler", "Kira", "Abend zwei")
    assert [e["sitzung"] for e in k.protokoll.liste(k.kennung[0])] == [1, 2]


def test_neustart_ohne_doppelte_und_ohne_platzhalter(tmp_path):
    k = sl.Kampagne(tmp_path)
    k.anhaengen("spieler", "Kira", "Hallo")
    k.anhaengen("spielleitung", "Spielleitung", "", schreibt=True)  # beim Beenden noch am Schreiben
    neu = sl.Kampagne(tmp_path)
    assert texte(neu) == [("spieler", "Hallo")]
    zeilen = neu.protokoll.db.execute("SELECT count(*) FROM protokoll").fetchone()[0]
    assert zeilen == 1  # Platzhalter auch aus der Datenbank weg
    assert neu.protokoll.db.execute("PRAGMA user_version").fetchone()[0] == len(datenbank.SCHEMA)


def test_bestehende_kampagne_und_archive_werden_uebernommen(tmp_path):
    """Erster Start mit Protokoll: laufender Verlauf (mit Sitzungen) und beendete Abenteuer kommen hinein."""
    verlauf = [{"id": f"e{i}", "rolle": "spieler", "name": "Kira", "text": f"Zeile {i}"} for i in range(5)]
    json_schreiben(tmp_path / "kampagne.json", {
        "id": "aaaaaaaaaaaa", "name": "Night City", "verlauf": verlauf,
        "sitzungen": [{"nr": 1, "bis_id": "e1"}, {"nr": 2, "bis_id": "e3"}]})
    json_schreiben(tmp_path / "kampagnen" / "bbbbbbbbbbbb.json", {
        "id": "bbbbbbbbbbbb", "name": "Alt", "verlauf": [{"id": "x", "rolle": "spielleitung", "name": "SL", "text": "Es war einmal."},
                                                        {"kaputt": True}]})
    k = sl.Kampagne(tmp_path)
    assert [(e["nid"], e["sitzung"]) for e in k.protokoll.liste("aaaaaaaaaaaa")] == [
        ("e0", 1), ("e1", 1), ("e2", 2), ("e3", 2), ("e4", 3)]
    assert [e["text"] for e in k.protokoll.liste("bbbbbbbbbbbb")] == ["Es war einmal."]
    # was im Archiv steht, fehlt nach dem nächsten Start nie im Protokoll (z. B. nach einem gescheiterten Schreiben)
    k.datenbank.loeschen("bbbbbbbbbbbb")
    assert [e["text"] for e in sl.Kampagne(tmp_path).protokoll.liste("bbbbbbbbbbbb")] == ["Es war einmal."]
    assert k.protokoll.liste("aaaaaaaaaaaa")[0]["zeit"] is None  # nachträglich übernommen: Zeitpunkt unbekannt


def test_abgleich_holt_fehlendes_und_korrekturen_nach(tmp_path, monkeypatch):
    k = sl.Kampagne(tmp_path)
    n = k.anhaengen("spielleitung", "Spielleitung", "Erste Fassung")
    monkeypatch.setattr(k.protokoll, "anhaengen", wirft)
    monkeypatch.setattr(k.protokoll, "korrigieren", wirft)
    k.anhaengen("spieler", "Kira", "Geht trotzdem")  # das Spiel läuft weiter
    k.korrigieren(n["id"], "Zweite Fassung")
    assert [e["text"] for e in k.offene()] == ["Zweite Fassung", "Geht trotzdem"]
    monkeypatch.undo()  # Platte wieder frei
    k.anhaengen("spieler", "Rex", "Später, aber geschrieben")
    neu = sl.Kampagne(tmp_path)
    assert texte(neu) == [("spielleitung", "Zweite Fassung"), ("spieler", "Geht trotzdem"),
                          ("spieler", "Später, aber geschrieben")]  # Nachgetragenes an seiner Stelle
    assert neu.protokoll.fassungen(neu.protokoll.liste(neu.kennung[0])[0]["nr"]) == ["Erste Fassung"]


def test_platzhalter_mit_gescheitertem_fertig_kommt_an_seine_stelle(tmp_path, monkeypatch):
    k = sl.Kampagne(tmp_path)
    platz = k.anhaengen("spielleitung", "Spielleitung", "", schreibt=True)
    k.anhaengen("spieler", "Rex", "Während sie schrieb")
    monkeypatch.setattr(k.protokoll, "fertig", wirft)
    k.ersetzen(platz["id"], text="Fertig.")
    assert texte(sl.Kampagne(tmp_path)) == [("spielleitung", "Fertig."), ("spieler", "Während sie schrieb")]


def test_zusatzfelder_werden_nachgezogen(tmp_path):
    k = sl.Kampagne(tmp_path)
    k.anhaengen("spielleitung", "Spielleitung", "Würfelt!", proben=[
        {"id": "a", "art": "probe", "charakter_id": "k", "fertigkeit": "schleichen"}],
        funde=[{"id": "f1", "name": "Pistole", "genommen": ""}])
    k.probe_abhaken({"id": "w1", "art": "probe", "charakter_id": "k", "fertigkeit": "schleichen"})
    k.fund_markieren("Kira", fid="f1")
    mehr = k.protokoll.liste(k.kennung[0])[0]["mehr"]
    assert mehr["proben"][0]["erledigt"] == "w1" and mehr["funde"][0]["genommen"] == "Kira"


def test_kaputte_datenbank_haelt_das_spiel_nicht_auf(tmp_path):
    (tmp_path / "dicetogether.db").write_bytes(b"kein SQLite" * 100)
    k = sl.Kampagne(tmp_path)
    k.anhaengen("spieler", "Kira", "Läuft")
    assert texte(k) == [("spieler", "Läuft")]  # vorerst nur im Arbeitsspeicher


def test_misslungenes_loeschen_meldet_sich(tmp_path, monkeypatch):
    k = sl.Kampagne(tmp_path)
    k.anhaengen("spieler", "Kira", "Bleibt")
    alt = k.kennung[0]
    monkeypatch.setattr(k.datenbank, "loeschen", wirft)
    with pytest.raises(sqlite3.OperationalError):
        k.neu("Neu", archivieren=False)
    assert k.kennung[0] == alt and k.offene()  # nichts halb gelöscht


def test_nur_komplett_loeschen_loescht(tmp_path):
    k = sl.Kampagne(tmp_path)
    erste = k.kennung[0]
    k.anhaengen("spieler", "Kira", "Archiviert")
    k.neu("Zweites")
    zweite = k.kennung[0]
    k.anhaengen("spieler", "Kira", "Gelöscht")
    k.neu("Drittes", archivieren=False)
    assert [e["text"] for e in k.protokoll.liste(erste)] == ["Archiviert"]
    assert k.protokoll.liste(zweite) == []
    assert k.archiv_loeschen(erste) and k.protokoll.liste(erste) == []


def test_nachgetragenes_landet_nicht_zwischen_alten_eintraegen(tmp_path, monkeypatch):
    """Fehlt ein Eintrag am Anfang des (gekürzten) Verlaufs, gehört er hinter das, was schon im Protokoll steht."""
    monkeypatch.setattr(sl, "MAX_VERLAUF", 3)
    k = sl.Kampagne(tmp_path)
    ids = [k.anhaengen("spieler", "Kira", f"Alt {i}")["id"] for i in range(4)]
    k.zusammenfassung_setzen("Bisher …", ids[-1], vorher="")
    echt = k.protokoll.anhaengen
    monkeypatch.setattr(k.protokoll, "anhaengen", wirft)
    k.anhaengen("spieler", "Kira", "Fehlte")
    monkeypatch.setattr(k.protokoll, "anhaengen", echt)  # (undo würde auch MAX_VERLAUF zurücksetzen)
    k.anhaengen("spieler", "Kira", "Danach")
    entfernt = k.anhaengen("spielleitung", "Spielleitung", "Wird neu erzählt")
    k.entfernen(entfernt["id"])
    k.anhaengen("spieler", "Kira", "Zuletzt")
    assert [t for _, t in texte(sl.Kampagne(tmp_path))] == ["Alt 0", "Alt 1", "Alt 2", "Alt 3", "Fehlte", "Danach",
                                                             "Zuletzt"]


def test_antwort_ohne_platzhalter_im_protokoll(tmp_path, monkeypatch):
    k = sl.Kampagne(tmp_path)
    monkeypatch.setattr(k.protokoll, "anhaengen", wirft)
    platz = k.anhaengen("spielleitung", "Spielleitung", "", schreibt=True)
    monkeypatch.undo()
    k.ersetzen(platz["id"], text="Trotzdem da.")
    assert texte(k) == [("spielleitung", "Trotzdem da.")]


def test_gescheitertes_commit_laesst_keine_transaktion_offen(tmp_path):
    db = datenbank.Datenbank(tmp_path / "x.db")
    try:
        with db.transaktion() as c:
            c.execute("SELECT 1")
            raise sqlite3.OperationalError("database or disk is full")
    except sqlite3.OperationalError:
        pass
    assert not db.db.in_transaction


def test_neu_erzaehlt_nach_gescheitertem_fertig_bleibt_mit_text(tmp_path, monkeypatch):
    k = sl.Kampagne(tmp_path)
    platz = k.anhaengen("spielleitung", "Spielleitung", "", schreibt=True)
    monkeypatch.setattr(k.protokoll, "fertig", wirft)
    k.ersetzen(platz["id"], text="Version eins.")
    monkeypatch.undo()
    k.entfernen(platz["id"])  # „neu erzählen“
    assert texte(k, entfernte=True) == [("spielleitung", "Version eins.")] and texte(k) == []


def test_notbetrieb_verweigert_endgueltiges_loeschen(tmp_path):
    (tmp_path / "dicetogether.db").write_bytes(b"kein SQLite" * 100)
    k = sl.Kampagne(tmp_path)
    with pytest.raises(Ungueltig):
        k.neu("Neu", archivieren=False)
    k.neu("Neu")  # archivieren geht weiterhin


def test_alte_spieltisch_datenbank_wird_mit_inhalt_uebernommen(tmp_path):
    """Bis 10.12.2026 hieß die Datei spieltisch.db – der Umzug nimmt sie samt WAL mit, eine neue gewinnt immer."""
    alt = sqlite3.connect(tmp_path / "spieltisch.db")
    alt.execute("PRAGMA journal_mode=WAL")
    alt.execute("CREATE TABLE probe (text)")
    alt.execute("INSERT INTO probe VALUES ('erhalten')")
    alt.commit()  # steht bei offener Verbindung nur in spieltisch.db-wal (wie nach einem Absturz)
    assert (tmp_path / "spieltisch.db-wal").stat().st_size > 0
    datenbank.alte_datei_umziehen(tmp_path)
    assert not list(tmp_path.glob("spieltisch.db*"))
    neu = sqlite3.connect(tmp_path / "dicetogether.db")
    assert neu.execute("SELECT text FROM probe").fetchall() == [("erhalten",)]
    neu.close()
    alt.close()
    (tmp_path / "spieltisch.db").write_bytes(b"alt")
    datenbank.alte_datei_umziehen(tmp_path)  # gibt es dicetogether.db schon, bleibt alles, wie es ist
    assert (tmp_path / "spieltisch.db").read_bytes() == b"alt"
