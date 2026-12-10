"""Langzeitgedächtnis: Einträge der KI, Abruf passend zur Lage, Löschen nur mit dem Abenteuer."""
import sqlite3

import pytest

from dicetogether import gedaechtnis as gd
from dicetogether import spielleiter as sl
from dicetogether.datenbank import Datenbank
from dicetogether import sitzung


@pytest.fixture
def g(tmp_path):
    return gd.Gedaechtnis(Datenbank(tmp_path / "dicetogether.db"))


def namen(eintraege):
    return [e["name"] for e in eintraege]


def test_zusammenfuegen_behaelt_kern_und_neuestes(monkeypatch):
    assert gd.zusammenfuegen("Fixerin im Hafen", "fixerin im hafen") == "Fixerin im Hafen"  # nichts Neues
    assert gd.zusammenfuegen("trägt Totenkopf-Tattoo", "tot") == "trägt Totenkopf-Tattoo · tot"  # Wörter, nicht Buchstaben
    assert gd.zusammenfuegen("Fixerin", "schuldet Kira Geld") == "Fixerin · schuldet Kira Geld"
    monkeypatch.setattr(gd, "MAX_BESCHREIBUNG", 25)
    assert gd.zusammenfuegen("Fixerin · alt eins · alt zwei", "ganz neu") == "Fixerin · ganz neu"


def test_eintragen_ergaenzen_erledigen(g):
    assert g.eintragen("k1", 1, "nsc", "Mama  Vargas", "Fixerin im Hafen")
    assert not g.eintragen("k1", 2, "nsc", "mama vargas", "Fixerin im Hafen")  # gleicher Name, nichts Neues
    assert g.eintragen("k1", 2, "nsc", "Mama Vargas", "hat die Gruppe verraten")
    assert not g.eintragen("k1", 2, "gott", "Zeus", "gibt es nicht") and not g.eintragen("k1", 2, "ort", "  ", "leer")
    e = g.liste("k1")[0]
    assert e["name"] == "Mama Vargas" and e["beschreibung"] == "Fixerin im Hafen · hat die Gruppe verraten"
    assert (e["zuerst"], e["zuletzt"]) == (1, 2)
    g.eintragen("k1", 2, "faden", "Der Chip für Arasaka", "Kira soll ihn bis Freitag liefern")
    g.eintragen("k1", 2, "faden", "Schulden bei Vargas", "2000 Eddies")
    assert not g.erledigen("k1", 3, "Gibt es nicht")
    assert g.erledigen("k1", 3, "Chip")  # Teil des Namens, eindeutig
    assert {e["name"]: e["status"] for e in g.liste("k1")}["Der Chip für Arasaka"] == "erledigt"
    assert g.eintragen("k1", 4, "faden", "der chip fuer arasaka", "")  # taucht wieder auf → wieder offen
    assert {e["name"]: e["status"] for e in g.liste("k1")}["Der Chip für Arasaka"] == "aktiv"
    assert g.liste("k2") == []


def test_erledigen_raet_nicht_bei_mehrdeutigem_namen(g):
    g.eintragen("k1", 1, "faden", "Chip liefern", "")
    g.eintragen("k1", 1, "faden", "Chip zerstören", "")
    assert not g.erledigen("k1", 1, "Chip")
    assert g.erledigen("k1", 1, "chip liefern")


def test_entfernen_und_loeschen(g):
    g.eintragen("k1", 1, "ort", "Lagerhaus 7", "")
    g.eintragen("k2", 1, "ort", "Lagerhaus 7", "")
    eid = g.liste("k1")[0]["id"]
    assert not g.entfernen("k2", eid)  # nur im eigenen Abenteuer
    assert g.entfernen("k1", eid) and g.liste("k1") == []
    g.datenbank.loeschen("k2")
    assert g.liste("k2") == []


def test_gleicher_name_trotz_satzzeichen(g):
    g.eintragen("k1", 1, "nsc", "Dr. Vale", "Ripperdoc")
    g.eintragen("k1", 1, "nsc", "Dr Vale", "schuldet Kira Geld")
    assert [(e["name"], e["beschreibung"]) for e in g.liste("k1")] == [("Dr. Vale", "Ripperdoc · schuldet Kira Geld")]
    assert namen(gd.erinnern(g.liste("k1"), "Wir gehen zu Dr.  Vale")) == ["Dr. Vale"]


def test_erledigen_nur_ganze_woerter(g):
    g.eintragen("k1", 1, "faden", "Chip", "liefern")
    assert not g.erledigen("k1", 1, "Lieferung an Chipdealer")
    assert g.erledigen("k1", 1, "Der Chip")  # „Chip“ steckt als ganzes Wort darin


def test_rueckgaengig(g):
    g.eintragen("k1", 1, "nsc", "Vargas", "Fixerin")
    g.eintragen("k1", 1, "faden", "Chip", "liefern")
    vorher = g.liste("k1")
    aenderungen = [g.eintragen("k1", 2, "nsc", "Viktor", "Verräter"), g.eintragen("k1", 2, "nsc", "Vargas", "lügt"),
                   g.erledigen("k1", 2, "Chip")]
    g.rueckgaengig("k1", aenderungen)
    assert g.liste("k1") == vorher  # auch zuletzt/geaendert: zählen nicht mehr als „gerade bewegt“
    fremd = {"id": vorher[0]["id"], "typ": "nsc", "schluessel": "viktor", "neu": True}  # Id aus einem Notbetrieb
    g.rueckgaengig("k1", [fremd])
    assert g.liste("k1") == vorher


