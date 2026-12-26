"""Dicetogether-Server: Charakterbögen, Würfel, Szene, KI-Spielleitung – live per WebSocket an alle am Tisch.

Starten:  uvicorn dicetogether.app:app --host 0.0.0.0 --port 8940
Umgebung: DICETOGETHER_DATEN   Datenordner (Standard ./daten)
          DICETOGETHER_EXPORT  optional: Ordner, in den jedes PDF zusätzlich kopiert wird (z. B. Nextcloud)
          SPIELLEITER_OLLAMA Adresse von Ollama (Standard http://localhost:11434)
          SPIELLEITER_MODELL Sprachmodell für die KI-Spielleitung (Standard gemma4:26b-a4b)
          SPIELLEITER_KONTEXT Kontextlänge in Token (Standard 16384)
          DICETOGETHER_STIMME  Piper-Stimmmodell (.onnx) für die Sprachausgabe (im Image: thorsten-high)
          DICETOGETHER_STIMME_EN dasselbe für englische Erzählung (Standard: stimme-en.onnx daneben)
          DICETOGETHER_COMFYUI ComfyUI-Adresse für Szenenbilder, z. B. http://<rechner>:8188 (leer = aus)
          DICETOGETHER_FLUX    Flux-Checkpoint in ComfyUI (Standard flux1-dev-fp8.safetensors)

Anmeldung: Beim ersten Start gibt es noch kein Konto – dann /einrichten?code=<Code aus daten/einrichtung.txt> öffnen
und die Spielleitung anlegen. Spieler legt die Spielleitung in Dicetogether an („Spieler“).
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import threading
import time
from functools import wraps
from pathlib import Path
from typing import Callable
from urllib.parse import quote

from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.requests import HTTPConnection, Request
from starlette.responses import FileResponse, JSONResponse, RedirectResponse, Response
from starlette.routing import Mount, Route, WebSocketRoute
from starlette.staticfiles import StaticFiles
from starlette.websockets import WebSocket, WebSocketDisconnect

from . import erschaffung, gedaechtnis as gedaechtnis_mod, inventar, pdf, regeln, regelwerk
from . import englisch, meldungen_en, module as zusatz, pruefung
from .datenbank import Datenbank, alte_datei_umziehen
from .kampf import MAX_GEGNER, Kampf, kampf_text, namensschluessel
from .konten import SITZUNG_TAGE, Konten
from .spielleiter import Beschaeftigt, Kampagne, Ollama, Spielleiter, Sprachmodell, figur_finden, ist_erzaehlung, ohne_denken
from .spielleiter import probe_bauen, probe_offen
from .spielleiter import zeile as sl_zeile
from .speicher import FREITEXTE, NichtGefunden, Speicher, Text, Ungueltig, json_laden, json_schreiben
from .bilder import STIL, ComfyUI, Szenenbilder
from .stimme import Stimme, Stimmen, Vorleser
from .diktat import MAX_BYTES as DIKTAT_MAX, Diktat
from .runde import Runde
from . import sitzung as sitzung_mod
from . import stufe as stufe_mod

log = logging.getLogger("dicetogether")
HIER = Path(__file__).parent
STATISCH = HIER / "statisch"
COOKIE = "dicetogether_sitzung"

OFFEN = ("/anmelden", "/einrichten", "/api/anmeldung", "/statisch/")       # ohne Anmeldung erreichbar


def _pfad_passt(pfad: str, praefixe: tuple[str, ...]) -> bool:
    return any(pfad == p or (p.endswith("/") and pfad.startswith(p)) or pfad.startswith(p + "/") for p in praefixe)


class AnmeldungMiddleware:
    """Wer bist du? Legt das Konto in scope["state"]["konto"] ab (Rolle sl, spieler oder gast).
    Reine ASGI-Middleware, damit sie auch für die WebSocket-Verbindung gilt."""

    def __init__(self, app, konten: Konten):
        self.app, self.konten = app, konten

    async def __call__(self, scope, receive, send):
        if scope["type"] not in ("http", "websocket"):
            return await self.app(scope, receive, send)
        verbindung = HTTPConnection(scope)
        pfad = scope["path"]
        # Änderungen nur von den eigenen Seiten: der Browser meldet, ob eine Anfrage von einer fremden (auch
        # benachbarten Sub-)Domain kommt – greift auch für Anfragen ohne JSON-Inhalt
        if scope["type"] == "http" and scope["method"] not in ("GET", "HEAD", "OPTIONS") and \
                verbindung.headers.get("sec-fetch-site") in ("cross-site", "same-site"):
            return await fehler("Anfrage von einer fremden Seite.", 403)(scope, receive, send)
        konto = self.konten.sitzung_pruefen(verbindung.cookies.get(COOKIE))
        # Sprache der Fehlermeldungen: die Seite schickt sie mit (Links als ?sprache=), sonst gilt die des Kontos
        meldungen_en.SPRACHE.set(verbindung.headers.get("x-sprache") or verbindung.query_params.get("sprache")
                                 or (konto or {}).get("sprache") or "de")
        if konto is not None and konto["rolle"] == "sl":
            # Ein Spielleitungs-Konto wählt je Browser-Tab, ob es leitet oder mitspielt (Kopfzeile X-Modus, bei der
            # Live-Verbindung ?modus=) – als Spieler wirkt es wie jedes Spielerkonto. Ohne Angabe: Spielleitung.
            modus = verbindung.headers.get("x-modus") or verbindung.query_params.get("modus")
            konto = {**konto, "sl_konto": True, "rolle": "spieler" if modus == "spieler" else "sl"}
        if konto is None and _pfad_passt(pfad, OFFEN):
            konto = {"id": None, "name": "", "rolle": "gast"}
        if konto is not None:
            scope.setdefault("state", {})["konto"] = konto
            return await self.app(scope, receive, send)
        if scope["type"] == "websocket":
            # erst annehmen, dann schließen: sonst sieht der Browser nur 1006 statt 4401 und versucht es endlos weiter
            await receive()
            await send({"type": "websocket.accept"})
            await send({"type": "websocket.close", "code": 4401})
            return
        if pfad.startswith("/api/"):
            return await fehler("Bitte erst anmelden.", 401)(scope, receive, send)
        ziel = "/einrichten" if self.konten.einrichtungscode else "/anmelden"
        return await RedirectResponse(ziel, 303)(scope, receive, send)


SICHERHEITS_KOPF = [
    (b"content-security-policy", b"default-src 'self'; connect-src 'self' ws: wss:; img-src 'self' data:; "
                                  b"media-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"),
    (b"x-content-type-options", b"nosniff"),
    (b"referrer-policy", b"no-referrer"),
]


class KopfzeilenMiddleware:
    """Strenge Sicherheits-Kopfzeilen: nur eigene Skripte, keine Einbettung in fremde Seiten."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def senden(nachricht):
            if nachricht["type"] == "http.response.start":
                kopf = list(nachricht.get("headers", []))
                # ohne Angabe heben Browser Skripte/Seiten nach eigenem Ermessen auf – nach einem Update liefe dann
                # alter Code; „no-cache“ = jedes Mal kurz nachfragen (meist nur „304 unverändert“)
                if not any(k.lower() == b"cache-control" for k, _ in kopf):
                    kopf.append((b"cache-control", b"no-cache"))
                nachricht["headers"] = kopf + SICHERHEITS_KOPF
            await send(nachricht)

        await self.app(scope, receive, senden)


class Verteiler:
    """Hält alle offenen Verbindungen (mit dem Konto dahinter) und schickt Änderungen an alle."""

    def __init__(self):
        self.verbindungen: dict[WebSocket, dict] = {}

    # Gedächtnis der Spielleitung (Hintergrund, Fakten …) – Spieler sollen nicht spicken
    # und Entwürfe der KI-Antworten im Freigabe-Modus
    SICHT = dict.fromkeys(("kampagne", "gedaechtnis", "nachtrag", "sl_entwurf", "sl_entwurf_weg"),
                          lambda k: k["rolle"] == "sl")

    async def senden(self, nachricht: dict) -> None:
        text = json.dumps(nachricht, ensure_ascii=False)
        darf = self.SICHT.get(nachricht.get("typ"), lambda k: True)
        ziele = [ws for ws, k in list(self.verbindungen.items()) if darf(k)]
        # gleichzeitig senden, höchstens 5 s je Teilnehmer: eine hängende Verbindung (z. B. OBS)
        # hält weder die anderen noch die Antwort auf die Änderung auf – sie fliegt raus und verbindet sich neu
        ergebnisse = await asyncio.gather(*(asyncio.wait_for(ws.send_text(text), 5) for ws in ziele),
                                          return_exceptions=True)
        for ws, ergebnis in zip(ziele, ergebnisse):
            if isinstance(ergebnis, BaseException):
                self.verbindungen.pop(ws, None)

    async def trennen(self, kid: str) -> None:
        """Verbindungen eines Kontos (gelöscht, Passwort geändert) schließen. Code 4001 = „neu verbinden“: mit
        gültigem Cookie geht es weiter, sonst weist die Anmeldung die neue Verbindung mit 4401 ab."""
        for ws, k in list(self.verbindungen.items()):
            if k["id"] == kid:
                self.verbindungen.pop(ws, None)
                try:
                    await ws.close(4001)
                except Exception:  # schon weg
                    pass


class Bremse:
    """Gegen Passwort-Raten: nach 5 Fehlversuchen 10 Minuten Pause – je Adresse und Name, damit hinter einem
    Reverse-Proxy (alle haben dieselbe Adresse) nicht ein Vertipper den ganzen Tisch aussperrt."""

    def __init__(self, versuche: int = 5, sperre: float = 600):
        self.versuche, self.sperre = versuche, sperre
        self.fehler: dict[str, list[float]] = {}

    def gesperrt(self, wer: str) -> bool:
        jetzt = time.monotonic()
        liste = [t for t in self.fehler.get(wer, []) if jetzt - t < self.sperre]
        self.fehler[wer] = liste
        if not liste:
            self.fehler.pop(wer, None)
        return len(liste) >= self.versuche

    def fehlschlag(self, wer: str) -> None:
        if len(self.fehler) > 1000:  # Alte Einträge wegräumen, damit die Liste nicht endlos wächst
            for alt in list(self.fehler):
                self.gesperrt(alt)
        self.fehler.setdefault(wer, []).append(time.monotonic())

    def erfolg(self, wer: str) -> None:
        self.fehler.pop(wer, None)


class Verboten(Exception):
    """Angemeldet, aber nicht berechtigt (fremde Figur) → 403."""


def konto(request: HTTPConnection) -> dict:
    return request.state.konto


# Nach der Erschaffung nur über Stufenaufstieg/Fertigkeitspunkte änderbar – Spieler nie direkt im Bogen (die
# Spielleitung darf berichtigen)
GESPERRT = {"attribute", "fertigkeiten", "stufe", "lp.max", "fertigkeitspunkte", "attribut_steigerungen", "aussenseiter",
            "szene_genutzt"}


def ist_sl(request: HTTPConnection) -> bool:
    return konto(request)["rolle"] == "sl"


def fehler(text: str, status: int = 400) -> JSONResponse:
    return JSONResponse({"fehler": meldungen_en.meldung(text)}, status)


def _nur(darf: Callable[[Request], bool], text: str, status: int = 403):
    """Decorator für Endpunkte: ohne Recht gibt es nur die Fehlermeldung."""
    def decorator(funktion):
        @wraps(funktion)
        async def huelle(request: Request):
            if not darf(request):
                return fehler(text, status)
            return await funktion(request)
        return huelle
    return decorator


nur_sl = _nur(ist_sl, "Das darf nur die Spielleitung.")
# für alles, was Spieler und Spielleitung dürfen – keine Gäste
nur_angemeldet = _nur(lambda r: konto(r)["rolle"] in ("sl", "spieler"), "Bitte erst anmelden.", 401)


