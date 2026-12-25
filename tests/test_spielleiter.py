"""Tests für die KI-Spielleitung – mit einem Schein-Sprachmodell statt Ollama."""
import asyncio
import json

import pytest
from starlette.testclient import TestClient

from dicetogether import inventar, spielleiter as sl
from dicetogether.speicher import neuer_charakter

from conftest import SPIELER, anmelden


class ScheinModell:
    """Gibt vorbereitete Antworten zurück, in Stücken wie beim Streaming, und merkt sich die Anfragen. Die Frage, ob
    eine Aktion eine Probe braucht, läuft daneben: `pruefungen` (Listen von Aktionen; leer = keine Probe nötig)."""
    name = "schein"

    def __init__(self, *antworten, warten: float = 0):
        self.antworten, self.anfragen, self.warten, self.formate = list(antworten), [], warten, []
        self.pruefungen, self.pruef_anfragen = [], []

    async def chat(self, nachrichten, bei_text=None, temperatur=0.8, format=None):
        if format and "aktionen" in format.get("properties", {}):
            self.pruef_anfragen.append(nachrichten)
            p = self.pruefungen.pop(0) if self.pruefungen else []
            if isinstance(p, Exception):
                raise p
            return p if isinstance(p, str) else json.dumps({"aktionen": p})
        self.anfragen.append(nachrichten)
        self.formate.append(format)
        text = self.antworten.pop(0) if self.antworten else "Es regnet weiter."
        if self.warten:
            await asyncio.sleep(self.warten)
        for i in range(0, len(text), 7):
            if bei_text:
                await bei_text(text[: i + 7])
        return text


def figur(name, **mehr):
    c = neuer_charakter(name)
    c.update(mehr)
    return c


def eintrag(rolle, text, name="Kira", **mehr):
    return {"id": text[:8], "rolle": rolle, "name": name, "text": text, **mehr}


LEER = {"hintergrund": "", "zusammenfassung": "", "fakten": []}


# ---------------------------------------------------------------- Auswerten der Antwort

def test_steuerzeilen_werden_erkannt_und_entfernt():
    kira, rex = figur("Kira „Glitch“ Novak"), figur("Rex Vance")
    roh = """Kira, du kniest vor der **Tür**. Ein Kartenleser blinkt.

Rex, ein Schritt hallt durch die Gasse.

[PROBE Kira | Programmieren | 10]
**[RETTUNG Rex | Ausweichen]**
[FAKT Kessler-Dynamics nutzt biometrische Schlösser]
[SZENE Lagerhaus | Hafenviertel, 23:50]
[PROBE Gruppe | Hacking]
[PROBE Kira | Tanzen | 8]
Würfelergebnis – Kira, Programmieren (Intelligenz): 9 gegen 8, Erfolg
[Wurf] Kira | Programmieren | 9 (Erfolg)"""
    e = sl.auswerten(roh, [kira, rex])
    assert e["text"] == "Kira, du kniest vor der Tür. Ein Kartenleser blinkt.\n\nRex, ein Schritt hallt durch die Gasse."
    p1, p2, p3, p4 = e["proben"]  # „Tanzen“ gibt es nicht – weg damit
    assert (p1["charakter_id"], p1["fertigkeit"], p1["ziel"]) == (kira["id"], "programmieren", 10)
    assert (p2["art"], p2["charakter_id"], p2["rettung"]) == ("rettung", rex["id"], "ausweichen")
    assert [p["charakter_id"] for p in (p3, p4)] == [kira["id"], rex["id"]]  # „Gruppe“ = jede Figur
    assert p3["fertigkeit"] == p4["fertigkeit"] == "programmieren" and p3["ziel"] == 8
    assert e["fakten"] == ["Kessler-Dynamics nutzt biometrische Schlösser"]
    assert e["szene"] == {"titel": "Lagerhaus", "untertitel": "Hafenviertel, 23:50"}


def test_anzeigetext_beim_streaming_ohne_halbe_steuerzeile():
    assert sl.anzeigetext("Der Regen fällt.\n\n[PRO", streaming=True) == "Der Regen fällt."
    assert sl.anzeigetext("Wurf um Wurf schlagen die Granaten ein.\n- Wurf des Messers: knapp vorbei.") \
        == "Wurf um Wurf schlagen die Granaten ein.\n- Wurf des Messers: knapp vorbei."
    assert sl.auswerten("Hm.\n<think>[SZENE Heimlich | x]", [])["szene"] is None  # nie Unsichtbares ausführen
    assert sl.anzeigetext("<think>überlegen …", streaming=True) == ""
    assert sl.anzeigetext("Text [mit Klammer] im Satz.") == "Text [mit Klammer] im Satz."
    assert sl.anzeigetext("„Keine Bewegung!“, brüllt er.\n\n## Kampf\n[KAMPF ENDE]") == "„Keine Bewegung!“, brüllt er."
    assert sl.anzeigetext("## Der Hafen\nNebel.") == "Nebel."
    assert sl.anzeigetext("Er zieht die Klinge.\n##Kampf") == "Er zieht die Klinge."
    assert sl.anzeigetext("#3 auf der Liste") == "#3 auf der Liste"
    assert sl.anzeigetext("An der Wand:\n#Widerstand lebt") == "An der Wand:\n#Widerstand lebt"  # kein Leerzeichen nach # = keine Überschrift


