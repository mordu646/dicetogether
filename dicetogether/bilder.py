"""Szenenbilder: bei einem Szenenwechsel ein Stimmungsbild mit Flux über die ComfyUI-API (im LAN) erzeugen.

Ablauf: Das Sprachmodell schreibt aus Szene + letzter Erzählung einen englischen Bild-Prompt, an den der Bildstil
der Spielleitung (Standard: Cyberpunk – Neon, Chrom, Regen) angehängt wird. ComfyUI rechnet das Bild (auf der 3090
~1 Minute, läuft im Hintergrund), es landet als JPEG in daten/bilder, kommt in die Galerie der laufenden Kampagne
und wird an alle verteilt. Läuft schon ein Bild und kommt eine neue Szene, wird nur die neueste nachgeholt.
"""
from __future__ import annotations

import asyncio
import io
import logging
import re
import secrets
import time
import uuid
from pathlib import Path
from typing import Awaitable, Callable

import httpx

from .speicher import atomar_schreiben, json_laden, json_schreiben

log = logging.getLogger("dicetogether.bilder")
FORMATE = {"breit": (1344, 768), "hoch": (768, 1344), "quadrat": (1024, 1024)}
BREITE, HOEHE = FORMATE["breit"]
VORSCHAU = 480          # Kantenlänge der Galerie-Kacheln (das Original lädt erst die Großansicht)
NAME = re.compile(r"^[A-Za-z0-9_-]{8,32}\.jpg$")
GALERIE_MAX = 2000      # Schutz gegen eine endlos wachsende Galerie-Datei (älteste fallen dann raus)

STIL = ("cyberpunk megacity at night, glowing neon signs in magenta, cyan and amber, rain-slicked streets with "
        "reflections, chrome and wet glass, holographic billboards, steam from street vents, dense layered "
        "architecture, volumetric fog, cinematic lighting, highly detailed digital concept art")

PROMPT_SYSTEM = """You write prompts for the image generator Flux. Reply with ONE line of English, 40 to 70 words, \
nothing else. Describe the location and mood of the current scene of a cyberpunk tabletop game as cinematic concept \
art: place, light, weather, colours, camera angle – and the cyberpunk details of this place (neon, chrome, cables, \
holograms, implants, grime, rain). The SCENE TITLE names the place and time and always wins: the narration may still \
describe an earlier place – use it only for mood and details that fit the title. \
People appear only as distant silhouettes, never close faces. \
Signs and screens are blank or show only symbols, no letters. No explanations, no quotation marks."""


def mit_stil(prompt: str, stil: str) -> str:
    return f"{prompt.rstrip(' .')}. {stil}" if stil else prompt


def workflow(prompt: str, modell: str, seed: int, breite: int = BREITE, hoehe: int = HOEHE) -> dict:
    """Flux-dev (fp8, ein Checkpoint mit CLIP/VAE) im API-Format von ComfyUI. Flux kennt keinen Negativ-Prompt."""
    return {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": modell}},
        "2": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["1", 1], "text": prompt}},
        "3": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["1", 1], "text": ""}},
        "4": {"class_type": "FluxGuidance", "inputs": {"conditioning": ["2", 0], "guidance": 3.5}},
        "5": {"class_type": "EmptySD3LatentImage", "inputs": {"width": breite, "height": hoehe, "batch_size": 1}},
        "6": {"class_type": "KSampler", "inputs": {
            "model": ["1", 0], "positive": ["4", 0], "negative": ["3", 0], "latent_image": ["5", 0], "seed": seed,
            "steps": 20, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0}},
        "7": {"class_type": "VAEDecode", "inputs": {"samples": ["6", 0], "vae": ["1", 2]}},
        "8": {"class_type": "SaveImage", "inputs": {"images": ["7", 0], "filename_prefix": "dicetogether/szene"}},
    }


