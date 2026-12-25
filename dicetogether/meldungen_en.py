"""Servermeldungen auf Englisch. Im Code stehen sie nur deutsch; übersetzt wird erst beim Antworten (app.fehler).

Schlüssel = deutsche Meldung, wobei jeder eingesetzte Wert {} heißt. Im englischen Text stehen die Werte als {0}, {1} …
in der Reihenfolge des deutschen Satzes; {0:t} übersetzt zusätzlich den Wert selbst (Fertigkeiten, Gegenstände).
Fehlt eine Meldung, bleibt sie deutsch – tests/test_uebersetzung.py findet das vorher.
"""
from __future__ import annotations

import re
from contextvars import ContextVar
from functools import lru_cache

from . import englisch, regeln, regelwerk

# Sprache der gerade bearbeiteten Anfrage (setzt AnmeldungMiddleware)
SPRACHE: ContextVar[str] = ContextVar("sprache", default="de")

MELDUNGEN = {
    # ---------------------------------------------------------------- Anmeldung und Konten
    "Anfrage von einer fremden Seite.": "Request from a different site.",
    "Bitte erst anmelden.": "Please log in first.",
    "Zu viele Fehlversuche – bitte in 10 Minuten noch einmal.": "Too many failed attempts – please try again in 10 minutes.",
    "Name oder Passwort stimmt nicht.": "Name or password is wrong.",
    "Das bisherige Passwort stimmt nicht.": "The current password is wrong.",
    "Konto nicht gefunden.": "Account not found.",
    "Das Konto des Inhabers ändert nur er selbst.": "Only the owner can change the owner's account.",
    "Das eigene Konto kann man hier nicht löschen.": "You can't delete your own account here.",
    "Die eigene Rolle kann man hier nicht ändern.": "You can't change your own role here.",
    "Bitte einen Namen angeben.": "Please enter a name.",
    "Diesen Namen gibt es schon.": "This name is already taken.",
    "Das Passwort braucht mindestens {} Zeichen.": "The password needs at least {0} characters.",
    "Das Passwort ist zu lang.": "The password is too long.",
    "Unbekannte Rolle.": "Unknown role.",
    "Unbekannte Sprache.": "Unknown language.",
    "Dicetogether ist schon eingerichtet.": "Dicetogether is already set up.",
    "Der Einrichtungscode stimmt nicht.": "The setup code is wrong.",
    "Der Inhaber dieses Tisches bleibt Spielleitung.": "The owner of this table stays game master.",
    "Das Konto des Inhabers kann nicht gelöscht werden.": "The owner's account can't be deleted.",
    # ---------------------------------------------------------------- Rechte
    "Das darf nur die Spielleitung.": "Only the game master can do that.",
    "Das ist nicht deine Figur.": "This is not your character.",
    "Als Spielleitung handelst du nicht für Figuren – würfeln, benutzen, sprechen und Figuren erschaffen machen die "
    "Spieler. Selbst mitspielen: beim Anmelden „Spieler“ oder „Beides“ wählen.":
        "As the game master you don't act for characters – rolling, using items, speaking and creating characters is up "
        "to the players. To play yourself, choose “Player” or “Both” when you log in.",
    "Attribute, Fertigkeiten, Stufe und LP max. ändern sich nur über den Stufenaufstieg (⬆ und ＋ mit Fertigkeitspunkten).":
        "Attributes, skills, level and max. HP only change by leveling up (⬆ and ＋ with skill points).",
    "EP vergibt die Spielleitung.": "The game master awards XP.",
    "Nur die Spielleitung darf Abenteuer löschen.": "Only the game master can delete adventures.",
    # ---------------------------------------------------------------- Eingaben
    "JSON erwartet.": "JSON expected.",
    "Ungültiges JSON.": "Invalid JSON.",
    "Objekt erwartet.": "Object expected.",
    "charakter_id muss Text sein.": "charakter_id must be text.",
    "Ungültige Angaben.": "Invalid input.",
    "Unbekanntes Feld.": "Unknown field.",
    "Diese Zeile gibt es nicht (mehr).": "This row doesn't exist (anymore).",
    "Zahl erwartet.": "Number expected.",
    "Text erwartet.": "Text expected.",
    "Liste erwartet.": "List expected.",
    "Die Zeilenkennung ist fest.": "The row ID can't be changed.",
    "Höchstens {} Zeilen.": "At most {0} rows.",
    "Unbekannte Änderung.": "Unknown change.",
    "Unbekannte Aktion.": "Unknown action.",
    "Unbekannte Entscheidung.": "Unknown decision.",
    "An/aus als true/false angeben.": "Give on/off as true/false.",
    "Nicht (mehr) vorhanden.": "Not available (anymore).",
    "Charakter nicht gefunden.": "Character not found.",
    "PDF konnte nicht erzeugt werden.": "The PDF could not be created.",
    "Kein Regelwerk hinterlegt (PDF nach daten/regelwerk/ legen).": "No rulebook stored (put the PDF into daten/regelwerk/).",
    # ---------------------------------------------------------------- Würfeln und Proben
    "Unbekannte Wurfart.": "Unknown type of roll.",
    "Diese Würfelformel geht nicht – z. B. 1W6+2.": "This dice formula doesn't work – try 1d6+2, for example.",
    "Das kann man nicht würfeln.": "This can't be rolled.",
    "Würfelformel nicht verstanden: {} (Beispiel: 2W6+1)": "Dice formula not understood: {0} (example: 2d6+1)",
    "Höchstens 20 Würfel mit 2 bis 100 Seiten.": "At most 20 dice with 2 to 100 sides.",
    "Gewürfelt wird, was die Spielleitung verlangt – schreib einfach, was deine Figur tut.":
        "You roll when the game master asks for it – just write what your character does.",
    "Zielwert außerhalb des Bereichs.": "Target number out of range.",
    "Schwierigkeit und Umstände bitte als Zahl.": "Please enter difficulty and circumstances as numbers.",
    "Diese Probe gilt nicht mehr – die Geschichte ist schon weiter.": "This check no longer counts – the story has moved on.",
    "Diese Probe ist schon gewürfelt.": "This check has already been rolled.",
    "Wiederholen oder so lassen?": "Reroll or keep it?",
    "Dieser Wurf gehört nicht zur Charaktererstellung.": "This roll is not part of character creation.",
    "Unbekanntes Attribut oder unbekannte Fertigkeit.": "Unknown attribute or skill.",
    "Diese Waffe gibt es auf dem Bogen nicht.": "This weapon is not on the sheet.",
    "Unbekannter Rettungswurf.": "Unknown saving throw.",
    # ---------------------------------------------------------------- Kampf
    "Erst Gegner anlegen.": "Add enemies first.",
    "Anzahl 1–10.": "Number must be 1–10.",
    "Höchstens {} Gegner.": "At most {0} enemies.",
    "{} ist ausgeschaltet.": "{0} is out of action.",
    "{} ist schon ausgeschaltet.": "{0} is already out of action.",
    "{} ist kampfunfähig (0 LP) und kann nicht handeln.": "{0} is down (0 HP) and can't act.",
    "Diesen Gegner gibt es nicht (mehr).": "This enemy doesn't exist (anymore).",
    "Die Gegner sind gerade am Zug.": "It's the enemies' turn.",
    "{} hat die Hauptaktion dieser Runde schon genutzt – erst in der nächsten Runde wieder (Bewegen und Sprechen gehen weiter).":
        "{0} has already used this round's Main Action – the next one comes next round (moving and speaking still work).",
    "Es läuft gerade kein Kampf.": "There is no combat right now.",
    "Die Spielleitung erzählt gerade den Zug der Gegner – danach ist die Gruppe dran.":
        "The game master is narrating the enemies' turn – the group is up next.",
    # ---------------------------------------------------------------- Gegenstände, Geld, Wirkungen
    "Diesen Gegenstand gibt es im Regelwerk nicht.": "This item is not in the rules.",
    "Das hat schon jemand mitgenommen.": "Someone has already taken that.",
    "Für wen gilt der Zustand?": "Who does the condition apply to?",
    "Zu wenig Geld: {} kostet {} $.": "Not enough money: {0:t} costs ${1}.",
    "„{}“ ist keine Spielerfigur – nichts verbraucht.": "“{0}” is not a player character – nothing was used up.",
    "{} ist „Naturbelassen“ – keine Cyberware möglich.": "{0} is “All Natural” – no cyberware possible.",
    "Systembelastung {} – mehr als {} verträgt der Körper nicht (KON, mit Cyber-Grundgerüst 12{}).":
        "System Strain {0} – the body can't take more than {1} (CON, or 12 with Cybernetic Infrastructure Baseline).",
    "{} hat keinen Platz mehr (höchstens {} Zeilen je Liste).": "{0} has no room left (at most {1} rows per list).",
    "{} hat kein „{}“ dabei.": "{0} doesn't have “{1:t}”.",
    "{} verabreichen braucht Heilen-{} – {} kann das nicht.": "Administering {0:t} needs Heal-{1} – {2} can't do that.",
    "{} hilft nur Sterbenden – {} hat noch {} LP.": "{0:t} only helps the dying – {1} still has {2} HP.",
    "{} wirkt nur bei Wachen – {} erst stabilisieren (z. B. Traumapflaster).":
        "{0:t} only works on someone who is awake – stabilize {1} first (e.g. with a trauma patch).",
    "{} gibt es nur einmal.": "There is only one {0:t}.",
    "„{}“ ist kein Verbrauchsgegenstand – es bleibt im Inventar.": "“{0:t}” is not a consumable – it stays in the inventory.",
    # ---------------------------------------------------------------- Zusatzregeln
    "Die Zusatzregel „{}“ ist in dieser Kampagne aus.": "The optional rule “{0:t}” is turned off in this campaign.",
    "Um wie viel? (−30 bis +30)": "By how much? (−30 to +30)",
    "Wer zahlt? Bitte eine Figur wählen.": "Who pays? Please choose a character.",
    "Die Strafe beträgt {} $ – {} hat nur {} $.": "The fine is ${0} – {1} only has ${2}.",
    "Strafe zahlen geht nur bei Hitze 1 bis 3.": "You can only pay a fine at Heat 1 to 3.",
    # ---------------------------------------------------------------- Stufenaufstieg
    "Höchste Stufe erreicht.": "Highest level reached.",
    "Für Stufe {} braucht {} {} EP – es sind erst {}.": "{1} needs {2} XP for level {0} – so far it's {3}.",
    "Das kostet {} Fertigkeitspunkte – {} hat {}.": "That costs {0} skill points – {1} has {2}.",
    "Auf Stufe {} geht {} höchstens bis {}.": "At level {0}, {1:t} can go up to {2} at most.",
    "Art muss fertigkeit oder attribut sein.": "Art must be fertigkeit or attribut.",
    "Unbekanntes Attribut.": "Unknown attribute.",
    "{} kam mit der Außenseiter-Regel ins Spiel – Attribute lassen sich nicht mit Fertigkeitspunkten steigern.":
        "{0} was created with the outsider rule – attributes can't be raised with skill points.",
    "Attribute lassen sich höchstens {}-mal steigern.": "Attributes can be raised at most {0} times.",
    "18 ist das Maximum.": "18 is the maximum.",
    # ---------------------------------------------------------------- Charaktererschaffung
    "Unbekannter Hintergrund oder unbekannte Tabelle.": "Unknown background or table.",
    "Für {} ist schon dreimal gewürfelt.": "{0:t} has already been rolled three times.",
    "{}: ungültige Angabe.": "{0:t}: invalid input.",
    "{}: erlaubt ist {}–{}.": "{0:t}: allowed is {1}–{2}.",
    "Attributsteigerungen: laut den Würfen sind {} Punkte erlaubt.": "Attribute increases: your rolls allow {0} points.",
    "Startpaket ungültig.": "Invalid starting package.",
    "Dieses Startpaket gibt es nicht.": "This starting package doesn't exist.",
    "Spezialist: bitte für jede Wahl eine Fertigkeit angeben.": "Specialist: please name a skill for each pick.",
    "Spezialist geht je Fertigkeit nur bis Stufe 2.": "Specialist only goes up to level 2 per skill.",
    "Spezialist: bitte eine Nicht-Kampffertigkeit wählen, die die Figur auch hat.":
        "Specialist: please choose a non-combat skill that the character has.",
    "Bitte einen Hintergrund wählen.": "Please choose a background.",
    "Bitte wählen, wie die Hintergrund-Fertigkeiten bestimmt werden.": "Please choose how to determine the background skills.",
    "Bitte alle drei Hintergrund-Würfe machen.": "Please make all three background rolls.",
    "Unbekannter Vorzug.": "Unknown Edge.",
    "Bitte genau {} Vorzüge wählen.": "Please choose exactly {0} Edges.",
    "Jeden Vorzug nur einmal (außer „Fokussiert“).": "Each Edge only once (except “Focused”).",
    "Unbekannter Schwerpunkt.": "Unknown Focus.",
    "Bitte genau {} Schwerpunkt-Wahl{} treffen.": "Focus picks needed: exactly {0}.",
    "{} hat nur {} Stufe(n).": "{0:t} only has {1} level(s).",
    "Unbekannte Fertigkeit.": "Unknown skill.",
    "Zu viele Fertigkeiten: die Auswahl gibt {} Punkte her, eingetragen sind {}.":
        "Too many skills: your choices give {0} points, but {1} are entered.",
    "Cyberware-Auswahl ungültig (höchstens 20 Teile).": "Invalid cyberware selection (at most 20 pieces).",
    "Cyberware zum Start gibt es nur mit dem Vorzug „Verdrahtet“.": "Starting cyberware needs the “Wired” Edge.",
    "Unbekannte Cyberware.": "Unknown cyberware.",
    "Die Cyberware kostet {} – „Verdrahtet“ gibt {}.": "The cyberware costs {0} – “Wired” gives you {1}.",
    "Beim Verteilen genau die Werte 14, 12, 11, 10, 9 und 7 nutzen.": "Assign exactly the values 14, 12, 11, 10, 9 and 7.",
    "Bitte Attribute würfeln oder verteilen.": "Please roll or assign the attributes.",
    "Bitte zuerst die Attribute würfeln.": "Please roll the attributes first.",
    "Die Attribute müssen dem Wurf entsprechen (eins darf auf 14).": "The attributes must match the roll (one may be set to 14).",
    "Einkaufsliste ungültig (höchstens 20 Posten).": "Invalid shopping list (at most 20 items).",
    "Unbekannter Gegenstand auf der Einkaufsliste.": "Unknown item on the shopping list.",
    "Unbekannter Start-Gegenstand.": "Unknown starting item.",
    "Der Start-Gegenstand darf höchstens {} $ kosten.": "The starting item may cost at most ${0}.",
    "Waren „nur über Kontakt“ gibt es nicht zum Start.": "Goods “only through a contact” are not available at the start.",
    "Der Einkauf kostet {} $ – zum Start gibt es {} $.": "The purchase costs ${0} – you start with ${1}.",
    "„Wunderkind“ geht nicht zusammen mit der Außenseiter-Regel.": "“Prodigy” can't be combined with the outsider rule.",
    "„Wunderkind“: bitte ein Attribut außer Konstitution wählen.": "“Prodigy”: please choose an attribute other than Constitution.",
    "„Naturbelassen“: bitte das Attribut wählen, dessen Modifikator um 1 steigt.":
        "“All Natural”: please choose the attribute whose modifier goes up by 1.",
    # ---------------------------------------------------------------- Erzählung und Runde
    "Bitte etwas schreiben.": "Please write something.",
    "Bitte wähle, welche deiner Figuren spricht.": "Please choose which of your characters is speaking.",
    "Die Spielleitung wartet nicht – sie lässt die KI mit „Weiter“ erzählen.":
        "The game master doesn't wait – they let the AI continue with “Next”.",
    "Die Gruppenrunde ist aus – die Spielleitung antwortet direkt.": "Group rounds are off – the game master answers directly.",
    "Der Text darf nicht leer sein.": "The text must not be empty.",
    "Der Text ist leer – dann lieber verwerfen.": "The text is empty – discard it instead.",
    "Nur fertige Antworten der Spielleitung, die noch nicht zusammengefasst sind.":
        "Only finished answers of the game master that haven't been summarized yet.",
    "Neu erzählen geht nur, solange nach der letzten Antwort noch niemand geschrieben oder gewürfelt hat.":
        "Retelling only works as long as nobody has written or rolled since the last answer.",
    "Es wartet gerade kein Entwurf.": "There is no draft waiting.",
    "Die Spielleitung schreibt gerade.": "The game master is writing.",
    "Die Spielleitung schreibt gerade – danach weiter.": "The game master is writing – continue after that.",
    "Die Spielleitung erzählt gerade – gleich noch einmal versuchen.": "The game master is narrating – try again in a moment.",
    "Die Spielleitung erzählt gerade – gleich bist du wieder dran.": "The game master is narrating – you're up again in a moment.",
    "Ollama ist unter {} nicht erreichbar.": "Can't reach Ollama at {0}.",
    "Ollama hat zu lange nicht geantwortet.": "Ollama took too long to answer.",
    "Modell „{}“ ist in Ollama nicht vorhanden.": "Ollama doesn't have the model “{0}”.",
    "Ollama meldet Fehler {}: {}": "Ollama reports error {0}: {1}",
    # ---------------------------------------------------------------- Sitzung, Abenteuer, Gedächtnis
    "Die Sitzung läuft schon.": "The session is already running.",
    "Diese Sitzung ist schon beendet – die EP sind gebucht.": "This session has already ended – the XP are booked.",
    "Es gibt noch keine Figuren.": "There are no characters yet.",
    "EP-Liste erwartet.": "XP list expected.",
    "EP müssen Zahlen sein.": "XP must be numbers.",
    "Gedächtnis-Liste erwartet.": "Memory list expected.",
    "Fakten als Liste erwartet.": "Facts expected as a list.",
    "Bitte dem neuen Abenteuer einen Namen geben.": "Please name the new adventure.",
    "Dieses Abenteuer gibt es nicht (mehr).": "This adventure doesn't exist (anymore).",
    "Das Gedächtnis ist gerade nicht erreichbar (siehe Server-Log).": "The memory can't be reached right now (see the server log).",
    "Die Datenbank ist gerade nicht erreichbar (siehe Server-Log) – endgültig löschen geht erst nach einem Neustart von Dicetogether.":
        "The database can't be reached right now (see the server log) – permanent deletion works again after restarting Dicetogether.",
    "Andere Namen als Liste erwartet.": "Other names expected as a list.",
    "Nichts abgehakt – zum Wegwerfen bitte „Verwerfen“.": "Nothing ticked – to throw it all away, use “Discard”.",
    "Diesen Eintrag gibt es nicht (mehr).": "This entry doesn't exist (anymore).",
    "Der Nachtrag läuft schon.": "The catch-up is already running.",
    "Der Nachtrag läuft noch.": "The catch-up is still running.",
    "Erst die Vorschläge übernehmen oder verwerfen.": "Accept or discard the suggestions first.",
    "Es gibt keine Vorschläge (mehr) – bitte neu nachtragen.": "There are no suggestions (anymore) – please run the catch-up again.",
    "Inzwischen läuft ein anderes Abenteuer – bitte neu nachtragen.":
        "A different adventure is running now – please run the catch-up again.",
    "Unbekannter Gedächtnis-Vorschlag.": "Unknown memory suggestion.",
    "Typ und Name fehlen.": "Type and name are missing.",
    "Unbekannter Typ.": "Unknown type.",
    "Der Name fehlt.": "The name is missing.",
    "Ein Eintrag lässt sich nicht mit sich selbst zusammenführen.": "An entry can't be merged with itself.",
    "„{}“ gibt es schon („{}“) – dort ergänzen.": "“{0}” already exists (“{1}”) – add to that entry.",
    "„{}“ passt schon zu „{}“ – mit ⇄ zusammenführen.": "“{0}” already matches “{1}” – merge them with ⇄.",
    "Status: aktiv oder erledigt.": "Status: active or done.",
    "Erledigt gibt es nur bei Fäden und Entscheidungen.": "Only plot threads and decisions can be done.",
    # ---------------------------------------------------------------- Ton und Bilder
    "Keine Bilderzeugung eingerichtet (DICETOGETHER_COMFYUI).": "Image generation is not set up (DICETOGETHER_COMFYUI).",
    "Kein Diktat eingerichtet (DICETOGETHER_DIKTAT).": "Dictation is not set up (DICETOGETHER_DIKTAT).",
    "Keine Stimme installiert (DICETOGETHER_STIMME).": "No voice installed (DICETOGETHER_STIMME).",
    "Audio erwartet.": "Audio expected.",
    "Nichts aufgenommen.": "Nothing was recorded.",
    "Die Aufnahme ist zu lang – bitte kürzer am Stück sprechen.": "The recording is too long – please speak in shorter pieces.",
    "Die Aufnahme ließ sich nicht umschreiben.": "The recording could not be transcribed.",
}