@pytest.mark.parametrize("roh,erwartet", [
    ("(Tisch, die Faktenliste (Silo, Café) passt nicht – ich ignoriere sie.)\n\nDer Regen fällt.", "Der Regen fällt."),
    ("*(Tisch: Kira, dein Hack sitzt.)*\n\nDer Regen fällt.", "Der Regen fällt."),
    ("(Tisch, kurz notiert.) Der Regen fällt.", "Der Regen fällt."),
    ("Der Regen fällt.\n\n(Tisch, bitte den Angriff würfeln!)\n\n„Lauf!“, ruft Rex.", "Der Regen fällt.\n\n„Lauf!“, ruft Rex."),
    ("Der Regen fällt.\n\n(Am Tisch eingetragen – erledigt: Kira −1 Medkit)", "Der Regen fällt."),
    ("(Tisch, die Klammer (fehlt hier.\n\nDer Regen fällt.", "Der Regen fällt."),  # nur dieser Absatz
    ("(Tisch: Kira, die Tür springt auf.)\n[FAKT Die Tür ist offen]", "Kira, die Tür springt auf."),  # sonst bliebe nichts
    ("Der Regen fällt.\n\n[Tisch: Für *Bannen* [Zauber] bitte würfeln lassen.]\n\nWas tut ihr?", "Der Regen fällt.\n\nWas tut ihr?"),
    ("Der Regen fällt.\n\n(Hinweis an den Tisch: Kira möchte [Bannen] einsetzen.)", "Der Regen fällt."),
    ("Der Regen fällt.\n\n(Hinweis: Der Tisch muss die Probe würfeln.)", "Der Regen fällt."),
    ("(Notiz am Kühlschrank: Code 4711)\n\n[Hinweis auf dem Display: Zugang gesperrt]",  # gehört zur Geschichte
     "(Notiz am Kühlschrank: Code 4711)\n\n[Hinweis auf dem Display: Zugang gesperrt]"),
    ("(Tisch und Stühle liegen umgeworfen da.)", "(Tisch und Stühle liegen umgeworfen da.)"),
    ("Er sitzt am Tisch (Tisch: Eiche).", "Er sitzt am Tisch (Tisch: Eiche)."),
])
def test_kommentare_an_den_tisch_fallen_weg(roh, erwartet):
    assert sl.anzeigetext(roh) == erwartet


def test_kommentare_blitzen_beim_streaming_nie_auf():
    roh = "(Tisch, die Liste (alt) stimmt nicht.)\n\nDer Regen fällt.\n\n(Leise) tropft es.\n\n(Hinweis an den Tisch: [Bannen] würfeln!)\n[FAKT x]"
    bisher = ""
    for i in range(len(roh) + 1):
        text = sl.anzeigetext(roh[:i], streaming=True)
        assert "Tis" not in text and "(H" not in text and "(T" not in text and "Liste" not in text and "Bannen" not in text
        assert all(a == b for a, b in zip(text.split("\n\n")[:-1], bisher.split("\n\n")[:-1]))  # schon Vorgelesenes bleibt
        bisher = text
    assert sl.anzeigetext(roh) == "Der Regen fällt.\n\n(Leise) tropft es."


def test_ki_sieht_ihre_alten_kommentare_nicht():
    """Sonst ahmt sie sich selbst nach."""
    offene = [{"rolle": "spielleitung", "name": "Spielleitung", "text": "(Tisch, notiert.)\n\nNebel."},
              {"rolle": "spieler", "name": "Kira", "text": "Ich warte."}]
    chat = sl.nachrichten_bauen(sl.leere_kampagne(), offene, [], {})
    assert chat[1] == {"role": "assistant", "content": "Nebel."}


@pytest.mark.parametrize("name,erwartet", [("Schleichen", "schleichen"), ("schießen", "schiessen"),
                                            ("Überreden", "reden"), ("Wahrnehmung", "bemerken"),
                                            ("Programmierung", "programmieren"), ("Nahkampfwaffen", "nahkampf"),
                                            ("Verbinden", "heilen"), ("Kochen", None)])
def test_fertigkeit_finden(name, erwartet):
    assert sl.fertigkeit_finden(name) == erwartet