def eintrag(name, typ="nsc", beschreibung="", status="aktiv"):
    return {"name": name, "schluessel": gd.norm(name), "typ": typ, "beschreibung": beschreibung, "status": status,
            "aliase": []}


def test_erinnern_waehlt_passendes():
    eintraege = [
        eintrag("Mama Vargas", beschreibung="Fixerin im Hafen"),
        eintrag("Der Händler", beschreibung="verkauft Waffen"),
        eintrag("Neon-Bar Kaskade", "ort", "Treffpunkt der Schmuggler am Kanal"),
        eintrag("Alter Auftrag", "faden", "erledigt", status="erledigt"),
        eintrag("Konvoi überfallen", "faden"), eintrag("Ratte finden", "faden"), eintrag("Schulden", "faden"),
        eintrag("Vierter Faden", "faden"),
        eintrag("Doktor Vale", beschreibung="Ripperdoc, operiert Schmuggler billig am Kanal"),
    ]
    lage = "Kira fragt nach Vargas. Die Gruppe trifft sich mit den Schmugglern unten am Kanal."
    gewaehlt = namen(gd.erinnern(eintraege, lage))
    assert gewaehlt[0] == "Mama Vargas"  # markantes Wort aus dem Namen
    assert "Der Händler" not in gewaehlt  # „der“ ist kein Name
    assert "Alter Auftrag" not in gewaehlt  # erledigt und nicht erwähnt
    assert gewaehlt[1:4] == ["Konvoi überfallen", "Ratte finden", "Schulden"]  # höchstens drei offene Fäden
    assert set(gewaehlt[4:]) == {"Neon-Bar Kaskade", "Doktor Vale"}  # teilen „Schmuggler“ + „Kanal“ mit der Lage
    assert namen(gd.erinnern(eintraege, "Der alte Auftrag von früher")) [:1] == ["Alter Auftrag"]
    assert len(gd.erinnern(eintraege, lage, anzahl=2)) == 2


def test_steuerzeilen_werden_erkannt_und_nicht_vorgelesen():
    erg = sl.auswerten("Mama Vargas grinst.\n[NSC Mama Vargas | Fixerin | trägt Goldzahn]\n[ORT Neon-Bar | laut]\n"
                       "[FADEN Der Chip | bis Freitag liefern]\n[ERLEDIGT Alter Auftrag]\n[FRAKTION ]", [])
    assert erg["text"] == "Mama Vargas grinst."
    assert erg["gedaechtnis"] == [
        {"typ": "nsc", "name": "Mama Vargas", "text": "Fixerin | trägt Goldzahn"},
        {"typ": "ort", "name": "Neon-Bar", "text": "laut"},
        {"typ": "faden", "name": "Der Chip", "text": "bis Freitag liefern"},
        {"typ": "erledigt", "name": "Alter Auftrag"}]
    vergessen = sl.auswerten("Da.\n[NSC Mama Vargas: Fixerin]\n[ORT Neon-Bar – laut]\n[NSC Jean-Luc]", [])["gedaechtnis"]
    assert [(e["name"], e["text"]) for e in vergessen] == [("Mama Vargas", "Fixerin"), ("Neon-Bar", "laut"), ("Jean-Luc", "")]


def test_prompt_bekommt_nur_passendes(tmp_path):
    k = sl.Kampagne(tmp_path)
    k.gedaechtnis_eintragen([{"typ": "nsc", "name": "Mama Vargas", "text": "Fixerin, schuldet Kira 500"},
                             {"typ": "ort", "name": "Orbitalstation", "text": "weit weg"}])
    k.anhaengen("spieler", "Kira", "Ich rufe Vargas an.")
    chat = sl.nachrichten_bauen(k.kopf(), k.offene(), [], {}, gedaechtnis=k.gedaechtnis_liste())
    letzte = chat[-1]["content"]
    assert "## Gedächtnis" in letzte and "Person Mama Vargas: Fixerin, schuldet Kira 500" in letzte
    assert "Orbitalstation" not in letzte
    assert "Gedächtnis" not in sl.nachrichten_bauen(k.kopf(), k.offene(), [], {})[-1]["content"]


def test_kampagne_gedaechtnis_und_komplett_loeschen(tmp_path, monkeypatch):
    k = sl.Kampagne(tmp_path)
    assert k.gedaechtnis_eintragen([{"typ": "faden", "name": "Chip", "text": "liefern"}])
    assert not k.gedaechtnis_eintragen([{"typ": "faden", "name": "Chip", "text": "liefern"}])
    assert k.gedaechtnis_eintragen([{"typ": "erledigt", "name": "Chip"}])
    assert [(e["name"], e["status"]) for e in k.gedaechtnis_liste()] == [("Chip", "erledigt")]
    platz = k.anhaengen("spielleitung", "Spielleitung", "Viktor taucht auf.")
    assert k.gedaechtnis_eintragen([{"typ": "nsc", "name": "Viktor", "text": "Verräter"}, {"typ": "faden", "name": "Chip",
                                                                                           "text": "doch nicht fertig"}],
                                   platz["id"])
    assert "Verräter" not in str(k.oeffentlich()["verlauf"])  # Spieler sehen den Verlauf – das Gedächtnis nicht
    assert [e["name"] for e in k.gedaechtnis_liste(ohne_antwort=platz["id"])] == ["Chip"]  # Prompt beim Neu-Erzählen
    k.entfernen(platz["id"])  # „neu erzählen“: Viktor war nie da, der Faden bleibt erledigt
    assert [(e["name"], e["status"], e["beschreibung"]) for e in k.gedaechtnis_liste()] == [("Chip", "erledigt", "liefern")]
    erste = k.kennung[0]
    k.neu("Zweites")  # archiviert: das Gedächtnis des alten Abenteuers bleibt
    assert k.gedaechtnis_liste() == [] and k.gedaechtnis.liste(erste)
    k.gedaechtnis_eintragen([{"typ": "ort", "name": "Hafen", "text": ""}])
    zweite = k.kennung[0]
    k.neu("Drittes", archivieren=False)
    assert k.gedaechtnis.liste(zweite) == []
    assert k.archiv_loeschen(erste) and k.gedaechtnis.liste(erste) == []

    def wirft(*_):
        raise sqlite3.OperationalError("database or disk is full")
    monkeypatch.setattr(k.gedaechtnis, "anwenden", wirft)
    monkeypatch.setattr(k.gedaechtnis, "liste", wirft)
    assert not k.gedaechtnis_eintragen([{"typ": "ort", "name": "Hafen", "text": ""}])  # das Spiel läuft weiter
    assert k.gedaechtnis_liste() == []


