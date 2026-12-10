"""Tests für Szenenbilder – mit Schein-ComfyUI statt echter Bilderzeugung."""
import asyncio
import io

import pytest
from PIL import Image
from starlette.testclient import TestClient

from dicetogether.bilder import Szenenbilder, prompt_bereinigen, workflow

from conftest import anmelden
from test_spielleiter import ScheinModell, bis_bereit


def png(farbe="red"):
    puffer = io.BytesIO()
    Image.new("RGB", (32, 18), farbe).save(puffer, "PNG")
    return puffer.getvalue()


class ScheinComfy:
    def __init__(self):
        self.prompts, self.aufrufe = [], []

    async def bild(self, prompt, breite=1344, hoehe=768):
        self.prompts.append(prompt)
        self.aufrufe.append({"prompt": prompt, "breite": breite, "hoehe": hoehe})
        await asyncio.sleep(0)
        return png()


def test_prompt_bereinigen():
    assert prompt_bereinigen('\n  Prompt: "Rainy harbor at night, neon"\nSonst noch was') == "Rainy harbor at night, neon"
    assert len(prompt_bereinigen("x" * 900)) == 600


def test_workflow_hat_prompt_und_groesse():
    wf = workflow("rainy alley", "flux.safetensors", 5)
    assert wf["2"]["inputs"]["text"] == "rainy alley" and wf["1"]["inputs"]["ckpt_name"] == "flux.safetensors"
    assert wf["6"]["inputs"]["seed"] == 5 and wf["5"]["inputs"]["width"] > wf["5"]["inputs"]["height"]


def test_neueste_anfrage_gewinnt_und_galerie(tmp_path):
    gesendet = []

    async def senden(n):
        gesendet.append(n)

    async def ablauf():
        comfy = ScheinComfy()
        sb = Szenenbilder(tmp_path, comfy, ScheinModell("Harbor one", "Harbor two", "Harbor three", "Harbor four"), senden,
                          kampagne=lambda: ("k1", "Night City"), stil=lambda: "neon rain")
        sb.anstossen({"titel": "Hafen"}, "Regen.")
        sb.anstossen({"titel": "Gasse"}, "Nebel.")   # ersetzt den wartenden Auftrag noch vor dem Start
        sb.anstossen({"titel": "Dach"}, "Wind.")
        while sb.laeuft:
            await asyncio.sleep(0.01)
        for titel in ("Kanal", "Markt"):
            sb.anstossen({"titel": titel}, "…")
            while sb.laeuft:
                await asyncio.sleep(0.01)
        return comfy, sb

    comfy, sb = asyncio.run(ablauf())
    assert comfy.prompts == ["Harbor one. neon rain", "Harbor two. neon rain", "Harbor three. neon rain"]
    bilder_gesendet = [n["bild"] for n in gesendet if n["typ"] == "szenenbild"]
    assert [b["titel"] for b in bilder_gesendet] == ["Dach", "Kanal", "Markt"]
    # alle Bilder bleiben in der Galerie der Kampagne – auch nach einem Neustart
    assert len(list(tmp_path.glob("*.jpg"))) == 6 and sb.aktuell["titel"] == "Markt"  # je Bild + Vorschau
    assert all(b["klein"].endswith("-v.jpg") for b in sb.liste()["bilder"])
    neu = Szenenbilder(tmp_path, None, None, senden, kampagne=lambda: ("k2", "Neo-Hamburg"))
    assert neu.aktuell == sb.aktuell
    g = neu.liste("k1")
    assert [b["titel"] for b in g["bilder"]] == ["Dach", "Kanal", "Markt"]
    assert g["kampagnen"] == [{"id": "k2", "name": "Neo-Hamburg", "anzahl": 0, "laufend": True},
                              {"id": "k1", "name": "Night City", "anzahl": 3, "laufend": False}]
    assert neu.liste()["bilder"] == []
    datei = g["bilder"][-1]["datei"]
    gesendet.clear()
    assert asyncio.run(neu.loeschen(datei)) and neu.aktuell is None and not (tmp_path / datei).exists()
    assert not (tmp_path / g["bilder"][-1]["vorschau"]).exists()  # Vorschau mit weg
    assert gesendet == [{"typ": "szenenbild", "bild": None}]  # der Tisch blendet es aus
    assert not asyncio.run(neu.loeschen(datei)) and len(neu.liste("k1")["bilder"]) == 2
    assert sb.datei("../aktuell.json") is None


def test_alte_bilder_kommen_in_die_galerie(tmp_path):
    (tmp_path / "AAAAAAAAAAAA.jpg").write_bytes(b"x")

    async def senden(n):
        pass
    sb = Szenenbilder(tmp_path, None, None, senden, kampagne=lambda: ("k1", "Alt"))
    assert [b["datei"] for b in sb.liste()["bilder"]] == ["AAAAAAAAAAAA.jpg"]
    # sofort festgeschrieben: nach einer neuen Kampagne und Neustart bleiben sie bei der alten
    sb = Szenenbilder(tmp_path, None, None, senden, kampagne=lambda: ("k2", "Neu"))
    assert sb.liste()["bilder"] == [] and len(sb.liste("k1")["bilder"]) == 1