def test_figur_finden():
    kira, rex, namenlos = figur("Kira „Glitch“ Novak"), figur("Rex Vance"), figur("")
    assert sl.figur_finden("Kira", [namenlos, kira, rex]) is kira
    assert sl.figur_finden("Glitch", [kira, rex]) is kira
    assert sl.figur_finden("rex vance", [kira, rex]) is rex
    assert sl.figur_finden("Alle", [kira, rex]) is None
    assert sl.figur_finden("", [kira, rex]) is None


def test_gewuerfelte_probe_wird_nicht_wiederholt():
    vorige = [{"art": "probe", "charakter_id": "k", "fertigkeit": "programmieren", "erledigt": "w1"},
              {"art": "rettung", "charakter_id": "r", "rettung": "geist"}]  # noch offen
    neue = [{"art": "probe", "charakter_id": "k", "fertigkeit": "programmieren"},
            {"art": "probe", "charakter_id": "k", "fertigkeit": "schleichen"},
            {"art": "rettung", "charakter_id": "r", "rettung": "geist"}]
    assert sl.ohne_wiederholung(neue, vorige) == neue[1:]
    assert sl.ohne_wiederholung(neue, []) == neue


# ---------------------------------------------------------------- Kontext

def test_kontext_mit_gedaechtnis_wuerfen_und_reihenfolge():
    kira = figur("Kira", hintergrund="Hackerin", ziele="Rache an Kessler")
    kira["fertigkeiten"]["programmieren"] = 1
    kampagne = {"hintergrund": "Neo-Hamburg 2091", "zusammenfassung": "Die Gruppe hat Mama Vargas getroffen.",
                "fakten": ["Mama Vargas zahlt 5000"]}
    offene = [eintrag("spieler", "Ich hacke die Tür."),
              eintrag("spielleitung", "Versuch es.", "Spielleitung"),
              eintrag("wurf", "Würfelergebnis – Kira, Programmieren (Intelligenz): 9 gegen 8, Erfolg"),
              eintrag("spieler", "Mach es spannend.", "Tisch"),
              eintrag("spielleitung", "", "Spielleitung", schreibt=True)]  # Platzhalter der laufenden Antwort
    chat = sl.nachrichten_bauen(kampagne, offene, [kira], {"titel": "Kapitel 1", "untertitel": "Hafen"})
    system, letzte = chat[0]["content"], chat[-1]["content"]
    for teil in ("Neo-Hamburg 2091", "Mama Vargas getroffen", "[STATUS Name | Zustand"):
        assert teil in system, teil
    for teil in ("Mama Vargas zahlt 5000", "Kira (Hackerin", "Fertigkeiten: Programmieren 1", "Kapitel 1"):
        assert teil not in system and teil in letzte, teil  # Wechselndes steht hinten (Prompt-Cache)
    assert [m["role"] for m in chat] == ["system", "user", "assistant", "user"]
    assert chat[1]["content"] == "Kira: Ich hacke die Tür."
    assert letzte.endswith("## Neu seit deiner letzten Antwort\n"
                           "Würfelergebnis – Kira, Programmieren (Intelligenz): 9 gegen 8, Erfolg\n"
                           "Tisch: Mach es spannend.")


def test_kontext_ohne_verlauf_startet_abenteuer():
    chat = sl.nachrichten_bauen(LEER, [], [], {})
    assert len(chat) == 2 and chat[-1]["content"] == "Tisch: Beginne das Abenteuer mit einer stimmungsvollen Eröffnungsszene."


def test_wurf_text_ohne_klammern():
    w = {"charakter_name": "Rex", "titel": "Angriff: Pistole", "summe": 17, "ziel": 14, "erfolg": True,
         "schaden": {"summe": 5}}
    assert sl.wurf_text(w) == "Würfelergebnis – Rex, Angriff: Pistole: 17 gegen 14, Erfolg, Schaden 5"


# ---------------------------------------------------------------- Kampagne

def test_kampagne_speichert_und_kuerzt(tmp_path, monkeypatch):
    k = sl.Kampagne(tmp_path)
    k.aendern(hintergrund="Welt", fakten=["A", " ", "B"])
    assert k.fakten_hinzu(["a", "C", " C "]) and not k.fakten_hinzu(["C"])
    assert k.kopf()["fakten"] == ["A", "B", "C"]
    monkeypatch.setattr(sl, "MAX_VERLAUF", 5)
    ids = [k.anhaengen("spieler", "Kira", f"Zeile {i}")["id"] for i in range(7)]
    assert len(k.offene()) == 7  # nichts zusammengefasst → nichts wird verworfen
    assert k.zusammenfassung_setzen("Bisher: viel.", ids[3], vorher="")
    assert [n["text"] for n in k.offene()] == ["Zeile 4", "Zeile 5", "Zeile 6"]
    k.anhaengen("spielleitung", "Spielleitung", "Neu")
    k.anhaengen("spielleitung", "Spielleitung", "", schreibt=True)  # Platzhalter, beim Laden verworfen
    assert len(k.d["verlauf"]) == 5
    neu = sl.Kampagne(tmp_path)  # von Platte
    assert neu.kopf()["zusammenfassung"] == "Bisher: viel." and [n["text"] for n in neu.offene()][-1] == "Neu"
    letzte = neu.letzte_spielleitung()
    assert letzte["text"] == "Neu" and neu.entfernen(letzte["id"]) and neu.letzte_spielleitung() is None
    assert not neu.entfernen(ids[0])  # Zusammengefasstes bleibt


