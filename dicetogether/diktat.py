"""Diktat: gesprochene Sprache → Text, ganz lokal (faster-whisper auf der CPU, Modell liegt im Image).

Der Browser nimmt mit dem Mikrofon auf (MediaRecorder: WebM/Opus, bei Safari MP4) und schickt die Aufnahme; hier wird
sie umgeschrieben. Es geht nichts an fremde Dienste. Immer nur eine Aufnahme zugleich – die CPU teilt sich der Tisch.
"""
from __future__ import annotations

import asyncio
import io
import logging
import threading
from pathlib import Path

log = logging.getLogger("dicetogether.diktat")
MAX_BYTES = 4 * 1024 * 1024   # ~ 3–4 Minuten Opus – ein Diktat ist meist ein paar Sätze


class Diktat:
    def __init__(self, modell: Path | None, threads: int = 8):
        """`modell`: Ordner mit einem faster-whisper-Modell (None = Diktat aus)."""
        self.modell_pfad, self.threads = modell, threads
        self._modell = None
        self._laden = threading.Lock()
        self._eins = asyncio.Lock()

    @property
    def verfuegbar(self) -> bool:
        return self.modell_pfad is not None and self.modell_pfad.is_dir()

    def _geladen(self):
        with self._laden:
            if self._modell is None:
                from faster_whisper import WhisperModel  # schwer – erst beim ersten Diktat laden
                self._modell = WhisperModel(str(self.modell_pfad), device="cpu", compute_type="int8",
                                            cpu_threads=self.threads)
            return self._modell

    def vorladen(self) -> None:
        """Im Hintergrund laden, damit das erste Diktat nicht warten muss."""
        try:
            self._geladen()
        except Exception as e:
            log.warning("Diktat-Modell nicht geladen: %s", e)

    def _umschreiben(self, audio: bytes, hinweis: str, sprache: str) -> str:
        teile, _ = self._geladen().transcribe(io.BytesIO(audio), language=sprache, beam_size=5, vad_filter=True,
                                              initial_prompt=hinweis or None, condition_on_previous_text=False)
        return " ".join(t.text.strip() for t in teile).strip()

    async def umschreiben(self, audio: bytes, hinweis: str = "", sprache: str = "de") -> str:
        """`hinweis`: Wörter, die vorkommen dürften (Namen der Figuren) – hilft bei der Schreibweise;
        `sprache`: in der gesprochen wird ("de"/"en")."""
        async with self._eins:
            return await asyncio.to_thread(self._umschreiben, audio, hinweis, sprache)