def test_bild_gehoert_zur_kampagne_beim_anstossen(tmp_path):
    kampagne = ["k1", "Alt"]
    gesendet = []

    async def senden(n):
        gesendet.append(n)

    class LangsamesComfy(ScheinComfy):
        async def bild(self, prompt, *a, **k):
            kampagne[:] = ["k2", "Neu"]  # während des Rechnens beginnt eine neue Kampagne
            return await super().bild(prompt)

    async def ablauf():
        sb = Szenenbilder(tmp_path, LangsamesComfy(), ScheinModell("Harbor"), senden, kampagne=lambda: tuple(kampagne))
        sb.anstossen({"titel": "Hafen"}, "…")
        while sb.laeuft:
            await asyncio.sleep(0.01)
        return sb
    sb = asyncio.run(ablauf())
    assert len(sb.liste("k1")["bilder"]) == 1 and sb.liste("k2")["bilder"] == []


@pytest.fixture
def tisch(app_bauen):
    comfy = ScheinComfy()
    modell = ScheinModell("Ihr erreicht den Hafen.\n[SZENE Der Hafen | Nacht, Regen]", "Rainy harbor at night")
    with TestClient(app_bauen(pdf_pause=60, llm=modell, comfy=comfy)) as sl:
        anmelden(sl)
        yield sl, comfy


def test_szenenwechsel_erzeugt_bild(tisch):
    sl, comfy = tisch
    assert sl.get("/api/zustand").json()["einstellungen"]["bilder_verfuegbar"] is True
    sl.put("/api/einstellungen", json={"bilder": True})
    with sl.websocket_connect("/live") as ws:
        ws.receive_json()
        sl.post("/api/spielleitung")
        n = bis_bereit(ws)
        while not any(x["typ"] == "szenenbild" for x in n):
            n.append(ws.receive_json())
    bild = next(x["bild"] for x in n if x["typ"] == "szenenbild")
    assert comfy.prompts[0].startswith("Rainy harbor at night. cyberpunk") and bild["titel"] == "Der Hafen – Nacht, Regen"
    r = sl.get(bild["url"])
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg" and r.content[:2] == b"\xff\xd8"
    assert TestClient(sl.app).get(bild["url"]).status_code == 401
    assert sl.get("/api/zustand").json()["szenenbild"] == bild


def test_ohne_comfyui_aus(app_bauen):
    with TestClient(app_bauen(pdf_pause=60, llm=ScheinModell())) as sl:
        anmelden(sl)
        assert sl.put("/api/einstellungen", json={"bilder": True}).status_code == 400
        assert sl.post("/api/szenenbild").status_code == 400


def test_bild_von_hand_nur_spielleitung(tisch):
    sl, comfy = tisch
    sl.post("/api/konten", json={"name": "Mira", "passwort": "spielen123"})
    with TestClient(sl.app) as mira:
        anmelden(mira, "Mira", passwort="spielen123")
        assert mira.post("/api/szenenbild").status_code == 403
    sl.put("/api/szene", json={"titel": "Dach"})
    assert sl.post("/api/szenenbild").status_code == 202


def test_galerie_und_kampagnen(tisch):
    sl, comfy = tisch
    sl.put("/api/kampagne", json={"name": "Night City"})
    sl.put("/api/einstellungen", json={"bildstil": "ink and neon"})
    sl.put("/api/szene", json={"titel": "Dach"})
    sl.post("/api/szenenbild")
    for _ in range(200):
        if sl.get("/api/galerie").json()["bilder"]:
            break
        import time
        time.sleep(0.02)
    g = sl.get("/api/galerie").json()
    assert g["kampagnen"][0]["name"] == "Night City" and len(g["bilder"]) == 1
    assert comfy.prompts[-1].endswith("ink and neon")
    datei = g["bilder"][0]["datei"]
    assert sl.post(f"/api/galerie/{datei}").status_code == 204
    sl.post("/api/konten", json={"name": "Mira", "passwort": "spielen123"})
    with TestClient(sl.app) as mira:
        anmelden(mira, "Mira", passwort="spielen123")
        assert mira.get("/api/galerie").json()["bilder"][0]["datei"] == datei  # ansehen ja,
        assert mira.delete(f"/api/galerie/{datei}").status_code == 403         # löschen nein
        assert mira.post("/api/kampagne/neu", json={"name": "X"}).status_code == 403
    # neue Kampagne: alte archiviert, Galerie bleibt unter dem alten Namen abrufbar
    alt = g["kampagne"]
    r = sl.post("/api/kampagne/neu", json={"name": "Neo-Hamburg"})
    assert r.status_code == 201 and r.json()["name"] == "Neo-Hamburg" and r.json()["id"] != alt
    assert (sl.app.state.kampagne.datei.parent / "kampagnen" / f"{alt}.json").is_file()
    g = sl.get("/api/galerie").json()
    assert g["bilder"] == [] and [k["name"] for k in g["kampagnen"]] == ["Neo-Hamburg", "Night City"]
    assert len(sl.get(f"/api/galerie?kampagne={alt}").json()["bilder"]) == 1
    assert sl.delete(f"/api/galerie/{datei}").status_code == 204
    assert sl.post("/api/kampagne/neu", json={"name": " "}).status_code == 400
    sl.put("/api/einstellungen", json={"bildstil": ""})
    e = sl.get("/api/zustand").json()["einstellungen"]
    assert e["bildstil"] == "" and e["bildstil_standard"].startswith("cyberpunk")  # Standard kommt aus dem Code