def test_platzhalter_fuellen_und_reihenfolge(tmp_path):
    k = sl.Kampagne(tmp_path)
    platz = k.anhaengen("spielleitung", "Spielleitung", "", schreibt=True)
    k.anhaengen("spieler", "Rex", "Während sie schrieb")
    n = k.ersetzen(platz["id"], text="Fertig.", proben=[])
    assert "schreibt" not in n and [e["text"] for e in k.offene()] == ["Fertig.", "Während sie schrieb"]
    assert k.letzte_spielleitung() is None  # nach Rex' Zeile gibt es nichts neu zu erzählen
    k.verlauf_leeren()
    assert k.ersetzen(platz["id"], text="zu spät") is None


def test_zusammenfassung_ueberschreibt_handarbeit_nicht(tmp_path):
    k = sl.Kampagne(tmp_path)
    n = k.anhaengen("spieler", "Kira", "Hallo")
    k.aendern(zusammenfassung="Von Hand korrigiert")
    assert not k.zusammenfassung_setzen("KI-Fassung", n["id"], vorher="")
    assert k.kopf()["zusammenfassung"] == "Von Hand korrigiert" and len(k.offene()) == 1
    assert k.zusammenfassung_setzen("KI-Fassung", n["id"], vorher="Von Hand korrigiert") and k.offene() == []


# ---------------------------------------------------------------- Ablauf über die API

def bis_bereit(ws, nachrichten=None):
    nachrichten = [] if nachrichten is None else nachrichten
    while True:
        n = ws.receive_json()
        nachrichten.append(n)
        if n["typ"] == "sl_status" and n["status"] == "bereit":
            return nachrichten


@pytest.fixture
def tisch(app_bauen):
    def bauen(*antworten, warten=0):
        modell = ScheinModell(*antworten, warten=warten)
        client = TestClient(app_bauen(pdf_pause=60, llm=modell))
        anmelden(client)
        return client, modell
    return bauen


def verlauf(client):
    return [(v["rolle"], v["text"]) for v in client.get("/api/kampagne").json()["verlauf"]]


def test_spieler_schreibt_und_spielleitung_antwortet(tisch):
    client, modell = tisch("Kira, der Leser blinkt rot.\n\n[PROBE Kira | Programmieren | 10]\n[FAKT Der Leser ist neu]\n"
                           "[SZENE Lagerhaus | 23:50]")
    with client:
        kira = client.post("/api/charaktere", json={"name": "Kira Novak"}, headers=SPIELER).json()
        with client.websocket_connect("/live?modus=spieler") as ws:
            start = ws.receive_json()
            assert ws.receive_json()["typ"] == "runde"
            assert start["spielleitung"] == {"status": "bereit", "modell": "schein"} and start["kampagne"]["verlauf"] == []
            r = client.post("/api/erzaehlung", json={"charakter_id": kira["id"], "text": "Ich knacke den Leser.", "antworten": True}, headers=SPIELER)
            assert r.status_code == 201 and r.json()["name"] == "Kira Novak"
            client.post("/api/spielleitung")  # Gruppenrunde: als Spieler wartet die KI – die Spielleitung lässt sie erzählen
            n = bis_bereit(ws)
        typen = [x["typ"] for x in n]
        platz = n[typen.index("erzaehlung", 1)]["nachricht"]
        assert [x["status"] for x in n if x["typ"] == "sl_status"] == ["prüft Proben", "schreibt", "bereit"]
        assert typen[0] == "erzaehlung" and platz["schreibt"] and typen.index("sl_text") < typen.index("sl_nachricht")
        fertig = next(x for x in n if x["typ"] == "sl_nachricht")["nachricht"]
        assert fertig["id"] == platz["id"] and fertig["text"] == "Kira, der Leser blinkt rot." and "schreibt" not in fertig
        assert fertig["proben"][0]["charakter_id"] == kira["id"] and fertig["proben"][0]["ziel"] == 10
        assert all("[" not in x["text"] for x in n if x["typ"] == "sl_text")
        assert next(x for x in n if x["typ"] == "szene")["szene"]["titel"] == "Lagerhaus"
        assert "Kira Novak: Ich knacke den Leser." in modell.anfragen[0][-1]["content"]
        assert verlauf(client)[-1] == ("spielleitung", "Kira, der Leser blinkt rot.")


