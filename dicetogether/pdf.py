"""Charakterbogen als PDF: wird nach jeder Änderung im Hintergrund neu erzeugt (gebündelt nach kurzer Pause)."""
from __future__ import annotations

import hashlib
import logging
import re
import threading
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from . import regeln
from .speicher import FREITEXTE, atomar_schreiben

log = logging.getLogger("dicetogether.pdf")
VORLAGEN = Path(__file__).parent / "vorlagen"
_umgebung = Environment(loader=FileSystemLoader(VORLAGEN), autoescape=select_autoescape(["html"]))
_umgebung.filters["zeichen"] = regeln.zeichen
# 1.0 → „1“, 0.25 → „0,25“, 12000 → „12.000“ (deutsche Schreibweise)
_umgebung.filters["zahl"] = lambda z: f"{z:,.2f}".rstrip("0").rstrip(".").replace(",", "X").replace(".", ",").replace("X", ".")
_umgebung.globals["zip"] = zip


def sicherer_name(text: str, ersatz: str) -> str:
    """Text als Teil eines Dateinamens: nur Buchstaben, Ziffern, _ und -."""
    return re.sub(r"[^A-Za-z0-9ÄÖÜäöüß_-]+", "-", text).strip("-") or ersatz


def dateiname(c: dict) -> str:
    return f"{sicherer_name(c['name'], 'Charakter')}-{c['id']}.pdf"


def html_fuer(c: dict) -> str:
    return _umgebung.get_template("bogen_pdf.html").render(
        c=c, w=regeln.abgeleitet(c), attribute=regeln.ATTRIBUTE,
        fertigkeiten=regeln.FERTIGKEITEN,
        rettungswuerfe=regeln.RETTUNGSWUERFE, freitexte=FREITEXTE)


def _nur_lokal(url: str, *args, **kwargs):
    """Der Bogen lädt nichts aus dem Netz nach (Schriften und Bilder sind eingebettet)."""
    from weasyprint.urls import default_url_fetcher
    if not url.startswith("data:"):
        raise ValueError(f"Externe Adresse im PDF gesperrt: {url}")
    return default_url_fetcher(url, *args, **kwargs)


def pdf_aus_html(html: str) -> bytes:
    from weasyprint import HTML  # erst hier laden: braucht Systembibliotheken (Pango)
    return HTML(string=html, url_fetcher=_nur_lokal).write_pdf()


def erzeugen(c: dict) -> bytes:
    return pdf_aus_html(html_fuer(c))


class PdfDienst:
    """Bündelt schnelle Änderungen: erst wenn ein Bogen `pause` Sekunden ruht, wird das PDF geschrieben.

    Jede Änderung und jedes Löschen erhöht die Generation des Charakters. Ein PDF wird nur geschrieben,
    wenn seine Generation beim Fertigwerden noch aktuell ist – so überschreibt kein älteres Rendern
    ein neueres, und ein gelöschter Charakter bekommt kein PDF zurück. Ändert sich am Bogen nichts
    Sichtbares (gleiches HTML), wird gar nicht erst gerendert.
    """

    def __init__(self, ordner: Path, export: Path | None = None, pause: float = 3.0):
        self.ordner = Path(ordner)
        self.export = Path(export) if export else None
        self.pause = pause
        self._timer: dict[str, threading.Timer] = {}
        self._generation: dict[str, int] = {}
        self._fingerabdruck: dict[str, str] = {}
        self._lock = threading.Lock()

    def vormerken(self, c: dict) -> None:
        with self._lock:
            alt = self._timer.pop(c["id"], None)
            if alt:
                alt.cancel()
            generation = self._generation.get(c["id"], 0) + 1
            self._generation[c["id"]] = generation
            t = threading.Timer(self.pause, self.schreiben, args=(c, generation))
            t.daemon = True
            self._timer[c["id"]] = t
            t.start()

    def schreiben(self, c: dict, generation: int) -> Path | None:
        cid = c["id"]
        with self._lock:
            if self._timer.get(cid) is threading.current_thread():
                self._timer.pop(cid, None)
            if self._generation.get(cid) != generation:
                return None
        ziel = self.ordner / dateiname(c)
        try:
            html = html_fuer(c)
            abdruck = hashlib.sha256(html.encode()).hexdigest()
            if self._fingerabdruck.get(cid) == abdruck and ziel.exists() and (
                    not self.export or (self.export / ziel.name).exists()):
                return ziel
            daten = pdf_aus_html(html)  # dauert ~1 s – bewusst außerhalb der Sperre
        except Exception:  # PDF ist Beiwerk – ein Fehler darf Dicetogether nicht stören
            log.exception("PDF für %s fehlgeschlagen", cid)
            return None
        with self._lock:  # Schreiben unter der Sperre: Löschen/neuere Fassung kann nicht dazwischenfunken
            if self._generation.get(cid) != generation:
                return None
            self._dateien_entfernen(cid, ausser=ziel.name)
            atomar_schreiben(ziel, daten)
            if self.export:
                try:
                    atomar_schreiben(self.export / ziel.name, daten)
                except OSError:  # nächstes Mal erneut versuchen (kein Fingerabdruck gemerkt)
                    log.exception("PDF-Kopie nach %s fehlgeschlagen", self.export)
                    return ziel
            self._fingerabdruck[cid] = abdruck
            return ziel

    def _dateien_entfernen(self, cid: str, ausser: str | None = None) -> None:
        for ordner in filter(None, (self.ordner, self.export)):
            for alt in Path(ordner).glob(f"*-{cid}.pdf"):
                if alt.name != ausser:
                    alt.unlink(missing_ok=True)

    def entfernen(self, cid: str) -> None:
        with self._lock:
            t = self._timer.pop(cid, None)
            if t:
                t.cancel()
            self._generation[cid] = self._generation.get(cid, 0) + 1
            self._fingerabdruck.pop(cid, None)
            self._dateien_entfernen(cid)