def bild_rechnen(sl):
    import time
    vorher = len(sl.get("/api/galerie").json()["bilder"])
    sl.post("/api/szenenbild")
    for _ in range(200):
        g = sl.get("/api/galerie").json()
        if len(g["bilder"]) > vorher:
            return g
        time.sleep(0.02)
    raise AssertionError("kein Bild")


def test_abenteuer_beenden_archiv_und_loeschen(tisch):
    sl, _ = tisch
    sl.put("/api/kampagne", json={"name": "Night City", "zusammenfassung": "Die Gruppe floh.", "plan": "Yuki steckt dahinter."})
    sl.post("/api/erzaehlung", json={"charakter_id": None, "text": "Es regnet.", "antworten": False})
    sl.put("/api/szene", json={"titel": "Dach"})
    alt = bild_rechnen(sl)["kampagne"]
    # 1) ins Archiv: nachlesbar, Szenenbilder bleiben
    r = sl.post("/api/kampagne/neu", json={"name": "Teil 2", "alte": "archiv"})
    assert r.status_code == 201 and r.json()["name"] == "Teil 2"
    assert [(a["id"], a["name"], a["eintraege"]) for a in sl.get("/api/archiv").json()] == [(alt, "Night City", 1)]
    a = sl.get(f"/api/archiv/{alt}").json()
    assert a["verlauf"][0]["text"] == "Es regnet." and a["plan"] == "Yuki steckt dahinter." and a["beendet"] > 0
    assert len(sl.get(f"/api/galerie?kampagne={alt}").json()["bilder"]) == 1
    sl.post("/api/konten", json={"name": "Mira", "passwort": "spielen123"})
    with TestClient(sl.app) as mira:
        anmelden(mira, "Mira", passwort="spielen123")
        m = mira.get(f"/api/archiv/{alt}").json()
        assert m["verlauf"] and "plan" not in m and "zusammenfassung" not in m  # Spieler: nur nachlesen
        assert mira.delete(f"/api/archiv/{alt}").status_code == 403
        assert mira.post("/api/kampagne/neu", json={"name": "X", "alte": "loeschen"}).status_code == 403
    assert sl.get("/api/archiv/abcdef123456").status_code == 404
    # 2) aus dem Archiv endgültig löschen: samt Szenenbildern
    datei = sl.get(f"/api/galerie?kampagne={alt}").json()["bilder"][0]["datei"]
    assert sl.delete(f"/api/archiv/{alt}").status_code == 204
    assert sl.get("/api/archiv").json() == [] and sl.get(f"/api/bilder/{datei}").status_code == 404
    assert alt not in [k["id"] for k in sl.get("/api/galerie").json()["kampagnen"]]
    # 3) direkt komplett löschen: nichts landet im Archiv, die Bilder sind weg
    teil2 = bild_rechnen(sl)["kampagne"]
    assert sl.post("/api/kampagne/neu", json={"name": "Teil 3", "alte": "loeschen"}).status_code == 201
    assert sl.get("/api/archiv").json() == []
    g = sl.get("/api/galerie").json()
    assert g["bilder"] == [] and teil2 not in [k["id"] for k in g["kampagnen"]]


def test_bild_eines_geloeschten_abenteuers_wird_verworfen(tisch):
    """Rechnet gerade ein Szenenbild, während das Abenteuer komplett gelöscht wird, darf es nicht zurückkommen."""
    sl, comfy = tisch
    sb = sl.app.state.szenenbilder
    alt = sl.get("/api/kampagne").json()["id"]
    original = comfy.bild

    async def langsam(*a, **k):  # das Löschen passiert, während ComfyUI noch rechnet
        await sb.kampagne_loeschen(alt)
        return await original(*a, **k)
    comfy.bild = langsam
    sl.portal.call(sb._eins, "Dach", "Regen.", (alt, "Night City"))
    assert sb.galerie["bilder"] == [] and alt not in sb.galerie["kampagnen"]
    assert sb.aktuell is None or alt not in str(sb.aktuell)