def test_neu_erzaehlen_ersetzt_letzte_antwort(tisch):
    client, modell = tisch("Version eins.", "Version zwei.")
    with client:
        with client.websocket_connect("/live") as ws:
            ws.receive_json()
            assert client.post("/api/spielleitung").status_code == 202
            bis_bereit(ws)
            assert client.post("/api/spielleitung", json={"neu": True}).status_code == 202
            n = bis_bereit(ws)
        typen = [x["typ"] for x in n]
        assert typen.index("sl_entfernt") < typen.index("sl_nachricht")  # alte Antwort erst weg, wenn die neue da ist
        assert verlauf(client) == [("spielleitung", "Version zwei.")]
        assert modell.anfragen[1][-1]["content"].startswith("Tisch: Beginne")  # Version eins ist nicht im Kontext


def test_neu_erzaehlen_mit_fehler_behaelt_alte_antwort(tisch):
    client, modell = tisch("Die alte Antwort.")
    with client:
        with client.websocket_connect("/live") as ws:
            ws.receive_json()
            client.post("/api/spielleitung")
            bis_bereit(ws)

            async def kaputt(*_, **__):
                raise sl.SpielleiterFehler("weg")

            modell.chat = kaputt
            client.post("/api/spielleitung", json={"neu": True})
            n = bis_bereit(ws)
        assert {"typ": "sl_fehler", "text": "weg"} in n
        assert verlauf(client) == [("spielleitung", "Die alte Antwort.")]


def test_beschaeftigt_und_abbrechen(tisch):
    client, _ = tisch("Lange Geschichte …", warten=5)
    with client:
        with client.websocket_connect("/live") as ws:
            ws.receive_json()
            client.post("/api/spielleitung")
            assert ws.receive_json() == {"typ": "sl_status", "status": "schreibt", "modell": "schein"}
            assert client.post("/api/spielleitung").status_code == 409
            assert client.delete("/api/erzaehlung").status_code == 409
            assert client.delete("/api/spielleitung").status_code == 204
            n = bis_bereit(ws)
        assert any(x["typ"] == "sl_entfernt" for x in n)
        assert verlauf(client) == []


def test_spieler_schreibt_waehrend_sl_schreibt(tisch):
    client, modell = tisch("Erste Antwort.", "Zweite Antwort.", warten=0.5)
    with client:
        with client.websocket_connect("/live") as ws:
            ws.receive_json()
            client.post("/api/spielleitung")
            assert ws.receive_json()["status"] == "schreibt"
            client.post("/api/erzaehlung", json={"text": "Ich ziehe die Waffe.", "antworten": True})
            bis_bereit(ws)
            n = bis_bereit(ws)  # zweiter Lauf startet von selbst
        assert next(x for x in n if x["typ"] == "sl_nachricht")["nachricht"]["text"] == "Zweite Antwort."
        assert [t for _, t in verlauf(client)] == ["Erste Antwort.", "Ich ziehe die Waffe.", "Zweite Antwort."]
        assert modell.anfragen[1][-1]["content"] == "Tisch: Ich ziehe die Waffe."  # (ohne Figuren/Fakten kein Stand-Block)


def test_fehler_von_ollama_wird_gemeldet(tisch):
    client, modell = tisch()

    async def kaputt(*_, **__):
        raise sl.SpielleiterFehler("Ollama ist unter http://x nicht erreichbar.")

    modell.chat = kaputt
    with client:
        with client.websocket_connect("/live") as ws:
            ws.receive_json()
            client.post("/api/spielleitung")
            n = bis_bereit(ws)
        assert {"typ": "sl_fehler", "text": "Ollama ist unter http://x nicht erreichbar."} in n
        assert verlauf(client) == []


def test_langer_verlauf_wird_zusammengefasst(tisch, monkeypatch):
    monkeypatch.setattr(sl, "ZUSAMMENFASSEN_AB", 6)
    monkeypatch.setattr(sl, "BEHALTEN", 2)
    client, modell = tisch("Antwort.", "- Die Gruppe ist im Lagerhaus.\n- Kira hat die Tür geknackt.")
    with client:
        for i in range(5):
            client.post("/api/erzaehlung", json={"text": f"Zug {i}"})
        with client.websocket_connect("/live") as ws:
            ws.receive_json()
            client.post("/api/spielleitung")
            n = bis_bereit(ws)
        assert {"typ": "sl_status", "status": "fasst zusammen", "modell": "schein"} in n
        k = client.app.state.spielleiter.kampagne
        assert k.kopf()["zusammenfassung"].startswith("- Die Gruppe ist im Lagerhaus.")
        assert [x["text"] for x in k.offene()] == ["Zug 4", "Antwort."]
        assert "Tisch: Zug 0" in modell.anfragen[1][-1]["content"]