def prompt_bereinigen(text: str) -> str:
    """Erste brauchbare Zeile der Modellantwort, ohne Anführungszeichen/Vorspann, höchstens 600 Zeichen."""
    zeile = next((z.strip() for z in text.splitlines() if z.strip()), "")
    zeile = re.sub(r"^(prompt\s*:\s*)", "", zeile, flags=re.I).strip(" \"'„“”*")
    return zeile[:600]


def als_jpeg(png: bytes, kante: int | None = None) -> bytes:
    """PNG → JPEG; mit `kante` verkleinert (Vorschaubild)."""
    from PIL import Image  # kommt mit WeasyPrint
    with Image.open(io.BytesIO(png)) as bild:
        bild = bild.convert("RGB")
        if kante:
            bild.thumbnail((kante, kante))
        puffer = io.BytesIO()
        bild.save(puffer, "JPEG", quality=86 if not kante else 80, optimize=True)
        return puffer.getvalue()


class ComfyUI:
    """Minimaler Client: Auftrag abschicken, auf das Ergebnis warten, Bild holen."""

    def __init__(self, url: str, modell: str, zeitlimit: float = 300):
        self.url, self.modell, self.zeitlimit = url.rstrip("/"), modell, zeitlimit

    async def bild(self, prompt: str, breite: int = BREITE, hoehe: int = HOEHE) -> bytes:
        """PNG nach `prompt`."""
        wf = workflow(prompt, self.modell, secrets.randbelow(2**31), breite, hoehe)
        async with httpx.AsyncClient(timeout=30) as c:
            r = await c.post(f"{self.url}/prompt", json={"prompt": wf, "client_id": str(uuid.uuid4())})
            r.raise_for_status()
            pid = r.json()["prompt_id"]
            ende = asyncio.get_running_loop().time() + self.zeitlimit
            while asyncio.get_running_loop().time() < ende:
                await asyncio.sleep(1.5)
                h = (await c.get(f"{self.url}/history/{pid}")).json().get(pid)
                if not h or h.get("status", {}).get("completed") is None:
                    continue
                if h["status"].get("status_str") != "success":
                    raise RuntimeError(f"ComfyUI meldet: {h['status'].get('status_str')}")
                info = next(b for aus in h["outputs"].values() for b in aus.get("images", []))
                r = await c.get(f"{self.url}/view", params=info)
                r.raise_for_status()
                return r.content
            raise TimeoutError("ComfyUI hat nicht rechtzeitig geliefert.")