@lru_cache(maxsize=1)
def _begriffe() -> dict[str, str]:
    """Deutscher Name → englischer Name: Attribute, Fertigkeiten und alles aus dem Regelkatalog"""
    b = {name: englisch.ATTRIBUTE[k][1] for k, _, name in regeln.ATTRIBUTE}
    b |= {f[1]: englisch.FERTIGKEITEN[f[0]] for f in regeln.FERTIGKEITEN}
    for liste in regelwerk.katalog_json().values():
        if isinstance(liste, list):
            b |= {x["name"]: x["original"] for x in liste if isinstance(x, dict) and x.get("name") and x.get("original")}
    return b | {"Hitze": "Heat"}


class _Wert(str):
    def __format__(self, art: str) -> str:
        return _begriffe().get(self, str(self)) if art == "t" else str(self)


# Meldungen mit eingesetzten Werten als Muster; die mit dem meisten festen Text zuerst, damit „{} ist ausgeschaltet.“
# nicht „{} ist schon ausgeschaltet.“ abfängt
_MUSTER = [(re.compile("(.*)".join(map(re.escape, de.split("{}"))), re.S), en)
           for de, en in sorted(MELDUNGEN.items(), key=lambda m: -len(m[0])) if "{}" in de]


def meldung(text: str) -> str:
    """Die Meldung in der Sprache der Anfrage"""
    if SPRACHE.get() != "en":
        return text
    if text in MELDUNGEN:
        return MELDUNGEN[text]
    for muster, en in _MUSTER:
        if m := muster.fullmatch(text):
            return en.format(*map(_Wert, m.groups()))
    return text