def test_ohne_aenderungen():
    def vorher(beschreibung, status, geaendert):
        return {"beschreibung": beschreibung, "status": status, "zuletzt": 1, "geaendert": geaendert}
    def k(eid, schluessel="x"):
        return {"id": eid, "typ": "nsc", "schluessel": schluessel}
    eintraege = [k(1) | vorher("Fixerin · lügt", "aktiv", 9), k(2) | vorher("neu", "aktiv", 8),
                 k(3) | vorher("liefern", "erledigt", 7), k(4) | vorher("still", "aktiv", 5)]
    aenderungen = [k(1) | {"vorher": vorher("Fixerin", "aktiv", 1)}, k(2) | {"neu": True},
                   k(3) | {"vorher": vorher("liefern", "aktiv", 6)},
                   k(1) | {"vorher": vorher("Fixerin · später", "aktiv", 9)},
                   k(4, "anderer") | {"neu": True}]  # Id gehört inzwischen einem anderen Eintrag: bleibt
    assert gd.ohne_aenderungen(eintraege, aenderungen) == [  # alter Stand, alte Reihenfolge
        k(3) | vorher("liefern", "aktiv", 6), k(4) | vorher("still", "aktiv", 5), k(1) | vorher("Fixerin", "aktiv", 1)]


def test_loeschen_erfasst_jede_tabelle_mit_kampagne(tmp_path):
    db = Datenbank(tmp_path / "x.db")
    db.db.execute("CREATE TABLE kuenftig (kampagne TEXT, x INTEGER)")
    db.db.execute("INSERT INTO kuenftig VALUES ('k1', 1), ('k2', 2)")
    db.loeschen("k1")
    assert db.db.execute("SELECT kampagne FROM kuenftig").fetchall() == [("k2",)]


def test_fuellwoerter_holen_nichts():
    erledigt = eintrag("Rache für Viktor", "faden", status="erledigt")  # käme nur, wenn sein Name fällt
    nsc = eintrag("Mann ohne Gesicht")
    assert namen(gd.erinnern([erledigt, nsc], "Ohne Geld geht für den Mann hier nichts")) == []
    assert namen(gd.erinnern([erledigt, nsc], "Wir suchen den Mann ohne Gesicht")) == ["Mann ohne Gesicht"]


def test_neuester_nachtrag_bleibt_ganz():
    alt, neu = "a" * 400, "b" * 300
    zusammen = gd.zusammenfuegen(alt, neu)
    assert len(zusammen) <= gd.MAX_BESCHREIBUNG and zusammen.endswith(" · " + neu) and zusammen.startswith("aaa")


def test_trennzeichen_im_text(g):
    g.eintragen("k1", 1, "nsc", "Vale", "Ripperdoc · Ex-Arasaka")
    assert g.liste("k1")[0]["beschreibung"] == "Ripperdoc, Ex-Arasaka"  # „ · “ trennt nur Nachträge


# ---------------------------------------------------------------- Etappe 3/4: andere Namen, Zusammenführen, Wiki

def test_doppelte_zusammenfuehren_und_andere_namen(g):
    g.eintragen("k1", 1, "nsc", "Mama Vargas", "Fixerin im Hafen")
    g.eintragen("k1", 2, "nsc", "Vargas", "schuldet Kira Geld")
    g.eintragen("k1", 2, "ort", "Arasaka Tower", "")
    g.eintragen("k1", 2, "ort", "Arasaka Plaza", "")
    g.eintragen("k1", 2, "faden", "Chip liefern", "")
    g.eintragen("k1", 2, "faden", "Chip zerstören", "")  # Fäden: nur sichere Dubletten
    paare = {(p["behalten"]["name"], p["weg"]["name"], p["sicher"]) for p in gd.doppelte(g.liste("k1"))}
    assert paare == {("Mama Vargas", "Vargas", True), ("Arasaka Tower", "Arasaka Plaza", False)}
    mama, vargas = (gd.finden(g.liste("k1"), "nsc", n) for n in ("Mama Vargas", "Vargas"))
    with pytest.raises(gd.Ungueltig):
        g.zusammenfuehren("k1", mama["id"], mama["id"])
    assert g.zusammenfuehren("k2", mama["id"], vargas["id"]) == set()  # fremdes Abenteuer
    assert g.zusammenfuehren("k1", mama["id"], vargas["id"]) == {mama["id"], vargas["id"]}
    e = gd.finden(g.liste("k1"), "nsc", "Vargas")  # jetzt unter anderem Namen zu finden
    assert (e["name"], e["aliase"], e["beschreibung"]) == ("Mama Vargas", ["Vargas"], "Fixerin im Hafen · schuldet Kira Geld")
    assert (e["zuerst"], e["zuletzt"]) == (1, 2)
    assert g.zusammenfuehren("k1", mama["id"], vargas["id"]) == set()  # schon geschehen
    g.eintragen("k1", 3, "nsc", "Vargas", "fährt ein Hovercar")  # die KI schreibt den alten Namen: kein neuer Eintrag
    assert [x["beschreibung"] for x in g.liste("k1") if x["typ"] == "nsc"] == [
        "Fixerin im Hafen · schuldet Kira Geld · fährt ein Hovercar"]
    assert "(auch: Vargas)" in gd.erinnerung_text(gd.finden(g.liste("k1"), "nsc", "Vargas"))