class Szenenbilder:
    """Szenenbilder erzeugen und als Galerie je Kampagne aufheben (galerie.json im Bilderordner).

    `kampagne` liefert (Kennung, Name) der laufenden Kampagne, `stil` den Bildstil der Spielleitung."""

    def __init__(self, ordner: Path, comfy: ComfyUI | None, llm, senden: Callable[[dict], Awaitable[None]],
                 kampagne: Callable[[], tuple[str, str]] = lambda: ("", ""), stil: Callable[[], str] = lambda: STIL):
        self.ordner = Path(ordner)
        self.comfy, self.llm, self.senden, self.kampagne, self.stil = comfy, llm, senden, kampagne, stil
        self.aktuell: dict | None = json_laden(self.ordner / "aktuell.json", None)
        self.galerie: dict = json_laden(self.ordner / "galerie.json", None)
        if self.galerie is None:  # gleich festschreiben – sonst landen sie nach „Neue Kampagne“ + Neustart falsch
            self.galerie = self._uebernehmen()
            if self.galerie["bilder"]:
                self._galerie_schreiben()
        self._wartend: tuple[str, str, tuple[str, str]] | None = None
        self._arbeiter: asyncio.Task | None = None
        self._geloescht: set[str] = set()  # gelöschte Kampagnen: ein noch laufendes Bild dafür wird verworfen

    def _uebernehmen(self) -> dict:
        """Erster Start mit Galerie: vorhandene Bilder gehören zur laufenden Kampagne."""
        kid, name = self.kampagne()
        alt = sorted(self.ordner.glob("*.jpg"), key=lambda p: p.stat().st_mtime) if self.ordner.is_dir() else []
        titel = (self.aktuell or {}).get("titel", "")
        return {"kampagnen": {kid: name} if alt else {},
                "bilder": [{"datei": p.name, "titel": titel if f"/{p.name}" in (self.aktuell or {}).get("url", "") else "",
                            "prompt": "", "zeit": int(p.stat().st_mtime), "kampagne": kid} for p in alt]}

    def _galerie_schreiben(self) -> None:
        json_schreiben(self.ordner / "galerie.json", self.galerie)

    @property
    def verfuegbar(self) -> bool:
        return self.comfy is not None

    @property
    def laeuft(self) -> bool:
        return bool(self._arbeiter and not self._arbeiter.done())

    def anstossen(self, szene: dict, erzaehlung: str) -> None:
        """Bild zur Szene erzeugen lassen – kehrt sofort zurück; die neueste Anfrage gewinnt."""
        if not self.verfuegbar:
            return
        titel = " – ".join(x for x in (szene.get("titel"), szene.get("untertitel")) if x)
        self._wartend = (titel, erzaehlung[-2500:], self.kampagne())  # Kampagne beim Anstoßen, nicht beim Fertigwerden
        if not self.laeuft:
            self._arbeiter = asyncio.create_task(self._arbeiten())

    async def _arbeiten(self) -> None:
        await self.senden({"typ": "szenenbild_status", "laeuft": True})
        try:
            while self._wartend:
                titel, erzaehlung, kampagne = self._wartend
                self._wartend = None
                try:
                    await self._eins(titel, erzaehlung, kampagne)
                except Exception as e:
                    log.warning("Szenenbild fehlgeschlagen: %s", e)
                    await self.senden({"typ": "szenenbild_fehler", "text": "Szenenbild fehlgeschlagen – ist ComfyUI erreichbar?"})
        finally:
            await self.senden({"typ": "szenenbild_status", "laeuft": False})

    async def _eins(self, titel: str, erzaehlung: str, kampagne: tuple[str, str]) -> None:
        antwort = await self.llm.chat([
            {"role": "system", "content": PROMPT_SYSTEM},
            {"role": "user", "content": f"Latest narration (German, may be from before the scene change):\n"
                                        f"{erzaehlung or '(none)'}\n\nSCENE TITLE: {titel or '(none)'}"},
        ], temperatur=0.6)
        prompt = prompt_bereinigen(antwort)
        if not prompt:
            raise ValueError("leerer Bild-Prompt")
        prompt = mit_stil(prompt, self.stil())
        png = await self.comfy.bild(prompt)
        if kampagne[0] in self._geloescht:  # während des Rechnens wurde das Abenteuer komplett gelöscht
            return
        jpeg, klein = await asyncio.to_thread(lambda: (als_jpeg(png), als_jpeg(png, VORSCHAU)))
        name = secrets.token_urlsafe(12)
        atomar_schreiben(self.ordner / f"{name}.jpg", jpeg)
        atomar_schreiben(self.ordner / f"{name}-v.jpg", klein)
        kid, kname = kampagne
        eintrag = {"datei": f"{name}.jpg", "vorschau": f"{name}-v.jpg", "titel": titel, "prompt": prompt,
                   "zeit": int(time.time()), "kampagne": kid}
        self.galerie["kampagnen"].setdefault(kid, kname)
        self.galerie["bilder"].append(eintrag)
        for weg in self.galerie["bilder"][:-GALERIE_MAX]:
            self._dateien_weg(weg)
        del self.galerie["bilder"][:-GALERIE_MAX]
        self._galerie_schreiben()
        await self._zeigen(eintrag)
        await self.senden({"typ": "galerie_neu", "bild": self.oeffentlich(eintrag)})

    async def _zeigen(self, eintrag: dict) -> None:
        self.aktuell = {"url": f"/api/bilder/{eintrag['datei']}", "titel": eintrag["titel"], "prompt": eintrag["prompt"]}
        json_schreiben(self.ordner / "aktuell.json", self.aktuell)
        await self.senden({"typ": "szenenbild", "bild": self.aktuell})

    # ---------------------------------------------------------------- Galerie

    @staticmethod
    def oeffentlich(e: dict) -> dict:
        return {**e, "url": f"/api/bilder/{e['datei']}", "klein": f"/api/bilder/{e.get('vorschau') or e['datei']}"}

    def _dateien_weg(self, e: dict) -> None:
        for name in (e["datei"], e.get("vorschau")):
            if name:
                (self.ordner / name).unlink(missing_ok=True)

    def kampagne_benennen(self, kid: str, name: str) -> None:
        if self.galerie["kampagnen"].get(kid, name) != name:
            self.galerie["kampagnen"][kid] = name
            self._galerie_schreiben()

    def liste(self, kid: str | None = None) -> dict:
        """Galerie einer Kampagne (Standard: der laufenden) samt Übersicht aller Kampagnen mit Bildern."""
        aktuell, name = self.kampagne()
        kid = kid or aktuell
        anzahl: dict[str, int] = {}
        for b in self.galerie["bilder"]:
            anzahl[b["kampagne"]] = anzahl.get(b["kampagne"], 0) + 1
        kampagnen = [{"id": k, "name": (name if k == aktuell else self.galerie["kampagnen"].get(k)) or "Ohne Namen",
                      "anzahl": anzahl.get(k, 0), "laufend": k == aktuell}
                     for k in dict.fromkeys([aktuell, *reversed(list(anzahl))])]
        return {"kampagne": kid, "kampagnen": kampagnen,
                "bilder": [self.oeffentlich(b) for b in self.galerie["bilder"] if b["kampagne"] == kid]}

    def _finden(self, datei: str) -> dict | None:
        return next((b for b in self.galerie["bilder"] if b["datei"] == datei), None)

    async def zeigen(self, datei: str) -> bool:
        """Bild aus der Galerie wieder groß zeigen (am Tisch)."""
        e = self._finden(datei)
        if e is None:
            return False
        await self._zeigen(e)
        return True

    async def loeschen(self, datei: str) -> bool:
        e = self._finden(datei)
        if e is None:
            return False
        self.galerie["bilder"].remove(e)
        self._galerie_schreiben()
        self._dateien_weg(e)
        if self.aktuell and self.aktuell["url"].endswith(f"/{datei}"):  # auch am Tisch weg
            self.aktuell = None
            json_schreiben(self.ordner / "aktuell.json", None)
            await self.senden({"typ": "szenenbild", "bild": None})
        return True

    async def kampagne_loeschen(self, kid: str) -> int:
        """Alle Szenenbilder einer Kampagne endgültig löschen (Abenteuer „komplett löschen“) → Anzahl."""
        self._geloescht.add(kid)
        if self._wartend and self._wartend[2][0] == kid:
            self._wartend = None
        weg = [b for b in self.galerie["bilder"] if b["kampagne"] == kid]
        self.galerie["bilder"] = [b for b in self.galerie["bilder"] if b["kampagne"] != kid]
        self.galerie["kampagnen"].pop(kid, None)
        self._galerie_schreiben()
        for e in weg:
            self._dateien_weg(e)
        if self.aktuell and any(self.aktuell["url"].endswith(f"/{e['datei']}") for e in weg):
            self.aktuell = None
            json_schreiben(self.ordner / "aktuell.json", None)
            await self.senden({"typ": "szenenbild", "bild": None})
        return len(weg)

    def datei(self, name: str) -> Path | None:
        p = self.ordner / name
        return p if NAME.match(name) and p.is_file() else None
