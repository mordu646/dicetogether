"""Sitzung beenden: Die KI schreibt einen Rückblick (wird zu Beginn der nächsten Sitzung gezeigt), schlägt je Figur
Erfahrungspunkte vor und sagt, was im Langzeitgedächtnis fehlt. Die Spielleitung prüft, ändert und bucht – hier nur
Prompts und Auswertung, ohne Speicher und Netz.
"""
from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass, field

from . import gedaechtnis as gedaechtnis_mod, regeln
from .speicher import json_aus_text
from .spielleiter import MAX_GEDAECHTNIS, SPRACHEN, auswerten as steuerzeilen, figur_finden

MAX_EP = 10  # mehr als das in einer Sitzung ist sicher ein Lesefehler
STANDARD_EP = 2

SITZUNG_ENDE = """Du bist die Spielleitung einer Pen-&-Paper-Runde (Cyberpunk, Regeln „Cities Without Number“). Die \
heutige Sitzung ist vorbei. Lies, was passiert ist, und antworte auf {sprache} genau in diesem Format (die Überschriften RÜCKBLICK und EP bleiben so):

RÜCKBLICK:
<„Was bisher geschah“ zum Vorlesen zu Beginn der nächsten Sitzung: 5–8 Sätze, lebendig erzählt, in der \
Vergangenheit, mit den Namen der Figuren, wichtigsten Entscheidungen, Beute, offenen Fäden; ende mit einem \
Satz, der neugierig auf die Fortsetzung macht>

EP:
<je Spielerfigur eine Zeile: Name | Zahl | kurzer Grund>

Richtwerte für EP (eine Sitzung): 2 für alle, die dabei waren; +1, wenn die Figur eines ihrer Ziele \
vorangebracht hat; +1 für eine besonders mutige, clevere oder gut gespielte Szene; meist 2–4, höchstens 5. \
Vergib nur EP an die unten genannten Spielerfiguren."""


def anfrage(figuren: list[dict], ereignisse: list[str], bisher: str, sprache: str = "de") -> list[dict]:
    """Nachrichten für die KI: Figuren (mit Zielen), Gedächtnis der Kampagne und was in dieser Sitzung geschah."""
    namen = "\n".join(f"- {c['name']}" + (f" (Ziele: {' '.join(c['ziele'].split())[:200]})" if c.get("ziele") else "")
                      for c in figuren)
    return [{"role": "system", "content": SITZUNG_ENDE.format(sprache=SPRACHEN[sprache])},
            {"role": "user", "content": f"Spielerfiguren:\n{namen}\n\nBisher in der Kampagne:\n{bisher or '(nichts)'}"
                                        f"\n\nDiese Sitzung:\n" + ("\n".join(ereignisse) or "(kaum etwas passiert)")}]


def auswerten(roh: str, figuren: list[dict], sprache: str = "de") -> dict:
    """Antwort der KI → {"rueckblick": Text, "ep": [{charakter_id, name, ep, grund}]} – jede Figur genau einmal;
    wen die KI vergisst oder falsch schreibt, der bekommt den Standardwert (die Spielleitung sieht es ohnehin)."""
    teile = re.split(r"^\s*\**\s*(?:EP|XP)\s*:?\s*\**\s*$", roh, maxsplit=1, flags=re.M | re.I)
    rueckblick = re.sub(r"^\s*\**\s*(?:R(?:Ü|UE|U)CKBLICK|RECAP)\s*:?\s*\**\s*", "", teile[0].strip(), flags=re.I).strip()
    vorschlaege: dict[str, tuple[int, str]] = {}
    for zeile in (teile[1] if len(teile) > 1 else "").splitlines():
        stuecke = [s.strip(" -*•\t") for s in zeile.split("|")]
        if len(stuecke) < 2 or not (m := re.search(r"\d+", stuecke[1])):
            continue
        c = figur_finden(stuecke[0], figuren)
        if c and c["id"] not in vorschlaege:
            vorschlaege[c["id"]] = (min(int(m.group()), MAX_EP), " ".join(stuecke[2:]).strip()[:200])
    dabei = "was there" if sprache == "en" else "dabei gewesen"
    ep = [{"charakter_id": c["id"], "name": c["name"],
           "ep": vorschlaege.get(c["id"], (STANDARD_EP, ""))[0],
           "grund": vorschlaege.get(c["id"], (0, ""))[1] or (dabei if c["id"] not in vorschlaege else "")}
          for c in figuren]
    return {"rueckblick": rueckblick[:3000], "ep": ep}


