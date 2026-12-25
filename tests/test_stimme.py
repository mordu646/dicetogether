"""Tests für die Sprachausgabe – mit einer Schein-Stimme statt Piper."""
import asyncio

import pytest
from starlette.testclient import TestClient

from dicetogether.stimme import Stimme, Vorleser, sprechtext

from conftest import anmelden
from test_spielleiter import ScheinModell, bis_bereit


class ScheinStimme(Stimme):
    def __init__(self):
        super().__init__(None)
        self.texte = []

    @property
    def verfuegbar(self):
        return True

    def laden(self):
        pass

    async def vertonen(self, text):
        self.texte.append(text)
        await asyncio.sleep(0)
        return b"RIFF" + text.encode()


def test_sprechtext():
    assert sprechtext("„Halt!“, ruft er – zu spät. **Peng**") == "Halt!, ruft er, zu spät. Peng"


def test_stuecke():
    from dicetogether.stimme import stuecke
    satz = "Der Regen trommelt auf das Blechdach der Halle und die Neonreklame flackert. "
    assert stuecke(satz * 5, 180) == [(satz * 3).strip(), (satz * 2).strip()]
    assert stuecke("Kurz.") == ["Kurz."]


def test_ohne_modell_nicht_verfuegbar(tmp_path):
    assert not Stimme(None).verfuegbar and not Stimme(tmp_path / "fehlt.onnx").verfuegbar


def test_vorleser_reihenfolge_und_abbruch():
    gesendet = []

    async def senden(n):
        gesendet.append(n)

    async def ablauf():
        stimme = ScheinStimme()
        v = Vorleser(stimme, senden, an=lambda: True)
        v.absatz("a", 0, "Erster.")
        v.absatz("b", 0, "Verworfen.")
        v.absatz("a", 1, "Zweiter.")
        await v.abbrechen("b")
        for _ in range(20):
            await asyncio.sleep(0)
        return stimme, v

    stimme, v = asyncio.run(ablauf())
    audio = [n for n in gesendet if n["typ"] == "sl_audio"]
    assert [(n["id"], n["nr"]) for n in audio] == [("a", 0), ("a", 1)]
    assert {"typ": "sl_audio_stopp", "id": "b"} in gesendet and "Verworfen." not in stimme.texte
    assert v.datei(audio[0]["url"].split("/")[-1].removesuffix(".wav")) == b"RIFFErster."


@pytest.fixture
def tisch(app_bauen):
    modell = ScheinModell("Der Regen fällt.\n\nEin Schatten bewegt sich.\n\n[PROBE Kira | Bemerken | 8]")
    stimme = ScheinStimme()
    with TestClient(app_bauen(pdf_pause=60, llm=modell, stimme=stimme)) as sl, TestClient(sl.app) as mira:
        sl.app.state.vorleser_test = stimme
        anmelden(sl)
        sl.post("/api/konten", json={"name": "Mira", "passwort": "spielen123"})
        anmelden(mira, "Mira", passwort="spielen123")
        yield sl, mira


def test_stimme_an_und_absaetze_werden_vertont(tisch):
    sl, mira = tisch
    assert mira.put("/api/einstellungen", json={"stimme": True}).status_code == 403
    assert sl.put("/api/einstellungen", json={"stimme": True}).json().items() >= {"stimme": True, "stimme_verfuegbar": True}.items()
    with sl.websocket_connect("/live") as ws:  # (gleicher Client wie die Anfrage – eine Ereignisschleife)
        assert ws.receive_json()["einstellungen"]["stimme"] is True
        mira.app.state.speicher.anlegen("Kira", besitzer=mira.get("/api/anmeldung").json()["ich"]["id"])
        sl.post("/api/spielleitung")
        n = bis_bereit(ws)
        while not sum(x["typ"] == "sl_audio" for x in n) == 3:  # Vertonung läuft nach der Antwort noch weiter
            n.append(ws.receive_json())
    audio = [x for x in n if x["typ"] == "sl_audio"]
    assert [x["nr"] for x in audio] == [0, 1, 2]
    assert sl.app.state.vorleser_test.texte[-1] == "Kira, würfle auf Bemerken gegen 8."  # Aufforderung immer gesprochen
    r = mira.get(audio[1]["url"])
    assert r.status_code == 200 and r.headers["content-type"] == "audio/wav" and r.content == b"RIFFEin Schatten bewegt sich."
    assert TestClient(sl.app).get(audio[1]["url"]).status_code == 401  # ohne Anmeldung nicht


def test_kommentare_der_ki_werden_weder_gezeigt_noch_gesprochen(app_bauen):
    modell = ScheinModell("(Tisch, die Faktenliste (alt) passt nicht.)\n\nDer Regen fällt.\n\n(Tisch: Jonas lügt!)\n\nEin Schatten.")
    stimme = ScheinStimme()
    with TestClient(app_bauen(pdf_pause=60, llm=modell, stimme=stimme)) as sl:
        anmelden(sl)
        sl.put("/api/einstellungen", json={"stimme": True})
        with sl.websocket_connect("/live") as ws:
            ws.receive_json()
            sl.post("/api/spielleitung")
            n = bis_bereit(ws)
            while sum(x["typ"] == "sl_audio" for x in n) < 2:
                n.append(ws.receive_json())
    assert stimme.texte == ["Der Regen fällt.", "Ein Schatten."]
    assert "Faktenliste" not in str(n) and "Jonas" not in str(n)


def test_stimme_aus_stoppt_alles(tisch):
    sl, _ = tisch
    sl.put("/api/einstellungen", json={"stimme": True})
    with sl.websocket_connect("/live") as ws:
        ws.receive_json()
        sl.put("/api/einstellungen", json={"stimme": False})
        assert ws.receive_json() == {"typ": "sl_audio_stopp"}
        assert ws.receive_json()["typ"] == "einstellungen"


def test_stimme_ohne_modell_laesst_sich_nicht_einschalten(app_bauen):
    with TestClient(app_bauen(pdf_pause=60, llm=ScheinModell(), stimme=Stimme(None))) as sl:
        anmelden(sl)
        assert sl.put("/api/einstellungen", json={"stimme": True}).status_code == 400
        assert sl.get("/api/zustand").json()["einstellungen"].items() >= {"stimme": False, "stimme_verfuegbar": False}.items()
