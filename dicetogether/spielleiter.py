"""KI-Spielleitung über ein lokales Sprachmodell (Ollama).

Damit die KI über einen langen Abend den Faden nicht verliert, bekommt sie bei jeder Antwort nicht den ganzen
Verlauf, sondern:  Grundregeln + Kampagnen-Hintergrund + laufende Zusammenfassung + die letzten (noch nicht
zusammengefassten) Einträge + den aktuellen Stand (Fakten, Bögen, Szene). Wird der offene Verlauf zu lang, fasst
die KI die ältesten Einträge selbst in die Zusammenfassung ein.

Der Verlauf ist EINE geordnete Liste: Spieler-Zeilen, Antworten der Spielleitung und Würfe. Die Reihenfolge ergibt
sich allein aus der Position – eine Antwort reserviert beim Start ihren Platz, was Spieler währenddessen schreiben
oder würfeln, steht dahinter und wird beim nächsten Mal beantwortet.

Gewürfelt wird nie von der KI. Haben alle geschrieben, was ihre Figuren tun, prüft sie zuerst alle Aktionen zusammen
(`pruefen`, strukturierte Antwort): Wer braucht eine Probe, worauf, gegen welche Schwierigkeit? Daraus wird ein
Eintrag mit `proben` (Feld `ruf`), die Spieler würfeln per Knopf genau das Verlangte – Werte und Schwierigkeit setzt
der Server ein –, und erst mit allen Ergebnissen wird erzählt. Erzählt die KI eine plötzliche Gefahr, darf sie dabei
Rettungswürfe verlangen ([RETTUNG …]).
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import secrets
import threading
import time
from pathlib import Path
from typing import Awaitable, Callable, Protocol

from . import gedaechtnis as gedaechtnis_mod
from . import inventar as inventar_mod
from . import meldungen_en
from . import module as zusatz
from . import englisch, regeln, regelwerk
from .datenbank import Datenbank
from .protokoll import Protokoll
from .speicher import Text, Ungueltig, json_aus_text, json_laden, json_schreiben

log = logging.getLogger("dicetogether.spielleiter")

MAX_VERLAUF = 600            # gespeicherte Einträge (ältere, bereits zusammengefasste fallen weg)
ZUSAMMENFASSEN_AB = 30       # so viele offene Einträge (inkl. Würfe), dann wird zusammengefasst …
BEHALTEN = 12                # … und die letzten so vielen bleiben wörtlich im Kontext
MAX_FAKTEN = 80
MAX_GEDAECHTNIS = 12         # Gedächtnis-Steuerzeilen je Antwort
MAX_STATUS = 16              # gemerkte Zustände („Kira: bewusstlos“)
LAGE = 6                     # so viele letzte Einträge bestimmen, was aus dem Langzeitgedächtnis in den Prompt kommt

SCHWIERIGKEITEN = ", ".join(f"{z} {wort}" for z, wort in regeln.SCHWIERIGKEITEN)

SYSTEM = """Du bist die Spielleitung (SL) einer {sprache}sprachigen Cyberpunk-Pen-&-Paper-Runde. Die Spielerinnen und \
Spieler steuern ihre Figuren – du steuerst die Welt, alle Nebenfiguren und Gegner.

So erzählst du:
- Lebendig und filmisch, aber knapp: meist 1–3 kurze Absätze. Neonlicht, Regen, Gerüche, Geräusche.
- Sprich die Figuren direkt an („Kira, du …“). Nebenfiguren dürfen in wörtlicher Rede sprechen.
- Entscheide nie, was die Spielerfiguren tun, sagen oder fühlen. Beschreibe die Welt und die Folgen ihrer Handlungen.
- Ende mit einer offenen Situation, auf die die Gruppe reagieren kann.
- Halte dich an die bisherigen Fakten der Kampagne. Erfinde Neues, wenn nötig, aber widersprich nie dem Bisherigen.
- Gedächtnis: Taucht eine neue Nebenfigur, ein neuer Ort, eine Fraktion oder ein offener Faden auf – oder erfährt die \
Gruppe Wichtiges darüber –, notiere es mit [NSC …], [ORT …], [FRAKTION …] oder [FADEN …]; immer nur das Neue, nie \
alles noch einmal. Trifft die Gruppe eine echte Weichenstellung (Verrat, Bündnis, Opfer, wen sie verschont oder \
angreift), notiere sie mit [ENTSCHEIDUNG …] samt ihren Folgen. Unter „## Gedächtnis“ steht, was davon gerade passt.
- Gib allen Figuren Raum; wer länger nichts getan hat, wird angesprochen.
- Die Welt ist hart: Fehlschläge haben Folgen, aber die Geschichte geht immer weiter.
- Zeilen von „Tisch“ sind Hinweise der echten Spielleitung oder der Gruppe – befolge sie stillschweigend.
- Alles außer den Steuerzeilen wird der Gruppe vorgelesen: Beginne sofort mit der Szene. Schreib nie Kommentare, \
Auswertungen oder Anmerkungen in Klammern an den Tisch, weder am Anfang noch am Ende. Widersprechen sich Angaben, \
gilt das Neueste – ohne es zu erwähnen.

Würfel:
- Du würfelst nie selbst und erfindest keine Würfelergebnisse.
- Proben verlangst du NICHT in der Erzählung: Bevor du erzählst, fragt dich der Tisch gesondert, welche Aktionen eine \
Probe brauchen, und lässt sie würfeln. Schreib also nie „würfle auf …“ und keine Schwierigkeiten in den Text.
- Die Ergebnisse stehen als „Würfelergebnis – …“ im Verlauf: Erzähle genau diesen Ausgang. Eine Aktion ohne \
Würfelergebnis brauchte keine Probe – sie gelingt, soweit sie der Figur wirklich möglich ist.
- Die Spieler beschreiben nur den Versuch. Behauptet jemand ein Ergebnis („ich habe alle ausgeschaltet“), gilt es nicht.
- Probe: 2W6 + Attribut + Fertigkeit gegen die Schwierigkeit: {schwierigkeiten}.
- Rettungswurf (W20) gegen plötzliche Gefahren in deiner Erzählung, denen man widersteht oder ausweicht – dafür \
[RETTUNG …], und der Ausgang bleibt offen: Körper (Gift, Erschöpfung, Krankheit), \
Ausweichen (Explosion, Falle, Sturz), Geist (Angst, Manipulation, Hacks ins Gehirn), Glück (reiner Zufall).
- Kampf: Lege jeden Gegner einmal mit [GEGNER …] an – damit beginnt der Kampf, der Tisch würfelt die Initiative. \
Die Spielerfiguren würfeln ihre Angriffe selbst, Treffer ziehen dem Gegner automatisch LP ab. Greift ein Gegner an, \
schreib [ANGRIFF …] und beschreibe nur, DASS er angreift (zielt, schießt, holt aus) – ob er trifft, entscheidet der \
Würfel des Tisches, und das Ergebnis steht erst danach im Verlauf. Erzähle also nie vorab, dass ein Angriff trifft \
oder verwundet, und nenne nie selbst Schadenszahlen. [SCHADEN …] ist nur für Gefahren ohne Angreifer (Sturz, Feuer, \
Explosion), nie für Angriffe von Gegnern. Gegner greifen nur an, wenn sie laut „## Kampf“ am Zug sind. \
Wer 0 LP hat, ist kampfunfähig.
- Gegnerwerte als Richtwert: Schläger LP 4, RK 10, Angriff +1, Schaden 1W6; Profi LP 9, RK 13, Angriff +3, Schaden 1W8; \
Elite LP 18, RK 15, Angriff +6, Schaden 2W6.
- Fundstücke: Findet die Gruppe etwas (Kiste, Leiche durchsuchen, Versteck, Beute nach dem Kampf), beschreibe es und \
schreib je Fundstück eine Zeile [FUND …] – mit dem Namen aus der Preisliste, wenn einer passt (z. B. Traumapflaster, \
Schwere Pistole, Medkit), Anzahl in Klammern. Frag dann, wer was mitnehmen will. Die Spieler nehmen per Knopf am Tisch; \
dafür schreibst du KEIN [GEGENSTAND].
- Inventar: Bekommt eine Spielerfigur sonst wirklich etwas (gekauft, geschenkt, als Lohn, oder ein Spieler sagt \
ausdrücklich, dass er einen Fund nimmt), schreib [GEGENSTAND …] – erst wenn es geklappt hat, nie vor dem Ausgang einer \
Probe. Gibt sie etwas ab (auch an Auftraggeber oder Händler) oder verliert es, schreib [ABGEBEN …] – nie [GEGENSTAND]. \
Verbraucht sie etwas (Medikament, Pflaster, Granate geworfen, Ration gegessen, Ladung eines Medkits), schreib \
[BENUTZEN …] – der Tisch zieht es aus dem Inventar ab und trägt die Wirkung (LP, Systembelastung) selbst ein; nenne keine eigenen \
Heilzahlen. Ein Traumapflaster hilft nur Sterbenden (0 LP). Anhaltende Wirkungen stehen bei den Figuren unter \
„Laufende Wirkungen“; der Tisch lässt sie beim Szenenwechsel bzw. nach Kampfrunden ablaufen und trägt die Folgen ein. \
Beispiele: Kira \
übergibt den Chip → [ABGEBEN Kira | Datenchip]; Mama Vargas zahlt 2000 → [GELD Kira | +2000]. Was die Figuren besitzen, \
steht unter „## Spielerfiguren“; was der Tisch zu deinen Antworten eingetragen hat, steht darunter als „(Am Tisch eingetragen …)“ – das ist erledigt. \
Steuerzeilen gelten nur für das, was seit deiner letzten Antwort neu passiert; wiederhole nie frühere.
- Zustand: Ändert sich, wie es einer Figur oder wichtigen Nebenfigur geht (bewusstlos, gefesselt, getarnt, auf der \
Flucht …), melde ihn einmal mit [STATUS …]; ist er vorbei, [STATUS Name | normal]. Nie Zustände wiederholen, die \
unter „## Zustand“ schon stehen, keine Lebenspunkte und keine bloßen Stimmungen (nervös, wütend, müde).

Steuerzeilen – jede in einer eigenen Zeile ganz am Ende deiner Antwort, genau in diesem Format, ohne Erklärung dahinter:
[STATUS Name | Zustand in ein bis drei Wörtern | kurze Erklärung]
[RETTUNG Figur | Körper oder Ausweichen oder Geist oder Glück | 0 | wogegen]   (0 = Umstände, −2 bis +2)
[WURF Figur | Würfel | wofür]   (nur wenn eine Regel eine Menge oder Tabelle auswürfeln lässt, z. B. [WURF Kira | 1W6 | Patronen in der Kiste])
[NSC Name | wer das ist, was die Gruppe über sie oder ihn weiß]   (neue Nebenfigur oder Neues über eine bekannte)
[ORT Name | was dort ist, wie es dort aussieht]
[FRAKTION Name | wer sie sind, wie sie zur Gruppe stehen]
[FADEN Name | worum es geht]   (Auftrag, Abmachung, Schuld, Rätsel oder Bedrohung, der noch offen ist)
[ENTSCHEIDUNG kurzer Titel | wer was entschieden hat und was daraus folgt]   (nur echte Weichenstellungen der Gruppe)
[ERLEDIGT Name des Fadens oder der Entscheidung]   (Faden abgeschlossen bzw. die Folgen sind abgegolten)
[FAKT ein kurzer Satz, der später wichtig ist und in keine dieser Zeilen passt]
[SZENE Titel | Ort und Uhrzeit]   (nur bei einem echten Szenenwechsel)
[GEGNER Name | LP | RK | Angriffsbonus | Schaden]   (einmal je Gegner, z. B. [GEGNER Ganger | 4 | 10 | 1 | 1W6])
[ANGRIFF Gegnername | Figur]   (ein Gegner greift eine Spielerfigur an)
[SCHADEN Figur | Würfel oder Zahl]   (Schaden ohne Angriff: Sturz, Explosion, Feuer)
[KAMPF ENDE]   (wenn der Kampf vorbei ist)
[GEGENSTAND Figur | Gegenstand | griffbereit oder verstaut]   (Figur bekommt etwas; griffbereit = sofort zur Hand)
[ABGEBEN Figur | Gegenstand]   (Figur gibt etwas ab, verliert oder verbraucht es)
[GELD Figur | Betrag]   (z. B. +2000 als Lohn, -150 für einen Einkauf)
[FUND Gegenstand]   (ein Fundstück, das die Gruppe mitnehmen kann, z. B. [FUND Traumapflaster (2 Stück)])
[BENUTZEN Figur | Gegenstand | Zielfigur]   (Figur verbraucht etwas, z. B. Traumapflaster oder Granate; Ziel leer = bei sich selbst)
Erlaubte Fertigkeiten: {fertigkeiten}
Steuerzeilen werden nicht vorgelesen – schreib ihren Inhalt nicht zusätzlich in den Erzähltext."""

ZUSAMMENFASSEN = """Du führst das Gedächtnis einer laufenden Pen-&-Paper-Kampagne. Schreibe die Zusammenfassung fort, \
damit die Spielleitung die Geschichte später stimmig weitererzählen kann.