def ep_text(c: dict, plus: int) -> str:
    """„Kira +3 EP (jetzt 7) – Stufe 3 möglich!“"""
    neu = c["ep"] + plus
    naechste = regeln.ep_fuer_stufe(c["stufe"] + 1) if c["stufe"] < regeln.MAX_STUFE else None
    aufstieg = f" – ⬆ Stufe {c['stufe'] + 1} möglich!" if naechste is not None and neu >= naechste else ""
    return f"{c['name']} +{plus} EP (jetzt {neu})" + aufstieg


GEDAECHTNIS_ENDE = """Du führst das Gedächtnis einer Pen-&-Paper-Runde (Cyberpunk). Unten steht, was am Tisch \
gespielt wurde. Vergleiche es mit dem, was schon notiert ist, und nenne NUR, was fehlt oder sich geändert hat – \
keine Spielerfiguren, keine Kleinigkeiten, höchstens 12 Einträge. Jeder Eintrag hat eine Art:
- nsc: wichtige Nebenfigur – Text: wer das ist, was die Gruppe über sie oder ihn weiß
- ort: Text: was dort ist, wie es dort aussieht
- fraktion: Gang, Firma, Behörde oder andere Gruppe – Text: wer sie sind, wie sie zur Gruppe stehen
- faden: Auftrag, Abmachung, Schuld, Rätsel oder Bedrohung, der noch offen ist – Text: worum es geht
- entscheidung: echte Weichenstellung der Spielerfiguren (Verrat, Bündnis, Opfer, wen sie verschonen oder \
angreifen) – Name: kurzer Titel, Text: wer was entschieden hat und was daraus folgt
- erledigt: ein notierter Faden wurde abgeschlossen oder die Folgen einer Entscheidung sind abgegolten – Name genau \
wie notiert, Text leer
Personen, Orte und Gruppen sind nie Fäden: Die Suche nach jemandem ist ein Faden, die Person selbst ein nsc.
Schreibe bekannte Namen genau so wie in der Liste. Antworte nur mit JSON: \
{"eintraege": [{"art": "nsc", "name": "…", "text": "…"}]} – fehlt nichts, bleibt die Liste leer."""
# Strukturierte Ausgabe (Ollama „format“): die Art kommt aus einer festen Liste – als Steuerzeilen vergaß gemma4 bei
# Personen, Orten und Fraktionen das Kennwort („[Mama Rosa | …]“), die gingen dann verloren (Nachtrag 08.12.)
GEDAECHTNIS_ARTEN = (*gedaechtnis_mod.TYPEN, "erledigt")
GEDAECHTNIS_SCHEMA = {
    "type": "object", "required": ["eintraege"],
    "properties": {"eintraege": {"type": "array", "items": {
        "type": "object", "required": ["art", "name", "text"],
        "properties": {"art": {"type": "string", "enum": list(GEDAECHTNIS_ARTEN)},
                       "name": {"type": "string"}, "text": {"type": "string"}}}}}}
MAX_NAMEN = 200  # bekannte Namen im Prompt (16k Kontext)
ABSCHNITT_ZEICHEN = 16000  # Protokoll je KI-Aufruf beim Nachtragen (gemma4: 16k Token – Namen und Antwort brauchen Platz)
MAX_NACHTRAG = 500  # Vorschläge je Nachtrag – mehr hakt niemand in Ruhe ab
MAX_ZEILE = 6000  # eine Zeile (lange Erzählung) darf einen Abschnitt nicht allein füllen