def test_aendern_neu_und_faden_unter_anderem_namen(g):
    eid = next(iter(g.neu("k1", 1, "faden", "Chip | liefern", "bis Freitag\n\n  an Arasaka ")))
    e = g.liste("k1")[0]
    assert (e["name"], e["beschreibung"]) == ("Chip liefern", "bis Freitag · an Arasaka")  # „|“ ist Trenner
    with pytest.raises(gd.Ungueltig):
        g.neu("k1", 1, "faden", "chip liefern", "")  # gibt es schon
    with pytest.raises(gd.Ungueltig):
        g.neu("k1", 1, "gott", "Zeus", "")
    g.neu("k1", 1, "faden", "Schulden", "")
    assert g.aendern("k1", eid, {"name": "Der Arasaka-Job", "beschreibung": "Chip liefern"}) == {eid}
    e = gd.finden(g.liste("k1"), "faden", "Der Arasaka-Job")
    assert e["aliase"] == ["Chip liefern"]  # der alte Name bleibt erkennbar
    with pytest.raises(gd.Ungueltig, match="passt schon zu „Schulden“"):
        g.aendern("k1", eid, {"name": "schulden"})
    with pytest.raises(gd.Ungueltig):
        g.aendern("k1", eid, {"status": "tot"})
    assert g.aendern("k1", 999, {"name": "x"}) == set()
    assert g.erledigen("k1", 2, "Chip liefern")  # auch unter dem alten Namen
    assert g.aendern("k1", eid, {"status": "aktiv", "aliase": ["Job", "job", "Der Arasaka-Job", ""]}) == {eid}
    assert gd.finden(g.liste("k1"), "faden", "Job")["aliase"] == ["Job"]  # ohne Doppelte und ohne den Namen selbst
    assert gd.erinnern(g.liste("k1"), "Was ist mit dem Job?")[0]["id"] == eid


def test_uebernehmen_am_sitzungsende(g):
    g.eintragen("k1", 1, "nsc", "Mama Vargas", "Fixerin")
    g.eintragen("k1", 1, "nsc", "Vargas", "alt")
    g.eintragen("k1", 1, "faden", "Chip liefern", "")
    ids = {e["name"]: e["id"] for e in g.liste("k1")}
    erg = g.uebernehmen("k1", 2, [
        {"art": "gleich", "behalten": ids["Mama Vargas"], "weg": ids["Vargas"]},
        {"art": "erledigt", "id": ids["Chip liefern"]},
        {"art": "erledigt", "id": ids["Mama Vargas"]},  # kein Faden: nichts
        {"art": "eintrag", "typ": "ort", "name": "Lagerhaus 7", "text": "am Hafen"}])
    stand = {e["name"]: e for e in g.liste("k1")}
    assert set(stand) == {"Mama Vargas", "Chip liefern", "Lagerhaus 7"}
    assert stand["Chip liefern"]["status"] == "erledigt" and stand["Lagerhaus 7"]["zuerst"] == 2
    assert erg == {ids["Mama Vargas"], ids["Vargas"], ids["Chip liefern"], stand["Lagerhaus 7"]["id"]}


def test_markdown():
    eintraege = [
        {"id": 1, "typ": "nsc", "name": "Mama Vargas", "schluessel": "mama vargas", "aliase": ["Vargas"],
         "beschreibung": "Fixerin · schuldet Kira Geld", "status": "aktiv", "zuerst": 1, "zuletzt": 3},
        {"id": 2, "typ": "faden", "name": "Chip", "schluessel": "chip", "aliase": [], "beschreibung": "liefern",
         "status": "erledigt", "zuerst": 2, "zuletzt": 2}]
    md = gd.markdown(eintraege, "Night City")
    assert md.startswith("# Kampagnen-Wiki – Night City\n")
    assert "## Personen\n\n### Mama Vargas\n\n*Sitzung 1–3 · auch: Vargas*\n\n- Fixerin\n- schuldet Kira Geld" in md
    assert "## Erledigte Fäden\n\n### Chip\n\n*Sitzung 2*\n\n- liefern\n" in md and "## Offene Fäden" not in md


