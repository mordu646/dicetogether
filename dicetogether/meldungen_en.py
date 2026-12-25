"""Servermeldungen auf Englisch. Im Code stehen sie nur deutsch; übersetzt wird erst beim Antworten (app.fehler).

Schlüssel = deutsche Meldung, wobei jeder eingesetzte Wert {} heißt. Im englischen Text stehen die Werte als {0}, {1} …
in der Reihenfolge des deutschen Satzes; {0:t} übersetzt zusätzlich den Wert selbst (Fertigkeiten, Gegenstände),
{0:l} eine Aufzählung („a, b“) Teil für Teil. ANZEIGE sind Texte, die gespeichert sind oder an alle gehen (Würfe,
Wirkungen, Hinweise im Bogen): Die übersetzt erst der Browser (`uebersetzt` in gemeinsam.js, gleiche Regeln).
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


ANZEIGE = {
    # ---------------------------------------------------------------- Würfe
    "{} ({})": "{0:t} ({1:t})",
    "Rettungswurf Körper": "Physical saving throw",
    "Rettungswurf Ausweichen": "Evasion saving throw",
    "Rettungswurf Geist": "Mental saving throw",
    "Rettungswurf Glück": "Luck saving throw",
    "Angriff: {}": "Attack: {0:t}",
    "Angriff: {} → {}": "Attack: {0:t} → {1}",
    "Angriff auf {}": "Attack on {0}",
    "Schaden: {}": "Damage: {0}",
    "Initiative: Gruppe": "Initiative: group",
    "Initiative: Gegner": "Initiative: enemies",
    "Erstellung {}: {}": "Creating {0}: {1:t}",
    "{} – Wachstum": "{0:t} – Growth",
    "{} – Lernen": "{0:t} – Learning",
    "Lebenspunkte {}": "Hit points {0}",
    "Hintergrund": "Background",
    "Umstände": "circumstances",
    "ungeübt": "untrained",
    "Angriffsbonus": "attack bonus",
    "Angriff": "attack",
    "Zuschlag": "modifier",
    "fest": "fixed",
    "Fertigkeit": "skill",
    "Attribut": "attribute",
    "Waffe": "weapon",
    "Probe": "check",
    "Natürliche 1 – daneben": "Natural 1 – miss",
    "Natürliche 20 – Treffer": "Natural 20 – hit",
    "{}W6, die zwei besten zählen ({})": "{0}d6, the best two count ({1:t})",
    "zweimal gewürfelt, der bessere zählt ({})": "rolled twice, the better one counts ({0:t})",
    "{} verliert {} LP ({}/{})": "{0} loses {1} HP ({2}/{3})",
    "{} verliert {} LP ({}/{}) – ausgeschaltet": "{0} loses {1} HP ({2}/{3}) – out of action",
    "Wiederholung durch {} – nur dieser Wurf zählt": "Reroll thanks to {0:t} – only this roll counts",
    # ---------------------------------------------------------------- laufende Wirkungen
    "bis Szenenende": "until the end of the scene",
    "noch {} Runde": "{0} round left",
    "noch {} Runden": "{0} rounds left",
    "bis sie beendet wird": "until ended",
    "Systembelastung +{}": "System Strain +{0}",
    "{} LP": "{0} HP",
    "{} LP, Systembelastung +{}": "{0} HP, System Strain +{1}",
    "+10 LP, Verletzungswurf −1": "+10 HP, −1 on the Major Injury roll",
    "+2 auf Treffer, Schaden, Schock, Moral; Trauma gegen dich +2":
        "+2 to hit, damage, Shock, Morale; Trauma against you +2",
    "bewusstlos (falls der Rettungswurf misslang)": "unconscious (if the saving throw failed)",
    "Erinnerung gelöscht bis zum nächsten Schlaf": "memory erased until the next sleep",
    "Krämpfe": "convulsions",
    "erlebt eine Erinnerung wieder (1W6 Stunden)": "relives a memory (1d6 hours)",
    "+2 auf Treffer, Moralwurf wiederholen": "+2 to hit, reroll Morale",
    "scheintot (24 Stunden)": "seemingly dead (24 hours)",
    "+2 auf Moral, keine Skrupel": "+2 Morale, no scruples",
    "Rausch": "high",
    "Bewegung gegen Cyberspace-Hauptaktion tauschen (je 1 Systembelastung)":
        "trade a move for a cyberspace Main Action (1 System Strain each)",
    # ---------------------------------------------------------------- Hinweise im Bogen
    "Spezialist: unter „Wahl“ die Fertigkeit eintragen (z. B. Programmieren) – sonst würfelt die Probe nur 2W6.":
        "Specialist: enter the skill under “Choice” (e.g. Program) – otherwise the check only rolls 2d6.",
    "Spezialist gilt nur für eine Nicht-Kampffertigkeit – Schießen, Nahkampf und Faustkampf würfeln weiter 2W6.":
        "Specialist only works for a non-combat skill – Shoot, Stab and Punch still roll 2d6.",
    "Naturbelassen: unter „Wahl“ noch {} Attribut{} eintragen (z. B. WEI) – jedes gibt +1 auf den Modifikator, "
    "höchstens +3.": "All Natural: enter {0} more attribute(s) under “Choice” (e.g. WIS) – each gives +1 to the "
                     "modifier, up to +3.",
    "Wunderkind: das 18er-Attribut unter „Vorzüge“ auswählen.": "Prodigy: pick the attribute with 18 under “Edges”.",
    # ---------------------------------------------------------------- Rückmeldungen (benutzen, aufsteigen, Punkte)
    "💊 {} benutzt {}": "💊 {0} uses {1:t}",
    "💊 {} benutzt {}: {}": "💊 {0} uses {1:t}: {2:l}",
    "💊 {} benutzt {} bei {}": "💊 {0} uses {1:t} on {2}",
    "💊 {} benutzt {} bei {}: {}": "💊 {0} uses {1:t} on {2}: {3:l}",
    "🎒 {} verbraucht {}": "🎒 {0} uses up {1:t}",
    "🎒 {} verbraucht {} → {}": "🎒 {0} uses up {1:t} → {2:t}",
    "stabilisiert": "stabilized",
    "{} LP ({}: {} + Heilen {})": "{0} HP ({1:t}: {2} + Heal {3})",
    "{} LP ({}: {})": "{0} HP ({1:t}: {2})",
    "{} LP (auch über das Maximum)": "{0} HP (even above the maximum)",
    "jetzt {}/{} LP": "now {0}/{1} HP",
    "wirkt bis Szenenende": "lasts until the end of the scene",
    "wirkt noch {} Runden": "lasts {0} rounds",
    "wirkt noch {} Runde": "lasts {0} round",
    "wirkt bis sie beendet wird": "lasts until ended",
    "⏳ {} bei {} lässt nach": "⏳ {0:t} wears off for {1}",
    "⏳ {} bei {} lässt nach: {}": "⏳ {0:t} wears off for {1}: {2:l}",
    "{} (jetzt {}/{} LP)": "{0:t} (now {1}/{2} HP)",
    "{} (jetzt {}/{} LP) – kampfunfähig!": "{0:t} (now {1}/{2} HP) – down!",
    "⬆ {} steigt auf Stufe {}: {}": "⬆ {0} reaches level {1}: {2:l}",
    "{} LP (W6: {}, KON {})": "{0} HP (d6: {1}, CON {2})",
    "{} LP (W6: {}, KON {}, Zäh +2)": "{0} HP (d6: {1}, CON {2}, Hard To Kill +2)",
    "{} Fertigkeitspunkte": "{0} skill points",
    "neuer Schwerpunkt (oder Stufe 2 eines vorhandenen) wählbar": "pick a new Focus (or level 2 of one you have)",
    "Angriffsbonus +1": "attack bonus +1",
    "📈 {}: {} {} → {} (−{} Punkte, {} übrig)": "📈 {0}: {1:t} {2} → {3} (−{4} points, {5} left)",
    # ---------------------------------------------------------------- neue Figur: Name und Startnotizen
    "Neuer Charakter": "New character",
    "Hacker: acht Programmteile (Verben/Subjekte) nach Wahl.": "Hacker: eight program elements (Verbs/Subjects) of your choice.",
    "Fahrzeugbudget Stufe 1: 5.000 $ (inkl. Ausbau).": "Vehicle budget at level 1: $5,000 (including mods).",
    "Drohnenbudget Stufe 1: 1.000 $; Fernsteuer-Implantat inklusive.":
        "Drone budget at level 1: $1,000; remote control implant included.",
    "Lebensstil: ein Monat Mittelschicht ist bezahlt.": "Lifestyle: one month of middle class is paid for.",
    "Verdrahtet: Cyberware bis {} aussuchen (Einbau gratis, zwei Monate Wartung bezahlt).":
        "Wired: pick cyberware up to {0:g} (installation free, two months of maintenance paid).",
    "Verdrahtet: Cyberware für {} eingebaut, zwei Monate Wartung bezahlt.":
        "Wired: cyberware for {0:g} installed, two months of maintenance paid.",
    # ---------------------------------------------------------------- Hitze
    "Grundregel: Wie sehr Konzerne und Stadt der Gruppe auf den Fersen sind (0–10+).":
        "Core rule: how hard the corps and the city are after the group (0–10+).",
    "Die Konzerne lassen die Gruppe in Ruhe – saubere Profis sind nützlich.":
        "The corps leave the group alone – clean professionals are useful.",
    "Die Büros und Wachen der Opfer meiden; sonst keine Jagd. Gefangene überleben meist.":
        "Stay away from the victims' offices and guards; otherwise nobody hunts you. Captives usually survive.",
    "Ernsthafte Verfolgung bei Aufträgen; Gefangene werden eher getötet.":
        "Serious pursuit during jobs; captives are more likely to be killed.",
    "Man will die Gruppe tot sehen: mindestens ein Killerteam ist auf ihrer Spur – untertauchen oder kämpfen.":
        "Someone wants the group dead: at least one kill team is on its trail – lie low or fight.",
    "Mehrere, deutlich stärkere Teams jagen die Gruppe; nur ein blutiger Sieg schreckt sie ab.":
        "Several much stronger teams are hunting the group; only a bloody victory scares them off.",
    "Ein Megakonzern oder die Stadt selbst will die Gruppe und alle ihre Leute vernichten.":
        "A megacorp or the city itself wants to destroy the group and everyone close to it.",
    "Stadtpolizist getötet": "City cop killed",
    "vier oder mehr Polizisten getötet": "four or more cops killed",
    "einfacher Konzernangestellter (nicht Wache) getötet": "ordinary corp employee (not a guard) killed",
    "Filialleitung getötet": "branch manager killed",
    "Regionalleitung getötet": "regional manager killed",
    "Konzernchef getötet": "corp CEO killed",
    "Splittergranaten oder kleine Sprengsätze": "frag grenades or small explosives",
    "Wände gesprengt": "walls blown up",
    "Konzerngebäude gesprengt": "corp building blown up",
    "wichtiges Konzerngebäude gesprengt": "important corp building blown up",
    "großflächige Zerstörung": "large-scale destruction",
    "Giftgas oder weit verteiltes Gift": "poison gas or widely spread poison",
    "wichtigen Konzernplan vereitelt": "important corp plan foiled",
    "entscheidenden Konzernplan vereitelt": "crucial corp plan foiled",
    "🔥 Hitze {} → {}: {}": "🔥 Heat {0} → {1}: {2:t}",
    "🔥 Hitze {} → {} ({}): {}": "🔥 Heat {0} → {1} ({2:t}): {3:t}",
    "🔥 Hitze bleibt bei {}": "🔥 Heat stays at {0}",
    "🔥 Hitze bleibt bei {} ({})": "🔥 Heat stays at {0} ({1:t})",
    "{} zahlt {} $ Strafe": "{0} pays a ${1} fine",
    "Strafe gegen Hitze": "Fine to lower Heat",
    "{} Strafe – Hitze −1": "{0:g} fine – Heat −1",
    "{} hat zu wenig Geld – keine Strafe gezahlt": "{0} doesn't have enough money – no fine paid",
    # ---------------------------------------------------------------- Nachtrag ins Gedächtnis (Wiki)
    "Die KI hat unterwegs abgebrochen (siehe Server-Log) – bisherige Vorschläge bleiben.":
        "The AI stopped along the way (see the server log) – the suggestions so far are kept.",
    "Schon {} Vorschläge – erst diese übernehmen, dann noch einmal nachtragen (Notiertes schlägt die KI nicht wieder vor).":
        "Already {0} suggestions – add these first, then catch up again (the AI won't suggest what is already noted).",
    "🛠 {}: Bogen ans Regelwerk angepasst – {}": "🛠 {0}: sheet matched to the rules – {1}",
}

# Regelcheck (pruefung.py): geht nur an den, der ihn öffnet, darum übersetzt ihn der Server. Nicht für den Browser –
# so kurze Muster wie „Waffe {}“ träfen dort auch selbst benannte freie Würfe.
BEFUNDE = {
    "Nichts anzupassen.": "Nothing to change.",
    "{}: Stufe {}": "{0:t}: level {1}",
    "Lebenspunkte: {}": "Hit points: {0}",
    "Waffe {}": "Weapon: {0:t}",
    "Rüstung {}": "Armor: {0:t}",
    "Cyberware {}": "Cyberware: {0:t}",
    "Auf Level {} geht jede Fertigkeit höchstens bis Stufe {} (Stufe 2 ab Level 3, Stufe 3 ab Level 6, Stufe 4 ab Level 9).":
        "At character level {0} every skill goes up to level {1} at most (skill level 2 from character level 3, "
        "3 from level 6, 4 from level 9).",
    "LP werden je Level gewürfelt: 1W6 + KON-Modifikator ({}). Auf Level {} sind selbst mit lauter Sechsen höchstens {} LP "
    "möglich. Andere Attribute zählen für die LP nicht.":
        "HP are rolled per level: 1d6 + CON modifier ({0}). At level {1}, even rolling nothing but sixes gives {2} HP at "
        "most. Other attributes don't count for HP.",
    "LP werden je Level gewürfelt: 1W6 + KON-Modifikator ({}) + 2 (Zäh). Auf Level {} sind selbst mit lauter Sechsen "
    "höchstens {} LP möglich. Andere Attribute zählen für die LP nicht.":
        "HP are rolled per level: 1d6 + CON modifier ({0}) + 2 (Hard To Kill). At level {1}, even rolling nothing but "
        "sixes gives {2} HP at most. Other attributes don't count for HP.",
    "Die Werte einer Katalogwaffe stehen fest; Verbesserungen laufen über Mods, nicht über die Würfel.":
        "The values of a weapon from the rules are fixed; improvements come from mods, not from the dice.",
    "Die Rüstungsklasse steht in der Rüstungstabelle fest.": "The Armor Class is fixed in the armor table.",
    "Die Systembelastung eines Implantats steht in der Cyberware-Liste fest.":
        "The System Strain of an implant is fixed in the cyberware list.",
    "Stufe {}": "level {0}",
    "höchstens {} LP": "{0} HP at most",
    "Schaden {}": "damage {0:t}",
    "Trauma-Würfel {}": "Trauma Die {0:t}",
    "Schaden {}, Trauma-Würfel {}": "damage {0:t}, Trauma Die {1:t}",
    "RK nah {}": "AC melee {0}",
    "RK fern {}": "AC ranged {0}",
    "RK nah {}, RK fern {}": "AC melee {0}, AC ranged {1}",
    "Systembelastung {}": "System Strain {0}",
}

# Gegenstände in den Bögen: „Traumapflaster (3 Stück)“
EINHEITEN = {"Stück": "pcs", "Ladungen": "charges", "Dosen": "doses", "Schuss": "rounds"}

# Meldungen des Tisches in der Erzählung. Der Server übersetzt sie beim Schreiben und legt das Englische dazu (Feld „en“),
# weil auch Regelcheck-Texte und Fehlermeldungen darin vorkommen, die der Browser nicht kennt.
TISCH = {
    "🎒 {}: {} → {}": "🎒 {0}: {1:t} → {2:t}",
    "🎒 {}: {} → jetzt {} (griffbereit)": "🎒 {0}: {1:t} → now {2:t} (readied)",
    "🎒 {}: {} → jetzt {} (verstaut)": "🎒 {0}: {1:t} → now {2:t} (stowed)",
    "🎒 {}: {} (griffbereit)": "🎒 {0}: {1:t} (readied)",
    "🎒 {}: {} (verstaut)": "🎒 {0}: {1:t} (stowed)",
    "🎒 {}: {} abgegeben": "🎒 {0}: {1:t} given away",
    "🎒 {}: {} (Waffe, {})": "🎒 {0}: {1:t} (weapon, {2:t})",
    "🎒 {}: {} angezogen (RK {}/{})": "🎒 {0}: {1:t} put on (AC {2}/{3})",
    "🎒 {}: {} angezogen (RK {}/{}), {} verstaut": "🎒 {0}: {1:t} put on (AC {2}/{3}), {4:t} stowed",
    "Spezial": "special",
    "💰 {}: {} Credits ({})": "💰 {0}: {1} credits ({2})",
    "⚠ {}": "⚠ {0:t}",
    "Runde {}: Die Gegner sind am Zug.": "Round {0}: The enemies take their turn.",
    "🏁 Sitzung {} beendet.": "🏁 Session {0} has ended.",
    "⭐ {} +{} EP (jetzt {})": "⭐ {0} +{1} XP (now {2})",
    "⭐ {} +{} EP (jetzt {}) – {}": "⭐ {0} +{1} XP (now {2}) – {3}",
    "⭐ {} +{} EP (jetzt {}) – ⬆ Stufe {} möglich!": "⭐ {0} +{1} XP (now {2}) – ⬆ level {3} available!",
    "⭐ {} +{} EP (jetzt {}) – ⬆ Stufe {} möglich! – {}": "⭐ {0} +{1} XP (now {2}) – ⬆ level {3} available! – {4}",
}


@lru_cache(maxsize=1)
def namen() -> dict[str, str]:
    """Namen aus dem Regelkatalog (Waffen, Vorzüge, Cyberware …), wie sie in den Bögen stehen"""
    n = {x["name"]: x["original"] for liste in regelwerk.katalog_json().values() if isinstance(liste, list)
         for x in liste if isinstance(x, dict) and x.get("name") and x.get("original")}
    return n | englisch.STARTPAKET_EXTRA


@lru_cache(maxsize=1)
def begriffe() -> dict[str, str]:
    """Deutscher Name → englischer Name: Attribute (auch Kürzel), Fertigkeiten und alles aus dem Regelkatalog"""
    b = {de: en for k, kurz, name in regeln.ATTRIBUTE for de, en in zip((kurz, name), englisch.ATTRIBUTE[k])}
    b |= {f[1]: englisch.FERTIGKEITEN[f[0]] for f in regeln.FERTIGKEITEN}
    return b | namen() | {"Hitze": "Heat"}


@lru_cache(maxsize=1)
def cyberware_texte() -> dict[str, str]:
    """Typ, Tarnung und Wirkung der Cyberware, wie sie in den Bögen stehen"""
    cyber = {x["kurz"]: englisch.CYBERWARE[x["key"]] for x in regelwerk.CYBERWARE if x["key"] in englisch.CYBERWARE}
    return {**englisch.CYBER_ARTEN, **{de: englisch.TARNUNG[k] for k, de in regelwerk.TARNUNG.items()}, **cyber}


def fuer_browser() -> dict:
    """Was `uebersetzt` und die Bogenfelder in gemeinsam.js brauchen: Namen, Satzmuster, Beschreibungen der Cyberware"""
    wahl = {de.lower(): begriffe()[name] for k, name, _ in regeln.FERTIGKEITEN for de in (name, k)}
    wahl |= {de.lower(): begriffe()[kurz] for k, kurz, name in regeln.ATTRIBUTE for de in (name, kurz, k)}
    return {"begriffe": begriffe(), "namen": namen(), "einheiten": EINHEITEN, "wahl": wahl, "cyberware": cyberware_texte(),
            "muster": sorted(ANZEIGE.items(), key=_vorrang)}


def _vorrang(m: tuple[str, str]) -> tuple[bool, int]:
    """Erst Muster, die mit festem Text beginnen, dann die mit dem meisten festen Text – so fängt „{} ist ausgeschaltet.“
    nicht „{} ist schon ausgeschaltet.“ ab und „{} LP, Systembelastung +{}“ nicht „💊 {} benutzt {}: {}“."""
    return m[0].startswith("{}"), -len(m[0].replace("{}", ""))


class _Wert(str):
    def __format__(self, art: str) -> str:
        if art == "t":
            return englisch_text(self)
        if art == "l":  # Kommas in Klammern trennen nicht
            return ", ".join(_uebersetzt(t) for t in re.split(r", (?![^()]*\))", self))
        if art == "g":  # Geld aus regelwerk.zeigen_preis
            return "$" + self.removesuffix(" $").replace(".", ",")
        return str(self)


_ALLE = MELDUNGEN | ANZEIGE | BEFUNDE | TISCH
# Texte mit eingesetzten Werten als Muster
_MUSTER = [(re.compile("(.*?)".join(map(re.escape, de.split("{}"))), re.S), en)
           for de, en in sorted(_ALLE.items(), key=_vorrang) if "{}" in de]


def _uebersetzt(text: str) -> str:
    if text in _ALLE:
        return _ALLE[text]
    for muster, en in _MUSTER:
        if m := muster.fullmatch(text):
            return en.format(*map(_Wert, m.groups()))
    return englisch.wuerfel(text) if regeln.FORMEL.match(text) else text


def _mit_anzahl(text: str, woerter: dict[str, str]) -> str | None:
    """„Medkit (3 Ladungen)“ → “Medkit (3 charges)”; None, wenn keine Anzahl dabeisteht"""
    if (m := re.fullmatch(r"(.*) \((\d+) ([^\s)]+)\)", text)) and m[3] in EINHEITEN:
        return f"{woerter.get(m[1], m[1])} ({m[2]} {EINHEITEN[m[3]]})"
    return None


def bogen(c: dict) -> dict:
    """Bogen mit englischen Namen aus dem Regelwerk – wie FELDARTEN in tisch.js. Eigene Namen und Texte bleiben."""
    def name(text: str) -> str:
        return namen().get(text) or _mit_anzahl(text, namen()) or text

    def zeilen(liste: str, **felder) -> list[dict]:
        return [{**z, "name": name(z["name"]), **{f: wie(z[f]) for f, wie in felder.items()}} for z in c[liste]]

    def cyber(text: str) -> str:
        return cyberware_texte().get(text, text)

    return {**c, "hintergrund": name(c["hintergrund"]), "vorzuege": [name(v) for v in c["vorzuege"]],
            "ruestung": {**c["ruestung"], "name": name(c["ruestung"]["name"])},
            "schwerpunkte": zeilen("schwerpunkte"), "griffbereit": zeilen("griffbereit"), "verstaut": zeilen("verstaut"),
            "waffen": zeilen("waffen", schaden=englisch.wuerfel, trauma_wuerfel=englisch.wuerfel,
                             schock=lambda s: s.replace("RK", "AC")),
            "cyberware": zeilen("cyberware", typ=cyber, tarnung=cyber, wirkung=cyber)}


def englisch_text(text: str) -> str:
    """Begriff der Regeln (auch mit Anzahl: „Medkit (3 Ladungen)“) oder Satz des Tisches auf Englisch, unabhängig von
    der Sprache der Anfrage"""
    return _mit_anzahl(text, begriffe()) or begriffe().get(text) or _uebersetzt(text)


def englisch_zeilen(text: str) -> str:
    """Tisch-Meldung in der Erzählung, Zeile für Zeile"""
    return "\n".join(map(_uebersetzt, text.split("\n")))


def meldung(text: str) -> str:
    """Die Meldung in der Sprache der Anfrage"""
    return _uebersetzt(text) if SPRACHE.get() == "en" else text


def meldungen(text: str) -> str:
    """Mehrere Zeilen, jede für sich"""
    return "\n".join(map(meldung, text.split("\n")))