def gedaechtnis_anfrage(figuren: list[dict], eintraege: list[dict], ereignisse: list[str],
                        ueberschrift: str = "Diese Sitzung", sprache: str = "de") -> list[dict]:
    """Nachrichten für die KI: Spielerfiguren (nicht notieren), was schon notiert ist (nur Namen – kurz), die Sitzung."""
    bekannt = []
    for typ, status, titel in gedaechtnis_mod.GRUPPEN:
        if namen := [e["name"] for e in gedaechtnis_mod.gruppe(eintraege[:MAX_NAMEN], typ, status)]:
            bekannt.append(f"{titel}: {', '.join(namen)}")
    return [{"role": "system", "content": GEDAECHTNIS_ENDE + ("\nSchreibe neue Namen und alle Texte auf Englisch."
                                                                  if sprache == "en" else "")},
            {"role": "user", "content": f"Spielerfiguren (nicht notieren): {', '.join(c['name'] for c in figuren) or '–'}"
                                        f"\n\nSchon notiert:\n" + ("\n".join(bekannt) or "(noch nichts)")
                                        + f"\n\n{ueberschrift}:\n" + ("\n".join(ereignisse) or "(kaum etwas passiert)")}]


def gedaechtnis_befehle(roh: str) -> list[dict]:
    """Gedächtnis-Posten aus der Antwort der KI – JSON nach GEDAECHTNIS_SCHEMA oder (Modell ohne strukturierte
    Ausgabe) Steuerzeilen. Aufbau wie `auswerten(…)["gedaechtnis"]`."""
    try:
        posten = json_aus_text(roh).get("eintraege")
    except ValueError:
        return steuerzeilen(roh, [])["gedaechtnis"]
    befehle = []
    for p in posten if isinstance(posten, list) else []:
        if not isinstance(p, dict) or not isinstance(name := p.get("name"), str) or not name.strip():
            continue
        if (art := str(p.get("art", "")).lower()) == "erledigt":
            befehle.append({"typ": "erledigt", "name": name})
        elif art in gedaechtnis_mod.TYPEN:
            befehle.append({"typ": art, "name": name, "text": str(p.get("text") or "")})
        if len(befehle) >= MAX_GEDAECHTNIS:
            break
    return befehle


def gedaechtnis_vorschlaege(roh: str, eintraege: list[dict], figuren: list[dict]) -> list[dict]:
    """Was die Spielleitung abhaken kann: neue oder ergänzte Einträge und erledigte Fäden aus der Antwort der KI
    (nichts, was schon so notiert ist, und keine Spielerfiguren). Doppeltes: `doppelte_vorschlaege`.
    Jeder Vorschlag: {"art": "eintrag"|"erledigt", …, "an": vorausgewählt?}."""
    vorschlaege, gesehen = [], set()
    offen = [e for e in eintraege if e["typ"] in gedaechtnis_mod.MIT_STATUS and e["status"] == "aktiv"]
    # Spielerfiguren (nur Personen): Name steht ganz in einem Figurennamen („Nova“ → „Nova Reyes“) oder beginnt mit
    # ihm („Kira Tanaka“ → „Kira“) – „Mama Kira“ oder der Faden „Kiras Schulden“ bleiben
    spieler = [gedaechtnis_mod.vergleichsform(c["name"]).split() for c in figuren]
    for b in gedaechtnis_befehle(roh):
        if b["typ"] == "erledigt":
            e = gedaechtnis_mod.faden_finden(offen, b["name"])
            # beim Nachtrag gibt es manchen Faden erst als Vorschlag (ohne Id) – dann zählt sein Name
            if e and (kennung := ("erledigt", e["id"] or e["schluessel"])) not in gesehen:
                gesehen.add(kennung)
                vorschlaege.append({"art": "erledigt", "id": e["id"], "typ": e["typ"], "name": e["name"], "an": True})
            continue
        name, text = gedaechtnis_mod.name_bereinigen(b["name"]), gedaechtnis_mod.text_bereinigen(b["text"])
        schluessel = (b["typ"], gedaechtnis_mod.vergleichsform(name))
        woerter = schluessel[1].split()
        if not woerter or schluessel in gesehen or (b["typ"] == "nsc" and any(
                set(woerter) <= set(s) or woerter[:len(s)] == s for s in spieler)):
            continue
        alt = gedaechtnis_mod.finden(eintraege, b["typ"], name)
        if alt and gedaechtnis_mod.ergaenzt(alt, text) is None:
            continue  # steht schon so da
        gesehen.add(schluessel)
        vorschlaege.append({"art": "eintrag", "typ": b["typ"], "name": alt["name"] if alt else name, "text": text,
                            "bekannt": bool(alt), "an": True})
    return vorschlaege