def test_spielleitung_aendert_nimmt_neu_erzaehlen_nichts_mehr_zurueck(tmp_path):
    k = sl.Kampagne(tmp_path)
    platz = k.anhaengen("spielleitung", "Spielleitung", "Viktor taucht auf.")
    k.gedaechtnis_eintragen([{"typ": "nsc", "name": "Viktor", "text": "Verräter"},
                             {"typ": "ort", "name": "Hafen", "text": "nass"}], platz["id"])
    viktor = gd.finden(k.gedaechtnis_liste(), "nsc", "Viktor")
    assert k.gedaechtnis_aendern(k.gedaechtnis.aendern, viktor["id"], {"beschreibung": "Verräter, arbeitet für Arasaka"})
    k.entfernen(platz["id"])  # „neu erzählen“: der Hafen war nie da – Viktor hat die Spielleitung bestätigt
    assert [(e["name"], e["beschreibung"]) for e in k.gedaechtnis_liste()] == [("Viktor", "Verräter, arbeitet für Arasaka")]
    with pytest.raises(gd.Ungueltig):
        k.gedaechtnis_aendern(k.gedaechtnis.neu, 1, "gott", "Zeus", "")


def test_alte_datenbank_bekommt_andere_namen(tmp_path):
    from dicetogether.datenbank import SCHEMA
    datei = tmp_path / "dicetogether.db"
    alt = sqlite3.connect(datei)
    alt.executescript(f"{SCHEMA[0]}; {SCHEMA[1]}; PRAGMA user_version = 2;")
    alt.execute("INSERT INTO eintrag (kampagne, typ, name, schluessel, beschreibung, zuerst, zuletzt, geaendert) "
                "VALUES ('k1', 'nsc', 'Viktor', 'viktor', 'Verräter', 1, 1, 0)")
    alt.commit()
    alt.close()
    g = gd.Gedaechtnis(Datenbank(datei))
    assert g.datenbank.db.execute("PRAGMA user_version").fetchone()[0] == len(SCHEMA)
    assert [(e["name"], e["aliase"]) for e in g.liste("k1")] == [("Viktor", [])]


def test_wiki_nur_fuer_die_spielleitung(app_bauen):
    from starlette.testclient import TestClient
    from conftest import SPIELER, anmelden
    with TestClient(app_bauen(pdf_pause=60)) as c:
        anmelden(c, "Mira", "spieler", "spielen123")
        assert c.post("/api/gedaechtnis", json={"typ": "nsc", "name": "X"}).status_code == 403
        assert c.get("/api/gedaechtnis/export").status_code == 403
        anmelden(c)
        assert c.post("/api/gedaechtnis", json={"typ": "nsc", "name": "X"}, headers=SPIELER).status_code == 403  # Spieler-Tab
        c.put("/api/kampagne", json={"name": "Night City"})
        with c.websocket_connect("/live") as ws:
            ws.receive_json()
            assert c.post("/api/gedaechtnis", json={"typ": "nsc", "name": "Mama Vargas",
                                                    "beschreibung": "Fixerin\nim Hafen"}).status_code == 204
            mama = ws.receive_json()["eintraege"][0]
            assert c.post("/api/gedaechtnis", json={"typ": "nsc", "name": "Vargas"}).status_code == 204
            vargas = next(e for e in ws.receive_json()["eintraege"] if e["name"] == "Vargas")
            assert c.post("/api/gedaechtnis", json={"typ": "nsc", "name": "vargas"}).status_code == 400
            assert c.patch(f"/api/gedaechtnis/{vargas['id']}", json={"aliase": "kein Text"}).status_code == 400
            assert c.patch(f"/api/gedaechtnis/{vargas['id']}", json={"beschreibung": "schuldet Kira"}).status_code == 204
            ws.receive_json()
            assert c.post(f"/api/gedaechtnis/{mama['id']}/zusammen", json={"weg": vargas["id"]}).status_code == 204
            e, = ws.receive_json()["eintraege"]
            assert (e["name"], e["aliase"], e["beschreibung"]) == ("Mama Vargas", ["Vargas"], "Fixerin · im Hafen · schuldet Kira")
            for fehlt in (c.post(f"/api/gedaechtnis/{mama['id']}/zusammen", json={"weg": vargas["id"]}),
                          c.post(f"/api/gedaechtnis/{mama['id']}/zusammen", json={"weg": True}),
                          c.patch("/api/gedaechtnis/99", json={"name": "x"}), c.delete("/api/gedaechtnis/abc"),
                          c.delete(f"/api/gedaechtnis/{'9' * 19}")):
                assert fehlt.status_code == 404
            r = c.get("/api/gedaechtnis/export")
            assert r.status_code == 200 and r.headers["content-type"].startswith("text/markdown")
            assert "filename*=UTF-8''Wiki-Night-City.md" in r.headers["content-disposition"]
            assert "### Mama Vargas" in r.text and "auch: Vargas" in r.text
            assert c.delete(f"/api/gedaechtnis/{mama['id']}").status_code == 204
            assert ws.receive_json()["eintraege"] == []


