"""Sprachausgabe der Spielleitung mit Piper (lokal, ohne Internet).

Sobald die KI einen Absatz fertig geschrieben hat, wird er vertont – die Stimme beginnt also schon, während der Rest
noch entsteht. Die WAV-Dateien liegen nur im Arbeitsspeicher (die letzten paar Dutzend) und werden über
/api/stimme/<id>.wav abgespielt: auf Wunsch in Dicetogether („hier vorlesen“).
"""
from __future__ import annotations

import asyncio
import io
import logging
import re
import secrets
import threading
import wave
from collections import OrderedDict
from pathlib import Path
from typing import Awaitable, Callable

log = logging.getLogger("dicetogether.stimme")
MAX_DATEIEN = 60


class Stimme:
    """Piper-Stimme, beim ersten Gebrauch geladen. Ohne Modelldatei ist sie einfach nicht verfügbar."""

    def __init__(self, modell: Path | None):
        self.modell = Path(modell) if modell else None
        self._piper = None
        self._lock = threading.Lock()

    @property
    def verfuegbar(self) -> bool:
        return bool(self.modell and self.modell.is_file())

    def laden(self) -> None:
        """Modell laden (1–3 s) – beim Einschalten im Hintergrund, damit der erste Satz nicht wartet."""
        with self._lock:
            if self._piper is None and self.verfuegbar:
                from piper import PiperVoice  # erst hier: braucht onnxruntime
                self._piper = PiperVoice.load(str(self.modell))

    def _vertonen(self, text: str) -> bytes:
        self.laden()
        with self._lock:  # ein Modell, eine Vertonung nach der anderen
            puffer = io.BytesIO()
            with wave.open(puffer, "wb") as wav:
                self._piper.synthesize_wav(text, wav)
            return puffer.getvalue()

    async def vertonen(self, text: str) -> bytes:
        return await asyncio.to_thread(self._vertonen, text)


class Stimmen:
    """Je Erzählsprache eine Stimme, von außen wie eine einzige (`Stimme`): Es spricht die der Kampagne."""

    def __init__(self, stimmen: dict[str, Stimme], sprache: Callable[[], str]):
        self.stimmen, self.sprache = stimmen, sprache

    @property
    def _jetzt(self) -> Stimme:
        return self.stimmen[self.sprache()]

    @property
    def verfuegbar(self) -> bool:
        return self._jetzt.verfuegbar

    def laden(self) -> None:
        self._jetzt.laden()

    async def vertonen(self, text: str) -> bytes:
        return await self._jetzt.vertonen(text)


def stuecke(text: str, laenge: int = 180) -> list[str]:
    """Absatz in Satzgruppen von etwa `laenge` Zeichen teilen – kurze Stücke sind schneller vertont, die Stimme
    beginnt also früher (ein Absatz von 20 s Sprache bräuchte sonst ~2 s, bevor überhaupt etwas zu hören ist)."""
    gruppen, aktuell = [], ""
    for satz in re.split(r"(?<=[.!?…])\s+", text):
        aktuell = f"{aktuell} {satz}".strip()
        if len(aktuell) >= laenge:
            gruppen.append(aktuell)
            aktuell = ""
    return gruppen + ([aktuell] if aktuell else [])


def sprechtext(text: str) -> str:
    """Was nicht vorgelesen werden soll: Anführungszeichen, Gedankenstriche als Pausen, Sternchen."""
    text = re.sub(r"[„“”\"*_]", "", text)
    return re.sub(r"\s+[–—-]\s+", ", ", text).strip()


class Vorleser:
    """Vertont Absätze der Reihe nach und meldet jede fertige Datei als „sl_audio“ an alle Teilnehmer."""

    def __init__(self, stimme: Stimme, senden: Callable[[dict], Awaitable[None]], an: Callable[[], bool]):
        self.stimme, self.senden, self.an = stimme, senden, an
        self.dateien: OrderedDict[str, bytes] = OrderedDict()
        self._schlange: asyncio.Queue | None = None
        self._arbeiter: asyncio.Task | None = None
        self._verworfen: set[str] = set()

    def absatz(self, nid: str, nr: int, text: str) -> None:
        """Absatz Nr. `nr` der Antwort `nid` vertonen (sofern die Stimme an ist)."""
        text = sprechtext(text)
        if not text or not self.an() or not self.stimme.verfuegbar:
            return
        if self._schlange is None:
            self._schlange = asyncio.Queue()
        if self._arbeiter is None or self._arbeiter.done():
            self._arbeiter = asyncio.create_task(self._arbeiten())
        for stueck in stuecke(text):
            self._schlange.put_nowait((nid, nr, stueck))

    async def abbrechen(self, nid: str) -> None:
        """Antwort wurde verworfen/abgebrochen: noch nicht Vertontes überspringen, Abspielen beenden."""
        self._verworfen.add(nid)
        await self.senden({"typ": "sl_audio_stopp", "id": nid})

    def datei(self, aid: str) -> bytes | None:
        return self.dateien.get(aid)

    async def _arbeiten(self) -> None:
        while True:
            if self._schlange.empty():
                self._verworfen.clear()  # nichts mehr in der Schlange, das noch übersprungen werden müsste
            nid, nr, text = await self._schlange.get()
            if nid in self._verworfen or not self.an():  # verworfen oder Stimme inzwischen aus
                continue
            try:
                wav = await self.stimme.vertonen(text)
            except Exception:
                log.exception("Vertonen fehlgeschlagen")
                continue
            if nid in self._verworfen:
                continue
            aid = secrets.token_urlsafe(12)
            self.dateien[aid] = wav
            while len(self.dateien) > MAX_DATEIEN:
                self.dateien.popitem(last=False)
            await self.senden({"typ": "sl_audio", "id": nid, "nr": nr, "url": f"/api/stimme/{aid}.wav"})