def test_abbruch_beim_zusammenfassen_behaelt_antwort(tisch, monkeypatch):
    monkeypatch.setattr(sl, "ZUSAMMENFASSEN_AB", 3)
    monkeypatch.setattr(sl, "BEHALTEN", 1)
    client, modell = tisch("Die Antwort bleibt.")
    echt = modell.chat

    async def langsam_beim_zusammenfassen(nachrichten, bei_text=None, temperatur=0.8):
        if nachrichten[0]["content"].startswith("Du führst das Gedächtnis"):
            await asyncio.sleep(5)
        return await echt(nachrichten, bei_text, temperatur)

    modell.chat = langsam_beim_zusammenfassen
    with client:
        for i in range(2):
            client.post("/api/erzaehlung", json={"text": f"Zug {i}"})
        with client.websocket_connect("/live") as ws:
            ws.receive_json()
            client.post("/api/spielleitung")
            while ws.receive_json() != {"typ": "sl_status", "status": "fasst zusammen", "modell": "schein"}:
                pass
            client.delete("/api/spielleitung")
            n = bis_bereit(ws)
        assert not any(x["typ"] == "sl_entfernt" for x in n)
        assert verlauf(client)[-1] == ("spielleitung", "Die Antwort bleibt.")


def test_eingaben_werden_geprueft(tisch):
    client, _ = tisch()
    with client:
        assert client.post("/api/erzaehlung", json={"text": "  "}).status_code == 400
        assert client.post("/api/erzaehlung", json={"text": "x", "charakter_id": "gibtsnicht"}, headers=SPIELER).status_code == 404
        assert client.post("/api/erzaehlung", json={"text": "x", "charakter_id": [1]}, headers=SPIELER).status_code == 400
        assert client.put("/api/kampagne", json={"fakten": "keine Liste"}).status_code == 400
        r = client.put("/api/kampagne", json={"hintergrund": "Neo-Hamburg", "fakten": ["A", ""]})
        assert {k: r.json()[k] for k in ("hintergrund", "zusammenfassung", "fakten")} == {"hintergrund": "Neo-Hamburg", "zusammenfassung": "", "fakten": ["A"]}
        assert len(r.json()["id"]) == 12 and r.json()["name"] == ""
        lang = client.post("/api/erzaehlung", json={"text": "x" * 5000}).json()
        assert len(lang["text"]) == 2000


def test_alte_kampagne_wird_umgestellt(tmp_path):
    from dicetogether.speicher import json_schreiben
    json_schreiben(tmp_path / "kampagne.json", {"verlauf": [
        {"id": "a", "rolle": "spielleitung", "name": "Spielleitung", "text": "Die **Tür** knarrt.",
         "roh": "Die **Tür** knarrt.\n[PROBE Kira | Schleichen]", "proben": [{"art": "probe"}]}]})
    n = sl.Kampagne(tmp_path).offene()[0]
    assert "roh" not in n and n["text"] == "Die Tür knarrt." and n["proben"][0]["erledigt"]


def test_neu_erzaehlen_nach_wurf_wird_abgelehnt(tisch):
    client, modell = tisch("Würfle!\n[PROBE Kira | Schleichen | 8]")
    with client:
        client.post("/api/charaktere", json={"name": "Kira"}, headers=SPIELER)
        with client.websocket_connect("/live") as ws:
            ws.receive_json()
            client.post("/api/spielleitung")
            bis_bereit(ws)
        assert [rolle for rolle, _ in verlauf(client)] == ["spielleitung", "wurf"]  # kein Spieler da: der Tisch würfelt
        r = client.post("/api/spielleitung", json={"neu": True})
        assert r.status_code == 400 and "Neu erzählen" in r.json()["fehler"]
        assert len(modell.anfragen) == 1 and modell.pruef_anfragen == []  # ohne neue Aktion keine Prüfung


def test_inventar_steuerzeilen_auswerten():
    erg = sl.auswerten("Du steckst den Chip ein.\n[GEGENSTAND Kira | Datenchip | verstaut]\n"
                       "[GEGENSTAND Kira | Pistole | griffbereit]\n[ABGEBEN Kira | Medkit]\n[GELD Kira | +2.000]\n"
                       "[GELD Kira | -150]\n[GELD Kira | -150]\n[GELD Kira | +2.000]", [figur("Kira")])
    assert erg["text"] == "Du steckst den Chip ein."
    assert erg["inventar"] == [  # die direkt wiederholte Zeile zählt nur einmal
        {"befehl": "nehmen", "figur": "Kira", "name": "Datenchip", "ort": "verstaut"},
        {"befehl": "nehmen", "figur": "Kira", "name": "Pistole", "ort": "griffbereit"},
        {"befehl": "abgeben", "figur": "Kira", "name": "Medkit"},
        {"befehl": "geld", "figur": "Kira", "betrag": 2000},
        {"befehl": "geld", "figur": "Kira", "betrag": -150},
        {"befehl": "geld", "figur": "Kira", "betrag": 2000}]