def test_keine_namen_doppelt_und_status_nur_bei_faeden(g):
    vargas = next(iter(g.neu("k1", 1, "nsc", "Vargas", "")))
    mama = next(iter(g.neu("k1", 1, "nsc", "Mama Vargas", "")))
    with pytest.raises(gd.Ungueltig, match="passt schon zu „Vargas“"):
        g.aendern("k1", mama, {"aliase": ["Vargas"]})  # sonst passte „Vargas“ zu zwei Einträgen
    dritte = next(iter(g.neu("k1", 1, "nsc", "Die Alte", "")))
    assert g.zusammenfuehren("k1", mama, dritte)  # „Die Alte“ wandert mit
    assert gd.finden(g.liste("k1"), "nsc", "Die Alte")["id"] == mama
    viktor = next(iter(g.neu("k1", 1, "nsc", "Viktor", "")))
    g.aendern("k1", viktor, {"aliase": ["Vik"]})
    assert g.zusammenfuehren("k1", mama, viktor)
    assert gd.finden(g.liste("k1"), "nsc", "Vik")["name"] == "Mama Vargas"
    faden = next(iter(g.neu("k1", 1, "faden", "Verrat", "")))
    g.aendern("k1", faden, {"status": "erledigt"})
    g.aendern("k1", faden, {"typ": "nsc", "name": "Verräter"})  # kein Faden mehr: wieder aktiv
    assert gd.finden(g.liste("k1"), "nsc", "Verräter")["status"] == "aktiv"
    with pytest.raises(gd.Ungueltig, match="nur bei Fäden"):
        g.aendern("k1", faden, {"status": "erledigt"})


def test_alte_doppelte_namen_bleiben_bearbeitbar_und_nachtrag_macht_zuerst_frueher(g):
    a = next(iter(g.neu("k1", 5, "nsc", "Mama Vargas", "")))
    b = next(iter(g.neu("k1", 5, "nsc", "Vargas Junior", "")))
    with g.datenbank.transaktion() as db:  # so konnte es das alte Zusammenführen hinterlassen
        db.execute("UPDATE eintrag SET aliase = 'Vargas' WHERE id IN (?, ?)", (a, b))
    assert g.aendern("k1", a, {"beschreibung": "Fixerin"}) == {a}
    with pytest.raises(gd.Ungueltig):
        g.aendern("k1", a, {"aliase": ["Vargas", "vargas junior"]})  # neu hinzugefügt: wird geprüft
    g.uebernehmen("k1", 6, [{"art": "eintrag", "typ": "nsc", "name": "Mama Vargas", "text": "schon in Sitzung 1", "sitzung": 1}])
    e = gd.finden(g.liste("k1"), "nsc", "Mama Vargas")
    assert (e["zuerst"], e["zuletzt"]) == (1, 5)


def test_zusammenfuehren_nimmt_keine_fremden_namen_mit(g):
    a = next(iter(g.neu("k1", 1, "nsc", "Mama Vargas", "")))
    b = next(iter(g.neu("k1", 1, "ort", "Vargas’ Laden", "")))
    c = next(iter(g.neu("k1", 1, "nsc", "Vargas’ Laden", "")))  # gleicher Name, anderer Typ
    assert g.zusammenfuehren("k1", a, b)  # über Typgrenzen: „Vargas’ Laden“ passt schon zu c → wandert nicht mit
    assert gd.finden(g.liste("k1"), "nsc", "Vargas’ Laden")["id"] == c
    assert gd.finden(g.liste("k1"), "nsc", "Mama Vargas")["aliase"] == []


def test_doppelte_offen_und_erledigt_nicht_vorausgewaehlt_und_zusammenfuehren_zuerst(g):
    g.eintragen("k1", 1, "faden", "Chip liefern an Arasaka", "")
    g.eintragen("k1", 1, "faden", "Chip liefern", "")
    g.erledigen("k1", 1, "Chip liefern")
    paar, = gd.doppelte(g.liste("k1"))
    assert not paar["sicher"]
    g.eintragen("k1", 1, "faden", "Chip liefern", "")  # wieder offen
    ids = {e["name"]: e["id"] for e in g.liste("k1")}
    g.uebernehmen("k1", 2, [{"art": "erledigt", "id": ids["Chip liefern an Arasaka"]},
                            {"art": "gleich", "behalten": ids["Chip liefern an Arasaka"], "weg": ids["Chip liefern"]}])
    e, = g.liste("k1")
    assert (e["name"], e["status"]) == ("Chip liefern an Arasaka", "erledigt")  # erst zusammengeführt, dann erledigt
    g.eintragen("k1", 3, "faden", "Chip liefern an Arasaka", "wieder offen")
    g.eintragen("k1", 3, "faden", "Schulden", "")
    ids = {e["name"]: e["id"] for e in g.liste("k1")}
    g.uebernehmen("k1", 3, [{"art": "erledigt", "id": ids["Schulden"]},  # trifft den behaltenen Eintrag
                            {"art": "gleich", "behalten": ids["Chip liefern an Arasaka"], "weg": ids["Schulden"]}])
    assert [e["status"] for e in g.liste("k1")] == ["erledigt"]
    g.eintragen("k1", 4, "faden", "Chip liefern an Arasaka", "noch einmal")
    g.uebernehmen("k1", 4, [{"art": "erledigt", "id": None, "name": "Chip"}])  # ohne Id nur der genaue Name
    assert [e["status"] for e in g.liste("k1")] == ["aktiv"]


def test_kuerzen_behaelt_anfang_und_neuestes(monkeypatch):
    assert gd.beschreibung_aus("Fixerin\n" + "x" * 592) == "Fixerin · " + "x" * 590  # Anfang bleibt ganz
    monkeypatch.setattr(gd, "MAX_BESCHREIBUNG", 25)
    assert gd.beschreibung_aus("Fixerin\nalt eins\nalt zwei\nganz neu") == "Fixerin · ganz neu"
    assert gd.markdown([{"id": 1, "typ": "nsc", "name": "*Spider*", "schluessel": "spider", "aliase": ["Ghost_1"],
                         "beschreibung": "# kein Titel", "status": "aktiv", "zuerst": 1, "zuletzt": 1}], "A [B]").splitlines() == [
        "# Kampagnen-Wiki – A \\[B\\]", "", "## Personen", "", "### \\*Spider\\*", "", "*Sitzung 1 · auch: Ghost\\_1*", "",
        "- \\# kein Titel"]