def erstellen(daten: Path | None = None, export: Path | None = None, pdf_pause: float = 3.0,
              llm: Sprachmodell | None = None, stimme: Stimme | None = None, comfy: ComfyUI | None = None,
              diktat: Diktat | None = None, trennen_pause: float = 8.0) -> Starlette:
    """`trennen_pause`: so lange darf ein Spieler weg sein (Seite neu laden, Handy gesperrt), bevor die Gruppenrunde
    ohne ihn weitergeht."""
    daten = Path(daten or os.environ.get("DICETOGETHER_DATEN", "daten"))
    export_env = os.environ.get("DICETOGETHER_EXPORT")
    export = export or (Path(export_env) if export_env else None)

    speicher = Speicher(daten)
    konten = Konten(daten)
    if konten.einrichtungscode:
        log.warning("Noch kein Konto – Spielleitung anlegen unter /einrichten?code=%s", konten.einrichtungscode)
    verteiler = Verteiler()
    bremse = Bremse()
    alte_datei_umziehen(daten)
    datenbank = Datenbank.oeffnen(daten / "dicetogether.db")  # eine Verbindung für alle Tabellen
    kampagne = Kampagne(daten, datenbank)
    pdfs = pdf.PdfDienst(daten / "pdf", export, pause=pdf_pause)
    kampf = Kampf(daten)
    llm = llm or Ollama(os.environ.get("SPIELLEITER_OLLAMA", "http://localhost:11434"),
                        os.environ.get("SPIELLEITER_MODELL", "gemma4:26b-a4b"),
                        int(os.environ.get("SPIELLEITER_KONTEXT", "16384")))
    # Einstellungen der Spielleitung, die den ganzen Tisch betreffen: Stimme und Szenenbilder an/aus
    # bildstil "" = Standard (STIL aus dem Code – so kommen Verbesserungen auch bei bestehenden Tischen an)
    # runde: Gruppenrunde (KI wartet, bis alle fertig sind); freigabe: KI-Antworten erst der Spielleitung zeigen
    einstellungen = {"stimme": False, "bilder": False, "bildstil": "", "runde": True, "freigabe": False,
                     **(json_laden(daten / "einstellungen.json", {}) or {})}
    runde = Runde()
    diktat_env = os.environ.get("DICETOGETHER_DIKTAT")
    diktat = diktat or Diktat(Path(diktat_env) if diktat_env else None)

    async def stimme_vorladen() -> None:
        try:
            await asyncio.to_thread(stimme.laden)
        except Exception:
            log.exception("Stimme konnte nicht geladen werden")

    hintergrund: set[asyncio.Task] = set()  # Referenzen halten, sonst räumt Python laufende Aufgaben weg

    def im_hintergrund(coro) -> None:
        hintergrund.add(t := asyncio.create_task(coro))
        t.add_done_callback(hintergrund.discard)

    pfad_de = os.environ.get("DICETOGETHER_STIMME")
    pfad_en = os.environ.get("DICETOGETHER_STIMME_EN") or (Path(pfad_de).with_name("stimme-en.onnx") if pfad_de else None)
    stimme = Stimmen({"de": stimme or Stimme(pfad_de), "en": Stimme(pfad_en)}, lambda: kampagne.sprache)
    vorleser = Vorleser(stimme, verteiler.senden, an=lambda: einstellungen["stimme"])
    spielleiter = Spielleiter(kampagne, speicher, llm, verteiler.senden, kampf_stand=lambda: kampf_kontext(),
                              kampf_befehle=lambda befehle: kampf_befehle(befehle),
                              vorleser=vorleser, szene_wechseln=lambda titel, untertitel: szene_wechseln(titel, untertitel),
                              inventar_befehle=lambda befehle: inventar_befehle(befehle),
                              beim_start=lambda: runde_neu(), freigabe=lambda: einstellungen["freigabe"],
                              kampf_lage=lambda: kampf_text(kampf.stand()),
                              spielerfigur=lambda c: spieler_wuerfelt(c),
                              wurf_melden=lambda wurf: wurf_veroeffentlichen(wurf), wartet=lambda: wuerfe_stehen_aus(),
                              nach_lauf=lambda: im_hintergrund(wuerfe_pruefen()))
    if comfy is None and os.environ.get("DICETOGETHER_COMFYUI"):
        comfy = ComfyUI(os.environ["DICETOGETHER_COMFYUI"], os.environ.get("DICETOGETHER_FLUX", "flux1-dev-fp8.safetensors"))
    szenenbilder = Szenenbilder(daten / "bilder", comfy, llm, verteiler.senden,
                                kampagne=lambda: kampagne.kennung, stil=lambda: einstellungen["bildstil"] or STIL)

    async def szene_wechseln(titel: str, untertitel: str) -> dict:
        """Szene setzen und verteilen – von der KI oder von Hand; mit „🖼 Bilder“ entsteht dazu ein Szenenbild."""
        alt = speicher.szene.get("titel", "")
        szene = speicher.szene_setzen(titel, untertitel)
        await verteiler.senden({"typ": "szene", "szene": szene})
        if szene["titel"] != alt:  # nur ein echter Wechsel (kein korrigierter Untertitel, keine wiederholte Zeile)
            await neue_szene()
        if einstellungen["bilder"]:
            szenenbild(szene)
        return szene

    async def neue_szene() -> None:
        """Was „für eine Szene“ gilt, ist vorbei: Drogen & Co., Einmal-pro-Szene-Fähigkeiten, Zustände der Nebenfiguren."""
        await wirkungen_ablaufen("szene")
        kampagne.status_behalten([c["name"] for c in speicher.liste()])
        await status_senden()

    async def status_senden() -> None:
        await verteiler.senden({"typ": "status", "status": kampagne.status_liste()})

    def spieler_wuerfelt(c: dict) -> bool:
        """Würfelt ein Mensch für diese Figur? Nicht bei Figuren ohne Spieler und denen der Spielleitung – außer sie
        spielt sie gerade im eigenen Spieler-Tab."""
        return (konten.holen(c["besitzer"]) or {}).get("rolle") == "spieler" or c["besitzer"] in wer_da_ist()

    def szenenbild(szene: dict) -> None:
        """Bild zur Szene anstoßen – mit den letzten Antworten der Spielleitung als Beschreibung."""
        texte = [n["text"] for n in kampagne.offene() if ist_erzaehlung(n)][-2:]
        szenenbilder.anstossen(szene, "\n\n".join(texte))

    def einstellungen_oeffentlich() -> dict:
        return {"stimme": einstellungen["stimme"], "stimme_verfuegbar": stimme.verfuegbar,
                "bilder": einstellungen["bilder"], "bilder_verfuegbar": szenenbilder.verfuegbar,
                "bildstil": einstellungen["bildstil"], "bildstil_standard": STIL,
                "runde": einstellungen["runde"], "freigabe": einstellungen["freigabe"], "sprache": kampagne.sprache,
                "diktat_verfuegbar": diktat.verfuegbar}

    # ---------------------------------------------------------------- Gruppenrunde
    def wer_da_ist() -> dict[str, str]:
        """Verbundene Spieler mit Figur: Kennung → Name."""
        return Runde.dabei(verteiler.verbindungen.values(), speicher.liste())

    def runde_stand() -> dict:
        return runde.stand(wer_da_ist(), einstellungen["runde"])

    def wuerfe_stehen_aus() -> bool:
        """Muss noch jemand würfeln, der auch da ist? Auf Proben von Abwesenden wartet die Runde nicht."""
        da = wer_da_ist()
        return any((c := speicher.holen(p["charakter_id"])) and c["besitzer"] in da for p in kampagne.proben_offen())

    async def nach_den_wuerfen() -> None:
        """Nur unter zug_sperre: Sind alle verlangten Proben gewürfelt, erzählt die KI von selbst weiter – auch, wenn nur
        die Spielleitung etwas verlangt hatte und inzwischen jemand eine Antwort wollte."""
        if spielleiter.beschaeftigt or wuerfe_stehen_aus():
            return
        # ohne einen einzigen Wurf nicht: Ist niemand zum Würfeln da, erzählte die KI sonst endlos weiter
        if spielleiter.vorgemerkt or kampagne.ki_wartet() and any(p.get("erledigt") for p in kampagne.proben()):
            await weiter_erzaehlen()

    async def wuerfe_pruefen() -> None:
        async with zug_sperre:
            await nach_den_wuerfen()

    async def weiter_erzaehlen() -> None:
        """Nur unter zug_sperre: Haben alle ihren Kampfzug beendet, sind die Gegner dran – sonst erzählt die KI."""
        stand = kampf.stand()
        fertig = einstellungen["runde"] and runde.alle_fertig(wer_da_ist())
        if fertig and stand["aktiv"] and stand["am_zug"] == "gruppe":
            await gegner_zug()
        else:  # ohne Kampf, oder die Gegner sind (noch) am Zug
            await ki_erzaehlen()

    async def ki_erzaehlen(neu: bool = False, warteschlange: bool = False, ohne_pruefung: bool = False) -> None:
        """KI erzählen lassen – nach einer beendeten Sitzung kommt vorher der Rückblick (nicht bei „neu erzählen“:
        der würde sonst zur letzten Antwort und es gäbe nichts mehr neu zu schreiben)."""
        if not neu and not spielleiter.beschaeftigt:
            await sitzung_beginnen()
        spielleiter.antworten(neu=neu, warteschlange=warteschlange, ohne_pruefung=ohne_pruefung)

    async def runde_pruefen() -> None:
        """Stand an alle; sind alle fertig (z. B. auch, weil der Letzte gegangen ist), erzählt die KI weiter."""
        dabei = wer_da_ist()
        await verteiler.senden({"typ": "runde", "runde": runde.stand(dabei, einstellungen["runde"])})
        async with zug_sperre:  # zwei fast gleichzeitige „fertig“ dürfen die KI nicht zweimal anstoßen
            if (einstellungen["runde"] and runde.alle_fertig(dabei) and kampagne.begonnen()
                    and not spielleiter.beschaeftigt and not wuerfe_stehen_aus()):
                await weiter_erzaehlen()

    zug_sperre = asyncio.Lock()

    async def gegner_zug() -> None:
        """Die Gruppe ist fertig: Gegner an den Zug, die KI erzählt ihre Züge (und würfelt über [ANGRIFF]).
        Nur unter zug_sperre aufrufen – bis spielleiter.antworten läuft, ist die KI noch nicht „beschäftigt“."""
        stand = await kampf_weiter()
        await kampf_senden()
        if stand["am_zug"] == "gegner":
            await tisch_hinweis(f"Runde {stand['runde']}: Die Gegner sind am Zug.")
            await ki_erzaehlen(warteschlange=True)

    async def runde_nach_trennen() -> None:
        await asyncio.sleep(trennen_pause)  # kommt er gleich wieder, zählt er weiter mit
        await runde_pruefen()
        await wuerfe_pruefen()  # vielleicht fehlte nur noch sein Wurf

    async def runde_neu() -> None:
        runde.zuruecksetzen()
        await verteiler.senden({"typ": "runde", "runde": runde_stand()})

    def konten_kurz() -> list[dict]:
        return [{"id": x["id"], "name": x["name"]} for x in konten.liste()]

    def kampagne_fuer(k: dict) -> dict:
        """Gedächtnis der Spielleitung (Hintergrund, Zusammenfassung, Fakten) sehen Spieler nicht – nur den Verlauf."""
        kamp = kampagne.oeffentlich()
        return kamp if k["rolle"] == "sl" else {"verlauf": kamp["verlauf"]}

    def mit_werten(c: dict) -> dict:
        return {**c, "werte": {**regeln.abgeleitet(c), "benutzbar": inventar.benutzbar(c),
                               "max_fertigkeit": regeln.max_fertigkeit(c["stufe"]),
                               "kosten_fertigkeit": {k: stufe_mod.kosten(c, "fertigkeit", k) for k in regeln.FERTIGKEIT_NAMEN},
                               "kosten_attribut": stufe_mod.kosten(c, "attribut", ""),
                               "wirkungen": [inventar.wirkung_anzeige(x) for x in c["wirkungen"]]}}

    def zusatz_stand() -> dict:
        """Zusatzregeln der Kampagne und Hitze – für alle am Tisch."""
        return {"module": kampagne.kopf()["module"], "hitze": kampagne.hitze,
                "hitze_text": zusatz.hitze_text(kampagne.hitze)}

    def zustand(k: dict) -> dict:
        return {"typ": "zustand", "ich": k, "konten": konten_kurz(),
                "charaktere": [mit_werten(c) for c in speicher.liste()],
                "szene": speicher.szene, "wuerfe": speicher.protokoll[-50:], "kampagne": kampagne_fuer(k), "kampf": kampf.stand(),
                "einstellungen": einstellungen_oeffentlich(),
                "szenenbild": szenenbilder.aktuell, "szenenbild_laeuft": szenenbilder.laeuft,
                "kampagne_name": kampagne.kennung[1],
                "spielleitung": {"status": spielleiter.status, "modell": llm.name}, "runde": runde_stand(),
                "proben": kampagne.proben(), "status": kampagne.status_liste(),
                "sitzung": kampagne.sitzung_stand(), "zusatz": zusatz_stand(),
                "entwurf": spielleiter.entwurf if k["rolle"] == "sl" else None,
                "gedaechtnis": kampagne.gedaechtnis_liste() if k["rolle"] == "sl" else None,
                "nachtrag": nachtrag.stand() if k["rolle"] == "sl" else None}

    async def json_body(request: Request) -> dict:  # Ungueltig → 400 (siehe exception_handlers)
        # nur echtes JSON: ein Formular einer fremden Seite kann diesen Typ nicht ohne Rückfrage des Browsers senden
        if not request.headers.get("content-type", "").startswith("application/json"):
            raise Ungueltig("JSON erwartet.")
        try:
            body = await request.json()
        except ValueError:
            raise Ungueltig("Ungültiges JSON.") from None
        if not isinstance(body, dict):
            raise Ungueltig("Objekt erwartet.")
        return body

    def figur_holen(cid) -> dict:
        if not isinstance(cid, str):
            raise Ungueltig("charakter_id muss Text sein.")
        c = speicher.holen(cid)
        if c is None:
            raise NichtGefunden(cid)
        return c

    def spieler_handelt(request: Request) -> None:
        """Figuren spielen (auch erschaffen) nur Spieler – die Spielleitung leitet. Mitspielen geht in einem eigenen
        Tab als Spieler."""
        if ist_sl(request):
            raise Verboten("Als Spielleitung handelst du nicht für Figuren – würfeln, benutzen, sprechen und "
                           "Figuren erschaffen machen die Spieler. Selbst mitspielen: beim Anmelden „Spieler“ oder "
                           "„Beides“ wählen.")

    def figur_handeln(request: Request, cid) -> dict:
        """Figur, für die der Angemeldete handelt (würfeln, benutzen, nehmen, kaufen, sprechen …): nur die eigene,
        nie als Spielleitung."""
        c = figur_holen(cid)
        spieler_handelt(request)
        if c["besitzer"] != konto(request)["id"]:
            raise Verboten("Das ist nicht deine Figur.")
        return c

    def figur_bearbeiten(request: Request, cid) -> dict:
        """Figur, deren Bogen der Angemeldete ändern darf: Spieler die eigene, die Spielleitung jede (berichtigen,
        schenken)."""
        c = figur_holen(cid)
        if ist_sl(request):
            return c
        if c["besitzer"] != konto(request)["id"]:
            raise Verboten("Das ist nicht deine Figur.")
        return c

    def pdf_vormerken(c: dict) -> None:
        """Bogen als PDF ablegen – in der Sprache dessen, dem die Figur gehört"""
        pdfs.vormerken(c, (konten.holen(c["besitzer"]) or {}).get("sprache") or "de")

    async def geaendert(c: dict, **mehr) -> None:
        pdf_vormerken(c)
        await verteiler.senden({"typ": "charakter", "charakter": mit_werten(c), **mehr})

    async def wurf_veroeffentlichen(wurf: dict) -> None:
        """Ins Protokoll, an alle und in die Erzählung."""
        speicher.wurf_merken(wurf)
        await verteiler.senden({"typ": "wurf", "wurf": wurf})
        try:  # der Wurf ist gespeichert – ein Fehler hier darf nicht zum erneuten Würfeln verleiten
            await spielleiter.wurf_eingegangen(wurf)
        except Exception:
            log.exception("Wurf konnte nicht in die Erzählung übernommen werden")

    # ---------------------------------------------------------------- Kampf (gemeinsam für API und KI)
    async def kampf_senden() -> None:
        await verteiler.senden({"typ": "kampf", "kampf": kampf.stand()})

    async def lp_abziehen(c: dict, menge: int) -> dict:
        lp = c["lp"]["aktuell"]
        neu = speicher.aendern(c["id"], "lp.aktuell", regeln.lp_minus(lp, menge))  # bei 0 ist Schluss
        await geaendert(neu)
        return neu

    async def kampf_beginnen() -> None:
        gegnerzug_angefragt["runde"] = None  # gehört zu einem früheren Kampf
        alle = speicher.liste()
        # Figuren abwesender Spieler zählen nicht mit (Wachsam, GES); die der Spielleitung schon
        da = {k["id"] for k in verteiler.verbindungen.values()} | {k["id"] for k in konten.liste() if k["rolle"] == "sl"}
        for wurf in kampf.beginnen([c for c in alle if c["besitzer"] in da] or alle):
            await wurf_veroeffentlichen(wurf)
        await kampf_senden()
        await runde_neu()  # „Zug beenden“ von vor dem Kampf zählt nicht als Kampfzug

    async def gegner_greift_an(gid: str, c: dict) -> dict:
        wurf = regeln.wurf_gegner_angriff(kampf.gegner(gid), c)
        if wurf["erfolg"] and wurf["schaden"]["summe"]:
            neu = await lp_abziehen(c, wurf["schaden"]["summe"])
            wurf["folge"] = regeln.lp_folge(c["name"], wurf["schaden"]["summe"], neu["lp"]["aktuell"], neu["lp"]["max"])
        await wurf_veroeffentlichen(wurf)
        return wurf

    async def umgebungsschaden(c: dict, formel: str) -> dict:
        wurf = regeln.wurf_schaden(c, formel)
        neu = await lp_abziehen(c, wurf["summe"])
        wurf["folge"] = regeln.lp_folge(c["name"], wurf["summe"], neu["lp"]["aktuell"], neu["lp"]["max"])
        await wurf_veroeffentlichen(wurf)
        return wurf

    async def wirkungen_ablaufen(art: str) -> None:
        """Zeit vergeht ("runde" = neue Kampfrunde, "szene" = Szenenwechsel): laufende Wirkungen zählen herunter,
        abgelaufene bringen ihre Folgen in den Bogen, Gift würfelt seinen Schaden – alles sichtbar im Verlauf."""
        texte = []
        for c in speicher.liste():
            felder, zeilen, schaden = inventar.wirkungen_ticken(c, art)
            if art == "szene" and c["szene_genutzt"]:
                felder["szene_genutzt"] = []
            if felder:
                try:
                    c = speicher.aendern_mehrere(c["id"], felder)
                except (Ungueltig, NichtGefunden) as e:
                    log.warning("Wirkungen von %s nicht eingetragen: %s", c["id"], e)
                    continue
                await geaendert(c)
                texte += zeilen
            for formel in schaden:  # Gift & Co.: offen gewürfelt wie Sturz- oder Feuerschaden
                try:
                    await umgebungsschaden(c, formel)
                except (ValueError, Ungueltig, NichtGefunden) as e:  # von Hand verbogene Formel hält das Spiel nicht auf
                    log.warning("Wirkungsschaden %r bei %s übersprungen: %s", formel, c["name"], e)
                c = speicher.holen(c["id"]) or c
        if texte:
            await tisch_hinweis("\n".join(texte))

    async def kampf_weiter() -> dict:
        """Die andere Seite ist dran – beginnt dabei eine neue Runde, laufen die Wirkungen eine Runde weiter."""
        vorher = kampf.stand()["runde"]
        stand = kampf.weiter()
        if stand["runde"] > vorher:
            await wirkungen_ablaufen("runde")
        return stand

    kampf_notizen: list[str] = []  # einmalige Hinweise an die KI für die nächste Antwort (nicht im Verlauf)

    gegnerzug_angefragt = {"runde": None}  # KI-Anfrage mit den Gegnern am Zug: deren Antwort ist der Gegnerzug

    def kampf_kontext() -> str:
        stand = kampf.stand()
        gegnerzug_angefragt["runde"] = stand["runde"] if kampf.gegner_am_zug() else None
        text = kampf_text(stand)
        if kampf_notizen:
            text += "\n" + "\n".join(f"Hinweis des Tisches: {n}" for n in kampf_notizen)
            kampf_notizen.clear()
        return text

    async def tisch_hinweis(text: str, **mehr) -> None:
        """Hinweis des Tisches in der Erzählung – die KI liest ihn bei der nächsten Antwort."""
        n = kampagne.anhaengen("spieler", "Tisch", text, charakter_id=None, en=meldungen_en.englisch_zeilen(text), **mehr)
        await verteiler.senden({"typ": "erzaehlung", "nachricht": n})

    async def inventar_befehle(befehle: list[dict]) -> None:
        """Inventar-Steuerzeilen der KI in die Bögen eintragen – je Figur einmal speichern und verteilen – und als
        Tisch-Zeile in den Verlauf schreiben (so sieht die KI, was erledigt ist, und „neu erzählen“ bucht nicht doppelt)."""
        figuren = {c["id"]: c for c in speicher.liste()}
        aenderungen: dict[str, dict] = {}
        texte: list[tuple[set[str], dict, str]] = []  # (betroffene Figuren, Befehl, Zeile für den Verlauf)
        abgelehnt: list[str] = []  # warum ein [BENUTZEN] nicht ging – die KI liest es, gebucht ist es aber nicht
        zusatz_gebucht: list[tuple[dict, str]] = []  # Hitze (sofort gebucht)
        for b in befehle:
            if b["befehl"] == "hitze":  # betrifft die ganze Gruppe
                if "hitze" in kampagne.module and b["um"]:
                    zusatz_gebucht.append((b, await hitze_aendern(b["um"], b["grund"], hinweis=False)))
                continue
            c = figur_finden(b["figur"], list(figuren.values()))
            if c is None:
                log.info("Inventar-Befehl übersprungen: %s", b)
                continue
            if b["befehl"] == "nehmen" and kampagne.fund_schon_genommen(c["name"], b["name"]):
                log.info("Fund schon per Knopf genommen: %s", b)  # die KI schreibt den Knopfdruck gern noch einmal
                continue
            if b["befehl"] == "benutzen":  # kann zwei Figuren betreffen: Anwender und Ziel
                ziel = figur_finden(b["ziel"], list(figuren.values()))
                try:
                    if ziel is None:
                        raise Ungueltig(f"„{b['ziel']}“ ist keine Spielerfigur – nichts verbraucht.")
                    erg, text = inventar.benutzen(c, figuren[ziel["id"]], b["name"])
                except Ungueltig as e:  # die KI soll erfahren, warum es nicht ging
                    abgelehnt.append(f"⚠ {e}")
                    continue
            else:
                einzeln = inventar.anwenden(c, b)
                if einzeln is None:
                    log.info("Inventar-Befehl übersprungen: %s", b)
                    continue
                erg, text = {c["id"]: einzeln[0]}, einzeln[1]
            for cid, felder in erg.items():
                figuren[cid] = {**figuren[cid], **felder}
                aenderungen.setdefault(cid, {}).update(felder)
            texte.append((set(erg), b, text))
        gespeichert = set()
        for cid, felder in aenderungen.items():
            try:  # alle Felder einer Figur in einem Schritt – ganz oder gar nicht
                neu = speicher.aendern_mehrere(cid, felder)
            except (Ungueltig, NichtGefunden) as e:
                log.warning("Inventar von %s nicht eingetragen: %s", cid, e)
                continue
            await geaendert(neu)
            gespeichert.add(cid)
        gebucht = [(b, t) for cids, b, t in texte if cids <= gespeichert] + zusatz_gebucht
        for b, _ in gebucht:  # nimmt jemand per Steuerzeile einen Fund, ist der Knopf dafür erledigt
            if b["befehl"] == "nehmen" and (f := kampagne.fund_markieren(b["figur"], name=b["name"])):
                await verteiler.senden({"typ": "sl_funde", "id": f[0], "funde": f[1]})
        if gebucht:  # die Befehle merken – wiederholt die KI sie in der nächsten Antwort, bucht der Tisch sie nicht noch mal
            await tisch_hinweis("\n".join(t for _, t in gebucht), eingetragen=True, befehle=[b for b, _ in gebucht])
        if abgelehnt:
            await tisch_hinweis("\n".join(abgelehnt))

    async def kampf_befehle(befehle: list[dict]) -> None:
        """Steuerzeilen der KI ausführen, abschnittsweise bis zum jeweiligen [KAMPF ENDE] (so überlebt ein neuer Kampf
        hinter einem beendeten). Je Abschnitt: erst neue Gegner (dann Initiative, falls der Kampf neu ist), danach
        Angriffe und Schaden. Unpassendes wird übersprungen. Gegner greifen nur an, wenn ihre Seite am Zug ist;
        danach ist automatisch wieder die Gruppe dran – auch wenn die Antwort keine Kampfzeilen hat."""
        if not befehle and not kampf.gegner_am_zug():
            return
        abschnitt: list[dict] = []
        bekannt = kampf.namen()  # schon vor dieser Antwort da – die KI wiederholt gern ihre Gegnerzeilen
        for b in befehle:
            if b["befehl"] != "ende":
                abschnitt.append(b)
                continue
            await kampf_abschnitt(abschnitt, bekannt)
            kampf.beenden()
            abschnitt, bekannt = [], set()
        await kampf_abschnitt(abschnitt, bekannt)
        await kampf_senden()

    async def kampf_abschnitt(befehle: list[dict], bekannt: set[str]) -> None:
        """`bekannt`: Gegnernamen aus früheren Antworten – deren Zeilen legen keinen Doppelgänger an (zwei gleiche
        Zeilen in derselben Antwort sind dagegen zwei Gegner: „Ganger“ und „Ganger 2“)."""
        neue = False
        for b in befehle:
            if b["befehl"] != "gegner" or namensschluessel(b["name"]) in bekannt:
                continue
            try:
                kampf.gegner_hinzu(name=b["name"], lp=b["lp"], rk=b["rk"], angriff=b["angriff"], schaden=b["schaden"])
                neue = True
            except Ungueltig as e:
                log.warning("Gegner nicht angelegt: %s", e)
        if neue and not kampf.stand()["aktiv"]:
            await kampf_beginnen()
        gegner_dran = kampf.gegner_am_zug()
        angegriffen = zurueckgehalten = False
        for b in befehle:
            try:
                if b["befehl"] == "angriff":
                    g, c = kampf.gegner_nach_name(b["gegner"]), figur_finden(b["figur"], speicher.liste())
                    if not (g and c and g["lp"] > 0):
                        log.info("Angriff übersprungen: %s", b)
                    elif not gegner_dran:
                        zurueckgehalten = True
                    else:
                        await gegner_greift_an(g["id"], c)
                        angegriffen = True
                elif b["befehl"] == "schaden":
                    c = figur_finden(b["figur"], speicher.liste())
                    if c:
                        await umgebungsschaden(c, b["formel"])
            except (Ungueltig, ValueError, NichtGefunden) as e:
                log.warning("Kampfbefehl %s übersprungen: %s", b, e)
        # Zug der Gegner erledigt: sie haben angegriffen, oder die KI wurde mit ihnen am Zug gefragt (auch ohne Angriff –
        # nicht aber eine Antwort, die schon vorher lief, und nicht der Beginn eines Kampfes, den die Gegner eröffnen)
        if kampf.gegner_am_zug() and (angegriffen or gegnerzug_angefragt["runde"] == kampf.stand()["runde"]):
            gegnerzug_angefragt["runde"] = None
            await kampf_weiter()
        if zurueckgehalten:
            kampf_notizen.append("Deine letzten Gegner-Angriffe wurden nicht gewürfelt – die Gruppe war am Zug. "
                                 "Die Gegner greifen erst an, wenn sie laut „## Kampf“ dran sind; korrigiere das, "
                                 "ohne die Angriffe als geschehen zu erzählen.")

    async def konten_geaendert() -> None:
        await verteiler.senden({"typ": "konten", "konten": konten_kurz()})

    def sitzung_setzen(request: Request, antwort: Response, kid: str) -> Response:
        antwort.set_cookie(COOKIE, konten.sitzung_ausstellen(kid), max_age=SITZUNG_TAGE * 86400, httponly=True, samesite="lax",
                           secure=request.url.scheme == "https")
        return antwort

    # ---------------------------------------------------------------- Seiten
    async def seite_tisch(_):
        return FileResponse(STATISCH / "tisch.html")

    async def seite_anmelden(_):
        return FileResponse(STATISCH / "anmelden.html")

    # ---------------------------------------------------------------- Anmeldung
    async def api_anmeldung(request: Request):
        """GET: Stand (eingerichtet?, wer bin ich?)  POST {name, passwort}: anmelden  DELETE: abmelden."""
        if request.method == "GET":
            k = konto(request)
            return JSONResponse({"eingerichtet": not konten.einrichtungscode,
                                 "ich": k if k["rolle"] in ("sl", "spieler") else None})
        if request.method == "DELETE":
            antwort = Response(status_code=204)
            antwort.delete_cookie(COOKIE)
            return antwort
        body = await json_body(request)
        wer = f"{request.client.host if request.client else '?'}|{str(body.get('name') or '').strip().lower()}"
        if bremse.gesperrt(wer):
            return fehler("Zu viele Fehlversuche – bitte in 10 Minuten noch einmal.", 429)
        k = await asyncio.to_thread(konten.pruefen, body.get("name"), body.get("passwort"))
        if k is None:
            bremse.fehlschlag(wer)
            return fehler("Name oder Passwort stimmt nicht.", 401)
        bremse.erfolg(wer)
        return sitzung_setzen(request, JSONResponse(k), k["id"])

    async def api_einrichten(request: Request):
        """Erstes Konto (Spielleitung) mit dem Einrichtungscode – danach ist dieser Weg zu."""
        wer = request.client.host if request.client else "?"
        if bremse.gesperrt(wer):
            return fehler("Zu viele Fehlversuche – bitte in 10 Minuten noch einmal.", 429)
        body = await json_body(request)
        try:
            k = await asyncio.to_thread(konten.einrichten, body.get("code"), body.get("name"), body.get("passwort"))
        except Ungueltig:
            bremse.fehlschlag(wer)
            raise
        if meldungen_en.SPRACHE.get() == "en" and not kampagne.begonnen():  # wer englisch anfängt, spielt auch so
            kampagne.aendern(sprache="en")
        return sitzung_setzen(request, JSONResponse(k, 201), k["id"])

    @nur_angemeldet
    async def api_ich_passwort(request: Request):
        """Eigenes Passwort ändern: {alt, neu}. Meldet alle anderen Geräte ab, dieses bleibt angemeldet."""
        body = await json_body(request)
        k = konto(request)
        if await asyncio.to_thread(konten.pruefen, k["name"], body.get("alt")) is None:
            return fehler("Das bisherige Passwort stimmt nicht.", 403)
        await asyncio.to_thread(konten.passwort_setzen, k["id"], body.get("neu"))
        await verteiler.trennen(k["id"])
        return sitzung_setzen(request, Response(status_code=204), k["id"])

    @nur_angemeldet
    async def api_ich_sprache(request: Request):
        """Eigene Sprache der Oberfläche: {sprache: "de" | "en"}."""
        k = konten.sprache_setzen(konto(request)["id"], (await json_body(request)).get("sprache"))
        for c in speicher.liste():
            if c["besitzer"] == k["id"]:
                pdf_vormerken(c)
        return JSONResponse({"sprache": k["sprache"]})

    @nur_angemeldet
    async def api_ich_neues(request: Request):
        """„Was ist neu“ gelesen – erscheint bei diesem Konto erst mit den nächsten Neuerungen wieder von selbst."""
        konten.neues_gelesen(konto(request)["id"])
        return Response(status_code=204)

    # ---------------------------------------------------------------- Konten (Spielleitung)
    @nur_sl
    async def api_konten(request: Request):
        if request.method == "GET":
            return JSONResponse({"konten": konten.liste()})
        body = await json_body(request)
        k = await asyncio.to_thread(konten.anlegen, body.get("name"), body.get("passwort"), body.get("rolle") or "spieler")
        await konten_geaendert()
        return JSONResponse(k, 201)

    @nur_sl
    async def api_konto(request: Request):
        """PATCH {name?, passwort?, rolle?} / DELETE – Figuren eines gelöschten Kontos gehen an die Spielleitung."""
        kid = request.path_params["kid"]
        alt = konten.holen(kid)
        if alt is None:
            return fehler("Konto nicht gefunden.", 404)
        if alt["inhaber"] and kid != konto(request)["id"]:  # sonst: neues Passwort setzen, als Inhaber anmelden
            return fehler("Das Konto des Inhabers ändert nur er selbst.", 403)
        if request.method == "DELETE":
            if kid == konto(request)["id"]:
                return fehler("Das eigene Konto kann man hier nicht löschen.")
            konten.loeschen(kid)
            for c in speicher.liste():
                if c["besitzer"] == kid:
                    await geaendert(speicher.besitzer_setzen(c["id"], konto(request)["id"]))
            await verteiler.trennen(kid)
        else:
            body = await json_body(request)
            neu_verbinden = False  # offene Verbindungen kennen noch alte Rolle/altes Passwort
            if body.get("rolle") not in (None, alt["rolle"]):  # zuerst: scheitert die Rolle, bleibt der Rest
                if kid == konto(request)["id"]:
                    return fehler("Die eigene Rolle kann man hier nicht ändern.")
                konten.rolle_setzen(kid, body["rolle"])
                neu_verbinden = True
            if body.get("name") is not None:
                konten.umbenennen(kid, body["name"])
            if body.get("passwort"):
                await asyncio.to_thread(konten.passwort_setzen, kid, body["passwort"])
                neu_verbinden = True
            if neu_verbinden:
                await verteiler.trennen(kid)
        await konten_geaendert()
        return Response(status_code=204)

    # ---------------------------------------------------------------- Charaktere
    @nur_angemeldet
    async def api_zustand(request: Request):
        return JSONResponse(zustand(konto(request)))

    async def api_regeln(_):
        d = {"attribute": regeln.ATTRIBUTE, "fertigkeiten": regeln.FERTIGKEITEN,
             "schwierigkeiten": regeln.SCHWIERIGKEITEN,
             "rettungswuerfe": [(k, n) for k, n, _ in regeln.RETTUNGSWUERFE],
             "kampf_fertigkeiten": regeln.KAMPF_FERTIGKEITEN, "freitexte": FREITEXTE,
             "fertigkeit_text": regeln.FERTIGKEIT_TEXT,
             "vorzuege": {v["name"]: v["kurz"] for v in regelwerk.VORZUEGE},
             "schwerpunkte": {x["name"]: x["stufen"] for x in regelwerk.SCHWERPUNKTE},
             "module": zusatz.MODULE, "hitze_anlaesse": zusatz.HITZE_ANLAESSE,
             "punkte_je_stufe": regeln.PUNKTE_JE_STUFE, "schwerpunkt_bei": regeln.SCHWERPUNKT_BEI_STUFE}
        if meldungen_en.SPRACHE.get() == "en":
            d = englisch.tisch(d) | {"englisch": meldungen_en.fuer_browser()}
        return JSONResponse(d)

    @nur_angemeldet
    async def api_anlegen(request: Request):
        spieler_handelt(request)
        body = await json_body(request)
        c = speicher.anlegen(str(body.get("name") or meldungen_en.meldung("Neuer Charakter")), besitzer=konto(request)["id"])
        await geaendert(c)
        return JSONResponse(mit_werten(c), 201)

    @nur_angemeldet
    async def api_aendern(request: Request):
        """{"pfad": "lp.aktuell", "wert": 3} oder {"pfad": "waffen", "op": "anhaengen"} / {"pfad": "waffen.2", "op": "entfernen"}.
        Antwort ohne Inhalt – den neuen Stand bekommen alle (auch der Absender) über die Live-Verbindung."""
        body = await json_body(request)
        cid = figur_bearbeiten(request, request.path_params["cid"])["id"]
        op, pfad = body.get("op"), str(body.get("pfad", ""))
        if (pfad.split(".")[0] in GESPERRT or pfad in GESPERRT) and not ist_sl(request):
            return fehler("Attribute, Fertigkeiten, Stufe und LP max. ändern sich nur über den Stufenaufstieg "
                          "(⬆ und ＋ mit Fertigkeitspunkten).", 403)
        if pfad.split(".")[0] == "ep" and not ist_sl(request):
            return fehler("EP vergibt die Spielleitung.", 403)
        c = speicher.aendern(cid, pfad, body.get("wert"), str(op) if op else None)
        await geaendert(c, von_hand=True)  # im Bogen getippt (speichert schon beim Tippen), kein Spielereignis
        return Response(status_code=204)

    @nur_sl
    async def api_besitzer(request: Request):
        """Figur einem Konto zuweisen: {"konto_id": "…"}."""
        body = await json_body(request)
        kid = body.get("konto_id")
        if not isinstance(kid, str) or konten.holen(kid) is None:
            return fehler("Konto nicht gefunden.", 404)
        await geaendert(speicher.besitzer_setzen(request.path_params["cid"], kid))
        return Response(status_code=204)

    @nur_angemeldet
    async def api_loeschen(request: Request):
        cid = figur_bearbeiten(request, request.path_params["cid"])["id"]
        speicher.loeschen(cid)
        pdfs.entfernen(cid)
        await verteiler.senden({"typ": "geloescht", "id": cid})
        return Response(status_code=204)

    @nur_angemeldet
    async def api_pdf(request: Request):
        c = figur_bearbeiten(request, request.path_params["cid"])
        sprache = meldungen_en.SPRACHE.get()
        try:
            daten = await asyncio.to_thread(pdf.erzeugen, c, sprache)
        except Exception:
            log.exception("PDF fehlgeschlagen")
            return fehler("PDF konnte nicht erzeugt werden.", 500)
        return Response(daten, media_type="application/pdf",
                        headers={"Content-Disposition": f"inline; filename*=UTF-8''{quote(pdf.dateiname(c, sprache))}"})

    # ---------------------------------------------------------------- Regelwerk & Charaktererstellung
    @nur_angemeldet
    async def api_regelwerk(request: Request):
        """Katalog für Erstellung und Bogen (?sprache=en: englisch)."""
        kat = regelwerk.katalog_json()
        if request.query_params.get("sprache") == "en":
            kat = englisch.katalog(kat)
        return JSONResponse(kat, headers={"Cache-Control": "no-store"})

    @nur_angemeldet
    async def api_regelwerk_pdf(_):
        """Das Regelwerk-PDF aus daten/regelwerk/ (liegt nur auf dem Server, nicht im Repo)."""
        datei = next(iter(sorted((daten / "regelwerk").glob("*.pdf"))), None)
        if datei is None:
            return fehler("Kein Regelwerk hinterlegt (PDF nach daten/regelwerk/ legen).", 404)
        return FileResponse(datei, media_type="application/pdf", headers={"Cache-Control": "private, max-age=86400"})

    async def protokoll_wurf(wurf: dict) -> None:
        """Nur ins Würfelprotokoll (nicht in die Erzählung) – z. B. Würfe bei der Charaktererstellung."""
        speicher.wurf_merken(wurf)
        await verteiler.senden({"typ": "wurf", "wurf": wurf})

    erschaffung_staende: dict[str, dict] = {}  # Konto → Erstellungswürfe (nur im Speicher; Neustart = neu würfeln)

    @nur_angemeldet
    async def api_erschaffung_wurf(request: Request):
        """{"art": "attribute"} | {"art": "hintergrund"} | {"art": "tabelle", "hintergrund": …, "tabelle": "wachstum"|"lernen"}.
        Würfe der Erstellung, offen im Protokoll; der Server merkt sie sich, um den fertigen Bogen zu prüfen."""
        spieler_handelt(request)
        body = await json_body(request)
        k = konto(request)
        stand = erschaffung_staende.setdefault(k["id"], erschaffung.neuer_stand())
        art = body.get("art")
        if art == "attribute":
            wuerfe = erschaffung.attribute_wuerfeln(stand)
            antwort = {"attribute": stand["attribute"]}
        elif art == "hintergrund":
            wuerfe = [regeln.wurf_frei("1W20", "Hintergrund")]
            antwort = {"hintergrund": regelwerk.HINTERGRUENDE[wuerfe[0]["summe"] - 1]["key"]}
        elif art == "tabelle":
            wurf, token = erschaffung.tabelle_wuerfeln(stand, str(body.get("hintergrund", "")), str(body.get("tabelle", "")))
            wuerfe, antwort = [wurf], {"token": token}
        else:
            raise Ungueltig("Dieser Wurf gehört nicht zur Charaktererstellung.")
        for w in wuerfe:
            w["titel"] = f"Erstellung {k['name']}: {w['titel']}"[:80]
            await protokoll_wurf(w)
        return JSONResponse(antwort, 201)

    @nur_angemeldet
    async def api_erschaffen(request: Request):
        """Fertige Auswahl der geführten Erstellung → neuer Bogen (geprüft gegen Regeln und gemerkte Würfe;
        Lebenspunkte würfelt der Server)."""
        spieler_handelt(request)
        body = await json_body(request)
        k = konto(request)
        neu = erschaffung.bauen(body, erschaffung_staende.get(k["id"]) or erschaffung.neuer_stand())
        lp = erschaffung.lebenspunkte(neu)
        neu["notizen"] = meldungen_en.meldungen(neu["notizen"])
        neu.update(lp={"aktuell": lp["summe"], "max": lp["summe"]}, spieler=k["name"])
        c = speicher.anlegen(besitzer=k["id"], daten=neu)
        erschaffung_staende.pop(k["id"], None)
        await protokoll_wurf(lp)
        await geaendert(c)
        return JSONResponse(mit_werten(c), 201)

    @nur_angemeldet
    async def api_gegenstand(request: Request):
        """{"key": "schwere_pistole", "kaufen": true} – Gegenstand aus dem Regelwerk in den Bogen (kaufen: Preis abziehen)."""
        body = await json_body(request)
        c = (figur_handeln if body.get("kaufen") else figur_bearbeiten)(request, request.path_params["cid"])
        key = str(body.get("key", ""))
        k = regelwerk.NACH_KEY.get(key) or regelwerk.CYBER_NACH_KEY.get(key)
        if not k:
            raise Ungueltig("Diesen Gegenstand gibt es im Regelwerk nicht.")
        preis = k["preis"]
        if k["typ"] == "cyberware":
            felder = inventar.cyber_kaufen(c, k)
        else:
            felder, _ = inventar.nehmen(c, {"name": k["name"], "ort": "verstaut"})
        if body.get("kaufen"):
            if c["geld"] < preis:
                raise Ungueltig(f"Zu wenig Geld: {k['name']} kostet {preis} $.")
            felder["geld"] = c["geld"] - preis
        await geaendert(speicher.aendern_mehrere(c["id"], felder))
        return Response(status_code=204)

    # ---------------------------------------------------------------- Würfel & Szene
    @nur_angemeldet
    async def api_wurf(request: Request):
        """Würfe, die niemand verlangen muss: {"art": "angriff", "charakter_id", "waffe", "ziel_gegner" oder "ziel"} für
        Spieler, {"art": "frei", "formel", "titel"} nur für die Spielleitung. Proben: api_probe."""
        body = await json_body(request)
        art = body.get("art")
        if art == "frei" and ist_sl(request):  # bleibt im Würfelprotokoll – mit der Erzählung hat er nichts zu tun
            try:
                wurf = regeln.wurf_frei(str(body.get("formel", "")), str(body.get("titel", "")))
            except ValueError as e:
                return fehler(str(e))
            await protokoll_wurf(wurf)
            return JSONResponse(wurf, 201)
        if art != "angriff":
            return fehler("Gewürfelt wird, was die Spielleitung verlangt – schreib einfach, was deine Figur tut.", 403)
        c = figur_handeln(request, body.get("charakter_id"))
        gegner = None
        try:
            ziel = body.get("ziel")
            ziel = int(ziel) if ziel not in (None, "") else None
            if ziel is not None and not 0 <= ziel <= 40:
                raise ValueError("Zielwert außerhalb des Bereichs.")
            gegner = kampf.gegner(str(body["ziel_gegner"])) if body.get("ziel_gegner") else None
            if gegner and gegner["lp"] <= 0:
                raise ValueError(f"{gegner['name']} ist schon ausgeschaltet.")
            with kampf.hauptaktion(c):  # Gegner am Zug, schon gehandelt, kampfunfähig
                wurf = regeln.wurf_angriff(c, int(body.get("waffe", -1)), gegner["rk"] if gegner else ziel)
        except (TypeError, ValueError) as e:
            return fehler(str(e) or "Ungültige Angaben.")
        if gegner:  # Treffer zieht dem Gegner die LP gleich ab
            wurf["titel"] += f" → {gegner['name']}"
            if wurf.get("erfolg") and wurf.get("schaden"):
                g = kampf.treffer(gegner["id"], wurf["schaden"]["summe"])
                wurf["folge"] = regeln.lp_folge(g["name"], wurf["schaden"]["summe"], g["lp"], g["lp_max"])
        if gegner or kampf.stand()["aktiv"]:
            await kampf_senden()  # Treffer und Hauptaktion in einem
        await wurf_veroeffentlichen(wurf)
        return JSONResponse(wurf, 201)

    @nur_sl
    async def api_probe_verlangen(request: Request):
        """Die Spielleitung verlangt selbst eine Probe: {"charakter_id", "art": "probe" | "rettung" | "frei", "was":
        Fertigkeit bzw. Rettungswurf, "attribut", "ziel", "umstaende", "grund", "formel", "zielschuss"}."""
        body = await json_body(request)
        c = figur_holen(body.get("charakter_id"))
        art = body.get("art")
        if art not in ("probe", "rettung", "frei"):
            raise Ungueltig("Unbekannte Wurfart.")
        try:
            ziel, umstaende = int(body.get("ziel") or 8), int(body.get("umstaende") or 0)
        except (TypeError, ValueError):
            raise Ungueltig("Schwierigkeit und Umstände bitte als Zahl.") from None
        p = probe_bauen(art, c, str(body.get("was") or ""), ziel, umstaende, str(body.get("grund") or ""),
                        str(body.get("attribut") or ""), body.get("zielschuss") is True, str(body.get("formel") or ""))
        if p is None:
            raise Ungueltig("Diese Würfelformel geht nicht – z. B. 1W6+2." if art == "frei" else "Das kann man nicht würfeln.")
        await spielleiter.proben_verlangen([p], "sl")
        return JSONResponse(p, 201)

    @nur_angemeldet
    async def api_probe(request: Request):
        """POST {} – eine verlangte Probe würfeln (Werte, Schwierigkeit und Umstände kennt der Server);
        {"wiederholen": true | false}: misslungenen Wurf mit einer Fähigkeit wiederholen oder so stehen lassen.
        DELETE (Spielleitung): Probe erlassen."""
        pid = request.path_params["pid"]
        body = await json_body(request) if request.method == "POST" else {}
        async with zug_sperre:  # der letzte Wurf stößt die Erzählung an – genau einmal
            p = next((p for p in kampagne.proben() if p["id"] == pid), None)
            if p is None:
                raise Ungueltig("Diese Probe gilt nicht mehr – die Geschichte ist schon weiter.")
            if not probe_offen(p):
                raise Ungueltig("Diese Probe ist schon gewürfelt.")
            if request.method == "DELETE":
                if not ist_sl(request):
                    raise Verboten("Das darf nur die Spielleitung.")
                await spielleiter.probe_aendern(pid, wiederholen=None, erledigt=p.get("erledigt") or "erlassen")
                wurf = None
            else:
                wurf = await probe_wuerfeln(figur_handeln(request, p["charakter_id"]), p, body.get("wiederholen"))
            await nach_den_wuerfen()
        await runde_pruefen()  # z. B. hatte nur die Spielleitung etwas verlangt und alle sind längst fertig
        return JSONResponse(wurf, 201) if wurf else Response(status_code=204)

    async def probe_wuerfeln(c: dict, p: dict, nochmal) -> dict | None:
        """Verlangte Probe würfeln; `nochmal` entscheidet bei einem misslungenen Wurf über die Wiederholung."""
        if p.get("wiederholen"):
            if not isinstance(nochmal, bool):
                raise Ungueltig("Wiederholen oder so lassen?")
            if not nochmal:
                await spielleiter.probe_aendern(p["id"], wiederholen=None)
                return None
            faehigkeit = p["wiederholen"]
            c = speicher.aendern(c["id"], "szene_genutzt", [*c["szene_genutzt"], f"wiederholen:{faehigkeit['key']}"])
            await geaendert(c)
            for x in kampagne.proben():  # einmal pro Szene: anderen misslungenen Würfen nicht mehr anbieten
                if x["id"] != p["id"] and x["charakter_id"] == c["id"] and (x.get("wiederholen") or {}).get("key") == faehigkeit["key"]:
                    await spielleiter.probe_aendern(x["id"], wiederholen=None)
        wurf = regeln.wurf_verlangt(c, p)
        if p.get("wiederholen"):
            wurf["folge"] = f"Wiederholung durch {faehigkeit['name']} – nur dieser Wurf zählt"
        # nach der Wiederholung ist Schluss; sonst: Darf die Figur einen misslungenen Wurf wiederholen?
        kann = None if p.get("wiederholen") else regeln.wiederholung(c, wurf)
        await spielleiter.probe_aendern(p["id"], erledigt=wurf["id"], erfolg=wurf.get("erfolg"), summe=wurf["summe"],
                                        wiederholen={"key": kann[0], "name": kann[1]} if kann else None)
        await wurf_veroeffentlichen(wurf)
        return wurf

    @nur_sl
    async def api_status(request: Request):
        """PUT {"name", "zustand", "text"} – Zustand einer Figur setzen; „normal“ beendet ihn."""
        body = await json_body(request)
        name, zustand_, text = (Text(n).bereinigen(body.get(k) or "").strip() for k, n in (("name", 60), ("zustand", 60), ("text", 160)))
        if not name:
            raise Ungueltig("Für wen gilt der Zustand?")
        kampagne.status_setzen([{"name": name, "zustand": zustand_ or "normal", "text": text}])
        await status_senden()
        return Response(status_code=204)

    # ---------------------------------------------------------------- Kampf-Steuerung (Spielleitung)
    @nur_sl
    async def api_kampf(request: Request):
        """{"aktion": "beginnen" | "weiter" | "beenden"}"""
        aktion = (await json_body(request)).get("aktion")
        if aktion == "beginnen":
            if not kampf.stand()["gegner"]:
                raise Ungueltig("Erst Gegner anlegen.")
            await kampf_beginnen()
            return Response(status_code=204)
        if aktion == "weiter":
            async with zug_sperre:
                if kampf.gegner_am_zug() and spielleiter.beschaeftigt:  # sonst wäre ihr Zug übersprungen
                    raise Ungueltig("Die Spielleitung erzählt gerade den Zug der Gegner – danach ist die Gruppe dran.")
                await gegner_zug()
            return Response(status_code=204)
        elif aktion == "beenden":
            kampf.beenden()
        else:
            raise Ungueltig("Unbekannte Aktion.")
        await kampf_senden()
        return Response(status_code=204)

    @nur_sl
    async def api_gegner_neu(request: Request):
        """Gegner anlegen; {"anzahl": n} legt n gleiche an („Ganger“, „Ganger 2“ …) – ein Schreiben, ein Senden."""
        body = await json_body(request)
        anzahl = body.pop("anzahl", 1)
        if type(anzahl) is not int or not 1 <= anzahl <= 10:
            raise Ungueltig("Anzahl 1–10.")
        if len(kampf.stand()["gegner"]) + anzahl > MAX_GEGNER:  # vorher prüfen – sonst entstünde nur ein Teil
            raise Ungueltig(f"Höchstens {MAX_GEGNER} Gegner.")
        neue = [kampf.gegner_hinzu(**body) for _ in range(anzahl)]
        await kampf_senden()
        return JSONResponse(neue[0] if anzahl == 1 else neue, 201)

    @nur_sl
    async def api_gegner(request: Request):
        gid = request.path_params["gid"]
        if request.method == "DELETE":
            kampf.gegner_entfernen(gid)
        else:
            kampf.gegner_aendern(gid, **await json_body(request))
        await kampf_senden()
        return Response(status_code=204)

    @nur_sl
    async def api_gegner_angriff(request: Request):
        """Gegner greift an: {"charakter_id": "…"} – der Tisch würfelt, Schaden wird abgezogen."""
        body = await json_body(request)
        g = kampf.gegner(request.path_params["gid"])
        if g["lp"] <= 0:
            raise Ungueltig(f"{g['name']} ist ausgeschaltet.")
        return JSONResponse(await gegner_greift_an(g["id"], figur_holen(body.get("charakter_id"))), 201)

    @nur_sl
    async def api_protokoll_leeren(_):
        speicher.protokoll_leeren()
        await verteiler.senden({"typ": "protokoll_geleert"})
        return Response(status_code=204)

    @nur_sl
    async def api_szene(request: Request):
        body = await json_body(request)
        return JSONResponse(await szene_wechseln(body.get("titel", ""), body.get("untertitel", "")))

    # ---------------------------------------------------------------- KI-Spielleitung
    @nur_angemeldet
    async def api_kampagne_lesen(request: Request):
        return JSONResponse(kampagne_fuer(konto(request)))

    @nur_sl
    async def api_kampagne(request: Request):
        body = await json_body(request)
        alter_name = kampagne.kennung[1]
        kopf = kampagne.aendern(body.get("hintergrund"), body.get("zusammenfassung"), body.get("fakten"),
                                body.get("name"), body.get("plan"), body.get("regie"))
        await verteiler.senden({"typ": "kampagne", "kampagne": kopf})
        if kopf["name"] != alter_name:
            szenenbilder.kampagne_benennen(kopf["id"], kopf["name"])
            await verteiler.senden({"typ": "kampagne_name", "name": kopf["name"]})
        return JSONResponse(kopf)

    # ---------------------------------------------------------------- Kampagnen-Wiki (Langzeitgedächtnis, nur SL)
    def eintrag_nr(wert) -> int | None:
        """Kennung eines Gedächtnis-Eintrags (aus der Adresse oder aus JSON) – sonst None."""
        s = str(wert) if isinstance(wert, (int, str)) and not isinstance(wert, bool) else ""
        return int(s) if s.isdecimal() and len(s) <= 18 else None

    async def gedaechtnis_senden() -> None:
        """Die Spielleitung bekommt überall (Wiki, Kampagnen-Kasten) den neuen Stand des Gedächtnisses."""
        await verteiler.senden({"typ": "gedaechtnis", "eintraege": kampagne.gedaechtnis_liste()})

    def gedaechtnis_weg() -> Response:
        return fehler("Das Gedächtnis ist gerade nicht erreichbar (siehe Server-Log).", 503)

    async def gedaechtnis_geaendert(ids: set[int] | None) -> Response:
        """Antwort auf eine Änderung der Spielleitung am Gedächtnis."""
        if ids is None:
            return gedaechtnis_weg()
        if not ids:
            return fehler("Diesen Eintrag gibt es nicht (mehr).", 404)
        await gedaechtnis_senden()
        return Response(status_code=204)

    @nur_sl
    async def api_gedaechtnis_neu(request: Request):
        """POST {"typ": "nsc"|"ort"|"fraktion"|"faden"|"entscheidung", "name", "beschreibung" (eine Zeile je Nachtrag)}."""
        body = await json_body(request)
        return await gedaechtnis_geaendert(kampagne.gedaechtnis_aendern(
            kampagne.gedaechtnis.neu, kampagne.sitzung_stand()["nr"], str(body.get("typ", "")), str(body.get("name", "")),
            str(body.get("beschreibung", ""))))

    @nur_sl
    async def api_gedaechtnis_eintrag(request: Request):
        """DELETE: Eintrag entfernen (die KI hat Unsinn notiert). PATCH {"typ", "name", "aliase": [...],
        "beschreibung", "status"} – nur, was berichtigt wird."""
        eid = eintrag_nr(request.path_params["eid"])
        if eid is None:
            return await gedaechtnis_geaendert(set())
        if request.method == "DELETE":
            return await gedaechtnis_geaendert(kampagne.gedaechtnis_aendern(kampagne.gedaechtnis.entfernen, eid))
        body = await json_body(request)
        if "aliase" in body and not isinstance(body["aliase"], list):
            raise Ungueltig("Andere Namen als Liste erwartet.")
        felder = {k: body[k] if k == "aliase" else str(body[k])
                  for k in ("typ", "name", "aliase", "beschreibung", "status") if k in body}
        return await gedaechtnis_geaendert(kampagne.gedaechtnis_aendern(kampagne.gedaechtnis.aendern, eid, felder))

    @nur_sl
    async def api_gedaechtnis_zusammen(request: Request):
        """POST {"weg": Kennung} – doppelt Notiertes: `weg` geht in diesen Eintrag auf (sein Name bleibt als anderer)."""
        eid, weg = eintrag_nr(request.path_params["eid"]), eintrag_nr((await json_body(request)).get("weg"))
        if eid is None or weg is None:
            return await gedaechtnis_geaendert(set())
        return await gedaechtnis_geaendert(kampagne.gedaechtnis_aendern(kampagne.gedaechtnis.zusammenfuehren, eid, weg))

    @nur_sl
    async def api_gedaechtnis_export(_):
        """Das Wiki als Markdown-Datei."""
        name, sprache = kampagne.kopf()["name"], meldungen_en.SPRACHE.get()
        datei = f"Wiki-{pdf.sicherer_name(name, 'Campaign' if sprache == 'en' else 'Kampagne')[:60]}.md"
        return Response(gedaechtnis_mod.markdown(kampagne.gedaechtnis_liste(), name, sprache),
                        media_type="text/markdown; charset=utf-8",
                        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(datei)}",
                                 "Cache-Control": "no-store"})

    # ---------------------------------------------------------------- Nachtrag: das schon Gespielte ins Gedächtnis
    nachtrag = sitzung_mod.Nachtrag()

    async def nachtrag_senden() -> None:
        await verteiler.senden({"typ": "nachtrag", "nachtrag": nachtrag.stand()})

    async def nachtrag_verwerfen() -> None:
        nachtrag.leeren()
        await nachtrag_senden()

    async def nachtrag_laufen() -> None:
        """Die KI liest das ganze Protokoll in Abschnitten (zuletzt Zusammenfassung und Fakten) und schlägt vor, was
        ins Gedächtnis gehört – jeder Abschnitt kennt, was die früheren schon vorgeschlagen haben."""
        try:
            figuren, kopf, kontext = sitzungsfiguren(), kampagne.kopf(), kampagne.gedaechtnis_liste()
            zeilen = await asyncio.to_thread(kampagne.protokoll_zeilen)
            teile = [(nr, z, f"Aus Sitzung {nr}") for nr, z in sitzung_mod.abschnitte(zeilen)]
            # Zusammenfassung und Fakten zuerst: der Überblick – die Sitzungen danach ergänzen und erledigen der Reihe
            # nach (zuletzt gelesen machte der Überblick sonst eben erledigte Fäden wieder offen)
            vorweg = ([f"Zusammenfassung: {z}"] if (z := kopf["zusammenfassung"]) else []) + [f"Fakt: {f}" for f in kopf["fakten"]]
            if vorweg:
                teile.insert(0, (teile[-1][0] if teile else kampagne.sitzung_stand()["nr"], vorweg, "Zusammenfassung und Fakten"))
            nachtrag.gesamt = len(teile)
            await nachtrag_senden()
            for nr, z, ueberschrift in teile:
                if len(nachtrag.vorschlaege) >= sitzung_mod.MAX_NACHTRAG:
                    nachtrag.fehler = (f"Schon {sitzung_mod.MAX_NACHTRAG} Vorschläge – erst diese übernehmen, dann noch einmal nachtragen "
                                       "(Notiertes schlägt die KI nicht wieder vor).")
                    break
                roh = await llm.chat(sitzung_mod.gedaechtnis_anfrage(figuren, kontext, z, ueberschrift, kopf["sprache"]), temperatur=0.3,
                                     format=sitzung_mod.GEDAECHTNIS_SCHEMA)
                neue = sitzung_mod.gedaechtnis_vorschlaege(ohne_denken(roh), kontext, figuren)
                nachtrag.vorschlaege += sitzung_mod.nachtrag_einordnen(kontext, neue, nr)
                nachtrag.fertig += 1
                await nachtrag_senden()
            nachtrag.vorschlaege += sitzung_mod.doppelte_vorschlaege(kampagne.gedaechtnis_liste())
        except Exception:
            log.exception("Nachtrag ins Gedächtnis fehlgeschlagen")
            nachtrag.fehler = "Die KI hat unterwegs abgebrochen (siehe Server-Log) – bisherige Vorschläge bleiben."
        finally:
            if nachtrag.aufgabe is asyncio.current_task():  # ein abgebrochener Lauf lässt einen neuen in Ruhe
                nachtrag.aufgabe = None
        await nachtrag_senden()

    @nur_sl
    async def api_nachtrag(request: Request):
        """POST: das schon Gespielte nachtragen lassen (läuft im Hintergrund, Fortschritt live) · DELETE: abbrechen
        bzw. die Vorschläge verwerfen."""
        if request.method == "DELETE":
            await nachtrag_verwerfen()
            return Response(status_code=204)
        if nachtrag.aufgabe:
            return fehler("Der Nachtrag läuft schon.", 409)
        if nachtrag.vorschlaege:
            return fehler("Erst die Vorschläge übernehmen oder verwerfen.", 409)
        nachtrag.leeren()
        nachtrag.kampagne = kampagne.kennung[0]
        nachtrag.aufgabe = asyncio.create_task(nachtrag_laufen())
        await nachtrag_senden()
        return Response(status_code=202)

    @nur_sl
    async def api_nachtrag_uebernehmen(request: Request):
        """POST {"posten": [abgehakte Vorschläge, der Reihe nach]} – ins Gedächtnis; die Vorschläge sind danach weg
        (auch ein neues Abenteuer verwirft sie, siehe api_kampagne_neu)."""
        if nachtrag.aufgabe:
            return fehler("Der Nachtrag läuft noch.", 409)
        if not nachtrag.vorschlaege:
            return fehler("Es gibt keine Vorschläge (mehr) – bitte neu nachtragen.", 409)
        posten = gedaechtnis_posten((await json_body(request)).get("posten"), hoechstens=sitzung_mod.MAX_NACHTRAG + 100)
        if not posten:
            raise Ungueltig("Nichts abgehakt – zum Wegwerfen bitte „Verwerfen“.")

        def anwenden() -> set[int] | None | bool:
            with kampagne.lock:  # erst hier prüfen: inzwischen könnte ein neues Abenteuer begonnen haben
                if kampagne.kennung[0] != nachtrag.kampagne:
                    return False
                return kampagne.gedaechtnis_aendern(kampagne.gedaechtnis.uebernehmen, kampagne.sitzung_stand()["nr"], posten)

        ids = await asyncio.to_thread(anwenden)
        if ids is False:
            return fehler("Inzwischen läuft ein anderes Abenteuer – bitte neu nachtragen.", 409)
        if ids is None:
            return gedaechtnis_weg()
        await nachtrag_verwerfen()
        await gedaechtnis_senden()
        return JSONResponse({"geaendert": len(ids)})

    async def kampagne_spuren_loeschen(kid: str) -> None:
        """Szenenbilder eines Abenteuers endgültig weg (die Galerie ändert sich für alle)."""
        await szenenbilder.kampagne_loeschen(kid)
        await verteiler.senden({"typ": "galerie_geaendert", "kampagne": kid})

    @nur_sl
    async def api_kampagne_neu(request: Request):
        """{"name": "Night City", "alte": "archiv" | "loeschen"} – Abenteuer beenden, ein neues beginnt (alles leer).
        archiv (Standard): das alte bleibt zum Nachlesen, die Galerie bleibt. loeschen: alles davon endgültig weg."""
        body = await json_body(request)
        name = Text(80).bereinigen(body.get("name", "")).strip()
        if not name:
            raise Ungueltig("Bitte dem neuen Abenteuer einen Namen geben.")
        archivieren = body.get("alte", "archiv") != "loeschen"
        if spielleiter.beschaeftigt:
            return fehler("Die Spielleitung schreibt gerade.", 409)
        if not archivieren:  # erst die Bilder, dann die Geschichte
            await kampagne_spuren_loeschen(kampagne.kennung[0])
        kopf = kampagne.neu(name, archivieren=archivieren)
        await verteiler.senden({"typ": "erzaehlung_geleert"})
        await verteiler.senden({"typ": "kampagne", "kampagne": kopf})
        await verteiler.senden({"typ": "gedaechtnis", "eintraege": []})  # neues Abenteuer: noch nichts notiert
        await spielleiter.proben_senden()
        await status_senden()
        await nachtrag_verwerfen()
        await verteiler.senden({"typ": "kampagne_name", "name": kopf["name"]})
        await zusatz_senden()  # Hitze und Zusatzregeln fangen neu an
        await verteiler.senden({"typ": "archiv"})
        await verteiler.senden({"typ": "sitzung", "sitzung": kampagne.sitzung_stand()})
        await runde_neu()
        return JSONResponse(kopf, 201)

    @nur_angemeldet
    async def api_archiv(request: Request):
        return JSONResponse(kampagne.archiv())

    @nur_angemeldet
    async def api_archiv_eintrag(request: Request):
        """GET: ein beendetes Abenteuer zum Nachlesen. DELETE (Spielleitung): samt Szenenbildern löschen."""
        kid = request.path_params["kid"]
        if request.method == "GET":
            d = kampagne.archiv_holen(kid, ist_sl(request))
            return JSONResponse(d) if d else fehler("Dieses Abenteuer gibt es nicht (mehr).", 404)
        if not ist_sl(request):
            return fehler("Nur die Spielleitung darf Abenteuer löschen.", 403)
        if kampagne.archiv_holen(kid, True) is None:
            return fehler("Dieses Abenteuer gibt es nicht (mehr).", 404)
        await kampagne_spuren_loeschen(kid)
        kampagne.archiv_loeschen(kid)
        await verteiler.senden({"typ": "archiv"})
        return Response(status_code=204)

    @nur_angemeldet
    async def api_fund(request: Request):
        """POST {"charakter_id": "…"} – Fundstück unter einer KI-Antwort für die eigene Figur
        mitnehmen; es landet passend einsortiert im Bogen."""
        c = figur_handeln(request, (await json_body(request)).get("charakter_id"))
        fid = request.path_params["fid"]
        markiert = kampagne.fund_markieren(c["name"], fid=fid)
        if markiert is None:
            raise Ungueltig("Das hat schon jemand mitgenommen.")
        nid, funde = markiert
        f = next(x for x in funde if x["id"] == fid)
        b = {"befehl": "nehmen", "figur": c["name"], "name": f["name"], "ort": inventar.fund_ort(f["name"])}
        try:
            felder, text = inventar.nehmen(c, b)
            neu = speicher.aendern_mehrere(c["id"], felder)
        except Exception:
            _, funde = kampagne.fund_markieren("", fid=fid, frei=True)  # nicht eingetragen → wieder frei
            await verteiler.senden({"typ": "sl_funde", "id": nid, "funde": funde})
            raise
        await geaendert(neu)
        await verteiler.senden({"typ": "sl_funde", "id": nid, "funde": funde})
        await tisch_hinweis(text, eingetragen=True, befehle=[b])
        return JSONResponse({"funde": funde, "text": meldungen_en.meldung(text)})

    @nur_angemeldet
    async def api_benutzen(request: Request):
        """POST {"name": "Traumapflaster", "ziel_id": "…"} – Medikament/Pflaster aus dem Inventar der eigenen Figur
        anwenden (ohne Ziel: bei sich selbst); Wirkung landet direkt in den Bögen."""
        c = figur_handeln(request, request.path_params["cid"])
        body = await json_body(request)
        ziel = speicher.holen(str(body.get("ziel_id") or c["id"]))
        if ziel is None:
            raise NichtGefunden("Ziel")
        name = Text(120).bereinigen(body.get("name", "")).strip()
        aenderungen, text = inventar.benutzen(c, ziel, name)
        for cid, felder in aenderungen.items():
            if felder:
                await geaendert(speicher.aendern_mehrere(cid, felder))
        await tisch_hinweis(text, eingetragen=True, befehle=[{"befehl": "benutzen", "figur": c["name"], "name": name,
                                                               "ziel": ziel["name"]}])
        return JSONResponse({"text": meldungen_en.meldung(text)})

    @nur_angemeldet
    async def api_aufstieg(request: Request):
        """POST – Stufenaufstieg der eigenen Figur (EP müssen reichen): LP würfeln, Fertigkeitspunkte gutschreiben."""
        c = figur_handeln(request, request.path_params["cid"])
        felder, text = stufe_mod.aufsteigen(c)
        await geaendert(speicher.aendern_mehrere(c["id"], felder))
        await tisch_hinweis(text)
        return JSONResponse({"text": meldungen_en.meldung(text)})

    @nur_angemeldet
    async def api_punkte(request: Request):
        """POST {"art": "fertigkeit"|"attribut", "key": "schiessen"} – einen Fertigkeitspunkt-Schritt ausgeben."""
        c = figur_handeln(request, request.path_params["cid"])
        body = await json_body(request)
        felder, text = stufe_mod.punkte_ausgeben(c, str(body.get("art", "")), str(body.get("key", "")))
        await geaendert(speicher.aendern_mehrere(c["id"], felder))
        return JSONResponse({"text": meldungen_en.meldung(text)})

    # ---------------------------------------------------------------- Regelcheck
    @nur_angemeldet
    async def api_pruefung(request: Request):
        """GET: Regelcheck des Bogens (eindeutige Verstöße mit Begründung und PDF-Seite).
        POST {"keys": [...]} (leer/fehlend = alle): die Korrekturen dieser Befunde übernehmen."""
        c = figur_bearbeiten(request, request.path_params["cid"])
        befunde = pruefung.pruefen(c)
        if request.method == "GET":
            sichtbar = ("titel", "warum", "ist", "soll")
            return JSONResponse({"befunde": [{**b, **{f: meldungen_en.meldung(b[f]) for f in sichtbar}} for b in befunde]})
        keys = (await json_body(request)).get("keys")
        wahl = [b for b in befunde if not keys or b["key"] in keys]
        if not wahl:
            return JSONResponse({"text": meldungen_en.meldung("Nichts anzupassen.")})

        def text(sprache=str) -> str:
            punkte = "; ".join(f"{sprache(b['titel'])} → {sprache(b['soll'])}" for b in wahl)
            return sprache(f"🛠 {c['name']}: Bogen ans Regelwerk angepasst – {punkte}")

        await geaendert(speicher.aendern_mehrere(c["id"], pruefung.anwenden(c, wahl)))
        await tisch_hinweis(text())
        return JSONResponse({"text": text(meldungen_en.meldung)})

    # ---------------------------------------------------------------- Hitze
    def modul_noetig(key: str) -> None:
        if key not in kampagne.module:
            raise Ungueltig(f"Die Zusatzregel „{zusatz.MODUL_NACH_KEY[key]['name']}“ ist in dieser Kampagne aus.")

    async def zusatz_senden() -> None:
        await verteiler.senden({"typ": "zusatz", "zusatz": zusatz_stand()})

    @nur_sl
    async def api_module(request: Request):
        """PUT {"hitze": true, …} – Zusatzregeln der laufenden Kampagne schalten."""
        body = await json_body(request)
        if not all(isinstance(v, bool) for v in body.values()):
            raise Ungueltig("An/aus als true/false angeben.")
        kampagne.module_setzen(body)
        await zusatz_senden()
        return JSONResponse(zusatz_stand())

    async def hitze_aendern(um: int, grund: str, hinweis: bool = True) -> str:
        alt, neu = kampagne.hitze_aendern(um)
        text = f"🔥 Hitze {alt} → {neu}" + (f" ({grund})" if grund else "") + f": {zusatz.hitze_text(neu)}"
        if alt == neu:
            return f"🔥 Hitze bleibt bei {neu}" + (f" ({grund})" if grund else "")
        await zusatz_senden()
        if hinweis:
            await tisch_hinweis(text)
        return text

    @nur_sl
    async def api_hitze(request: Request):
        """POST {"um": 2, "grund": "Polizist getötet"} – Hitze der Gruppe ändern."""
        modul_noetig("hitze")
        body = await json_body(request)
        um = body.get("um")
        if isinstance(um, bool) or not isinstance(um, int) or not -30 <= um <= 30 or um == 0:
            raise Ungueltig("Um wie viel? (−30 bis +30)")
        return JSONResponse({"text": meldungen_en.meldung(await hitze_aendern(um, str(body.get("grund") or "")[:120]))})

    @nur_sl
    async def api_hitze_strafe(request: Request):
        """POST {"charakter_id": "…"} – Strafe zahlen (bis Hitze 3): 1W6 × 1.000 $ × Hitze von dieser Figur, Hitze −1."""
        modul_noetig("hitze")
        cid = (await json_body(request)).get("charakter_id")
        c = speicher.holen(cid) if isinstance(cid, str) else None
        if c is None:
            raise Ungueltig("Wer zahlt? Bitte eine Figur wählen.")
        wurf = zusatz.strafe_wurf(kampagne.hitze)
        wurf["charakter_id"], wurf["charakter_name"] = c["id"], c["name"]
        if c["geld"] < wurf["betrag"]:
            await protokoll_wurf({**wurf, "folge": f"{c['name']} hat zu wenig Geld – keine Strafe gezahlt"})
            raise Ungueltig(f"Die Strafe beträgt {wurf['betrag']} $ – {c['name']} hat nur {c['geld']} $.")
        await geaendert(speicher.aendern(c["id"], "geld", c["geld"] - wurf["betrag"]))
        await protokoll_wurf(wurf)
        text = await hitze_aendern(-1, f"{c['name']} zahlt {wurf['betrag']} $ Strafe")
        return JSONResponse({"text": meldungen_en.meldung(text)})

    @nur_angemeldet
    async def api_wirkung_ende(request: Request):
        """POST {"rid": "…"} – laufende Wirkung jetzt beenden (eigene Figur; Spielleitung: jede), Folgen kommen sofort."""
        c = figur_bearbeiten(request, request.path_params["cid"])
        rid = (await json_body(request)).get("rid")
        x = next((x for x in c["wirkungen"] if x["rid"] == rid), None)
        if x is None:
            raise NichtGefunden("Wirkung")
        felder: dict = {}
        text = inventar.wirkung_beenden(c, x, felder)
        await geaendert(speicher.aendern_mehrere(c["id"], felder))
        await tisch_hinweis(text)
        return JSONResponse({"text": meldungen_en.meldung(text)})

    # ---------------------------------------------------------------- Sitzungen: Ende mit EP, Neubeginn mit Rückblick
    def sitzungsfiguren() -> list[dict]:
        """Spielerfiguren mit Besitzer (ohne NSC-Bögen der Spielleitung ohne Konto)."""
        konten_ids = {k["id"] for k in konten.liste()}
        return [c for c in speicher.liste() if c["besitzer"] in konten_ids] or speicher.liste()

    @nur_sl
    async def api_sitzung_vorschlag(request: Request):
        """POST – die KI schreibt Rückblick und EP-Vorschlag für die laufende Sitzung (noch nichts gebucht)."""
        if spielleiter.beschaeftigt:
            return fehler("Die Spielleitung erzählt gerade – gleich noch einmal versuchen.", 409)
        figuren = sitzungsfiguren()
        if not figuren:
            raise Ungueltig("Es gibt noch keine Figuren.")
        ereignisse = [sl_zeile(e) for e in kampagne.sitzung_ereignisse() if not e.get("schreibt")][-120:]
        eintraege = kampagne.gedaechtnis_liste()

        async def gedaechtnis_roh() -> str:  # scheitert er, gibt es eben keine Vorschläge (Rückblick und EP gehen vor)
            try:
                return await llm.chat(sitzung_mod.gedaechtnis_anfrage(figuren, eintraege, ereignisse, sprache=kampagne.sprache), temperatur=0.3,
                                      format=sitzung_mod.GEDAECHTNIS_SCHEMA)
            except Exception:
                log.exception("Sitzungsende: Gedächtnis-Vorschlag fehlgeschlagen")
                return ""

        aufgabe = asyncio.create_task(gedaechtnis_roh())
        try:
            roh = await llm.chat(sitzung_mod.anfrage(figuren, ereignisse, kampagne.kopf()["zusammenfassung"], kampagne.sprache),
                                 temperatur=0.4)
        except BaseException:
            aufgabe.cancel()  # ohne Rückblick kein Dialog – dann soll die KI auch nicht weiter daran rechnen
            raise
        roh_gedaechtnis = await aufgabe
        return JSONResponse(sitzung_mod.auswerten(ohne_denken(roh), figuren, kampagne.sprache)
                            | {"gedaechtnis": sitzung_mod.gedaechtnis_vorschlaege(ohne_denken(roh_gedaechtnis), eintraege, figuren)
                                               + sitzung_mod.doppelte_vorschlaege(eintraege)})

    def gedaechtnis_posten(roh, hoechstens: int = 60) -> list[dict]:
        """Abgehakte Gedächtnis-Vorschläge (Sitzungsende, Nachtrag) prüfen – Aufbau: Gedaechtnis.uebernehmen."""
        if roh is None:
            return []
        if not isinstance(roh, list) or len(roh) > hoechstens:
            raise Ungueltig("Gedächtnis-Liste erwartet.")
        posten = []
        for p in roh:
            art = p.get("art") if isinstance(p, dict) else None
            nr = p.get("sitzung") if art else None
            mehr = {"sitzung": nr} if type(nr) is int and 0 < nr < 10000 else {}
            if art == "eintrag" and isinstance(p.get("typ"), str) and p["typ"] in gedaechtnis_mod.TYPEN:
                posten.append({"art": art, "typ": p["typ"], "name": str(p.get("name", "")), "text": str(p.get("text", "")),
                               **mehr})
            elif art == "erledigt" and eintrag_nr(p.get("id")) is not None:
                posten.append({"art": art, "id": eintrag_nr(p["id"]), **mehr})
            elif art == "erledigt" and p.get("id") is None and isinstance(p.get("name"), str) and p["name"].strip():
                typ = {"typ": p["typ"]} if p.get("typ") in gedaechtnis_mod.MIT_STATUS else {}  # sonst Faden vor Entscheidung
                posten.append({"art": art, "id": None, "name": p["name"][:gedaechtnis_mod.MAX_NAME], **typ, **mehr})
            elif (art == "gleich" and None not in (behalten := eintrag_nr(p.get("behalten")), weg := eintrag_nr(p.get("weg")))
                  and behalten != weg):
                posten.append({"art": art, "behalten": behalten, "weg": weg})
            else:
                raise Ungueltig("Unbekannter Gedächtnis-Vorschlag.")
        return posten

    @nur_sl
    async def api_sitzung_ende(request: Request):
        """POST {"rueckblick": "…", "ep": [{"charakter_id", "ep", "grund"}], "gedaechtnis": [abgehakte Vorschläge]} –
        EP buchen, Gedächtnis übernehmen, Sitzung beenden."""
        body = await json_body(request)
        posten = gedaechtnis_posten(body.get("gedaechtnis"))
        rueckblick = Text(3000).bereinigen(body.get("rueckblick", "")).strip()
        eintraege = body.get("ep") or []
        if not isinstance(eintraege, list):
            raise Ungueltig("EP-Liste erwartet.")
        gebucht, zeilen, figuren = [], [], {}
        for x in eintraege:  # erst alles prüfen – gebucht wird ganz oder gar nicht
            if not isinstance(x, dict):
                raise Ungueltig("EP-Liste erwartet.")
            c = speicher.holen(str(x.get("charakter_id", "")))
            try:
                plus = max(0, min(sitzung_mod.MAX_EP, int(x.get("ep", 0))))
            except (TypeError, ValueError):
                raise Ungueltig("EP müssen Zahlen sein.") from None
            if c is None or not plus or c["id"] in figuren:
                continue
            figuren[c["id"]] = c
            grund = Text(200).bereinigen(x.get("grund", "")).strip()
            zeilen.append(sitzung_mod.ep_text(c, plus) + (f" – {grund}" if grund else ""))
            gebucht.append({"charakter_id": c["id"], "name": c["name"], "ep": plus, "grund": grund})
        s = kampagne.sitzung_abschliessen(rueckblick, gebucht)  # wirft, wenn die Sitzung schon beendet ist (Doppelklick)
        ids = kampagne.gedaechtnis_aendern(kampagne.gedaechtnis.uebernehmen, s["nr"], posten) if posten else set()
        if ids:
            await gedaechtnis_senden()
        for x in gebucht:
            c = speicher.holen(x["charakter_id"]) or figuren[x["charakter_id"]]
            await geaendert(speicher.aendern(c["id"], "ep", min(c["ep"] + x["ep"], 9999)))
        await tisch_hinweis(f"🏁 Sitzung {s['nr']} beendet." + ("\n" + "\n".join(f"⭐ {z}" for z in zeilen) if zeilen else ""))
        await verteiler.senden({"typ": "sitzung", "sitzung": kampagne.sitzung_stand(), "ep": gebucht})
        return JSONResponse(s | ({"gedaechtnis_fehler": True} if ids is None else {}))  # Sitzung ist trotzdem zu

    async def sitzung_beginnen() -> bool:
        """Nach einer beendeten Sitzung: Rückblick in den Verlauf (die KI liest ihn mit), Sitzung läuft wieder."""
        letzte = kampagne.sitzung_beginnen()
        if letzte is None:
            return False
        if letzte["rueckblick"]:
            n = kampagne.anhaengen("spieler", "Rückblick", f"📜 Was bisher geschah (Sitzung {letzte['nr']}):\n\n"
                                                         f"{letzte['rueckblick']}", charakter_id=None, rueckblick=True,
                                   en=f"📜 The story so far (session {letzte['nr']}):\n\n{letzte['rueckblick']}")
            await verteiler.senden({"typ": "erzaehlung", "nachricht": n})
        await verteiler.senden({"typ": "sitzung", "sitzung": kampagne.sitzung_stand()})
        return True

    @nur_sl
    async def api_sitzung_beginnen(_):
        if not await sitzung_beginnen():
            raise Ungueltig("Die Sitzung läuft schon.")
        return Response(status_code=204)

    @nur_angemeldet
    async def api_erzaehlung(request: Request):
        """Zeile für die Erzählung: {"charakter_id": "…", "text": "…", "antworten": true}.
        Spieler schreiben als eine ihrer Figuren; nur die Spielleitung darf als „Tisch“ (ohne Figur) schreiben."""
        body = await json_body(request)
        text = Text(2000).bereinigen(body.get("text", "")).strip()
        if not text:
            raise Ungueltig("Bitte etwas schreiben.")
        cid = body.get("charakter_id")
        if not cid and not ist_sl(request):
            raise Ungueltig("Bitte wähle, welche deiner Figuren spricht.")
        c = figur_handeln(request, cid) if cid else None
        await sitzung_beginnen()  # wer nach einer Pause weiterspielt, bekommt erst den Rückblick
        n = kampagne.anhaengen("spieler", c["name"] if c else "Tisch", text, charakter_id=c["id"] if c else None)
        await verteiler.senden({"typ": "erzaehlung", "nachricht": n})
        # In der Gruppenrunde wartet die KI auf „fertig“ von allen – nur die Spielleitung kann sie sofort antworten lassen
        # (stehen noch Würfe aus, geht es danach von selbst weiter)
        if body.get("antworten") and (ist_sl(request) or not einstellungen["runde"]):
            if wuerfe_stehen_aus():
                spielleiter.vormerken()
            else:
                await ki_erzaehlen(warteschlange=True)  # schreibt sie gerade, antwortet sie direkt danach
        return JSONResponse(n, 201)

    @nur_angemeldet
    async def api_runde(request: Request):
        """{"fertig": true} – Spieler bestätigt seinen Zug (false: doch noch nicht). Sind alle fertig, erzählt die KI."""
        if ist_sl(request):
            raise Ungueltig("Die Spielleitung wartet nicht – sie lässt die KI mit „Weiter“ erzählen.")
        if not einstellungen["runde"]:
            raise Ungueltig("Die Gruppenrunde ist aus – die Spielleitung antwortet direkt.")
        if spielleiter.beschaeftigt:
            return fehler("Die Spielleitung erzählt gerade – gleich bist du wieder dran.", 409)
        runde.setzen(konto(request)["id"], bool((await json_body(request)).get("fertig")))
        await runde_pruefen()
        return Response(status_code=204)

    @nur_sl
    async def api_entwurf(request: Request):
        """Freigabe-Modus: {"aktion": "senden" | "neu" | "verwerfen", "roh": "bearbeiteter Text (optional)"}."""
        body = await json_body(request)
        spielleiter.entscheiden(str(body.get("aktion", "")), body.get("roh"))
        return Response(status_code=204)

    @nur_sl
    async def api_erzaehlung_eintrag(request: Request):
        """PUT {"text": "…"} – Antwort der KI nachträglich korrigieren (nur der Erzähltext; Proben bleiben)."""
        nid = request.path_params["nid"]
        text = Text(8000).bereinigen((await json_body(request)).get("text", "")).strip()
        if not text:
            raise Ungueltig("Der Text darf nicht leer sein.")
        n = kampagne.korrigieren(nid, text)
        if n is None:
            raise Ungueltig("Nur fertige Antworten der Spielleitung, die noch nicht zusammengefasst sind.")
        await verteiler.senden({"typ": "erzaehlung", "nachricht": n})  # nicht sl_nachricht: keine neue Antwort der Spielleitung
        return JSONResponse(n)

    @nur_angemeldet
    async def api_diktat(request: Request):
        """Aufnahme (audio/webm, audio/ogg, audio/mp4 …) → {"text": "…"} – alles lokal auf dem Server."""
        if not diktat.verfuegbar:
            return fehler("Kein Diktat eingerichtet (DICETOGETHER_DIKTAT).", 404)
        if not request.headers.get("content-type", "").startswith("audio/"):
            raise Ungueltig("Audio erwartet.")
        audio = bytearray()
        async for stueck in request.stream():
            audio += stueck
            if len(audio) > DIKTAT_MAX:
                return fehler("Die Aufnahme ist zu lang – bitte kürzer am Stück sprechen.", 413)
        if len(audio) < 1000:
            raise Ungueltig("Nichts aufgenommen.")
        namen = ", ".join(c["name"] for c in speicher.liste() if c["name"])
        try:
            en = kampagne.sprache == "en"
            hinweis = f"Cyberpunk role-playing game. Characters: {namen}." if en else f"Cyberpunk-Rollenspiel. Figuren: {namen}."
            text = await diktat.umschreiben(bytes(audio), hinweis if namen else "", kampagne.sprache)
        except Exception:
            log.exception("Diktat fehlgeschlagen")
            return fehler("Die Aufnahme ließ sich nicht umschreiben.", 500)
        return JSONResponse({"text": text})

    @nur_sl
    async def api_erzaehlung_leeren(_):
        if spielleiter.beschaeftigt:
            return fehler("Die Spielleitung schreibt gerade.", 409)
        kampagne.verlauf_leeren()
        await verteiler.senden({"typ": "erzaehlung_geleert"})
        await spielleiter.proben_senden()
        return Response(status_code=204)

    @nur_sl
    async def api_spielleitung(request: Request):
        """POST {"neu": false, "warteschlange": false} = antworten lassen (neu: letzte Antwort neu erzählen;
        warteschlange: wenn sie gerade schreibt, direkt danach noch einmal; zug_ende: „Weiter – nicht warten“ der
        Gruppenrunde – im Kampf sind dann die Gegner dran); DELETE = abbrechen."""
        if request.method == "DELETE":
            spielleiter.abbrechen()
            return Response(status_code=204)
        body = await json_body(request) if await request.body() else {}
        if body.get("zug_ende") and kampf.stand()["am_zug"] == "gruppe":  # „Weiter – nicht warten“ wie „alle fertig“
            async with zug_sperre:
                if spielleiter.beschaeftigt:  # sonst gingen die Gegner mitten in der laufenden Antwort an den Zug
                    return fehler("Die Spielleitung schreibt gerade – danach weiter.", 409)
                await gegner_zug()
            return Response(status_code=202)
        try:
            # stehen noch Würfe aus, will die Spielleitung ausdrücklich nicht darauf warten
            await ki_erzaehlen(neu=bool(body.get("neu")), warteschlange=bool(body.get("warteschlange")),
                               ohne_pruefung=not body.get("neu") and bool(kampagne.proben_offen()))
        except Beschaeftigt:
            return fehler("Die Spielleitung schreibt gerade.", 409)
        return Response(status_code=202)

    # ---------------------------------------------------------------- Einstellungen & Stimme
    @nur_sl
    async def api_einstellungen(request: Request):
        """{"stimme": true, "bilder": true} – Sprachausgabe bzw. Szenenbilder für den ganzen Tisch an/aus.
        {"sprache": "de"|"en"}: Erzählsprache dieser Kampagne."""
        body = await json_body(request)
        if "sprache" in body:
            kampagne.aendern(sprache=body["sprache"])
            if einstellungen["stimme"]:
                im_hintergrund(stimme_vorladen())
        if "stimme" in body:
            if body["stimme"] and not stimme.verfuegbar:
                raise Ungueltig("Keine Stimme installiert (DICETOGETHER_STIMME).")
            einstellungen["stimme"] = bool(body["stimme"])
            if einstellungen["stimme"]:
                im_hintergrund(stimme_vorladen())  # erster Satz ohne Ladepause
            else:
                await verteiler.senden({"typ": "sl_audio_stopp"})
        if "bilder" in body:
            if body["bilder"] and not szenenbilder.verfuegbar:
                raise Ungueltig("Keine Bilderzeugung eingerichtet (DICETOGETHER_COMFYUI).")
            einstellungen["bilder"] = bool(body["bilder"])
        if "bildstil" in body:
            stil = Text(600).bereinigen(body["bildstil"] or "").strip()
            einstellungen["bildstil"] = "" if stil == STIL else stil
        if "runde" in body:
            einstellungen["runde"] = bool(body["runde"])
            runde.zuruecksetzen()  # alte Haken von vor dem Umschalten zählen nicht
        if "freigabe" in body:
            einstellungen["freigabe"] = bool(body["freigabe"])
            if not einstellungen["freigabe"]:
                spielleiter.freigabe_beendet()
        json_schreiben(daten / "einstellungen.json", einstellungen)
        await verteiler.senden({"typ": "einstellungen", "einstellungen": einstellungen_oeffentlich()})
        if "runde" in body:
            await runde_pruefen()
        return JSONResponse(einstellungen_oeffentlich())

    async def api_stimme(request: Request):
        """Vertonter Absatz (WAV) – für den Tisch; die Kennung ist zufällig und nur kurz gültig."""
        daten_wav = vorleser.datei(request.path_params["aid"])
        if daten_wav is None:
            return fehler("Nicht (mehr) vorhanden.", 404)
        return Response(daten_wav, media_type="audio/wav", headers={"Cache-Control": "private, max-age=3600"})

    @nur_sl
    async def api_szenenbild(request: Request):
        """Neues Bild zur aktuellen Szene (von Hand, auch wenn automatische Bilder aus sind)."""
        if not szenenbilder.verfuegbar:
            raise Ungueltig("Keine Bilderzeugung eingerichtet (DICETOGETHER_COMFYUI).")
        szenenbild(dict(speicher.szene))
        return Response(status_code=202)

    # ---------------------------------------------------------------- Galerie
    @nur_angemeldet
    async def api_galerie(request: Request):
        return JSONResponse(szenenbilder.liste(request.query_params.get("kampagne") or None))

    @nur_sl
    async def api_galerie_bild(request: Request):
        """POST = Bild wieder groß zeigen (am Tisch), DELETE = aus der Galerie löschen."""
        datei = request.path_params["name"]
        if request.method == "DELETE":
            if not await szenenbilder.loeschen(datei):
                return fehler("Nicht (mehr) vorhanden.", 404)
            await verteiler.senden({"typ": "galerie_geloescht", "datei": datei, "url": f"/api/bilder/{datei}"})
            return Response(status_code=204)
        if not await szenenbilder.zeigen(datei):
            return fehler("Nicht (mehr) vorhanden.", 404)
        return Response(status_code=204)

    async def api_bild(request: Request):
        datei = szenenbilder.datei(request.path_params["name"])
        if datei is None:
            return fehler("Nicht (mehr) vorhanden.", 404)
        return FileResponse(datei, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})

    async def ws_live(ws: WebSocket):
        k = ws.state.konto
        await ws.accept()
        verteiler.verbindungen[ws] = k
        try:
            await ws.send_text(json.dumps(zustand(k), ensure_ascii=False))
            if k["rolle"] == "spieler":
                await runde_pruefen()  # wer dazukommt, ist Teil der Runde
            while True:
                await ws.receive_text()  # Clients schicken nur „ping“, Änderungen laufen über die API
        except WebSocketDisconnect:
            pass
        finally:
            verteiler.verbindungen.pop(ws, None)
            if k["rolle"] == "spieler":  # wer geht, hält die Runde nicht auf – nach kurzer Gnadenfrist
                im_hintergrund(runde_nach_trennen())

    routen = [
        Route("/", seite_tisch),
        Route("/anmelden", seite_anmelden),
        Route("/einrichten", seite_anmelden),
        Route("/api/anmeldung", api_anmeldung, methods=["GET", "POST", "DELETE"]),
        Route("/api/anmeldung/einrichten", api_einrichten, methods=["POST"]),
        Route("/api/ich/passwort", api_ich_passwort, methods=["POST"]),
        Route("/api/ich/sprache", api_ich_sprache, methods=["PUT"]),
        Route("/api/ich/neues", api_ich_neues, methods=["PUT"]),
        Route("/api/konten", api_konten, methods=["GET", "POST"]),
        Route("/api/konten/{kid}", api_konto, methods=["PATCH", "DELETE"]),
        Route("/api/zustand", api_zustand),
        Route("/api/regeln", api_regeln),
        Route("/api/charaktere", api_anlegen, methods=["POST"]),
        Route("/api/charaktere/erschaffen", api_erschaffen, methods=["POST"]),
        Route("/api/charaktere/{cid}/gegenstand", api_gegenstand, methods=["POST"]),
        Route("/api/regelwerk", api_regelwerk),
        Route("/api/regelwerk.pdf", api_regelwerk_pdf),
        Route("/api/erschaffung/wurf", api_erschaffung_wurf, methods=["POST"]),
        Route("/api/charaktere/{cid}", api_aendern, methods=["PATCH"]),
        Route("/api/charaktere/{cid}", api_loeschen, methods=["DELETE"]),
        Route("/api/charaktere/{cid}/besitzer", api_besitzer, methods=["PUT"]),
        Route("/api/charaktere/{cid}/pdf", api_pdf),
        Route("/api/wuerfe", api_wurf, methods=["POST"]),
        Route("/api/wuerfe", api_protokoll_leeren, methods=["DELETE"]),
        Route("/api/proben", api_probe_verlangen, methods=["POST"]),
        Route("/api/proben/{pid}", api_probe, methods=["POST", "DELETE"]),
        Route("/api/status", api_status, methods=["PUT"]),
        Route("/api/szene", api_szene, methods=["PUT"]),
        Route("/api/kampf", api_kampf, methods=["POST"]),
        Route("/api/kampf/gegner", api_gegner_neu, methods=["POST"]),
        Route("/api/kampf/gegner/{gid}", api_gegner, methods=["PATCH", "DELETE"]),
        Route("/api/kampf/gegner/{gid}/angriff", api_gegner_angriff, methods=["POST"]),
        Route("/api/kampagne", api_kampagne_lesen, methods=["GET"]),
        Route("/api/kampagne", api_kampagne, methods=["PUT"]),
        Route("/api/kampagne/neu", api_kampagne_neu, methods=["POST"]),
        Route("/api/gedaechtnis", api_gedaechtnis_neu, methods=["POST"]),
        Route("/api/gedaechtnis/export", api_gedaechtnis_export),
        Route("/api/gedaechtnis/nachtrag", api_nachtrag, methods=["POST", "DELETE"]),
        Route("/api/gedaechtnis/nachtrag/uebernehmen", api_nachtrag_uebernehmen, methods=["POST"]),
        Route("/api/gedaechtnis/{eid}", api_gedaechtnis_eintrag, methods=["DELETE", "PATCH"]),
        Route("/api/gedaechtnis/{eid}/zusammen", api_gedaechtnis_zusammen, methods=["POST"]),
        Route("/api/archiv", api_archiv, methods=["GET"]),
        Route("/api/sitzung/vorschlag", api_sitzung_vorschlag, methods=["POST"]),
        Route("/api/sitzung/ende", api_sitzung_ende, methods=["POST"]),
        Route("/api/sitzung/beginnen", api_sitzung_beginnen, methods=["POST"]),
        Route("/api/fund/{fid}", api_fund, methods=["POST"]),
        Route("/api/charaktere/{cid}/benutzen", api_benutzen, methods=["POST"]),
        Route("/api/charaktere/{cid}/wirkung_ende", api_wirkung_ende, methods=["POST"]),
        Route("/api/charaktere/{cid}/aufstieg", api_aufstieg, methods=["POST"]),
        Route("/api/charaktere/{cid}/punkte", api_punkte, methods=["POST"]),
        Route("/api/charaktere/{cid}/pruefung", api_pruefung, methods=["GET", "POST"]),
        Route("/api/kampagne/module", api_module, methods=["PUT"]),
        Route("/api/hitze", api_hitze, methods=["POST"]),
        Route("/api/hitze/strafe", api_hitze_strafe, methods=["POST"]),
        Route("/api/archiv/{kid}", api_archiv_eintrag, methods=["GET", "DELETE"]),
        Route("/api/galerie", api_galerie),
        Route("/api/galerie/{name}", api_galerie_bild, methods=["POST", "DELETE"]),
        Route("/api/erzaehlung", api_erzaehlung, methods=["POST"]),
        Route("/api/erzaehlung", api_erzaehlung_leeren, methods=["DELETE"]),
        Route("/api/erzaehlung/{nid}", api_erzaehlung_eintrag, methods=["PUT"]),
        Route("/api/runde", api_runde, methods=["POST"]),
        Route("/api/diktat", api_diktat, methods=["POST"]),
        Route("/api/spielleitung/entwurf", api_entwurf, methods=["POST"]),
        Route("/api/spielleitung", api_spielleitung, methods=["POST", "DELETE"]),
        Route("/api/einstellungen", api_einstellungen, methods=["PUT"]),
        Route("/api/stimme/{aid}.wav", api_stimme),
        Route("/api/szenenbild", api_szenenbild, methods=["POST"]),
        Route("/api/bilder/{name}", api_bild),
        WebSocketRoute("/live", ws_live),
        Mount("/statisch", StaticFiles(directory=STATISCH), name="statisch"),
    ]

    async def ungueltig(_, e: Exception):
        return fehler(str(e))

    async def nicht_gefunden(_, e: Exception):
        return fehler("Charakter nicht gefunden.", 404)

    async def verboten(_, e: Exception):
        return fehler(str(e), 403)

    app = Starlette(routes=routen,
                    exception_handlers={Ungueltig: ungueltig, NichtGefunden: nicht_gefunden, Verboten: verboten},
                    middleware=[Middleware(KopfzeilenMiddleware), Middleware(AnmeldungMiddleware, konten=konten)])
    app.state.speicher, app.state.pdfs, app.state.spielleiter, app.state.konten = speicher, pdfs, spielleiter, konten
    app.state.kampf, app.state.kampagne, app.state.diktat = kampf, kampagne, diktat
    app.state.szenenbilder = szenenbilder
    return app


app = erstellen() if os.environ.get("DICETOGETHER_KEIN_AUTOSTART") != "1" else None
if app is not None and app.state.diktat.verfuegbar:  # nur im echten Betrieb: Modell vorladen (erstes Diktat ohne Wartezeit)
    threading.Thread(target=app.state.diktat.vorladen, daemon=True).start()