def test_ki_legt_gegenstand_ins_inventar(app_bauen):
    modell = ScheinModell("Du schnappst dir den Chip und zahlst den Wachmann.\n[GEGENSTAND Kira | Datenchip]\n"
                          "[GEGENSTAND Kira | Datenchip]\n[ABGEBEN Kira | Medkit]\n[ABGEBEN Kira | Einhorn]\n"
                          "[GELD Kira | -100]")
    with TestClient(app_bauen(pdf_pause=60, llm=modell)) as c:
        anmelden(c)
        kira = c.post("/api/charaktere", json={"name": "Kira"}, headers=SPIELER).json()
        c.patch(f"/api/charaktere/{kira['id']}", json={"pfad": "griffbereit", "wert": [{"name": "Medkit (2 Ladungen)", "last": 1}]})
        with c.websocket_connect("/live") as ws:
            ws.receive_json()
            c.post("/api/spielleitung")
            n = bis_bereit(ws)
        neu = c.app.state.speicher.holen(kira["id"])
        assert [x["name"] for x in neu["verstaut"]] == ["Datenchip"]
        assert [x["name"] for x in neu["griffbereit"]] == ["Medkit (1 Ladungen)"]  # eine Ladung weg, nicht alles
        assert neu["geld"] == kira["geld"] - 100
        assert sum(1 for x in n if x["typ"] == "charakter") == 1  # je Figur einmal verteilt
        # als Tisch-Zeile im Verlauf – die KI liest sie mit, „neu erzählen“ ist danach gesperrt (wie nach Würfen)
        letzte = c.get("/api/kampagne").json()["verlauf"][-1]
        assert letzte["name"] == "Tisch" and letzte["text"] == (
            f"🎒 Kira: Datenchip (verstaut)\n🎒 Kira: Medkit (2 Ladungen) → Medkit (1 Ladungen)\n"
            f"💰 Kira: -100 Credits ({kira['geld'] - 100})")  # „Einhorn“ hat sie nicht – übersprungen
        assert c.post("/api/spielleitung", json={"neu": True}).status_code == 400
        chat = sl.nachrichten_bauen(c.app.state.spielleiter.kampagne.kopf(), c.app.state.spielleiter.kampagne.offene(),
                                    [neu], {})
        assert chat[-2]["role"] == "assistant" and "(Am Tisch eingetragen – erledigt: 🎒 Kira: Datenchip" in chat[-2]["content"]
        assert "Geld:" in sl.figur_kurz(neu) and "Verstaut: Datenchip" in sl.figur_kurz(neu)


def test_geld_wird_richtig_gelesen():
    werte = {"+2000 (Vorschuss 50%)": 2000, "+500 Kopf-Geld": 500, "1.250,50": 1250, "-150": -150, "− 80": -80,
             "300 Credits": 300}
    for text, betrag in werte.items():
        assert sl.auswerten(f"x\n[GELD Kira | {text}]", [])["inventar"][0]["betrag"] == betrag, text


def test_inventar_logik():
    c = figur("Kira", griffbereit=[{"name": "Seil", "last": 1}, {"name": "Medkit (2 Ladungen)", "last": 1}],
              verstaut=[{"name": "Medkit", "last": 1}], geld=100)
    assert inventar.gegenstand_finden(c, "Medkit") == ("verstaut", 0)  # gleicher Name vor Teilwort
    assert inventar.gegenstand_finden(c, "Seilwinde") == (None, -1) and inventar.gegenstand_finden(c, "—") == (None, -1)
    assert inventar.weniger("Munition (20 Schuss)") == "Munition (19 Schuss)"
    assert inventar.weniger("Medkit (1 Ladung)") is None and inventar.weniger("Pistole (9mm)") is None
    felder, _ = inventar.anwenden(c, {"befehl": "nehmen", "figur": "Kira", "name": "Medkit", "ort": "verstaut"})
    assert [x["name"] for x in felder["verstaut"]] == ["Medkit", "Medkit"]  # Geräte stapeln nicht – zweites Stück erlaubt
    assert inventar.anwenden(c, {"befehl": "abgeben", "figur": "Kira", "name": "Einhorn"}) is None
    assert inventar.anwenden(c, {"befehl": "geld", "figur": "Kira", "betrag": 10**10})[0] == {"geld": 10**9}