def test_nachtrag_aus_dem_protokoll(app_bauen):
    from starlette.testclient import TestClient
    from conftest import anmelden
    from test_runde_regie import bis
    from test_spielleiter import ScheinModell
    modell = ScheinModell("[NSC Mama Vargas | Fixerin im Hafen]\n[FADEN Chip liefern | für Arasaka]\n[NSC Kira Tanaka | Runnerin]",
                          "[NSC Mama Vargas | Fixerin im Hafen]\n[ERLEDIGT Chip liefern]\n[ORT Lagerhaus 7 | am Kanal]")
    with TestClient(app_bauen(pdf_pause=60, llm=modell)) as c:
        anmelden(c, "Mira", "spieler", "spielen123")
        c.post("/api/charaktere", json={"name": "Kira"}, headers={"X-Modus": "spieler"})
        assert c.post("/api/gedaechtnis/nachtrag").status_code == 403
        anmelden(c)
        k = c.app.state.spielleiter.kampagne
        k.anhaengen("spieler", "Kira", "Wir treffen Mama Vargas im Hafen.", charakter_id=None)
        k.anhaengen("spielleitung", "Spielleitung", "Sie will, dass ihr den Chip liefert.")
        c.put("/api/kampagne", json={"fakten": ["Der Chip ist geliefert."]})
        with c.websocket_connect("/live") as ws:
            assert ws.receive_json()["nachtrag"]["vorschlaege"] == []
            assert c.post("/api/gedaechtnis/nachtrag").status_code == 202
            s = bis(ws, "nachtrag", lambda n: not n["nachtrag"]["laeuft"])[-1]["nachtrag"]
            assert (s["fertig"], s["gesamt"], s["fehler"]) == (2, 2, "")
            assert modell.formate == [sitzung.GEDAECHTNIS_SCHEMA] * 2  # strukturierte Ausgabe
            assert "Zusammenfassung und Fakten:\nFakt: Der Chip ist geliefert." in modell.anfragen[0][1]["content"]  # zuerst
            assert "Aus Sitzung 1:\nKira: Wir treffen Mama Vargas" in modell.anfragen[1][1]["content"]
            assert "Mama Vargas" in modell.anfragen[1][1]["content"].split("Schon notiert:")[1]  # kennt den Vorschlag
            assert [(v["art"], v.get("name"), v.get("id"), v["sitzung"]) for v in s["vorschlaege"]] == [
                ("eintrag", "Mama Vargas", None, 1), ("eintrag", "Chip liefern", None, 1),
                ("erledigt", "Chip liefern", None, 1), ("eintrag", "Lagerhaus 7", None, 1)]
            assert c.post("/api/gedaechtnis/nachtrag").status_code == 409  # erst übernehmen oder verwerfen
            assert c.post("/api/gedaechtnis/nachtrag/uebernehmen", json={"posten": []}).status_code == 400  # nichts abgehakt
            r = c.post("/api/gedaechtnis/nachtrag/uebernehmen", json={"posten": s["vorschlaege"][:3]})
            assert r.status_code == 200 and r.json()["geaendert"] == 2
            stand = {e["name"]: e["status"] for e in k.gedaechtnis_liste()}
            assert stand == {"Mama Vargas": "aktiv", "Chip liefern": "erledigt"}  # Lagerhaus nicht abgehakt
            nochmal = c.post("/api/gedaechtnis/nachtrag/uebernehmen", json={"posten": s["vorschlaege"][3:]})
            assert nochmal.status_code == 409  # schon übernommen (z. B. zweiter Tab)
            assert c.delete("/api/gedaechtnis/nachtrag").status_code == 204


def test_nachtrag_abschnitte_und_einordnen():
    zeilen = [(1, "a" * 10), (1, "b" * 10), (1, "c" * 10), (2, "d")]
    assert sitzung.abschnitte(zeilen, zeichen=25) == [(1, ["a" * 10, "b" * 10]), (1, ["c" * 10]), (2, ["d"])]
    kontext = []
    neue = [{"art": "eintrag", "typ": "faden", "name": "Chip", "text": "liefern", "bekannt": False, "an": True},
            {"art": "erledigt", "id": None, "name": "Chip", "an": True}]
    assert [v["sitzung"] for v in sitzung.nachtrag_einordnen(kontext, neue, 3)] == [3, 3]
    assert [(e["name"], e["status"]) for e in kontext] == [("Chip", "erledigt")]
    kontext = []
    sitzung.nachtrag_einordnen(kontext, sitzung.gedaechtnis_vorschlaege("[FADEN Chip | liefern]\n[FADEN Schulden | bei Vargas]", kontext, []), 1)
    erledigt = sitzung.gedaechtnis_vorschlaege("[ERLEDIGT Chip]\n[ERLEDIGT Schulden]", kontext, [])
    assert [(v["art"], v["name"], v["id"]) for v in erledigt] == [("erledigt", "Chip", None), ("erledigt", "Schulden", None)]