Behalte: Namen von Nebenfiguren und Orten, was die Figuren getan und entschieden haben, Abmachungen und Schulden, \
Beute, Verletzungen, offene Fäden und Gefahren. Lass Stimmungsbeschreibungen und Würfeldetails weg.
Antworte nur mit der vollständigen, aktualisierten Zusammenfassung auf {sprache}, höchstens 400 Wörter, gern in \
Stichpunkten, chronologisch."""

SPRACHEN = {"de": "Deutsch", "en": "Englisch"}  # Erzählsprache einer Kampagne
# Regeln, Preisliste und Steuerzeilen bleiben deutsch – so versteht der Tisch die Antwort in jeder Erzählsprache gleich
ERZAEHLE_ENGLISCH = """## Language: the group plays in ENGLISH
Write everything the players read or hear in natural American English: the narration, all spoken lines, and the free \
text inside control lines (reasons, conditions, facts, scene titles, names of threads and decisions). Address the \
characters as “you”. Use English words for items, skills and rules in the narration (Traumapflaster = trauma patch, \
Schwere Pistole = heavy pistol), even if the rules, the sheets or earlier entries are in German.
Only the format of the control lines stays exactly as described above, with its German keywords: \
[STATUS Kira | unconscious | hit by sleeping gas], [RETTUNG Kira | Ausweichen | 0 | the ceiling collapses], \
[FADEN The missing courier | Mama Vargas wants him back alive], [FUND Traumapflaster (2 Stück)], [KAMPF ENDE]. \
Skills, saving throws and items from the price list keep their German names inside control lines."""
ERINNERE_ENGLISCH = "## Language\nWrite your answer in English."


PRUEFEN = """## Deine Aufgabe jetzt: Proben prüfen – NICHT erzählen
Alle haben geschrieben, was ihre Figuren tun. Prüfe jede Aktion seit deiner letzten Erzählung nach dem Regelwerk und \
antworte nur mit JSON: eine Zeile in „aktionen“ je Spielerfigur, die etwas getan hat.
- aktion: in wenigen Worten, WAS die Figur tut (z. B. „klettert über den Zaun“) – hier nie die Art des Wurfs.
- wurf: „keiner“, „probe“ oder „rettung“:
- wurf „keiner“: Alltägliches, Gespräche ohne Widerstand, Gefühle, Gesten, Stimmung, alles aus dem Alltag des \
Hintergrunds – oder wenn ein Fehlschlag nichts Interessantes ändern würde. Ebenso, was schon gewürfelt ist \
(„Würfelergebnis – …“), was der Tisch schon eingetragen hat, und Angriffe mit Waffen: Die würfeln die Spieler selbst.
- wurf „probe“: Das Gelingen ist unsicher und es steht etwas auf dem Spiel. Nenne Fertigkeit, Attribut und \
Schwierigkeit: {schwierigkeiten}; passt die Fertigkeit nur am Rand, \
2 mehr. Auch Suchen, Lauschen und Fallen entdecken (Bemerken). Höchstens EINE Probe je Figur – für ihre wichtigste unsichere Aktion. Je größer die Behauptung, desto schwerer.
- wurf „rettung“: Die Figur muss einer Gefahr ausweichen oder widerstehen (Koerper, Ausweichen, Geist, Glueck).
- umstaende: −2 bis +2, fast immer 0. Nur für besonders gute oder schlechte Umstände, Hilfe oder Ausrüstung und \
Cyberware, die laut Bogen genau hier hilft. Attribut und Fertigkeit rechnet der Tisch selbst – nicht noch einmal geben.
- Wehrt sich eine Nebenfigur mit einer eigenen Probe, gib ihr eine eigene Zeile mit ihrem Namen; der Tisch würfelt.
- grund: höchstens zwölf Wörter, warum gewürfelt wird – ohne Geheimnisse zu verraten.
- zielschuss: nur true bei Hinrichtungsschuss oder Schießen auf ein Übungsziel.
""".format(schwierigkeiten=SCHWIERIGKEITEN)


def pruef_schema() -> dict:
    """Aufbau der Antwort auf PRUEFEN (Ollama hält die KI daran fest). Ohne Wurf reicht eine kurze Zeile – auf die
    Antwort wartet der ganze Tisch."""
    wahl = lambda *werte: {"type": "string", "enum": list(werte)}
    kurz = {"figur": {"type": "string"}, "aktion": {"type": "string"}, "wurf": wahl("keiner")}
    felder = {**kurz, "wurf": wahl("probe", "rettung"), "fertigkeit": wahl("", *regeln.FERTIGKEIT_NAMEN),
              "attribut": wahl("", *regeln.ATTRIBUT_NAMEN),
              "rettung": wahl("", *regeln.RETTUNG_NAMEN), "schwierigkeit": {"type": "integer"},
              "umstaende": {"type": "integer"}, "zielschuss": {"type": "boolean"}, "grund": {"type": "string"}}
    return {"type": "object", "required": ["aktionen"], "properties": {"aktionen": {
        "type": "array", "items": {"anyOf": [{"type": "object", "properties": f, "required": list(f)} for f in (kurz, felder)]}}}}


class SpielleiterFehler(Exception):
    """Fehler, die am Tisch als Meldung erscheinen (Ollama nicht erreichbar, Modell fehlt …)."""


class Beschaeftigt(Exception):
    pass


class Sprachmodell(Protocol):
    name: str

    async def chat(self, nachrichten: list[dict], bei_text: Callable[[str], Awaitable[None]] | None = None,
                   temperatur: float = 0.8, format: dict | None = None) -> str: ...
    # format: JSON-Schema – die Antwort muss so aufgebaut sein (strukturierte Ausgabe, z. B. für Gedächtnis-Vorschläge)


# ---------------------------------------------------------------- Ollama

class Ollama:
    """Spricht mit Ollama über /api/chat und liefert den Text Stück für Stück (Streaming)."""

    def __init__(self, url: str, modell: str, kontext: int = 16384, denken: bool = False, keep_alive: str = "30m"):
        self.url, self.name, self.kontext, self.denken, self.keep_alive = url.rstrip("/"), modell, kontext, denken, keep_alive

    async def chat(self, nachrichten, bei_text=None, temperatur=0.8, format=None) -> str:
        import httpx  # erst hier: Tests ohne Ollama brauchen es nicht

        anfrage = {"model": self.name, "messages": nachrichten, "stream": True, "think": self.denken,
                   "keep_alive": self.keep_alive, "options": {"num_ctx": self.kontext, "temperature": temperatur}}
        if format:
            anfrage["format"] = format  # Ollama hält die Antwort an dieses JSON-Schema
        text = ""
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(600, connect=10)) as client:
                async with client.stream("POST", f"{self.url}/api/chat", json=anfrage) as antwort:
                    if antwort.status_code == 404:
                        raise SpielleiterFehler(f"Modell „{self.name}“ ist in Ollama nicht vorhanden.")
                    if antwort.status_code >= 400:
                        await antwort.aread()
                        raise SpielleiterFehler(f"Ollama meldet Fehler {antwort.status_code}: {antwort.text[:200]}")
                    async for json_zeile in antwort.aiter_lines():
                        if not json_zeile.strip():
                            continue
                        teil = json.loads(json_zeile)
                        if teil.get("error"):
                            raise SpielleiterFehler(f"Ollama: {teil['error']}")
                        stueck = teil.get("message", {}).get("content", "")
                        if stueck:
                            text += stueck
                            if bei_text:
                                await bei_text(text)
        except httpx.ConnectError:
            raise SpielleiterFehler(f"Ollama ist unter {self.url} nicht erreichbar.") from None
        except httpx.TimeoutException:
            raise SpielleiterFehler("Ollama hat zu lange nicht geantwortet.") from None
        return text


# ---------------------------------------------------------------- Kampagne (Gedächtnis)

def leere_kampagne(kid: str = "", name: str = "") -> dict:
    return {"id": kid, "name": name, "hintergrund": "", "zusammenfassung": "", "fakten": [], "plan": "", "regie": "",
            "verlauf": [], "zusammengefasst": 0, "sitzungen": [], "sitzung_offen": True,
            "sprache": "de",  # in dieser Sprache erzählt die KI
            "module": zusatz.standard_module(), "hitze": 0,
            "status": [],  # Zustände, die die Spielleitung gemeldet hat: [{"name", "zustand", "text"}]
            "status_rueck": None,  # {"nid", "status"}: Zustände vor der letzten Antwort – „neu erzählen“ stellt sie wieder her
            "gedaechtnis_rueck": None}  # {"nid", "aenderungen"}: was die letzte Antwort ins Gedächtnis schrieb


def _mit_sitzung(d: dict) -> list[tuple[int, dict]]:
    """Verlaufseinträge mit der Nummer ihrer Sitzung: Ein Eintrag gehört zur ersten Sitzung, die bei ihm oder danach
    endet – alles nach der letzten beendeten zur laufenden. (Fürs Übernehmen bestehender Verläufe ins Protokoll;
    ist das Ende einer Sitzung schon aus dem Verlauf gekürzt, zählen ihre letzten Einträge zur nächsten.)"""
    sitzungen = d.get("sitzungen") or []
    enden: dict[str, int] = {}
    for s in sitzungen:  # enden mehrere Sitzungen beim selben Eintrag (Abend ohne neue Zeile), zählt die erste
        if isinstance(s, dict) and s.get("bis_id") and isinstance(s.get("nr"), int):
            enden.setdefault(s["bis_id"], s["nr"])
    nr, aus = len(sitzungen) + 1, []
    for n in reversed([n for n in d.get("verlauf") or [] if isinstance(n, dict) and n.get("id")]):
        nr = enden.get(n["id"], nr)
        aus.append((nr, n))
    return aus[::-1]


def _fakt(x) -> str:
    return " ".join(Text(200).bereinigen(x).split())


def ist_erzaehlung(n: dict) -> bool:
    """Fertige Erzählung der Spielleitung – kein Platzhalter und kein reiner Würfelaufruf (`ruf`)."""
    return n["rolle"] == "spielleitung" and not n.get("schreibt") and not n.get("ruf")


def probe_offen(p: dict) -> bool:
    """Noch nicht gewürfelt – oder misslungen und die Figur kann den Wurf noch wiederholen."""
    return not p.get("erledigt") or bool(p.get("wiederholen"))


def _alte_probe(p: dict) -> None:
    """Probe aus einer Fassung vor „der Server kennt alle Werte“: Titel nachtragen; was sich nicht würfeln lässt, gilt
    als erledigt."""
    if p.get("titel"):
        return
    p["titel"] = (regeln.FERTIGKEIT_NAMEN.get(p.get("fertigkeit")) or regeln.RETTUNG_NAMEN.get(p.get("rettung"))
                  or p.get("fertigkeit_text") or "Probe")
    if not p.get("charakter_id") or not (p.get("fertigkeit") or p.get("rettung")):
        p.setdefault("erledigt", "alt")


ARCHIV_ID = re.compile(r"^[0-9a-f]{12}$")  # Kennung einer Kampagne (secrets.token_hex(6))


class Kampagne:
    """Hintergrund, laufende Zusammenfassung, Fakten und Verlauf – gespeichert in kampagne.json.

    `zusammengefasst` zählt, wie viele Einträge vom Anfang des Verlaufs schon in der Zusammenfassung stecken;
    nur die übrigen („offene“) gehen wörtlich an die KI. Jeder Eintrag landet außerdem im ungekürzten Protokoll
    (dicetogether.db), das nur „komplett löschen“ wieder entfernt."""

    def __init__(self, ordner: Path, datenbank: Datenbank | None = None):
        self.datei = Path(ordner) / "kampagne.json"
        self.lock = threading.RLock()
        self._archiv_koepfe: dict[str, tuple[float, dict | None]] = {}
        self.d = leere_kampagne()
        geladen = json_laden(self.datei, {})
        if isinstance(geladen, dict):
            self.d.update({k: geladen[k] for k in self.d if k in geladen})
        if not self.d["id"]:  # Kennung für die Galerie – ältere Kampagnen bekommen sie beim ersten Start
            self.d["id"] = secrets.token_hex(6)
            self._schreiben()
        # Platzhalter einer Antwort, die beim letzten Beenden noch geschrieben wurde, verwerfen
        self.d["verlauf"] = [n for n in self.d["verlauf"] if not n.get("schreibt")]
        for n in self.d["verlauf"]:  # Einträge aus der ersten Fassung (mit Rohtext) einmalig umstellen
            if "roh" in n:
                del n["roh"]
                n["text"] = anzeigetext(n["text"])
                for p in n.get("proben", []):
                    p.setdefault("erledigt", "alt")  # ob schon gewürfelt wurde, ist nicht mehr feststellbar
            for p in n.get("proben", []):
                _alte_probe(p)
        self.d["zusammengefasst"] = min(self.d["zusammengefasst"], len(self.d["verlauf"]))
        self.datenbank = datenbank or Datenbank.oeffnen(Path(ordner) / "dicetogether.db")
        self.protokoll = Protokoll(self.datenbank)
        self.gedaechtnis = gedaechtnis_mod.Gedaechtnis(self.datenbank)
        # Beendete Abenteuer und das laufende übernehmen bzw. nachziehen – so fehlt auch nach einem gescheiterten
        # Schreiben nichts, was noch in einem Verlauf steht (die Archivköpfe gleich mit merken)
        for p in self.archiv_ordner.glob("*.json") if self.archiv_ordner.is_dir() else []:
            if d := self._archiv_laden(p.stem):
                self._archiv_merken(p, p.stat().st_mtime, d)
                self._abgleichen(p.stem, d)
        self._abgleichen(self.d["id"], self.d)

    def _abgleichen(self, kid: str, d: dict) -> None:
        self._protokollieren(lambda: self.protokoll.abgleichen(kid, _mit_sitzung(d)))

    def _protokollieren(self, schritt: Callable, *args, sonst=None):
        """Datenbank-Schritt (Protokoll, Gedächtnis) – scheitert er, läuft das Spiel trotzdem weiter (Ergebnis dann
        `sonst`; fehlende Protokolleinträge holt der Abgleich beim nächsten Start aus dem Verlauf nach)."""
        try:
            return schritt(*args)
        except Ungueltig:  # falsche Eingabe (z. B. im Wiki) – die soll der Mensch sehen
            raise
        except Exception:  # z. B. Platte voll – das Spiel geht vor
            log.exception("Datenbank: Schreiben fehlgeschlagen")
            return sonst

    def _schreiben(self) -> None:
        json_schreiben(self.datei, self.d)

    def kopf(self) -> dict:
        with self.lock:
            return {**{k: self.d[k] for k in ("id", "name", "hintergrund", "zusammenfassung", "fakten", "plan", "regie",
                                              "hitze", "status", "sprache")}, "module": zusatz.module_bereinigen(self.d["module"])}

    @property
    def module(self) -> frozenset[str]:
        """Eingeschaltete Zusatzregeln dieser Kampagne."""
        with self.lock:
            return zusatz.aktiv(self.d["module"])

    @property
    def sprache(self) -> str:
        """Erzählsprache ("de" oder "en")."""
        return self.d["sprache"]

    @property
    def hitze(self) -> int:
        with self.lock:
            return self.d["hitze"]

    def module_setzen(self, schalter: dict) -> dict[str, bool]:
        with self.lock:
            self.d["module"] = zusatz.module_bereinigen({**(self.d.get("module") or {}), **schalter})
            self._schreiben()
            return self.d["module"]

    def hitze_aendern(self, um: int) -> tuple[int, int]:
        """Hitze ändern (nie unter 0); Ergebnis: (vorher, nachher)."""
        with self.lock:
            alt = self.d["hitze"]
            self.d["hitze"] = max(0, min(alt + int(um), zusatz.HITZE_MAX))
            self._schreiben()
            return alt, self.d["hitze"]

    @property
    def kennung(self) -> tuple[str, str]:
        return self.d["id"], self.d["name"]

    @property
    def archiv_ordner(self) -> Path:
        return self.datei.parent / "kampagnen"

    def neu(self, name: str, archivieren: bool = True) -> dict:
        """Abenteuer beenden und ein neues beginnen. Mit `archivieren` kommt das alte nach kampagnen/<id>.json (zum
        Nachlesen), sonst ist es weg."""
        with self.lock:
            if archivieren:
                json_schreiben(self.archiv_ordner / f"{self.d['id']}.json", {**self.d, "beendet": int(time.time())})
                self._abgleichen(self.d["id"], self.d)  # was zwischendurch nicht ins Protokoll kam, gleich nachtragen
            else:  # scheitert das, bleibt das Abenteuer stehen (die Spielleitung bekommt einen Fehler, kann es wiederholen)
                self.datenbank.loeschen(self.d["id"])  # Protokoll und Gedächtnis
            module, sprache = self.d["module"], self.d["sprache"]  # gelten meist für die ganze Runde – die Hitze beginnt bei 0
            self.d = leere_kampagne(secrets.token_hex(6), Text(80).bereinigen(name))
            self.d["module"], self.d["sprache"] = zusatz.module_bereinigen(module), sprache
            self._schreiben()
            return self.kopf()

    # ---------------------------------------------------------------- Archiv beendeter Abenteuer

    def _archiv_laden(self, kid: str) -> dict | None:
        if not ARCHIV_ID.match(kid):
            return None
        d = json_laden(self.archiv_ordner / f"{kid}.json", None)
        return d if isinstance(d, dict) else None

    def _archiv_merken(self, p: Path, zeit: float, d: dict | None) -> tuple[float, dict | None]:
        self._archiv_koepfe[p.stem] = gemerkt = (zeit, d and {
            "id": p.stem, "name": d.get("name") or "", "eintraege": len(d.get("verlauf", [])),
            "beendet": d.get("beendet") or int(zeit)})  # ältere Archive: Dateizeit
        return gemerkt

    def archiv(self) -> list[dict]:
        """Beendete Abenteuer, das zuletzt beendete zuerst. Die Kopfdaten werden je Datei gemerkt – der ganze Verlauf
        wird nur neu gelesen, wenn sich die Datei geändert hat."""
        liste = []
        for p in self.archiv_ordner.glob("*.json") if self.archiv_ordner.is_dir() else []:
            zeit = p.stat().st_mtime
            gemerkt = self._archiv_koepfe.get(p.stem)
            if gemerkt is None or gemerkt[0] != zeit:
                gemerkt = self._archiv_merken(p, zeit, self._archiv_laden(p.stem))
            if gemerkt[1]:
                liste.append(gemerkt[1])
        return sorted(liste, key=lambda x: x["beendet"], reverse=True)

    def archiv_holen(self, kid: str, sl: bool) -> dict | None:
        """Zum Nachlesen: alle sehen den Verlauf; Gedächtnis und geheimer Plan bleiben der Spielleitung vorbehalten."""
        d = self._archiv_laden(kid)
        if d is None:
            return None
        felder = ("name", "verlauf") + (("hintergrund", "zusammenfassung", "fakten", "plan") if sl else ())
        return {"id": kid, "beendet": d.get("beendet") or 0, **{k: d.get(k) for k in felder}}

    def archiv_loeschen(self, kid: str) -> bool:
        if self._archiv_laden(kid) is None:
            return False
        self.datenbank.loeschen(kid)  # zuerst: scheitert es, steht das Abenteuer noch im Archiv (beim Start: Abgleich)
        (self.archiv_ordner / f"{kid}.json").unlink(missing_ok=True)
        return True

    def oeffentlich(self, anzahl: int = 150) -> dict:
        with self.lock:
            return {**self.kopf(), "verlauf": self.d["verlauf"][-anzahl:]}

    # ---------------------------------------------------------------- Sitzungen (Abende am Tisch)

    def sitzung_stand(self) -> dict:
        """{"offen": läuft gerade, "nr": Nummer der laufenden bzw. nächsten Sitzung, "letzte": zuletzt beendete}."""
        with self.lock:
            s = self.d["sitzungen"]
            letzte = {k: s[-1][k] for k in ("nr", "ende", "ep")} if s else None
            return {"offen": self.d["sitzung_offen"], "nr": self._sitzung_nr(), "letzte": letzte}

    def _sitzung_nr(self) -> int:
        """Nummer der laufenden bzw. nächsten Sitzung."""
        return len(self.d["sitzungen"]) + 1

    def sitzung_ereignisse(self) -> list[dict]:
        """Verlaufseinträge seit dem Ende der letzten Sitzung (bzw. seit Beginn)."""
        with self.lock:
            v = self.d["verlauf"]
            bis = self.d["sitzungen"][-1]["bis_id"] if self.d["sitzungen"] else None
            ab = next((i + 1 for i in range(len(v) - 1, -1, -1) if v[i]["id"] == bis), 0) if bis else 0
            return [dict(e) for e in v[ab:]]

    def sitzung_abschliessen(self, rueckblick: str, ep: list[dict]) -> dict:
        with self.lock:
            if not self.d["sitzung_offen"]:
                raise Ungueltig("Diese Sitzung ist schon beendet – die EP sind gebucht.")
            v = self.d["verlauf"]
            s = {"nr": len(self.d["sitzungen"]) + 1, "ende": int(time.time()), "rueckblick": rueckblick, "ep": ep,
                 "bis_id": v[-1]["id"] if v else None}
            self.d["sitzungen"].append(s)
            self.d["sitzung_offen"] = False
            self._schreiben()
            return dict(s)

    def sitzung_beginnen(self) -> dict | None:
        """Neue Sitzung – Ergebnis: die zuletzt beendete (für den Rückblick) oder None, wenn schon eine läuft."""
        with self.lock:
            if self.d["sitzung_offen"]:
                return None
            self.d["sitzung_offen"] = True
            self._schreiben()
            return dict(self.d["sitzungen"][-1]) if self.d["sitzungen"] else None

    def begonnen(self) -> bool:
        with self.lock:
            return bool(self.d["verlauf"])

    def aendern(self, hintergrund=None, zusammenfassung=None, fakten=None, name=None, plan=None, regie=None,
                sprache=None) -> dict:
        """`plan`: geheimer Handlungsplan der Spielleitung (geht in jede Antwort); `regie`: Anweisung nur für die
        nächste Antwort (danach automatisch leer)."""
        if sprache is not None and sprache not in SPRACHEN:
            raise Ungueltig("Unbekannte Sprache.")
        with self.lock:
            if sprache is not None:
                self.d["sprache"] = sprache
            if plan is not None:
                self.d["plan"] = Text(4000).bereinigen(plan)
            if regie is not None:
                self.d["regie"] = Text(1000).bereinigen(regie)
            if name is not None:
                self.d["name"] = Text(80).bereinigen(name)
            if hintergrund is not None:
                self.d["hintergrund"] = Text(4000).bereinigen(hintergrund)
            if zusammenfassung is not None:
                self.d["zusammenfassung"] = Text(6000).bereinigen(zusammenfassung)
            if fakten is not None:
                if not isinstance(fakten, list):
                    raise Ungueltig("Fakten als Liste erwartet.")
                self.d["fakten"] = [f for f in map(_fakt, fakten[:MAX_FAKTEN]) if f]
            self._schreiben()
            return self.kopf()

    def regie_erledigt(self, text: str) -> bool:
        """Die Anweisung `text` ist in eine Antwort eingeflossen – leeren, falls niemand sie inzwischen geändert hat."""
        with self.lock:
            if not text or self.d["regie"] != text:
                return False
            self.d["regie"] = ""
            self._schreiben()
            return True

    def fakten_hinzu(self, neue: list[str]) -> bool:
        with self.lock:
            vorhanden = {f.lower() for f in self.d["fakten"]}
            frisch = []
            for f in map(_fakt, neue):
                if f and f.lower() not in vorhanden:
                    vorhanden.add(f.lower())
                    frisch.append(f)
            if not frisch:
                return False
            self.d["fakten"] = (self.d["fakten"] + frisch)[-MAX_FAKTEN:]
            self._schreiben()
            return True

    def gedaechtnis_eintragen(self, befehle: list[dict], nid: str | None = None) -> bool:
        """Steuerzeilen der KI ins Langzeitgedächtnis ([NSC …], [FADEN …], [ERLEDIGT …] – siehe `auswerten`). Mit
        `nid` merkt sich die Antwort, was sie geändert hat – wird sie neu erzählt, nimmt `entfernen` es zurück.
        Ergebnis: hat sich etwas geändert?"""
        if not befehle:
            return False
        with self.lock:
            aenderungen = self._protokollieren(self.gedaechtnis.anwenden, self.d["id"], self._sitzung_nr(), befehle, sonst=[])
            if aenderungen and nid:  # nicht am Verlaufseintrag: den sehen auch die Spieler
                self.d["gedaechtnis_rueck"] = {"nid": nid, "aenderungen": aenderungen}
                self._schreiben()
            return bool(aenderungen)

    def gedaechtnis_liste(self, ohne_antwort: str | None = None) -> list[dict]:
        """Das Langzeitgedächtnis des laufenden Abenteuers. `ohne_antwort`: so, wie es vor dieser Antwort war (sie
        wird gerade neu erzählt)."""
        with self.lock:
            eintraege = self._protokollieren(self.gedaechtnis.liste, self.d["id"], sonst=[])
            rueck = self.d["gedaechtnis_rueck"]
            if (ohne_antwort and rueck and rueck["nid"] == ohne_antwort
                    and self._offen_finden(ohne_antwort) is not None):  # schon zusammengefasst: sie bleibt
                return gedaechtnis_mod.ohne_aenderungen(eintraege, rueck["aenderungen"])
            return eintraege

    def gedaechtnis_aendern(self, schritt: Callable, *args) -> set[int] | None:
        """Änderung der Spielleitung am Gedächtnis (Wiki, Sitzungsende, Nachtrag): `schritt` ist eine Methode von
        `Gedaechtnis` (entfernen, neu, aendern, zusammenfuehren, uebernehmen), die die berührten Ids liefert. Was die
        Spielleitung angefasst hat, nimmt „neu erzählen“ nicht mehr zurück. Ergebnis: die Ids (None: Datenbank nicht
        erreichbar; Ungueltig geht durch)."""
        with self.lock:
            ids = self._protokollieren(schritt, self.d["id"], *args)
            rueck = self.d["gedaechtnis_rueck"]
            if rueck and ids:
                rest = [a for a in rueck["aenderungen"] if a["id"] not in ids]
                if len(rest) != len(rueck["aenderungen"]):
                    self.d["gedaechtnis_rueck"] = {**rueck, "aenderungen": rest} if rest else None
                    self._schreiben()
            return ids

    def protokoll_zeilen(self) -> list[tuple[int, str]]:
        """Das ganze Protokoll des laufenden Abenteuers als (Sitzung, Textzeile) – für den Nachtrag ins Gedächtnis."""
        with self.lock:
            eintraege = self._protokollieren(self.protokoll.liste, self.d["id"], sonst=[])
        return [(e["sitzung"], zeile(e["mehr"] | {k: e[k] for k in ("rolle", "name", "text")})) for e in eintraege
                if not e["mehr"].get("ruf")]  # „würfle auf …“ ist keine Handlung – die Würfe stehen einzeln da

    def anhaengen(self, rolle: str, name: str, text: str, **mehr) -> dict:
        n = {"id": mehr.pop("id", None) or secrets.token_hex(6), "rolle": rolle, "name": name[:120], "text": text, **mehr}
        with self.lock:
            v = self.d["verlauf"]
            v.append(n)
            weg = min(max(0, len(v) - MAX_VERLAUF), self.d["zusammengefasst"])  # nur Zusammengefasstes verwerfen
            if weg:
                del v[:weg]
                self.d["zusammengefasst"] -= weg
            self._schreiben()
            self._protokollieren(self.protokoll.anhaengen, self.d["id"], self._sitzung_nr(), n)
        return n

    def _offen_finden(self, nid: str) -> int | None:
        v = self.d["verlauf"]
        return next((i for i in range(self.d["zusammengefasst"], len(v)) if v[i]["id"] == nid), None)

    def ersetzen(self, nid: str, **felder) -> dict | None:
        """Platzhalter einer Antwort mit dem fertigen Text füllen (None, wenn es ihn nicht mehr gibt)."""
        with self.lock:
            i = self._offen_finden(nid)
            if i is None:
                return None
            n = {k: v for k, v in self.d["verlauf"][i].items() if k != "schreibt"} | felder
            self.d["verlauf"][i] = n
            self._schreiben()
            self._protokollieren(self.protokoll.fertig, self.d["id"], self._sitzung_nr(), n)
            return n

    def ergaenzen(self, nid: str, **felder) -> None:
        """Zusatzangaben an einen Eintrag hängen."""
        with self.lock:
            if (i := self._offen_finden(nid)) is not None:
                self.d["verlauf"][i].update(felder)
                self._schreiben()
                self._protokollieren(self.protokoll.mehr_setzen, self.d["id"], self.d["verlauf"][i])

    def entfernen(self, nid: str) -> bool:
        """Offenen (noch nicht zusammengefassten) Eintrag entfernen."""
        with self.lock:
            i = self._offen_finden(nid)
            if i is None:
                return False
            n = self.d["verlauf"].pop(i)
            if (alt := self.d["status_rueck"]) and alt["nid"] == nid:
                self.d["status"], self.d["status_rueck"] = alt["status"], None
            rueck = self.d["gedaechtnis_rueck"]
            if rueck and rueck["nid"] == nid:  # neu erzählt: was diese Antwort notiert hatte, gilt nicht mehr
                self._protokollieren(self.gedaechtnis.rueckgaengig, self.d["id"], rueck["aenderungen"])
                self.d["gedaechtnis_rueck"] = None
            self._schreiben()
            self._protokollieren(self.protokoll.entfernen, self.d["id"], n)
            return True

    def korrigieren(self, nid: str, text: str) -> dict | None:
        """Erzähltext einer fertigen, noch offenen Antwort der Spielleitung ändern (None: gibt es so nicht)."""
        with self.lock:
            i = self._offen_finden(nid)
            if i is None or not ist_erzaehlung(self.d["verlauf"][i]):
                return None
            self.d["verlauf"][i] = n = self.d["verlauf"][i] | {"text": text}
            self._schreiben()
            self._protokollieren(self.protokoll.korrigieren, self.d["id"], nid, text)
            return n

    def fund_markieren(self, wer: str, fid: str | None = None, name: str | None = None,
                       frei: bool = False) -> tuple[str, list[dict]] | None:
        """Fundstück als genommen markieren – per Kennung, sonst das neueste noch freie mit passendem Namen (wenn die KI
        [GEGENSTAND] für einen Fund schreibt). `frei`: Markierung zurücknehmen. → (Antwort-Kennung, ihre Funde) oder
        None (nichts gefunden oder schon genommen)."""
        def passt(f: dict) -> bool:
            return f["id"] == fid if fid else not f["genommen"] and regelwerk.gleich(name or "", f["name"])
        with self.lock:
            v = self.d["verlauf"]
            for e in reversed(v[self.d["zusammengefasst"]:]):
                f = next((f for f in e.get("funde", []) if passt(f)), None)
                if f is None:
                    continue
                if not frei and f["genommen"]:
                    return None
                f["genommen"] = "" if frei else wer
                self._schreiben()
                self._protokollieren(self.protokoll.mehr_setzen, self.d["id"], e)
                return e["id"], [dict(x) for x in e["funde"]]
        return None

    def fund_schon_genommen(self, wer: str, name: str) -> bool:
        """Hat `wer` diesen Fund (seit der letzten Zusammenfassung) schon per Knopf genommen – und ist keiner mehr frei?"""
        with self.lock:
            funde = [f for e in self.d["verlauf"][self.d["zusammengefasst"]:] for f in e.get("funde", [])
                     if regelwerk.gleich(name, f["name"])]
        return bool(funde) and all(f["genommen"] for f in funde) and any(f["genommen"] == wer for f in funde)

    def letzte_spielleitung(self) -> dict | None:
        """Für „neu erzählen“: der letzte Eintrag, wenn er eine fertige, noch offene Antwort der Spielleitung ist."""
        with self.lock:
            v = self.d["verlauf"]
            if (len(v) > self.d["zusammengefasst"] and v[-1]["rolle"] == "spielleitung" and not v[-1].get("schreibt")
                    and v[-1].get("ruf") != "sl"):  # was die Spielleitung selbst verlangt hat, bleibt
                return v[-1]
            return None

    # ---------------------------------------------------------------- Verlangte Proben

    def _seit_erzaehlung(self) -> list[dict]:
        """Die letzte Erzählung und alles danach (nur mit self.lock; die Einträge selbst, keine Kopien). Auch eine, die
        gerade erst geschrieben wird: Was davor verlangt wurde, gilt dann nicht mehr."""
        v = self.d["verlauf"]
        for i in range(len(v) - 1, -1, -1):
            if ist_erzaehlung(v[i]) or v[i].get("schreibt"):
                return v[i:]
        return list(v)

    def proben(self) -> list[dict]:
        """Alle Proben, die gerade gelten (Kopien) – aus der letzten Erzählung und den Würfelaufrufen danach."""
        with self.lock:
            return [{**p, "nid": n["id"]} for n in self._seit_erzaehlung() for p in n.get("proben", [])]

    def proben_offen(self) -> list[dict]:
        return [p for p in self.proben() if probe_offen(p)]

    def ki_wartet(self) -> bool:
        """Will die KI nach den Würfen weitererzählen? Nicht, wenn nur die (echte) Spielleitung etwas verlangt hat."""
        with self.lock:
            return any(n.get("proben") and n.get("ruf") != "sl" for n in self._seit_erzaehlung())

    def tisch_gewuerfelt(self) -> set[tuple]:
        """Was der Tisch seit der letzten Erzählung schon für Nebenfiguren gewürfelt hat (probe_schluessel)."""
        with self.lock:
            return {tuple(n["wurf"]["verlangt"]) for n in self._seit_erzaehlung() if (n.get("wurf") or {}).get("verlangt")}

    def aktionen_neu(self, ohne: str | None = None, geprueft: str | None = None) -> dict | None:
        """Spieler-Aktionen, die noch niemand auf Proben geprüft hat: {"bis": Kennung der jüngsten, "nur": None oder –
        wurde seit der letzten Erzählung schon einmal geprüft – die Figuren, die danach noch etwas getan haben, "taten":
        die neuen Zeilen „Figur: Text“}. `ohne`: diesen
        Würfelaufruf nicht mitzählen (er wird neu geprüft); `geprueft`: bis hier ergab eine Prüfung keine Würfe."""
        with self.lock:
            seit = [n for n in self._seit_erzaehlung() if n["id"] != ohne]
            marken = {n["bis"] for n in seit if n.get("ruf") == "ki"} | {geprueft}
            bis = next((i + 1 for i in range(len(seit) - 1, -1, -1) if seit[i]["id"] in marken), 0)
            seit = seit[bis:]
            neu = [n for n in seit if n["rolle"] == "spieler" and n.get("charakter_id") and not n.get("eingetragen")]
            return {"bis": neu[-1]["id"], "nur": {n["charakter_id"] for n in neu} if bis else None,
                    "taten": [zeile(n) for n in neu]} if neu else None

    def probe_aendern(self, pid: str, **felder) -> dict | None:
        """Geltende Probe ändern (Wert None = Feld löschen). Ergebnis: der geänderte Eintrag."""
        with self.lock:
            for n in self._seit_erzaehlung():
                p = next((p for p in n.get("proben", []) if p["id"] == pid), None)
                if p is None:
                    continue
                for k, w in felder.items():
                    if w is None:
                        p.pop(k, None)
                    else:
                        p[k] = w
                self._schreiben()
                self._protokollieren(self.protokoll.mehr_setzen, self.d["id"], n)
                return n
            return None

    # ---------------------------------------------------------------- Zustände

    def status_liste(self, ohne_antwort: str | None = None) -> list[dict]:
        """Die gemeldeten Zustände. `ohne_antwort`: so, wie sie vor dieser Antwort waren (sie wird neu erzählt)."""
        with self.lock:
            rueck = self.d["status_rueck"]
            return list(rueck["status"] if ohne_antwort and rueck and rueck["nid"] == ohne_antwort else self.d["status"])

    def status_setzen(self, neue: list[dict], nid: str | None = None, davor: list[dict] | None = None) -> list[dict]:
        """Gemeldete Zustände übernehmen; „normal“ & Co. beendet einen. `nid`: Antwort, aus der sie stammen –
        wird sie neu erzählt, gilt wieder `davor` (Standard: der jetzige Stand).
        Ergebnis: nur, was sich wirklich geändert hat."""
        geaendert = []
        with self.lock:
            self.d["status_rueck"] = {"nid": nid, "status": list(self.d["status"] if davor is None else davor)} if nid else None
            stand = {_norm(x["name"]): x for x in self.d["status"]}
            for x in neue:
                k, vorher = _norm(x["name"]), stand.get(_norm(x["name"]))
                if _norm(x["zustand"]) in STATUS_ENDE:
                    if stand.pop(k, None):
                        geaendert.append({**x, "zustand": "normal", "text": ""})
                elif not vorher or _norm(vorher["zustand"]) != _norm(x["zustand"]):
                    stand.pop(k, None)  # frisch Gemeldetes nach hinten – bei zu vielen fällt das älteste weg
                    stand[k] = x
                    geaendert.append(x)
                elif vorher["text"] != x["text"]:  # nur die Erklärung ist neu: merken, aber nicht noch einmal melden
                    stand[k] = x
            self.d["status"] = list(stand.values())[-MAX_STATUS:]
            self._schreiben()
        return geaendert

    def status_behalten(self, namen: list[str]) -> None:
        """Szenenwechsel: nur die Zustände dieser (Spieler-)Figuren gelten weiter."""
        with self.lock:
            da = {_norm(n) for n in namen}
            self.d["status"] = [x for x in self.d["status"] if _norm(x["name"]) in da]
            self.d["status_rueck"] = None
            self._schreiben()

    def offene(self) -> list[dict]:
        with self.lock:
            return list(self.d["verlauf"][self.d["zusammengefasst"]:])

    def zusammenfassung_setzen(self, text: str, bis_id: str, vorher: str) -> bool:
        """Neue Zusammenfassung, die alles bis einschließlich Eintrag `bis_id` enthält. Hat jemand die
        Zusammenfassung inzwischen von Hand geändert (≠ `vorher`), gewinnt die Hand – dann beim nächsten Mal."""
        with self.lock:
            if self.d["zusammenfassung"] != vorher:
                return False
            self.d["zusammenfassung"] = Text(6000).bereinigen(text.strip())
            i = self._offen_finden(bis_id)
            if i is not None:  # (fehlt der Eintrag, wurde der Verlauf inzwischen geleert)
                self.d["zusammengefasst"] = i + 1
            self._schreiben()
            return True

    def verlauf_leeren(self) -> None:
        with self.lock:
            self.d["verlauf"], self.d["zusammengefasst"] = [], 0
            self._schreiben()


# ---------------------------------------------------------------- Kontext für die KI

_norm = regeln.norm
STATUS_ENDE = {"", "normal", "wieder normal", "ok", "okay", "keiner", "keine", "beendet", "vorbei", "fit", "unverletzt",
               "back to normal", "none", "over", "ended", "fine", "unharmed"}


def _namen(liste: list[dict]) -> str:
    return ", ".join(x["name"] for x in liste if x["name"])


def figur_kurz(c: dict) -> str:
    w = regeln.abgeleitet(c)
    teile = [f"Stufe {c['stufe']}", f"LP {c['lp']['aktuell']}/{c['lp']['max']}"]
    if c["hintergrund"]:
        teile.insert(0, c["hintergrund"])
    attr = ", ".join(f"{kurz} {c['attribute'][k]} ({regeln.zeichen(w['mods'][k])})" for k, kurz, _ in regeln.ATTRIBUTE)
    fert = ", ".join(f"{regeln.FERTIGKEIT_NAMEN[k]} {s}" for k, s in c["fertigkeiten"].items() if s is not None)
    zeilen = [f"- {c['name']} ({'; '.join(teile)})", f"  Attribute: {attr}",
              f"  Fertigkeiten: {fert or 'keine'}; Rüstungsklasse {w['rk_nah']}/{w['rk_fern']}"]
    waffen = ", ".join(f"{x['name']} ({x['schaden'] or '?'})" for x in c["waffen"] if x["name"])
    cyber = ", ".join(x["name"] for x in c["cyberware"] if x["name"])
    vorz = ", ".join(v for v in c["vorzuege"] if v)
    schwer = ", ".join(f"{x['name']} {x['stufe']}" for x in c["schwerpunkte"] if x["name"])
    if c["ruestung"]["name"]:
        zeilen.append(f"  Rüstung: {c['ruestung']['name']}")
    zeilen.append(f"  Geld: {c['geld']}")
    for titel, wert, laenge in (("Waffen", waffen, 300), ("Griffbereit", _namen(c["griffbereit"]), 600),
                                ("Verstaut", _namen(c["verstaut"]), 600), ("Cyberware", cyber, 300), ("Vorzüge", vorz, 300),
                                ("Schwerpunkte", schwer, 300),
                                ("Laufende Wirkungen", "; ".join(
                                    f"{x['name']} ({x['solange'] or 'wirkt'}, {inventar_mod.dauer_text(x)}"
                                    + (f", danach {f}" if (f := inventar_mod.folgen_text(x)) else "") + ")"
                                    for x in c.get("wirkungen", [])), 400),
                                ("Schwere Verletzungen", c["schwere_verletzungen"], 300), ("Ziele", c["ziele"], 300)):
        if wert:  # Inventar länger – die KI soll wissen, was die Figur schon hat
            zeilen.append(f"  {titel}: {' '.join(wert.split())[:laenge]}")
    return "\n".join(zeilen)


def wurf_text(w: dict) -> str:
    """Wurf als Satz für Verlauf und KI – bewusst ohne eckige Klammern, damit das Modell ihn nicht für eine
    Steuerzeile hält und nachahmt."""
    text = f"Würfelergebnis – {w.get('charakter_name') or 'Tisch'}, {w['titel']}: {w['summe']}"
    if w.get("ziel") is not None:
        text += f" gegen {w['ziel']}"
    if w.get("erfolg") is not None:
        text += ", Erfolg" if w["erfolg"] else ", Fehlschlag"
    if w.get("schaden") and w.get("erfolg") is not False:
        text += f", Schaden {w['schaden']['summe']}"
    if w.get("grund"):
        text += f" (es ging um: {w['grund']})"
    if w.get("folge"):
        text += f" – {w['folge']}"
    return text


def zeile(e: dict) -> str:
    """Ein Verlaufseintrag als Textzeile (für die KI und für die Zusammenfassung)."""
    if e["rolle"] == "wurf":
        return e["text"]
    if e.get("eingetragen"):  # Inventar-Buchungen des Tisches – sonst bucht die KI sie gern noch einmal
        return f"(Am Tisch eingetragen – erledigt: {'; '.join(e['text'].splitlines())})"
    return f"{e['name']}: {e['text']}"


def proben_stand(e: dict) -> str:
    """Was die KI über die Proben dieses Eintrags wissen muss, das nicht schon als Würfelergebnis im Verlauf steht."""
    zeilen = []
    for p in e.get("proben", []):
        was = f"{p['charakter_name']}, {p['titel']}" + (f" ({p['grund']})" if p.get("grund") else "")
        if p.get("erledigt") == "erlassen":
            zeilen.append(f"Tisch: (Keine Probe nötig: {was})")
        elif not p.get("erledigt"):
            zeilen.append(f"Tisch: (Verlangt, aber nicht gewürfelt: {was} – lass den Ausgang offen.)")
    return "\n".join(zeilen)


def system_bauen(kampagne: dict) -> str:
    """Nur was sich selten ändert – so kann Ollama den Anfang des Prompts zwischen zwei Antworten wiederverwenden."""
    module = zusatz.aktiv(kampagne.get("module"))
    auf_englisch = kampagne.get("sprache") == "en"
    teile = [SYSTEM.format(sprache="englisch" if auf_englisch else "deutsch", schwierigkeiten=SCHWIERIGKEITEN, fertigkeiten=", ".join(n for _, n, _ in regeln.FERTIGKEITEN)), regelwerk.REGELN_KURZ.strip(),
             "## Preisliste\n" + regelwerk.preisliste()]
    if zusatz_text := zusatz.regeln_text(module):
        teile.append(zusatz_text)
    if kampagne["hintergrund"]:
        teile.append("## Kampagne und Welt\n" + kampagne["hintergrund"])
    if kampagne["zusammenfassung"]:
        teile.append("## Was bisher geschah\n" + kampagne["zusammenfassung"])
    if kampagne.get("plan"):
        teile.append("## Geheimer Plan der Spielleitung\nNur für dich – verrate ihn nie direkt. Lenke die Geschichte "
                     "behutsam in diese Richtung; was die Spielerfiguren entscheiden, hat Vorrang.\n" + kampagne["plan"])
    if auf_englisch:
        teile.append(ERZAEHLE_ENGLISCH)
    return "\n\n".join(teile)


def stand_bauen(kampagne: dict, charaktere: list[dict], szene: dict, kampf: str = "",
                erinnerungen: list[dict] = ()) -> str:
    """Was sich oft ändert (Fakten, Gedächtnis, LP, Szene, Kampf) – steht in der letzten Nachricht statt im System-Prompt."""
    teile = []
    if kampagne["fakten"]:
        teile.append("## Wichtige Fakten\n" + "\n".join(f"- {f}" for f in kampagne["fakten"]))
    if erinnerungen:
        teile.append("## Gedächtnis (passt zur aktuellen Lage – halte dich daran)\n"
                     + "\n".join(map(gedaechtnis_mod.erinnerung_text, erinnerungen)))
    module = zusatz.aktiv(kampagne.get("module"))
    if "hitze" in module and (hitze := kampagne.get("hitze", 0)):  # bei 0 lässt man die Gruppe in Ruhe – kein Text nötig
        teile.append(f"## Hitze der Gruppe\n{hitze} – {zusatz.hitze_text(hitze)}")
    if charaktere:
        teile.append("## Spielerfiguren\n" + "\n".join(figur_kurz(c) for c in charaktere))
    if kampagne.get("status"):
        teile.append("## Zustand\n" + "\n".join(f"- {x['name']}: {x['zustand']}" + (f" ({x['text']})" if x["text"] else "")
                                                for x in kampagne["status"]))
    if szene.get("titel") or szene.get("untertitel"):
        teile.append(f"## Aktuelle Szene\n{szene.get('titel', '')} – {szene.get('untertitel', '')}".strip(" –"))
    if kampf:
        teile.append(kampf)
    return "\n\n".join(teile)


def nachrichten_bauen(kampagne: dict, offene: list[dict], charaktere: list[dict], szene: dict,
                      kampf: str = "", gedaechtnis: list[dict] = ()) -> list[dict]:
    """Chat für Ollama: System + offene Einträge in ihrer Reihenfolge + aktueller Stand in der letzten Nachricht.
    Spieler-Zeilen und Würfe hintereinander werden zu einer Nachricht der Gruppe zusammengefasst."""
    chat = [{"role": "system", "content": system_bauen(kampagne)}]
    for e in offene:
        if e.get("schreibt"):
            continue
        if e.get("ruf"):  # Würfelaufruf: die Ergebnisse stehen als eigene Einträge dahinter – hier nur, was fehlt
            if text := proben_stand(e):
                if chat[-1]["role"] == "user":
                    chat[-1]["content"] += "\n" + text
                else:
                    chat.append({"role": "user", "content": text})
        elif e["rolle"] == "spielleitung":
            funde = "; ".join(f"{f['name']} – " + (f"genommen von {f['genommen']}" if f["genommen"] else "liegt noch da")
                              for f in e.get("funde", []))
            chat.append({"role": "assistant", "content": anzeigetext(e["text"]) + (f"\n\n(Fundstücke: {funde})" if funde else "")})
        elif e.get("eingetragen") and chat[-1]["role"] == "assistant":  # gehört zur eigenen Antwort – so erkennt die
            chat[-1]["content"] += "\n\n" + zeile(e)                     # KI sie als erledigt und bucht nicht doppelt
        elif chat[-1]["role"] == "user":
            chat[-1]["content"] += "\n" + zeile(e)
        else:
            chat.append({"role": "user", "content": zeile(e)})
    if chat[-1]["role"] != "user":
        chat.append({"role": "user", "content": "Tisch: (Die Gruppe wartet – erzähle weiter.)" if len(chat) > 1
                     else "Tisch: Beginne das Abenteuer mit einer stimmungsvollen Eröffnungsszene."})
    lage = [szene.get("titel", ""), szene.get("untertitel", "")] + [e["text"] for e in offene[-LAGE:] if not e.get("schreibt")]
    erinnerungen = gedaechtnis_mod.erinnern(list(gedaechtnis), "\n".join(lage))
    stand = stand_bauen(kampagne, charaktere, szene, kampf, erinnerungen)
    if stand:
        chat[-1]["content"] = f"{stand}\n\n## Neu seit deiner letzten Antwort\n{chat[-1]['content']}"
    if kampagne.get("regie", "").strip():
        chat[-1]["content"] += ("\n\n## Regieanweisung der echten Spielleitung (geheim)\nSetze sie in dieser Antwort "
                                "um, ohne sie zu erwähnen:\n" + kampagne["regie"])
    if kampagne.get("sprache") == "en":  # noch einmal ganz am Ende – sonst zieht der deutsche Verlauf die KI mit
        chat[-1]["content"] += "\n\n" + ERINNERE_ENGLISCH
    return chat


# ---------------------------------------------------------------- Antwort auswerten

# die Gedächtnis-Arten (NSC, ORT, …, ENTSCHEIDUNG) kommen aus gedaechtnis.TYPEN
# Hinter der Klammer darf noch eine Erklärung in runden Klammern stehen – manche Modelle hängen sie trotz Verbot an
# Auf Englisch erzählend übersetzt die KI (oder die Spielleitung im Entwurf) die Kennwörter gelegentlich mit
KENNWORT_EN = {"CHECK": "PROBE", "SAVE": "RETTUNG", "ROLL": "WURF", "FACT": "FAKT", "NPC": "NSC", "PLACE": "ORT", "LOCATION": "ORT",
               "FACTION": "FRAKTION", "THREAD": "FADEN", "DECISION": "ENTSCHEIDUNG", "RESOLVED": "ERLEDIGT", "SCENE": "SZENE",
               "ENEMY": "GEGNER", "ATTACK": "ANGRIFF", "DAMAGE": "SCHADEN", "COMBAT": "KAMPF", "ITEM": "GEGENSTAND",
               "GIVE": "ABGEBEN", "MONEY": "GELD", "FIND": "FUND", "LOOT": "FUND", "USE": "BENUTZEN", "HEAT": "HITZE"}
STEUERZEILE = re.compile(r"^[ \t>*_-]*\[\s*(PROBE|RETTUNG|WURF|STATUS|FAKT|" + "|".join([*map(str.upper, gedaechtnis_mod.TYPEN), *KENNWORT_EN])
                         + r"|ERLEDIGT|SZENE|GEGNER|ANGRIFF|SCHADEN|KAMPF|GEGENSTAND|ABGEBEN|GELD|FUND|BENUTZEN|HITZE)\b\s*:?\s*(.*?)\s*\][ \t*_]*(?:\(([^\n]*)\))?[ \t*_]*$", re.I | re.M)
WURFZEILE = re.compile(r"^[ \t>*_-]*(\[\s*Wurf\b|Würfelergebnis – |(?:Dice|Roll) results?\s*[–:-])[^\n]*$", re.I | re.M)  # Echo der Würfe
HALBE_STEUERZEILE = re.compile(r"\n?[ \t>*_-]*\[[^\]\n]*$")  # beim Streaming: „[PRO…“ am Ende
# Markdown-Überschriften: die Erzählung braucht keine – Modelle geben aber gern unsere Kontext-Köpfe mit aus („## Kampf“)
# „## Kampf“, „##Kampf“ – aber nicht „#3“ oder ein Hashtag wie „#Widerstand“
UEBERSCHRIFT = re.compile(r"^[ \t]*(?:#{1,6}[ \t]|#{2,6}(?=[^\W\d_])).*$", re.M)

# Kommentare der KI an den Tisch („(Tisch, die Faktenliste …)“) und nachgeplapperte Notizen – immer am Zeilenanfang
KOMMENTAR = re.compile(r"^[ \t>*_]*[(\[][ \t*_]*(?:(?:Tisch|Table)[ \t*_]*[,:]|(?:Hinweis|Anmerkung|Note|GM note)[ \t*_]*:|Note[ \t]+(?:to|for)[ \t]+the[ \t]+(?:table|GM|game master)[ \t*_]*:|(?:Hinweis|Anmerkung|Notiz|Frage)[ \t]+(?:an|für)[ \t]+"
                       r"(?:den[ \t]+Tisch|die[ \t]+Spielleitung)[ \t*_]*:|Am Tisch eingetragen\b)[ \t*_]*", re.I | re.M)
HALBER_KOMMENTAR = re.compile(r"^[ \t>*_]*\([^)\n]{0,45}\Z", re.M)  # beim Streaming: könnte noch einer werden

# Wörter, die Modelle gern statt unserer Fertigkeitsnamen benutzen
FERTIGKEIT_SYNONYME = {
    "hacken": "programmieren", "hacking": "programmieren", "computer": "programmieren", "technik": "reparieren",
    "sprechen": "reden", "ueberreden": "reden", "ueberzeugen": "reden", "taeuschen": "reden", "luegen": "reden",
    "einschuechtern": "fuehren", "wahrnehmung": "bemerken", "aufmerksamkeit": "bemerken", "suchen": "bemerken",
    "athletik": "kraftakt", "sport": "kraftakt", "klettern": "kraftakt", "staerke": "kraftakt",
    "heimlichkeit": "schleichen", "verstecken": "schleichen", "schusswaffen": "schiessen",
    "medizin": "heilen", "erste hilfe": "heilen", "verbinden": "heilen", "netzwerk": "kontakte", "darbieten": "auftreten",
    "verhandeln": "handeln", "feilschen": "handeln", "faust": "faustkampf", "raufen": "faustkampf",
} | {_norm(en): k for k, en in englisch.FERTIGKEITEN.items()}
RETTUNG_SYNONYME = {"koerper": "koerper", "physisch": "koerper", "zaehigkeit": "koerper", "ausweichen": "ausweichen",
                    "reflexe": "ausweichen", "geist": "geist", "mental": "geist", "wille": "geist",
                    "glueck": "glueck", "zufall": "glueck",
                    "physical": "koerper", "evasion": "ausweichen", "luck": "glueck"}
FERTIGKEIT_NORM = {k: _norm(titel) for k, titel in regeln.FERTIGKEIT_NAMEN.items()}


def ohne_denken(roh: str) -> str:
    """Denk-Abschnitte entfernen – auch einen nicht geschlossenen (abgebrochene Antwort)."""
    return re.sub(r"<think>.*?(</think>|$)", "", roh, flags=re.S)


def ohne_kommentare(text: str) -> tuple[str, str]:
    """Kommentare an den Tisch herausnehmen – bis zu ihrer schließenden Klammer, höchstens bis zum Ende des Absatzes.
    → (Rest, Inhalt des ersten Kommentars)"""
    inhalt = ""
    while m := KOMMENTAR.search(text):
        absatz = text.find("\n\n", m.end())
        absatz = innen = ende = len(text) if absatz < 0 else absatz
        tiefe = 1
        for i in range(m.end(), absatz):
            tiefe += (text[i] in "([") - (text[i] in ")]")
            if not tiefe:
                innen, ende = i, i + 1
                break
        inhalt = inhalt or text[m.end():innen].strip()
        text = text[:m.start()] + text[ende:].lstrip(" \t*_")
    return text, inhalt


def anzeigetext(roh: str, streaming: bool = False) -> str:
    """Erzähltext ohne Steuerzeilen, Würfel-Echo, Kommentare an den Tisch und Markdown-Sternchen – die einzige Stelle,
    die das Format kennt. Beim Streaming fällt außerdem weg, was am Ende erst halb geschrieben ist („[…“, „(Tis…“)."""
    text = ohne_denken(roh)
    text = UEBERSCHRIFT.sub("", WURFZEILE.sub("", STEUERZEILE.sub("", text)))
    if streaming:
        text = HALBER_KOMMENTAR.sub("", HALBE_STEUERZEILE.sub("", text))
    text, kommentar = ohne_kommentare(text)
    if not streaming and not text.strip():
        text = kommentar  # die ganze Antwort steckte in der Klammer: lieber zeigen als eine leere Antwort
    text = re.sub(r"\*\*?", "", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def figur_finden(name: str, charaktere: list[dict]) -> dict | None:
    n = _norm(name)
    if not n:
        return None
    for c in charaktere:
        cn = _norm(c["name"])
        if not cn:  # namenlose Figur passt sonst auf alles
            continue
        if n == cn or n in cn.split() or (len(n) > 3 and (n in cn or cn in n)):
            return c
    return None


def fertigkeit_finden(name: str) -> str | None:
    n = _norm(name)
    for k, titel in FERTIGKEIT_NORM.items():
        if n in (k, titel):
            return k
    if n in FERTIGKEIT_SYNONYME:
        return FERTIGKEIT_SYNONYME[n]
    for k, titel in FERTIGKEIT_NORM.items():  # „Schleichen (GES)“, „Programmierung“ …
        if len(n) >= 5 and (titel.startswith(n[:5]) or n.startswith(titel[:5])):
            return k
    return None


def aufforderung(proben: list[dict], sprache: str = "de") -> str:
    """Würfelaufforderung zum Lesen und Hören, z. B. „Kira, würfle auf Schleichen gegen 8.“"""
    if sprache == "en":
        en = meldungen_en.englisch_text
        was = {"probe": lambda p: f"roll {en(p['titel'])} against {p['ziel']}.",
               "rettung": lambda p: f"make a saving throw: {englisch.RETTUNGSWUERFE[p['rettung']]}.",
               "frei": lambda p: f"roll {en(p['formel'])}" + (f" for {p['grund']}." if p.get("grund") else ".")}
    else:
        was = {"probe": lambda p: f"würfle auf {p['titel']} gegen {p['ziel']}.",
               "rettung": lambda p: f"würfle einen Rettungswurf: {p['titel']}.",
               "frei": lambda p: f"würfle {p['formel']}" + (f" für {p['grund']}." if p.get("grund") else ".")}
    return " ".join(f"{p['charakter_name']}, {was[p['art']](p)}" for p in proben)


def status_ansage(neue: list[dict], sprache: str = "de") -> str:
    normal = "back to normal" if sprache == "en" else "wieder normal"
    return " ".join(f"{x['name']}: {normal if x['zustand'] == 'normal' else x['zustand']}." for x in neue)


ALLE_FIGUREN = {"alle", "gruppe", "die gruppe", "jeder", "alle figuren", "all", "everyone", "group", "the group", "party"}
SCHWIERIGKEIT = (6, 16)  # 6 einfach … 14 fast unmöglich; mehr nur, wenn es weit hergeholt ist


def probe_bauen(art: str, figur: dict | str, was: str = "", ziel=None, umstaende: int = 0, grund: str = "",
                attribut: str = "", zielschuss: bool = False, formel: str = "") -> dict | None:
    """Eine verlangte Probe, fertig für den Würfelknopf. `figur`: Bogen oder Name einer Nebenfigur; `was`: Fertigkeit
    bzw. Rettungswurf, so wie Mensch oder KI sie nennen („Schießen (GES)“, „Ausweichen“). None: nicht zu gebrauchen."""
    c = figur if isinstance(figur, dict) else None
    klammer = " ".join(re.findall(r"\(([^)]*)\)", was))
    was = " ".join(re.sub(r"\([^)]*\)", " ", was).split())[:60]
    attribut = next(iter(regeln.attribute_aus(attribut) or regeln.attribute_aus(klammer)), "")
    grenze = regeln.UMSTAENDE_HOECHSTENS
    p = {"id": secrets.token_hex(4), "art": art, "charakter_id": c["id"] if c else None,
         "charakter_name": c["name"] if c else str(figur)[:60], "umstaende": max(-grenze, min(grenze, umstaende)),
         "grund": " ".join(grund.split()).strip(" .")[:160]}
    if art == "frei":
        formel = formel.strip()[:12]
        try:
            regeln.formel_lesen(formel)
        except ValueError:
            return None
        return {**p, "formel": formel, "titel": formel, "umstaende": 0}
    fertigkeit = fertigkeit_finden(was) if art == "probe" else None
    rettung = RETTUNG_SYNONYME.get((_norm(was).split() or [""])[0])
    if fertigkeit:
        ziel = ziel if isinstance(ziel, int) and ziel > 0 else 8
        p |= {"fertigkeit": fertigkeit, "titel": regeln.FERTIGKEIT_NAMEN[fertigkeit],
              "attribut": regeln.probe_attribut(fertigkeit, attribut),
              "ziel": max(SCHWIERIGKEIT[0], min(SCHWIERIGKEIT[1], ziel)),
              "zielschuss": fertigkeit == "schiessen" and (zielschuss or "zielschuss" in _norm(klammer))}
        if c:
            anzahl, warum = regeln.probe_wuerfel(c, fertigkeit, p["zielschuss"])
            p |= {"zuschlaege": [{"name": n, "wert": w} for n, w in
                                 regeln.probe_zuschlaege(c, p["attribut"], fertigkeit, p["umstaende"]) if w],
                  "hinweis": regeln.wuerfel_hinweis(anzahl, warum)}
    elif rettung:  # auch „Probe auf Ausweichen“ – das ist nach dem Regelwerk ein Rettungswurf
        p |= {"art": "rettung", "rettung": rettung, "titel": regeln.RETTUNG_NAMEN[rettung],
              "ziel": regeln.abgeleitet(c)["rettung"][rettung] if c else regeln.NSC_RETTUNG,
              "zuschlaege": [{"name": "Umstände", "wert": p["umstaende"]}] if p["umstaende"] else []}
    else:
        return None
    return p


def proben_bauen(art: str, name: str, charaktere: list[dict], was: str = "", **mehr) -> list[dict]:
    """Wie probe_bauen, aber die Figur kommt als Name: Spielerfigur, „Gruppe“ (alle) oder Nebenfigur."""
    c = figur_finden(name, charaktere)
    if c is None and not name.strip():
        c = charaktere[0] if len(charaktere) == 1 else None
        if c is None:
            return []
    figuren = [c] if c else charaktere if _norm(name) in ALLE_FIGUREN else [name.strip()]
    proben = [p for f in figuren if (p := probe_bauen(art, f, was, **mehr))]
    if not proben:
        log.warning("Verlangte Probe nicht verstanden: %s %s %s", art, name, was)
    return proben


def probe_als_zeile(p: dict) -> str:
    """Die Probe als Steuerzeile – so kann die Spielleitung sie im Freigabe-Modus lesen und ändern."""
    umstaende = regeln.zeichen(p["umstaende"])
    if p["art"] == "rettung":
        return f"[RETTUNG {p['charakter_name']} | {p['titel']} | {umstaende} | {p['grund']}]"
    if p["art"] == "frei":
        return f"[WURF {p['charakter_name']} | {p['formel']} | {p['grund']}]"
    kurz = next((x[1] for x in regeln.ATTRIBUTE if x[0] == p["attribut"]), "")
    return (f"[PROBE {p['charakter_name']} | {p['titel']} ({kurz}{', Zielschuss' if p['zielschuss'] else ''}) | {p['ziel']} "
            f"| {umstaende} | {p['grund']}]")


def pruefung_auswerten(roh: str, charaktere: list[dict], nur: set[str] | None = None) -> list[dict]:
    """Antwort der KI auf PRUEFEN → verlangte Proben, höchstens eine je Figur (ValueError: kein brauchbares JSON).
    `nur`: Fertigkeitsproben nur für diese Spielerfiguren – die übrigen sind schon geprüft."""
    daten = json_aus_text(ohne_denken(roh))
    if not isinstance(daten.get("aktionen"), list):
        raise ValueError("Liste „aktionen“ fehlt.")
    zahl = lambda x: int(x) if isinstance(x, (int, float)) else 0
    proben: list[dict] = []
    for a in daten["aktionen"]:
        if not isinstance(a, dict) or a.get("wurf") not in ("probe", "rettung"):
            continue
        text = {k: str(a.get(k) or "") for k in ("figur", "fertigkeit", "attribut", "rettung", "grund", "aktion")}
        art = a["wurf"]
        for p in proben_bauen(art, text["figur"], charaktere, text["rettung" if art == "rettung" else "fertigkeit"]
                              or text["rettung"], ziel=zahl(a.get("schwierigkeit")), umstaende=zahl(a.get("umstaende")),
                              grund=text["grund"] or text["aktion"], attribut=text["attribut"],
                              zielschuss=a.get("zielschuss") is True):
            wer = p["charakter_id"] or _norm(p["charakter_name"])
            doppelt = any((x["charakter_id"] or _norm(x["charakter_name"])) == wer for x in proben)
            if not doppelt and not (nur is not None and p["charakter_id"] and p["art"] == "probe"
                                    and p["charakter_id"] not in nur):
                proben.append(p)
    return proben


def probe_schluessel(p: dict) -> tuple:
    """Wer würfelt worauf – daran erkennt der Tisch dieselbe Probe wieder (freie Würfe auch am Anlass)."""
    was = p.get("fertigkeit") or p.get("rettung") or f"{p.get('formel')} {_norm(p.get('grund') or '')}"
    return p["art"], p["charakter_id"] or _norm(p["charakter_name"]), was


def ohne_wiederholung(proben: list[dict], vorige: list[dict]) -> list[dict]:
    """Proben weglassen, die seit der vorigen Erzählung schon verlangt wurden (`vorige`) und gewürfelt sind –
    Sicherheitsnetz, falls das Modell trotz Hinweis noch einmal dasselbe anfordert."""
    erledigt = {probe_schluessel(p) for p in vorige if p.get("erledigt")}
    return [p for p in proben if probe_schluessel(p) not in erledigt]


def _zahl(text: str, standard: int) -> int:
    m = re.search(r"[-+]?\d+", text)
    return int(m.group()) if m else standard


_EINHEIT_EN = re.compile(r"\((\d+) (piece|pc|charge|dose|round)s?\)", re.I)
_EINHEIT_DE = {"piece": "Stück", "pc": "Stück", "charge": "Ladungen", "dose": "Dosen", "round": "Schuss"}


def _gegenstand(name: str) -> str:
    """Name eines Gegenstands aus einer Steuerzeile, Anzahl auf Deutsch wie im Bogen („Medkit (2 charges)“)."""
    return _EINHEIT_EN.sub(lambda m: f"({m[1]} {_EINHEIT_DE[m[2].lower()]})", name)[:120]


def auswerten(roh: str, charaktere: list[dict]) -> dict:
    """Trennt Erzähltext und Steuerzeilen. Ergebnis: text, proben, status, fakten, szene, kampf, inventar (Befehle für
    den Tisch), funde und gedaechtnis (Einträge fürs Langzeitgedächtnis)."""
    proben, fakten, szene, kampf, inventar, funde, gedaechtnis, status = [], [], None, [], [], [], [], []
    for art, inhalt, zusatztext in STEUERZEILE.findall(ohne_denken(roh)):
        teile = [t.strip() for t in inhalt.split("|")] + [""] * 5
        figur, zweites, drittes = teile[:3]
        art = KENNWORT_EN.get(art.upper(), art.upper())
        if art == "GEGNER" and figur:
            kampf.append({"befehl": "gegner", "name": figur[:60], "lp": _zahl(zweites, 6), "rk": _zahl(drittes, 12),
                          "angriff": _zahl(teile[3], 1), "schaden": teile[4][:20] or "1W6"})
        elif art == "ANGRIFF" and figur:
            kampf.append({"befehl": "angriff", "gegner": figur, "figur": zweites})
        elif art == "SCHADEN" and figur:
            kampf.append({"befehl": "schaden", "figur": figur, "formel": zweites or "1W6"})
        elif art == "KAMPF" and _norm(inhalt).startswith(("ende", "end", "over")):
            kampf.append({"befehl": "ende"})
        elif art == "GEGENSTAND" and figur and zweites:
            inventar.append({"befehl": "nehmen", "figur": figur, "name": _gegenstand(zweites),
                             "ort": "griffbereit" if _norm(drittes).startswith(("griff", "read")) else "verstaut"})
        elif art == "FUND" and inhalt.strip() and len(funde) < 12:
            fund = _gegenstand(" ".join(inhalt.replace("|", " ").split()))
            k = regelwerk.finden(fund)
            funde.append({"id": secrets.token_hex(4), "name": inventar_mod.katalog_name(k, fund) if k else fund,
                          "typ": k["typ"] if k else "", "genommen": ""})
        elif art == "BENUTZEN" and figur and zweites:
            inventar.append({"befehl": "benutzen", "figur": figur, "name": _gegenstand(zweites), "ziel": drittes or figur})
        elif art == "ABGEBEN" and figur and zweites:
            inventar.append({"befehl": "abgeben", "figur": figur, "name": _gegenstand(zweites)})
        elif art == "GELD" and figur and (m := re.search(r"([+\-−]?)\s*\$?\s*(\d+(?:[.,]\d{3})*)", zweites)):
            betrag = int(re.sub(r"[.,]", "", m.group(2))[:9])  # erste Zahl, Tausenderpunkte (oder -kommas) weg; Vorzeichen direkt davor
            inventar.append({"befehl": "geld", "figur": figur, "betrag": -betrag if m.group(1) in ("-", "−") else betrag})
        elif art == "HITZE" and (m := re.match(r"\s*([+\-−]?)\s*(\d{1,2})\b", figur)):  # Zahl am Anfang
            inventar.append({"befehl": "hitze", "figur": "", "um": -int(m.group(2)) if m.group(1) in ("-", "−") else int(m.group(2)),
                             "grund": zweites[:120]})
        elif art == "FAKT" and inhalt.strip():
            fakten.append(inhalt)
        elif art.lower() in gedaechtnis_mod.TYPEN and figur and len(gedaechtnis) < MAX_GEDAECHTNIS:
            name, text = figur, " | ".join(t for t in teile[1:] if t)
            if "|" not in inhalt and (m := re.match(r"(.+?)\s*(?::|\s[–—-]\s)\s*(.+)", figur)):
                name, text = m.groups()  # „|“ vergessen („[NSC Mama Vargas: Fixerin]“) – sonst würde alles zum Namen
            gedaechtnis.append({"typ": art.lower(), "name": name, "text": text})
        elif art == "ERLEDIGT" and figur and len(gedaechtnis) < MAX_GEDAECHTNIS:
            gedaechtnis.append({"typ": "erledigt", "name": figur})
        elif art == "SZENE":
            szene = {"titel": figur[:120], "untertitel": zweites[:120]}
        elif art in ("PROBE", "RETTUNG"):
            if art == "PROBE":
                umstaende, grund, mehr = teile[3], teile[4], {"ziel": _zahl(drittes, 8)}
            else:
                umstaende, grund, mehr = drittes, teile[3], {}
            proben += proben_bauen(art.lower(), figur, charaktere, zweites, umstaende=_zahl(umstaende.replace("−", "-"), 0),
                                   grund=grund or zusatztext, **mehr)
        elif art == "WURF" and figur and zweites:
            proben += proben_bauen("frei", figur, charaktere, formel=zweites, grund=drittes or zusatztext)
        elif art == "STATUS" and figur and len(status) < MAX_STATUS:
            c = figur_finden(figur, charaktere)
            status.append({"name": c["name"] if c else figur[:60], "zustand": zweites[:60],
                           "text": " ".join(" ".join(teile[2:]).split() or zusatztext.split())[:160]})
    inventar = [b for i, b in enumerate(inventar) if not i or b != inventar[i - 1]]  # direkt wiederholte Zeile
    return {"text": anzeigetext(roh), "proben": proben, "fakten": fakten, "szene": szene, "kampf": kampf,
            "inventar": inventar, "funde": funde, "gedaechtnis": gedaechtnis, "status": status}


def zuletzt_gebucht(offene: list[dict]) -> list[dict]:
    """Inventar-Befehle, die der Tisch seit der vorigen Antwort eingetragen hat (aus allen Tisch-Zeilen dazwischen –
    auch Knopfdrücke wie „Mitnehmen“ oder „Benutzen“)."""
    befehle: list[dict] = []
    for e in reversed(offene):
        if ist_erzaehlung(e):
            break
        if e.get("eingetragen"):
            befehle = e.get("befehle", []) + befehle
    return befehle


# ---------------------------------------------------------------- Ablauf

class Spielleiter:
    """Führt eine Antwort nach der anderen aus (nie zwei gleichzeitig) und meldet alles live an den Tisch."""

    def __init__(self, kampagne: Kampagne, speicher, llm: Sprachmodell, senden: Callable[[dict], Awaitable[None]],
                 kampf_stand: Callable[[], str] = lambda: "",
                 kampf_befehle: Callable[[list[dict]], Awaitable[None]] | None = None, vorleser=None,
                 szene_wechseln: Callable[[str, str], Awaitable[dict]] | None = None,
                 inventar_befehle: Callable[[list[dict]], Awaitable[None]] | None = None,
                 beim_start: Callable[[], Awaitable[None]] | None = None, freigabe: Callable[[], bool] = lambda: False,
                 kampf_lage: Callable[[], str] | None = None, spielerfigur: Callable[[dict], bool] = lambda c: True,
                 wurf_melden: Callable[[dict], Awaitable[None]] | None = None, wartet: Callable[[], bool] | None = None,
                 nach_lauf: Callable[[], None] | None = None):
        """`kampf_stand`: Kampfstand als Text für die Erzählung, `kampf_lage`: derselbe nur zum Nachsehen (Probenprüfung);
        `spielerfigur`: würfelt ein Spieler für diese Figur? sonst der Tisch; `wurf_melden`: Wurf des Tisches
        veröffentlichen; `wartet`: muss noch jemand würfeln, der auch da ist? `nach_lauf`: nach jeder gelungenen Antwort
        oder Prüfung und wenn noch eine gewünscht ist – entscheidet, ob es gleich weitergeht; `kampf_befehle`: führt Kampf-Steuerzeilen am Tisch aus;
        `vorleser`: vertont fertige Absätze (stimme.Vorleser); `szene_wechseln`: Szene setzen + verteilen (+ Szenenbild) – ohne: nur setzen und verteilen;
        `beim_start`: läuft, sobald eine Antwort beginnt (neue Gruppenrunde); `freigabe`: True = jede Antwort erst der
        Spielleitung als Entwurf zeigen und auf ihre Entscheidung warten."""
        self.kampagne, self.speicher, self.llm, self.senden = kampagne, speicher, llm, senden
        self.kampf_stand, self.kampf_befehle, self.vorleser = kampf_stand, kampf_befehle, vorleser
        self.szene_wechseln = szene_wechseln or self._szene_setzen
        self.inventar_befehle = inventar_befehle  # trägt [GEGENSTAND]/[ABGEBEN]/[GELD] in die Bögen ein
        self.beim_start, self.freigabe = beim_start, freigabe
        self.kampf_lage, self.spielerfigur = kampf_lage or kampf_stand, spielerfigur
        self.wurf_melden = wurf_melden or self.wurf_eingegangen
        self.wartet, self.nach_lauf = wartet or (lambda: bool(kampagne.proben_offen())), nach_lauf or self._nachlauf
        self.entwurf: dict | None = None  # Antwort, die auf die Freigabe der Spielleitung wartet
        self._entscheidung: asyncio.Future | None = None
        self.status = "bereit"
        self._aufgabe: asyncio.Task | None = None
        self._geprueft: str | None = None  # letzte Aktion, deren Prüfung keine Würfe ergab – bricht die Erzählung ab, nicht noch einmal prüfen
        self._nochmal = False  # jemand will (noch) eine Antwort – nach der laufenden bzw. nach den Würfen

    @property
    def beschaeftigt(self) -> bool:
        return self._aufgabe is not None and not self._aufgabe.done()

    async def _status(self, status: str) -> None:
        self.status = status
        await self.senden({"typ": "sl_status", "status": status, "modell": self.llm.name})

    def antworten(self, neu: bool = False, warteschlange: bool = False, ohne_pruefung: bool = False) -> None:
        """Antwort starten – davor werden neue Aktionen auf Proben geprüft (`ohne_pruefung`: gleich erzählen). Mit `warteschlange` wird, falls gerade geschrieben wird, direkt danach noch einmal
        geantwortet (z. B. wenn ein Spieler während der Erzählung etwas schreibt)."""
        if self.beschaeftigt:
            if warteschlange and not neu:
                self._nochmal = True
                return
            raise Beschaeftigt
        alt = self.kampagne.letzte_spielleitung() if neu else None
        if neu and not alt:  # sonst würde stillschweigend eine zusätzliche Antwort angehängt
            raise Ungueltig("Neu erzählen geht nur, solange nach der letzten Antwort noch niemand geschrieben "
                            "oder gewürfelt hat.")
        self._nochmal = False  # diese Antwort ist die gewünschte
        self._aufgabe = asyncio.create_task(self._lauf(alt, pruefen=not ohne_pruefung))

    def vormerken(self) -> None:
        """Jemand will eine Antwort, aber erst wird gewürfelt – danach kommt sie von selbst."""
        self._nochmal = True

    @property
    def vorgemerkt(self) -> bool:
        return self._nochmal

    def abbrechen(self) -> None:
        self._nochmal = False
        if self.beschaeftigt:
            self._aufgabe.cancel()

    def entscheiden(self, aktion: str, roh: str | None = None) -> None:
        """Entscheidung der Spielleitung über den Entwurf: "senden" (mit `roh`: ihre bearbeitete Fassung, Steuerzeilen
        inklusive), "neu" (verwerfen und neu schreiben lassen) oder "verwerfen"."""
        if self._entscheidung is None or self._entscheidung.done():
            raise Ungueltig("Es wartet gerade kein Entwurf.")
        if aktion not in ("senden", "neu", "verwerfen"):
            raise Ungueltig("Unbekannte Entscheidung.")
        text = Text(8000).bereinigen(roh).strip() if isinstance(roh, str) else self.entwurf["roh"]
        if aktion == "senden" and not text:
            raise Ungueltig("Der Text ist leer – dann lieber verwerfen.")
        self._entscheidung.set_result((aktion, text))

    def freigabe_beendet(self) -> None:
        """Die Spielleitung prüft nicht mehr: ein wartender Entwurf geht so raus, statt den Tisch zu blockieren."""
        if self.entwurf and not self._entscheidung.done():
            self._entscheidung.set_result(("senden", self.entwurf["roh"]))

    async def _freigabe_abwarten(self, nid: str, roh: str, **mehr) -> tuple[str, str]:
        """Entwurf der Spielleitung zeigen und auf ihre Entscheidung warten → (aktion, text)."""
        self.entwurf = {"id": nid, "roh": ohne_denken(roh).strip(), "fertig": True, **mehr}
        self._entscheidung = asyncio.get_running_loop().create_future()
        await self.senden({"typ": "sl_entwurf", **self.entwurf})
        await self._status("wartet auf Freigabe")
        try:
            return await self._entscheidung
        finally:
            self.entwurf = self._entscheidung = None
            await self.senden({"typ": "sl_entwurf_weg", "id": nid})

    def _nachlauf(self) -> None:
        if self._nochmal and not self.beschaeftigt and not self.wartet():
            self.antworten()

    async def wurf_eingegangen(self, wurf: dict) -> None:
        """Würfe gehören zur Erzählung, sobald sie begonnen hat."""
        if self.kampagne.begonnen():
            e = self.kampagne.anhaengen("wurf", wurf.get("charakter_name") or "Tisch", wurf_text(wurf), wurf=wurf)
            await self.senden({"typ": "erzaehlung", "nachricht": e})

    # ---------------------------------------------------------------- Proben

    async def proben_senden(self) -> None:
        """Welche Proben gerade gelten – danach richten sich alle Würfelknöpfe."""
        await self.senden({"typ": "proben", "proben": self.kampagne.proben()})

    async def probe_aendern(self, pid: str, **felder) -> None:
        if self.kampagne.probe_aendern(pid, **felder):
            await self.proben_senden()

    async def proben_verlangen(self, proben: list[dict], ruf: str, text: str = "", **mehr) -> None:
        """Würfelaufruf an den Tisch: im Verlauf, als Knöpfe und vorgelesen. `ruf`: "ki" oder "sl" (echte
        Spielleitung). Für Nebenfiguren (und Figuren der Spielleitung) würfelt der Tisch sofort."""
        spieler = [p for p in proben if self._spieler_wuerfelt(p)]
        if spieler:
            if not text:  # im Verlauf sieht sie jeder in seiner Sprache
                text, mehr["en"] = aufforderung(spieler), aufforderung(spieler, "en")
            n = self.kampagne.anhaengen("spielleitung", "Spielleitung", text, proben=spieler, ruf=ruf, **mehr)
            await self.senden({"typ": "sl_nachricht", "nachricht": n})
            await self.proben_senden()
            if self.vorleser:
                self.vorleser.absatz(n["id"], 0, aufforderung(spieler, self.kampagne.sprache))
        await self._tisch_wuerfelt(proben)

    def _spieler_wuerfelt(self, p: dict) -> bool:
        c = self.speicher.holen(p["charakter_id"]) if p["charakter_id"] else None
        return c is not None and self.spielerfigur(c)

    async def _tisch_wuerfelt(self, proben: list[dict]) -> None:
        for p in proben:
            if not self._spieler_wuerfelt(p):
                wurf = regeln.wurf_verlangt(self.speicher.holen(p["charakter_id"] or ""), p)
                await self.wurf_melden({**wurf, "verlangt": list(probe_schluessel(p))})

    async def _pruefen(self, neu: dict, ohne: str | None = None) -> list[dict]:
        """Die KI alle neuen Aktionen (`neu`: aktionen_neu) zusammen prüfen lassen: Wer muss worauf würfeln? `ohne`:
        Würfelaufruf, der gerade neu geprüft wird."""
        nur = neu["nur"]
        charaktere, kopf = self.speicher.liste(), self.kampagne.kopf() | {"regie": ""}
        offene = [n for n in self.kampagne.offene() if n["id"] != ohne]
        chat = nachrichten_bauen(kopf, offene, charaktere, dict(self.speicher.szene), self.kampf_lage(),
                                 self.kampagne.gedaechtnis_liste())
        hinweise = [f"- {c['name']} ({regeln.FERTIGKEIT_NAMEN[h['fertigkeit']]}): {h['text']}"
                    for c in charaktere for h in regeln.probe_hinweise(c)["eigen"]]
        hinweise += [f"- {regeln.FERTIGKEIT_NAMEN[h['fertigkeit']]}: {h['text']}"
                     for c in charaktere for h in regeln.probe_hinweise(c)["patient"]]
        if hinweise:
            chat[-1]["content"] += "\n\n## Boni, die nur in passender Lage zählen (bei umstaende mitrechnen)\n" + "\n".join(hinweise)
        chat[-1]["content"] += "\n\n" + PRUEFEN + zusatz.pruefen_text(self.kampagne.module)
        # ausdrücklich nennen: Nach einigen Runden prüft das Modell sonst gern die Tat von vorhin noch einmal
        chat[-1]["content"] += ("\n## Diese Taten prüfst du jetzt – nur sie, jede genau so, wie sie hier steht. Alles davor ist "
                                "erledigt.\n" + "\n".join(f"- {t}" for t in neu["taten"]))
        if kopf["sprache"] == "en":  # den Grund lesen die Spieler; die Auswahlwerte legt das Schema fest
            chat[-1]["content"] += "\n\nSchreibe „aktion“ und „grund“ auf Englisch."
        for _ in range(2):
            try:
                proben = pruefung_auswerten(await self.llm.chat(chat, temperatur=0.2, format=pruef_schema()), charaktere, nur)
                break
            except ValueError as e:
                log.warning("Probenprüfung unbrauchbar: %s", e)
        else:
            return []  # lieber ohne Probe weitererzählen als gar nicht
        # seit der letzten Erzählung schon verlangt: Rettungswürfe und Nebenfiguren kein zweites Mal
        schon = self.kampagne.tisch_gewuerfelt() | {probe_schluessel(p) for p in self.kampagne.proben() if p["nid"] != ohne}
        return [p for p in proben if probe_schluessel(p) not in schon
                or (p["art"] == "probe" and self._spieler_wuerfelt(p))]

    async def _proben_klaeren(self, alt: dict | None = None) -> bool:
        """Vor dem Erzählen: Braucht eine der neuen Aktionen eine Probe? True: Es wird gewürfelt, erzählt wird später.
        `alt`: Würfelaufruf, der neu geprüft wird – er bleibt stehen, bis das Ergebnis da ist."""
        geprueft, ohne = None, alt and alt["id"]
        while (neu := self.kampagne.aktionen_neu(ohne, None if ohne else self._geprueft)) and neu["bis"] != geprueft:  # auch, was während der Prüfung dazukam
            await self._status("prüft Proben")
            proben, text = await self._pruefen(neu, ohne), ""
            geprueft = neu["bis"]
            while proben and self.freigabe():
                ansage = aufforderung(list(filter(self._spieler_wuerfelt, proben)))  # den Rest würfelt der Tisch verdeckt
                aktion, roh = await self._freigabe_abwarten(
                    "proben", "\n".join([ansage, "", *map(probe_als_zeile, proben)]).strip(), art="proben")
                await self._status("prüft Proben")
                if aktion == "neu":
                    proben = await self._pruefen(neu, ohne)
                    continue
                erg = auswerten(roh, self.speicher.liste()) if aktion == "senden" else {"proben": [], "text": ""}
                # unveränderte Ansage neu bilden: Die Spielleitung kann in den Steuerzeilen die Schwierigkeit geändert haben
                proben, text = erg["proben"], "" if erg["text"] == ansage else erg["text"]
                break
            if ohne:
                if any(p["nid"] == ohne and p.get("erledigt") for p in self.kampagne.proben()):
                    return True  # inzwischen wurde dafür schon gewürfelt: Der alte Aufruf gilt
                if self.kampagne.entfernen(ohne):
                    await self.senden({"typ": "sl_entfernt", "id": ohne})
                    await self.proben_senden()
                ohne = None
            if any(map(self._spieler_wuerfelt, proben)):
                await self.proben_verlangen(proben, "ki", text, bis=geprueft)
                if self.wartet():
                    return True  # sonst ist niemand da, der würfeln könnte: Der Ausgang bleibt offen
            else:
                await self._tisch_wuerfelt(proben)
                self._geprueft = geprueft
        return False

    async def _lauf(self, alt: dict | None, pruefen: bool = True) -> None:
        """Proben klären, dann erzählen. `alt`: bei „neu erzählen“ die zu ersetzende Antwort – sie bleibt stehen, bis die neue fertig ist."""
        nid = secrets.token_hex(6)
        platz = None
        gelungen = False
        gespeichert = False  # danach darf die Antwort bei einem späteren Fehler nicht mehr verschwinden
        try:
            ruf = alt if alt and alt.get("ruf") else None  # „neu“ bei einem Würfelaufruf: noch einmal prüfen
            alt = None if ruf else alt
            if pruefen and not alt and await self._proben_klaeren(ruf):
                gelungen = True
                return
            await self._status("schreibt")
            if self.beim_start:
                await self.beim_start()
            mit_freigabe = self.freigabe()  # Entwurf erst der Spielleitung zeigen (Spieler sehen nur „…“)
            offene = [n for n in self.kampagne.offene() if not alt or n["id"] != alt["id"]]
            verlangt = self.kampagne.proben()
            platz = self.kampagne.anhaengen("spielleitung", "Spielleitung", "", id=nid, schreibt=True)  # Platz reservieren
            await self.senden({"typ": "erzaehlung", "nachricht": platz})
            await self.proben_senden()  # ab hier gilt nichts früher Verlangtes mehr
            vorgelesen = 0

            def vorlesen(text: str, fertig: bool) -> None:
                """Fertige Absätze an die Stimme – beim Streamen alle außer dem letzten (der wächst noch)."""
                nonlocal vorgelesen
                if self.vorleser:
                    absaetze = text.split("\n\n")
                    for i in range(vorgelesen, len(absaetze) if fertig else len(absaetze) - 1):
                        self.vorleser.absatz(nid, i, absaetze[i])
                        vorgelesen = i + 1

            async def bei_text(text: str) -> None:  # höchstens ~6 Zwischenstände pro Sekunde an alle
                jetzt = asyncio.get_running_loop().time()
                if jetzt - bei_text.zuletzt > 0.15:
                    bei_text.zuletzt = jetzt
                    if mit_freigabe:  # nur die Spielleitung liest mit – roh, mit Steuerzeilen
                        await self.senden({"typ": "sl_entwurf", "id": nid, "roh": ohne_denken(text), "fertig": False})
                        return
                    anzeige = anzeigetext(text, streaming=True)
                    await self.senden({"typ": "sl_text", "id": nid, "text": anzeige})
                    vorlesen(anzeige, fertig=False)
            bei_text.zuletzt = 0.0

            while True:  # „Neu schreiben“ im Freigabe-Modus: frisch bauen (neue Regie greift), gleicher Platz, gleiches `alt`
                charaktere, kopf = self.speicher.liste(), self.kampagne.kopf()
                kopf["status"] = self.kampagne.status_liste(alt["id"] if alt else None)
                chat = nachrichten_bauen(kopf, offene, charaktere, dict(self.speicher.szene), self.kampf_stand(),
                                         self.kampagne.gedaechtnis_liste(alt["id"] if alt else None))
                roh = await self.llm.chat(chat, bei_text)
                if not (mit_freigabe and self.freigabe()):  # inzwischen ausgeschaltet: direkt senden
                    break
                aktion, roh = await self._freigabe_abwarten(nid, roh)
                if aktion == "verwerfen":
                    return
                if aktion == "senden":
                    break
                o = self.kampagne.offene()
                if not o or o[-1]["id"] != nid:  # inzwischen kam etwas dazu: Platz ans Ende, neuer Entwurf kennt es
                    self.kampagne.entfernen(nid)
                    await self.senden({"typ": "sl_entfernt", "id": nid})
                    nid = secrets.token_hex(6)
                    platz = self.kampagne.anhaengen("spielleitung", "Spielleitung", "", id=nid, schreibt=True)
                    await self.senden({"typ": "erzaehlung", "nachricht": platz})
                    offene = [n for n in self.kampagne.offene() if n["id"] != nid and (not alt or n["id"] != alt["id"])]
                    self._nochmal = False  # wer währenddessen um eine Antwort gebeten hat, bekommt genau diese
                await self._status("schreibt")
            erg = auswerten(roh, charaktere)
            proben = ohne_wiederholung(erg["proben"], [p for p in verlangt if not alt or p["nid"] != alt["id"]])
            zurueck = False  # neu erzählt: ihr Gedächtnis-Anteil ist zurückgenommen – die Spielleitung bekommt den Stand
            if alt and self.kampagne.entfernen(alt["id"]):
                await self.senden({"typ": "sl_entfernt", "id": alt["id"]})
                zurueck = True
            n = self.kampagne.ersetzen(nid, text=erg["text"] or "…", proben=list(filter(self._spieler_wuerfelt, proben)),
                                       **({"funde": erg["funde"]} if erg["funde"] else {}))
            if n is None:
                if zurueck:
                    await self.senden({"typ": "gedaechtnis", "eintraege": self.kampagne.gedaechtnis_liste()})
                return
            gespeichert = gelungen = True
            await self.senden({"typ": "sl_nachricht", "nachricht": n})
            await self.proben_senden()
            vorlesen(n["text"], fertig=True)
            if self.vorleser and n["proben"]:  # die Aufforderung immer auch hören – falls die KI sie nicht ausspricht
                self.vorleser.absatz(nid, vorgelesen, aufforderung(n["proben"], self.kampagne.sprache))
                vorgelesen += 1
            # (nicht kurz schreiben: alle müssen laufen)
            if self.kampagne.fakten_hinzu(erg["fakten"]) | self.kampagne.regie_erledigt(kopf["regie"]):
                await self.senden({"typ": "kampagne", "kampagne": self.kampagne.kopf()})
            if self.kampagne.gedaechtnis_eintragen(erg["gedaechtnis"], nid) or zurueck:
                await self.senden({"typ": "gedaechtnis", "eintraege": self.kampagne.gedaechtnis_liste()})
            zustaende_davor = self.kampagne.status_liste()
            if erg["szene"]:
                await self.szene_wechseln(erg["szene"]["titel"], erg["szene"]["untertitel"])
            neu = []
            if erg["status"] or erg["szene"]:  # nach dem Szenenwechsel: der räumt alte Zustände auf
                neu = self.kampagne.status_setzen(erg["status"], nid, zustaende_davor)
                await self.senden({"typ": "status", "status": self.kampagne.status_liste()})
            if neu:  # im Text und vorgelesen nur, was sich geändert hat – alles zusammen zeigt die Übersicht
                self.kampagne.ergaenzen(nid, zustaende=neu)
                await self.senden({"typ": "sl_zustaende", "id": nid, "zustaende": neu})
                if self.vorleser:
                    self.vorleser.absatz(nid, vorgelesen, status_ansage(neu, self.kampagne.sprache))
            await self._tisch_wuerfelt(proben)  # Nebenfiguren – die Ergebnisse stehen hinter der Antwort
            gebucht = zuletzt_gebucht(offene)  # die KI wiederholt sich gern – schon Gebuchtes nicht noch einmal
            inventar = [b for b in erg["inventar"] if b not in gebucht]
            if inventar and self.inventar_befehle:  # landet als Tisch-Zeile hinter der Antwort im Verlauf
                await self.inventar_befehle(inventar)
            if self.kampf_befehle:  # Würfe landen hinter der Antwort im Verlauf; auch ohne Zeilen (Gegnerzug endet)
                await self.kampf_befehle(erg["kampf"])
            # Zusammenfassen erst, wenn niemand auf eine Antwort wartet
            if len(self.kampagne.offene()) >= ZUSAMMENFASSEN_AB and not self._nochmal:
                await self._status("fasst zusammen")
                await self.zusammenfassen()
        except asyncio.CancelledError:
            self._nochmal = gelungen = False
        except Exception as e:
            if not isinstance(e, SpielleiterFehler):
                log.exception("Spielleitung fehlgeschlagen")
            await self.senden({"typ": "sl_fehler", "text": str(e) if isinstance(e, SpielleiterFehler)
                               else "Die Spielleitung ist gestolpert – Details im Server-Log."})
        finally:
            if platz and not gespeichert:
                self.kampagne.entfernen(nid)
                await self.senden({"typ": "sl_entfernt", "id": nid})
                if self.vorleser:
                    await self.vorleser.abbrechen(nid)
                await self.proben_senden()  # ohne diese Antwort gilt wieder, was davor verlangt war
            await self._status("bereit")
            if gelungen or self._nochmal:  # stehen noch Würfe aus, bleibt der Wunsch vorgemerkt
                asyncio.get_running_loop().call_soon(self.nach_lauf)

    async def _szene_setzen(self, titel: str, untertitel: str) -> dict:
        szene = self.speicher.szene_setzen(titel, untertitel)
        await self.senden({"typ": "szene", "szene": szene})
        return szene

    async def zusammenfassen(self) -> None:
        alt = self.kampagne.offene()[:-BEHALTEN]
        if not alt:
            return
        vorher = self.kampagne.kopf()["zusammenfassung"]
        neu = await self.llm.chat([
            {"role": "system", "content": ZUSAMMENFASSEN.format(sprache=SPRACHEN[self.kampagne.sprache])},
            {"role": "user", "content": f"Bisherige Zusammenfassung:\n{vorher or '(noch keine)'}\n\n"
                                        f"Neue Ereignisse:\n" + "\n".join(map(zeile, alt))},
        ], temperatur=0.3)
        if neu.strip() and self.kampagne.zusammenfassung_setzen(neu, alt[-1]["id"], vorher):
            await self.senden({"typ": "kampagne", "kampagne": self.kampagne.kopf()})