def test_wiederholte_buchung_der_vorrunde_wird_uebersprungen(app_bauen):
    modell = ScheinModell("Mama Vargas zahlt.\n[GELD Kira | +2000]", "Du verbindest dich.\n[GELD Kira | +2000]\n[GELD Kira | -50]")
    with TestClient(app_bauen(pdf_pause=60, llm=modell)) as c:
        anmelden(c)
        kira = c.post("/api/charaktere", json={"name": "Kira"}, headers=SPIELER).json()
        with c.websocket_connect("/live") as ws:
            ws.receive_json()
            c.post("/api/spielleitung")
            bis_bereit(ws)
            c.post("/api/erzaehlung", json={"text": "Ich verbinde meinen Arm.", "charakter_id": kira["id"]}, headers=SPIELER)
            c.post("/api/spielleitung")
            bis_bereit(ws)
        assert c.app.state.speicher.holen(kira["id"])["geld"] == kira["geld"] + 2000 - 50


def test_protokoll_ueber_die_api(tisch):
    """Spielerzeile, Antwort und „neu erzählen“ landen im Protokoll – die ersetzte Antwort nur als entfernt."""
    client, _ = tisch("Version eins.", "Version zwei.")
    with client:
        kira = client.post("/api/charaktere", json={"name": "Kira"}, headers=SPIELER).json()
        with client.websocket_connect("/live") as ws:
            ws.receive_json()
            client.post("/api/erzaehlung", json={"charakter_id": kira["id"], "text": "Ich schaue mich um."}, headers=SPIELER)
            client.post("/api/spielleitung")
            bis_bereit(ws)
            client.post("/api/spielleitung", json={"neu": True})
            bis_bereit(ws)
        k = client.app.state.kampagne
        assert [(e["name"], e["text"]) for e in k.protokoll.liste(k.kennung[0])] == [
            ("Kira", "Ich schaue mich um."), ("Spielleitung", "Version zwei.")]
        assert [e["text"] for e in k.protokoll.liste(k.kennung[0], entfernte=True)][1] == "Version eins."


def test_gedaechtnis_ueber_die_api(tisch):
    """[NSC …] in einer Antwort landet im Gedächtnis (nur die Spielleitung sieht es) und lässt sich löschen."""
    client, modell = tisch("Mama Vargas winkt.\n[NSC Mama Vargas | Fixerin im Hafen]", "Vargas nickt.")
    with client:
        with client.websocket_connect("/live") as ws:
            ws.receive_json()
            client.post("/api/spielleitung")
            n = bis_bereit(ws)
        eintraege = next(x for x in n if x["typ"] == "gedaechtnis")["eintraege"]
        assert [(e["typ"], e["name"], e["beschreibung"]) for e in eintraege] == [("nsc", "Mama Vargas", "Fixerin im Hafen")]
        with client.websocket_connect("/live") as ws:
            ws.receive_json()
            client.post("/api/erzaehlung", json={"text": "Wir fragen Vargas nach dem Job.", "antworten": True})
            bis_bereit(ws)
        assert "Person Mama Vargas: Fixerin im Hafen" in modell.anfragen[1][-1]["content"]
        spieler = TestClient(client.app)
        anmelden(spieler, name="Rex", rolle="spieler")
        assert "gedaechtnis" not in spieler.get("/api/kampagne").json()
        assert spieler.delete(f"/api/gedaechtnis/{eintraege[0]['id']}").status_code == 403
        assert client.delete(f"/api/gedaechtnis/{eintraege[0]['id']}").status_code == 204
        assert client.delete(f"/api/gedaechtnis/{eintraege[0]['id']}").status_code == 404
        assert client.delete("/api/gedaechtnis/abc").status_code == 404
        assert client.delete("/api/gedaechtnis/" + "9" * 30).status_code == 404
        assert client.app.state.kampagne.gedaechtnis_liste() == []
        k = client.app.state.kampagne
        k.gedaechtnis.entfernen = lambda *a: (_ for _ in ()).throw(OSError("Platte voll"))
        assert client.delete("/api/gedaechtnis/1").status_code == 503  # nicht „gibt es nicht“



def test_neu_erzaehlen_nimmt_gedaechtnis_zurueck(tisch):
    client, modell = tisch("Viktor lauert.\n[NSC Viktor | Verräter am Hafen]", "Niemand da.")
    with client:
        with client.websocket_connect("/live") as ws:
            ws.receive_json()
            client.post("/api/spielleitung")
            bis_bereit(ws)
            assert [e["name"] for e in client.app.state.kampagne.gedaechtnis_liste()] == ["Viktor"]
            client.post("/api/spielleitung", json={"neu": True})
            n = bis_bereit(ws)
        assert next(x for x in n if x["typ"] == "gedaechtnis")["eintraege"] == []
        assert "Viktor" not in modell.anfragen[1][-1]["content"]  # beim Neu-Erzählen nicht wieder vorgesetzt