def test_entscheidungen_merken_abgelten_und_exportieren(g):
    erg = sl.auswerten("Raven grinst.\n[ENTSCHEIDUNG Drohnen gehackt | Raven hat die Drohnen gehackt – sie sind feindlich]", [])
    assert erg["text"] == "Raven grinst."
    assert erg["gedaechtnis"] == [{"typ": "entscheidung", "name": "Drohnen gehackt",
                                   "text": "Raven hat die Drohnen gehackt – sie sind feindlich"}]
    b = erg["gedaechtnis"][0]
    assert g.eintragen("k1", 1, b["typ"], b["name"], b["text"])
    eid = g.liste("k1")[0]["id"]
    assert g.erledigen("k1", 2, "Drohnen gehackt")  # [ERLEDIGT …] gilt auch für Entscheidungen
    assert g.liste("k1")[0]["status"] == "erledigt"
    g.aendern("k1", eid, {"status": "aktiv"})  # von Hand wieder offen – wie beim Faden
    assert g.liste("k1")[0]["status"] == "aktiv"
    g.aendern("k1", eid, {"status": "erledigt"})
    e = g.liste("k1")[0]
    assert gd.erinnerung_text(e) == "- Abgegoltene Entscheidung Drohnen gehackt: Raven hat die Drohnen gehackt – sie sind feindlich"
    md = gd.markdown(g.liste("k1"), "Rostheim")
    assert "## Abgegoltene Entscheidungen\n\n### Drohnen gehackt\n" in md and "offenen Folgen" not in md
    # Nachtrag: erst angelegt, dann im selben Lauf abgegolten (ohne Id, nur der genaue Name)
    g.uebernehmen("k1", 3, [{"art": "eintrag", "typ": "entscheidung", "name": "Funke verschont", "text": "lassen ihn laufen"},
                            {"art": "erledigt", "id": None, "name": "Funke verschont"}])
    assert gd.finden(g.liste("k1"), "entscheidung", "Funke verschont")["status"] == "erledigt"


def test_erinnern_holt_entscheidungen_der_beteiligten():
    eintraege = [eintrag(f"Wahl {n}", "entscheidung", f"Raven hat im Tunnel {n} entschieden") for n in "ABCD"]
    eintraege += [eintrag("Abgegolten", "entscheidung", "Raven hat im Tunnel bezahlt", status="erledigt"),
                  eintrag("Kira verraten", "entscheidung", "Raven hat Kira verraten"),  # nur „Raven“ gemeinsam
                  eintrag("Funke verschont", "entscheidung", "die Gruppe ließ den Toaster laufen"),
                  eintrag("Chip liefern", "faden")]
    gewaehlt = namen(gd.erinnern(eintraege, "Raven schleicht durch den Tunnel."))
    # Fäden zuerst, dann höchstens drei Entscheidungen – die vierte reiht sich mit dem Rest ein
    assert gewaehlt == ["Chip liefern", "Wahl A", "Wahl B", "Wahl C", "Wahl D"]
    assert namen(gd.erinnern(eintraege, "Funke piepst."))[0] == "Funke verschont"  # Name fällt: immer dabei
    # Titel mit einer Spielerfigur: ein Wort holt höchstens drei offene Entscheidungen, Abgegoltenes nur der ganze Name
    kira = [eintrag(f"Kira {n}", "entscheidung", status="erledigt" if n in "EFGH" else "aktiv") for n in "ABCDEFGH"]
    gewaehlt = namen(gd.erinnern(kira + [eintrag("Chip liefern", "faden"), eintrag("Vargas finden", "faden")],
                                 "Kira: Ich gehe zur Tür."))
    assert gewaehlt == ["Kira A", "Kira B", "Kira C", "Chip liefern", "Vargas finden"]
    assert namen(gd.erinnern(kira, "Kira denkt an Kira E."))[-1] == "Kira E"


def test_erledigt_trifft_faeden_vor_entscheidungen(g):
    g.eintragen("k1", 1, "faden", "Vargas finden", "")
    g.eintragen("k1", 1, "entscheidung", "Verrat an Vargas", "")
    assert g.erledigen("k1", 2, "Vargas")  # Teilname: der Faden – nicht „mehrdeutig“ wegen der Entscheidung
    assert not g.erledigen("k1", 2, "Vargas")  # wiederholt: Entscheidungen nur mit genauem Namen
    assert {e["name"]: e["status"] for e in g.liste("k1")} == {"Vargas finden": "erledigt", "Verrat an Vargas": "aktiv"}
    assert g.erledigen("k1", 2, "Verrat an Vargas")
    # gleicher Name als erledigter Faden und offene Entscheidung: ohne Id zählt nur, was noch offen ist
    g.eintragen("k1", 2, "faden", "Hafen", "")
    g.erledigen("k1", 2, "Hafen")
    g.eintragen("k1", 2, "entscheidung", "Hafen", "Kai gesprengt")
    g.uebernehmen("k1", 3, [{"art": "erledigt", "id": None, "name": "Hafen"}])
    assert gd.finden(g.liste("k1"), "entscheidung", "Hafen")["status"] == "erledigt"
    # offener Faden und neue Entscheidung mit gleichem Namen: der Posten nennt die Art
    g.eintragen("k1", 3, "faden", "Der Deal", "")
    g.uebernehmen("k1", 4, [{"art": "eintrag", "typ": "entscheidung", "name": "Der Deal", "text": "angenommen"},
                            {"art": "erledigt", "id": None, "typ": "entscheidung", "name": "Der Deal"}])
    assert [gd.finden(g.liste("k1"), t, "Der Deal")["status"] for t in ("faden", "entscheidung")] == ["aktiv", "erledigt"]