def doppelte_vorschlaege(eintraege: list[dict]) -> list[dict]:
    return [{"art": "gleich", "behalten": p["behalten"]["id"], "weg": p["weg"]["id"],
             "name": p["behalten"]["name"], "weg_name": p["weg"]["name"], "an": p["sicher"]}
            for p in gedaechtnis_mod.doppelte(eintraege)]


# ---------------------------------------------------------------- Nachtrag: das schon Gespielte ins Gedächtnis

def abschnitte(zeilen: list[tuple[int, str]], zeichen: int = ABSCHNITT_ZEICHEN) -> list[tuple[int, list[str]]]:
    """Protokollzeilen (Sitzung, Text) in Abschnitte für je einen KI-Aufruf: höchstens `zeichen` lang, nie über eine
    Sitzungsgrenze (so bekommt jeder Eintrag die richtige Sitzung). Ergebnis: [(Sitzung, Zeilen)]."""
    teile, laenge = [], 0
    for sitzung, text in zeilen:
        text = text[:MAX_ZEILE]
        if not teile or teile[-1][0] != sitzung or laenge + len(text) > zeichen:
            teile.append((sitzung, []))
            laenge = 0
        teile[-1][1].append(text)
        laenge += len(text) + 1
    return teile


@dataclass
class Nachtrag:
    """Stand des Nachtrags ins Gedächtnis (läuft im Hintergrund, die Spielleitung sieht den Fortschritt live)."""
    fertig: int = 0
    gesamt: int = 0
    vorschlaege: list[dict] = field(default_factory=list)
    fehler: str = ""
    aufgabe: asyncio.Task | None = None
    kampagne: str | None = None  # die Vorschläge gehören zu diesem Abenteuer

    def stand(self) -> dict:
        """Für die Spielleitung – die Vorschläge erst, wenn der Lauf fertig ist (vorher nur ihre Anzahl)."""
        laeuft = self.aufgabe is not None
        return {"laeuft": laeuft, "fertig": self.fertig, "gesamt": self.gesamt, "anzahl": len(self.vorschlaege),
                "vorschlaege": [] if laeuft else self.vorschlaege, "fehler": self.fehler}

    def leeren(self) -> None:
        """Abbrechen bzw. Vorschläge verwerfen."""
        if self.aufgabe:
            self.aufgabe.cancel()
        self.fertig, self.gesamt, self.vorschlaege, self.fehler, self.aufgabe = 0, 0, [], "", None


def nachtrag_einordnen(kontext: list[dict], neue: list[dict], sitzung: int) -> list[dict]:
    """Vorschläge eines Abschnitts beim Nachtragen in `kontext` (Einträge samt schon Vorgeschlagenem) einarbeiten –
    spätere Abschnitte sehen sie dann als notiert und schlagen nur noch Neues vor. Ergebnis: die Vorschläge mit
    ihrer Sitzung (erledigte Fäden, die es erst durch einen Vorschlag gibt, per Name)."""
    for v in neue:
        v["sitzung"] = sitzung
        if v["art"] == "eintrag":
            if e := gedaechtnis_mod.finden(kontext, v["typ"], v["name"]):
                kontext.remove(e)
                e.update(beschreibung=gedaechtnis_mod.zusammenfuegen(e["beschreibung"], v["text"]), status="aktiv")
            else:
                e = {"id": None, "typ": v["typ"], "name": v["name"], "aliase": [], "status": "aktiv",
                     "schluessel": gedaechtnis_mod.vergleichsform(v["name"]), "beschreibung": v["text"]}
            kontext.insert(0, e)  # nach vorn wie das zuletzt Geänderte: die Anfrage nennt nur die ersten MAX_NAMEN
        elif v["art"] == "erledigt" and (e := gedaechtnis_mod.offen_genau(kontext, v["name"], v.get("typ"))):
            e["status"] = "erledigt"
    return neue
