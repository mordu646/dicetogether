"""Regelkatalog für Cities Without Number (kostenlose Fassung): Charaktererstellung und Ausrüstung.

Die Spielwerte (Schaden, Rüstungsklasse, Preise, Tabellen) stammen aus dem Regelwerk; Namen sind übersetzt, alle
Beschreibungen sind eigene Kurzfassungen – kein Buchtext. Der englische Originalname steht jeweils mit dabei, damit
man im PDF nachschlagen kann und die KI auch englische Namen zuordnen kann.

Fertigkeiten verwenden die Schlüssel aus regeln.FERTIGKEITEN. In Tabellen gibt es außerdem:
  kampf = eine Kampffertigkeit nach Wahl (Schießen, Nahkampfwaffen, Faustkampf), fertigkeit = beliebige Fertigkeit,
  stat1 = +1 auf ein Attribut, koerper2 = +2 auf STÄ/GES/KON (teilbar), geist2 = +2 auf INT/WEI/CHA (teilbar).
"""
from __future__ import annotations

import functools

from . import regeln

# ---------------------------------------------------------------- Charaktererstellung

STANDARDWERTE = [14, 12, 11, 10, 9, 7]   # statt würfeln, frei verteilbar (dann keine 14 extra)
STARTGELD = 500                          # dazu ein Gegenstand bis 1000 $ (oder ein Startpaket)
STARTTEIL_MAX = 1000
STARTLEBENSSTIL = "mittelschicht"        # ein Monat ist schon bezahlt


def _hg(key, name, original, kurz, frei, schnell, wachstum, lernen):
    return {"key": key, "name": name, "original": original, "kurz": kurz, "frei": frei, "schnell": schnell.split(),
            "wachstum": wachstum.split(), "lernen": lernen.split()}


# Reihenfolge = W20-Tabelle
HINTERGRUENDE = [
    _hg("streuner", "Straßenstreuner", "Bum", "Hat auf der Straße überlebt, wo andere untergehen.",
        "ueberleben", "kontakte schleichen", "stat1 koerper2 koerper2 geist2 ueberleben fertigkeit",
        "kampf ueberleben kontakte schleichen bemerken reden reparieren handeln"),
    _hg("buerokrat", "Bürokrat", "Bureaucrat", "Hat in einer Stadtbehörde die Maschine am Laufen gehalten.",
        "verwalten", "wissen reden", "stat1 geist2 geist2 geist2 verwalten fertigkeit",
        "verwalten wissen reden programmieren fuehren handeln bemerken fertigkeit"),
    _hg("klerus", "Geistlicher", "Clergy", "Predigt in den Slums – ob mit Kirche im Rücken oder auf eigene Faust.",
        "fuehren", "reden kontakte", "stat1 geist2 geist2 geist2 kontakte fertigkeit",
        "fuehren reden kontakte auftreten wissen heilen bemerken fertigkeit"),
    _hg("coder", "Coder", "Coder", "Hat für irgendwen Code geschrubbt.",
        "programmieren", "verwalten reparieren", "stat1 geist2 geist2 geist2 programmieren fertigkeit",
        "programmieren verwalten reparieren reden kontakte wissen bemerken fertigkeit"),
    _hg("konzernschutz", "Konzernschutz", "Corp Security", "War Muskelkraft für einen Konzern vor Ort.",
        "kampf", "bemerken kraftakt", "stat1 koerper2 koerper2 koerper2 kampf fertigkeit",
        "kampf verwalten kontakte bemerken kraftakt heilen schleichen fuehren"),
    _hg("konzerner", "Konzerner", "Corper", "Ein gesichtsloses Rädchen in der Konzernmaschine.",
        "arbeiten", "reden kontakte", "stat1 stat1 koerper2 geist2 fertigkeit fertigkeit",
        "arbeiten reden kontakte kampf bemerken schleichen reparieren fertigkeit"),
    _hg("krimineller", "Krimineller", "Criminal", "Dieb, Räuber oder Schlimmeres.",
        "schleichen", "bemerken kontakte", "stat1 stat1 koerper2 geist2 schleichen fertigkeit",
        "kampf schleichen bemerken kontakte reden ueberleben kraftakt fuehren"),
    _hg("arzt", "Arzt", "Doctor", "Konzernmediziner oder Straßendoc.",
        "heilen", "bemerken wissen", "stat1 koerper2 geist2 geist2 heilen fertigkeit",
        "heilen bemerken wissen reden verwalten kontakte reparieren fertigkeit"),
    _hg("drohnenjockey", "Drohnenjockey", "Drone Jockey", "Hat Drohnen als Rückendeckung gesteuert.",
        "fahren", "reparieren schiessen", "stat1 koerper2 koerper2 geist2 fahren fertigkeit",
        "fahren reparieren schiessen bemerken schleichen kraftakt programmieren fertigkeit"),
    _hg("ganger", "Ganger", "Ganger", "Fußvolk einer Straßengang.",
        "kampf", "kontakte ueberleben", "stat1 koerper2 koerper2 geist2 kampf fertigkeit",
        "kampf kontakte ueberleben bemerken schleichen reden reparieren fertigkeit"),
    _hg("arbeiter", "Tagelöhner", "Laborer", "Hat geschuftet, wo es gerade Arbeit gab.",
        "kraftakt", "arbeiten reparieren", "stat1 koerper2 koerper2 koerper2 kraftakt fertigkeit",
        "kraftakt arbeiten schleichen handeln ueberleben reparieren kampf fertigkeit"),
    _hg("gesetz", "Gesetzeshüter", "Law Enforcement", "Polizist – so wie Polizei heute eben ist.",
        "verwalten", "kampf bemerken", "stat1 koerper2 koerper2 geist2 verwalten fertigkeit",
        "verwalten kampf bemerken schleichen reden kontakte heilen fertigkeit"),
    _hg("manager", "Manager", "Manager", "Hat die Rädchen verwaltet.",
        "verwalten", "reden handeln", "stat1 geist2 geist2 geist2 verwalten fertigkeit",
        "verwalten reden handeln kontakte bemerken fuehren programmieren fertigkeit"),
    _hg("aussenlaender", "Außenländer", "Outlander", "Jenseits der Stadt im Ödland geboren.",
        "ueberleben", "fahren kampf", "stat1 geist2 koerper2 koerper2 ueberleben fertigkeit",
        "ueberleben fahren reparieren handeln schleichen kontakte kampf fertigkeit"),
    _hg("kuenstler", "Künstler", "Performer", "Musiker, Darsteller oder anderer Künstler.",
        "auftreten", "fuehren kontakte", "stat1 stat1 geist2 koerper2 auftreten fertigkeit",
        "auftreten fuehren kontakte reden handeln schleichen kampf fertigkeit"),
    _hg("soldat", "Soldat", "Soldier", "Hat für eine Regierung gekämpft.",
        "kampf", "kraftakt fuehren", "stat1 geist2 koerper2 koerper2 kampf fertigkeit",
        "kampf kraftakt fuehren bemerken ueberleben heilen verwalten fertigkeit"),
    _hg("spion", "Spion", "Spy", "Tief eingeschleust – für den eigentlichen Auftraggeber.",
        "schleichen", "bemerken reden", "stat1 stat1 geist2 koerper2 schleichen fertigkeit",
        "schleichen bemerken reden kontakte programmieren kraftakt kampf fertigkeit"),
    _hg("haendler", "Händler", "Trader", "Hausierer, Marktschreier oder Zwischenhändler.",
        "handeln", "bemerken kontakte", "stat1 geist2 geist2 koerper2 handeln fertigkeit",
        "handeln bemerken kontakte reparieren reden verwalten kampf fertigkeit"),
    _hg("escort", "Escort", "Streetwalker", "Hat sich verkauft – billig oder in der gehobenen Klasse.",
        "reden", "auftreten kontakte", "stat1 stat1 koerper2 geist2 reden fertigkeit",
        "reden auftreten kontakte handeln schleichen bemerken heilen fertigkeit"),
    _hg("techniker", "Techniker", "Technician", "Freiberuflich oder beim Konzern angestellt.",
        "reparieren", "programmieren kraftakt", "stat1 koerper2 geist2 geist2 reparieren fertigkeit",
        "reparieren programmieren kraftakt handeln bemerken kontakte fahren fertigkeit"),
]

# Vorzüge (Edges): zwei bei der Erschaffung, ein dritter ab Stufe 5.
# fertigkeit = Bonusfertigkeit (kampf / fertigkeit = nach Wahl); effekt = was der Bogen automatisch umsetzt
VORZUEGE = [
    {"key": "gebildet", "name": "Gebildet", "original": "Educated", "fertigkeit": "fertigkeit",
     "kurz": "Eine Bonusfertigkeit nach Wahl; bei jedem Stufenaufstieg ein Fertigkeitspunkt mehr."},
    {"key": "vermittler", "name": "Vermittler", "original": "Face", "fertigkeit": "kontakte",
     "kurz": "Kontakte als Bonus. Einmal pro Spielwoche einen vorübergehenden Bekannten nach Wunsch herbeizaubern."},
    {"key": "fokussiert", "name": "Fokussiert", "original": "Focused", "effekt": "schwerpunkt",
     "kurz": "Ein zusätzlicher Schwerpunkt (mehrfach wählbar)."},
    {"key": "phantom", "name": "Phantom", "original": "Ghost", "fertigkeit": "schleichen",
     "kurz": "Schleichen als Bonus; Rückzug im Kampf kostet keine Hauptaktion; einmal pro Szene einen misslungenen "
             "Schleichwurf wiederholen; einmal pro Tag 10 m ungesehen bewegen."},
    {"key": "hacker", "name": "Hacker", "original": "Hacker", "fertigkeit": "programmieren", "cyberware": ["schaedelbuchse"],
     "kurz": "Programmieren als Bonus; Start mit Schädelbuchse, Schrott-Deck und acht Programmteilen; jede Runde "
             "eine zusätzliche Hauptaktion nur fürs Hacken."},
    {"key": "zaeh", "name": "Zäh", "original": "Hard To Kill", "effekt": "zaeh",
     "kurz": "Lebenspunkte mit 1W6+2 statt 1W6 pro Stufe; Trauma-Schwelle +1 (7 statt 6)."},
    {"key": "todesstoss", "name": "Todesstoß", "original": "Killing Blow", "fertigkeit": "kampf",
     "kurz": "Kampffertigkeit als Bonus; jeder LP-Schaden +1 pro zwei Stufen (aufgerundet); Trauma-Würfel +1."},
    {"key": "meisterhaft", "name": "Meisterhaft", "original": "Masterful Expertise",
     "kurz": "Einmal pro Szene einen misslungenen Wurf einer Nicht-Kampffertigkeit wiederholen."},
    {"key": "treffsicher", "name": "Treffsicher", "original": "On Target", "fertigkeit": "kampf", "effekt": "auf_ziel",
     "kurz": "Kampffertigkeit als Bonus; Angriffsbonus = volle Stufe statt halbe."},
    {"key": "wunderkind", "name": "Wunderkind", "original": "Prodigy", "effekt": "wunderkind",
     "kurz": "Ein Attribut außer KON wird 18 und gibt +3 statt +2. Nicht mit der Außenseiter-Regel."},
    {"key": "glueckspilz", "name": "Glückspilz", "original": "Operator's Fortune",
     "kurz": "Einmal pro Sitzung bei einem Unglück 1W6: 1 nichts, 2–5 abgewendet, 6 trifft stattdessen einen Gegner."},
    {"key": "veteranenglueck", "name": "Veteranenglück", "original": "Veteran's Luck",
     "kurz": "Einmal pro Szene einen Treffer gegen sich zum Fehlschlag machen – oder einen eigenen Fehlschuss zum Treffer."},
    {"key": "stimme_der_strasse", "name": "Stimme der Straße", "original": "Voice of the People",
     "kurz": "Bekannter Künstler oder Aufwiegler: beide Stufen des Schwerpunkts Popidol und ein Freund als Kontakt."},
    {"key": "verdrahtet", "name": "Verdrahtet", "original": "Wired",
     "kurz": "Start mit Cyberware im Wert bis 200.000 $ (Einbau gratis, zwei Monate Wartung bezahlt)."},
]

# Schwerpunkte (Foci): einer bei der Erschaffung; die meisten haben zwei Stufen.
# fertigkeiten = Bonusfertigkeiten je Stufe („a|b“ = eine von beiden)
SCHWERPUNKTE = [
    {"key": "fahrass", "name": "Fahr-Ass", "original": "Ace Driver", "fertigkeiten": [["fahren"], ["reparieren"]],
     "stufen": ["Fahrzeuge im Wert des Fahrzeugbudgets; einmal pro Szene einen Fahr- oder Wartungswurf wiederholen.",
                "Gefahrene Fahrzeuge Tempo +1; je Fahrzeug eine kostenlose Modifikation."]},
    {"key": "wachsam", "name": "Wachsam", "original": "Alert", "fertigkeiten": [["bemerken"], []],
     "stufen": ["Nie überrascht, keine Hinrichtungsangriffe gegen dich; die Gruppe würfelt Initiative zweimal.",
                "Du handelst in jeder Runde zuerst."]},
    {"key": "naturbelassen", "name": "Naturbelassen", "original": "All Natural", "fertigkeiten": [["fertigkeit"]],
     "stufen": ["Keine Cyberware möglich. Ein Attributmodifikator +1 (weitere auf Stufe 3, 5, 7, 10); keine schweren "
                "Verletzungen."]},
    {"key": "waffenmeister", "name": "Waffenmeister", "original": "Armsmaster", "fertigkeiten": [["nahkampf"], []],
     "stufen": ["Nahkampf- und Wurfwaffen sofort ziehen; Nahkampfwaffen-Stufe auf Schaden und Schock.",
                "Schock wirkt immer wie gegen RK 10; +1 auf Nahkampf- und Wurfangriffe."]},
    {"key": "attentaeter", "name": "Attentäter", "original": "Assassin", "fertigkeiten": [["schleichen"], []],
     "stufen": ["Eine messer- oder pistolengroße Waffe unauffindbar verstecken; Schüsse aus der Überraschung auf "
                "kürzeste Distanz treffen immer.",
                "Beim Hinrichtungsangriff zusätzlich bewegen."]},
    {"key": "autoritaet", "name": "Autorität", "original": "Authority", "fertigkeiten": [["fuehren"], []],
     "stufen": ["Einmal pro Tag eine Bitte an einen nicht feindseligen NSC (CHA/Führen gegen seine Moral).",
                "Deine Gefolgsleute bekommen Moral- und Trefferbonus in Höhe deiner Führen-Stufe und +1 auf Würfe."]},
    {"key": "nahkaempfer", "name": "Nahkämpfer", "original": "Close Combatant", "fertigkeiten": [["kampf"], []],
     "stufen": ["Pistolen im Nahkampf ohne Abzug; Schock von Nahkämpfern prallt an dir ab.",
                "Dein Nahkampf-Schock wirkt wie gegen RK 10; Rückzug kostet keine Hauptaktion."]},
    {"key": "cyberdoc", "name": "Cyberdoc", "original": "Cyberdoc", "fertigkeiten": [["reparieren", "heilen"], []],
     "stufen": ["Start mit Cyberdoc-Koffer, Einbau schon mit Heilen-0, +2 auf Implantat-Operationen; deine Wartung "
                "senkt die Systembelastung um 1.",
                "Wartung senkt die Belastung um 2, Einbau gelingt immer; je Patient eine Modifikation gratis."]},
    {"key": "scharfschuetze", "name": "Kunstschütze", "original": "Deadeye", "fertigkeiten": [["schiessen"], []],
     "stufen": ["Fernwaffen sofort ziehen; Gewehre im Nahkampf mit −4; Schießen-Stufe auf den Schaden.",
                "Schnelles Nachladen; Fernwaffen jeder Größe im Nahkampf; einmal pro Szene unbewegte Ziele sicher treffen."]},
    {"key": "diplomat", "name": "Diplomat", "original": "Diplomat", "fertigkeiten": [["reden"], []],
     "stufen": ["Sprichst alle Sprachen der Stadt; beim Verhandeln Einsen neu würfeln.",
                "Einmal pro Sitzung die Reaktion eines NSC um eine Stufe freundlicher machen."]},
    {"key": "drohnenpilot", "name": "Drohnenpilot", "original": "Drone Pilot",
     "fertigkeiten": [["fahren", "reparieren"], []],
     "stufen": ["Fernsteuer-Implantat und Drohnen im Wert des Drohnenbudgets; Reparatur ohne Ersatzteile.",
                "Mehr Drohnenbefehle pro Runde; deine Drohnen +2 auf Treffer."]},
    {"key": "programmierer", "name": "Programmier-Genie", "original": "Expert Programmer",
     "fertigkeiten": [["programmieren"], []],
     "stufen": ["Zusätzliche Programmteile (Stufe + 2); einmal pro Tag ein Subjekt-Programm umschreiben.",
                "Programme brauchen halb so viel Speicher; dein Deck bekommt CPU-Bonus = Programmieren-Stufe."]},
    {"key": "heiler", "name": "Heiler", "original": "Healer", "fertigkeiten": [["heilen"], []],
     "stufen": ["Jede Runde nebenbei einen Sterbenden stabilisieren; Heilen-Würfe mit 3W6, niedrigster fällt weg.",
                "Medikamente heilen doppelt; zehn Minuten Erste Hilfe heilt die ganze Gruppe um 1W6+Heilen."]},
    {"key": "anfuehrer", "name": "Gefolgschaft", "original": "Henchkeeper", "fertigkeiten": [["fuehren"], []],
     "stufen": ["Findet in jeder Gegend schnell Handlanger (einer je drei Stufen); sie kämpfen nur in Notwehr.",
                "Die Handlanger sind treu, kampferprobt und kämpfen für dich."]},
    {"key": "viele_gesichter", "name": "Viele Gesichter", "original": "Many Faces", "fertigkeiten": [["schleichen"]],
     "stufen": ["Echte Zweitidentitäten in allen Datenbanken (eine je drei Stufen); Ersatz in einer Woche."]},
    {"key": "popidol", "name": "Popidol", "original": "Pop Idol", "fertigkeiten": [["auftreten"], []],
     "stufen": ["Einmal pro Woche rund hundert Fans für eine harmlose Aktion mobilisieren oder Spenden sammeln.",
                "Hundert Fans pro Stufe, verdeckt über Fanführer; mehr Spenden; CHA-Modifikator +1."]},
    {"key": "herumtreiber", "name": "Herumtreiber", "original": "Roamer",
     "fertigkeiten": [["ueberleben", "fahren"], []],
     "stufen": ["Sprichst die Sprachen der Region, verirrst dich nie; Fahrzeuge im Wert des Fahrzeugbudgets.",
                "Einmal pro Szene einen Wurf zu Reise oder Fahrzeug wiederholen."]},
    {"key": "unterschlupf", "name": "Unterschlupf", "original": "Safe Haven", "fertigkeiten": [["schleichen"], []],
     "stufen": ["Nach einer Woche im Viertel ein sicheres Versteck samt Notfall-Doc (so viele wie deine Stufe).",
                "Die Verstecke stehen unter dem Schutz der örtlichen Macht und haben Werkstatt oder Klinik."]},
    {"key": "schockangriff", "name": "Schockangriff", "original": "Shocking Assault",
     "fertigkeiten": [["faustkampf|nahkampf"], []],
     "stufen": ["Der Schock deiner Waffe wirkt immer wie gegen RK 10.", "+2 auf den Schock aller Nahkampfangriffe."]},
    {"key": "scharfes_auge", "name": "Scharfes Auge", "original": "Sniper's Eye", "fertigkeiten": [["schiessen"], []],
     "stufen": ["Beim Hinrichtungsschuss und Zielschießen 3W6, niedrigster fällt weg.",
                "Hinrichtungsschüsse treffen immer; Rettungswurf des Ziels −4, doppelter Schaden."]},
    {"key": "spezialist", "name": "Spezialist", "original": "Specialist", "fertigkeiten": [["fertigkeit"], []],
     "mehrfach": True,
     "stufen": ["Eine Nicht-Kampffertigkeit als Bonus; Würfe darin mit 3W6, niedrigster fällt weg.",
                "Würfe darin mit 4W6, die zwei niedrigsten fallen weg."]},
    {"key": "bastler", "name": "Bastler", "original": "Tinker", "fertigkeiten": [["reparieren"], []],
     "stufen": ["Doppelter Wartungswert; Modifikationen kosten nur die Hälfte.",
                "Reparieren zählt für Modifikationen eine Stufe höher; fortgeschrittene Mods brauchen ein Bauteil weniger."]},
    {"key": "waffenlos", "name": "Faustkämpfer", "original": "Unarmed Combatant", "fertigkeiten": [["faustkampf"], []],
     "stufen": ["Waffenlos 1W6 (steigt mit Faustkampf bis 1W12+1), ab Faustkampf-1 Schock; tödlich Trauma 1W6 ×2.",
                "Auch bei Fehlschlag 1W6 Schaden; Trauma-Würfel 1W8."]},
    {"key": "einzigartige_gabe", "name": "Einzigartige Gabe", "original": "Unique Gift", "fertigkeiten": [[]],
     "stufen": ["Eine besondere Fähigkeit oder Cyberware nach Absprache mit der Spielleitung."]},
    {"key": "unregistriert", "name": "Unregistriert", "original": "Unregistered", "fertigkeiten": [[]],
     "stufen": ["Kein Eintrag in irgendeiner Datenbank – Konten und Eigentum fast unmöglich, nur Bargeld."]},
    {"key": "wirbelsturm", "name": "Wirbelsturm", "original": "Whirlwind Assault",
     "fertigkeiten": [["faustkampf|nahkampf"], []],
     "stufen": ["Einmal pro Szene den Schock auf alle Gegner in Reichweite anwenden.",
                "Erster Kill pro Runde gibt sofort einen weiteren Angriff."]},
]

# Lebenspunkte, Angriffsbonus, Rettungswürfe: regeln.abgeleitet (Rettung 16 − Stufe − bester Modifikator)

# ---------------------------------------------------------------- Ausrüstung

def _w(key, name, original, art, schaden, reichweite, preis, munition, attribut, last, trauma, faktor,
       schock="", kontakt=False, hinweis=""):
    fertigkeit = {"fern": "schiessen", "schwer": "schiessen", "granate": "schiessen", "waffenlos": "faustkampf"}.get(
        art, "nahkampf")
    return {"key": key, "typ": "waffe", "name": name, "original": original, "art": art, "schaden": schaden,
            "reichweite": reichweite, "preis": preis, "munition": munition, "attribut": attribut, "last": last,
            "trauma_wuerfel": trauma, "trauma_faktor": faktor, "schock": schock, "kontakt": kontakt,
            "hinweis": hinweis, "fertigkeit": fertigkeit}


FEUERSTOSS = "Feuerstoß: 3 Schuss für +2 auf Treffer und Schaden"
WAFFEN = [
    _w("leichte_pistole", "Leichte Pistole", "Light Pistol", "fern", "1W6", "10/80", 200, 15, "ges", 1, "1W8", "x2"),
    _w("schwere_pistole", "Schwere Pistole", "Heavy Pistol", "fern", "1W8", "10/100", 200, 8, "ges", 1, "1W6", "x3"),
    _w("bogen", "Hightech-Bogen", "Advanced Bow", "fern", "1W8", "30/200", 500, 1, "ges", 2, "1W8+1", "x3",
       hinweis="Nachladen als Bewegung (ab Schießen-1 nebenbei)"),
    _w("gewehr", "Gewehr", "Rifle", "fern", "1W10+2", "200/400", 1000, 6, "ges", 2, "1W8", "x3"),
    _w("sturmgewehr", "Sturmgewehr", "Combat Rifle", "fern", "1W12", "100/300", 2500, 30, "ges", 2, "1W8", "x3",
       kontakt=True, hinweis=FEUERSTOSS),
    _w("mp", "Maschinenpistole", "Submachine Gun", "fern", "1W8", "30/100", 2000, 20, "ges", 1, "1W6", "x2",
       kontakt=True, hinweis=FEUERSTOSS),
    _w("schrotflinte", "Schrotflinte", "Shotgun", "fern", "3W4", "10/30", 200, 2, "ges", 2, "1W10", "x3",
       hinweis="Flintenlaufgeschosse: doppelte Reichweite, −1 auf Treffer"),
    _w("halbautomatik_schrot", "Halbautomatische Schrotflinte", "Semi-Auto Shotgun", "fern", "3W4", "10/30", 1000, 6,
       "ges", 2, "1W10", "x3"),
    _w("kampfschrot", "Kampfschrotflinte", "Combat Shotgun", "fern", "3W4", "10/30", 3000, 12, "ges", 2, "1W10", "x3",
       kontakt=True, hinweis=FEUERSTOSS),
    _w("scharfschuetzengewehr", "Scharfschützengewehr", "Sniper Rifle", "fern", "2W8", "1000/2000", 3000, 1, "ges", 2,
       "1W10", "x4", hinweis="Nur aufgelegt; sonst Werte wie ein Gewehr"),
    _w("taser", "Taser", "Taser Pistol", "fern", "1W8", "10/15", 500, 2, "ges", 1, "", "",
       hinweis="Nicht tödlich, kein Trauma"),
    _w("mg", "Maschinengewehr", "Automatic Rifle", "fern", "2W8", "200/400", 10000, 10, "ges", 4, "1W10", "x3",
       kontakt=True, hinweis="Sperrfeuer möglich (abgestützt oder liegend); Schuss kostet 50 $"),
    _w("waffenlos", "Waffenlos", "Unarmed Attack", "waffenlos", "1W2", "", 0, 0, "str/ges", 0, "1W6", "x1",
       hinweis="Nicht tödlich, außer gewollt; Faustkampf-Stufe auf den Schaden"),
    _w("messer", "Messer", "Knife", "nah", "1W4", "10/20", 20, 0, "str/ges", 1, "1W6", "x3", schock="1/RK 15"),
    _w("knueppel", "Knüppel", "Club", "nah", "1W4", "10/20", 0, 0, "str", 1, "1W6", "x2", schock="1/RK 18",
       hinweis="Nicht tödlich, außer gewollt"),
    _w("speer", "Speer", "Spear", "nah", "1W6", "10/20", 50, 0, "str/ges", 1, "1W8", "x3", schock="2/RK 13"),
    _w("schwert", "Schwert", "Sword", "nah", "1W8", "", 200, 0, "str/ges", 1, "1W8", "x2", schock="2/RK 13"),
    _w("grosses_schwert", "Großes Schwert", "Big Sword", "nah", "2W6", "", 500, 0, "str", 2, "1W8", "x3",
       schock="2/RK 15", hinweis="Zweihändig"),
    _w("grosser_knueppel", "Großer Knüppel", "Big Club", "nah", "1W10", "", 100, 0, "str", 2, "1W8", "x3",
       schock="2/RK 18", hinweis="Zweihändig; nicht tödlich, außer gewollt"),
    _w("hightech_messer", "Hightech-Messer", "Advanced Knife", "nah", "1W6", "10/20", 200, 0, "str/ges", 1, "1W8",
       "x3", schock="2/RK 15"),
    _w("hightech_schwert", "Hightech-Schwert", "Advanced Sword", "nah", "1W10", "", 1000, 0, "str/ges", 1, "1W8", "x3",
       schock="3/RK 15"),
    _w("grosses_hightech_schwert", "Großes Hightech-Schwert", "Advanced Big Sword", "nah", "2W8", "", 2500, 0, "str",
       2, "1W8", "x3", schock="4/RK 15", hinweis="Zweihändig"),
    _w("hightech_knueppel", "Hightech-Knüppel", "Advanced Club", "nah", "1W8", "", 500, 0, "str", 1, "1W8", "x3",
       schock="2/RK 18", hinweis="Nicht tödlich, außer gewollt"),
    _w("blendgranate", "Blendgranate", "Grenade, Flash", "granate", "", "10/30", 50, 0, "ges", 1, "", "",
       hinweis="Ohne Augen-/Ohrenschutz Körper-Rettungswurf, sonst Hauptaktion weg und −2 für 1W6 Runden"),
    _w("splittergranate", "Splittergranate", "Grenade, Frag", "granate", "2W6", "10/30", 100, 0, "ges", 1, "1W8", "x2",
       kontakt=True, hinweis="5 m Radius, Ausweichen halbiert; Nahkampf-RK über 14 senkt den Schaden"),
    _w("gasgranate", "Gasgranate", "Grenade, Gas", "granate", "1W10", "10/30", 50, 0, "ges", 1, "", "",
       hinweis="Nicht tödlich, 10-m-Wolke, Körper-Rettungswurf halbiert; nutzlos gegen Atemschutz"),
    _w("rauchgranate", "Rauchgranate", "Grenade, Smoke", "granate", "", "10/30", 25, 0, "ges", 1, "", "",
       hinweis="10-m-Rauchkuppel als Deckung"),
    _w("anti_material", "Anti-Material-Gewehr", "Anti-Materiel Rifle", "schwer", "3W8", "1000/2000", 8000, 5, "ges", 3,
       "1W12", "x3", kontakt=True, hinweis="Nur aufgelegt; Trauma auch gegen Maschinen"),
    _w("granatwerfer", "Granatwerfer", "Grenade Launcher", "schwer", "Granate", "150/350", 3000, 3, "ges", 1, "", "",
       kontakt=True),
    _w("sprengladung", "Sprengladung", "Demo Charge", "schwer", "3W10", "20/20", 1000, 0, "", 1, "1W10", "x3",
       kontakt=True, hinweis="Trauma auch gegen Maschinen"),
    _w("schweres_mg", "Schweres MG", "Heavy Machine Gun", "schwer", "3W6", "500/2000", 10000, 10, "ges", 3, "1W12",
       "x3", kontakt=True, hinweis="Nur aufgelegt; Sperrfeuer von Fahrzeug oder Stellung"),
    _w("moerser", "Mörser", "Mortar", "schwer", "3W6", "1000/2000", 5000, 1, "wei", 3, "1W12", "x3", kontakt=True),
    _w("raketenwerfer", "Raketenwerfer", "Rocket Launcher", "schwer", "3W10", "2000/4000", 5000, 0, "ges", 2, "1W10",
       "x3", kontakt=True, hinweis="Trauma auch gegen Maschinen"),
    _w("mine_personen", "Landmine (Personen)", "Land Mine, Anti-Pers.", "schwer", "1W8", "", 150, 0, "", 1, "1W10",
       "x3", kontakt=True, hinweis="2 m Radius, Ausweichen halbiert"),
    _w("mine_fahrzeuge", "Landmine (Fahrzeuge)", "Land Mine, Anti-Vehic.", "schwer", "3W8", "", 1000, 0, "", 2,
       "1W20", "x3", kontakt=True, hinweis="5 m Radius, nur durch Fahrzeuge ausgelöst"),
]


def _r(key, name, original, rk_fern, rk_nah, abfangen, last, trauma, unauffaellig, preis, kontakt=False,
       schwer=False, zubehoer=False, hinweis=""):
    return {"key": key, "typ": "zubehoer" if zubehoer else "ruestung", "name": name, "original": original,
            "rk_fern": rk_fern, "rk_nah": rk_nah, "abfangen": abfangen, "last": last, "trauma": trauma,
            "unauffaellig": unauffaellig, "preis": preis, "kontakt": kontakt, "schwer": schwer, "hinweis": hinweis}


SCHWER = "−1 auf Schleichen und Kraftakt"
RUESTUNGEN = [
    _r("kleidung", "Normale Kleidung", "Ordinary Clothing", 10, 10, 0, 0, 0, True, 25),
    _r("verstaerkte_kleidung", "Verstärkte Kleidung", "Reinforced Clothing", 13, 10, 2, 0, 0, True, 100),
    _r("kriegsgeschirr", "Kriegsgeschirr", "War Harness", 13, 14, 5, 1, 0, False, 200),
    _r("strassenleder", "Straßenleder", "Street Leathers", 13, 12, 3, 0, 0, True, 250),
    _r("verstaerkter_mantel", "Verstärkter Mantel", "Reinforced Longcoat", 15, 13, 5, 1, 1, True, 500),
    _r("panzerkleidung", "Panzerkleidung", "Armored Clothing", 16, 14, 5, 2, 1, True, 1000),
    _r("plattenmantel", "Plattenmantel", "Plated Longcoat", 17, 15, 5, 3, 1, False, 2000, schwer=True, hinweis=SCHWER),
    _r("prallschutzjacke", "Prallschutzjacke", "Impact Jacket", 12, 14, 8, 1, 1, False, 1000),
    _r("leichter_anzug", "Leichter Panzeranzug", "Light Armored Suit", 16, 13, 5, 2, 2, False, 5000, kontakt=True),
    _r("mittlerer_anzug", "Mittlerer Panzeranzug", "Medium Armored Suit", 18, 14, 10, 3, 2, False, 10000,
       kontakt=True),
    _r("schwerer_anzug", "Schwerer Panzeranzug", "Heavy Armored Suit", 20, 18, 15, 3, 3, False, 20000, kontakt=True,
       schwer=True, hinweis=SCHWER),
    _r("schild", "Einsatzschild", "Riot Shield", 2, 4, 0, 2, 0, False, 1000, zubehoer=True,
       hinweis="In einer Hand bereit; schluckt den ersten Nahkampf-Schock pro Runde"),
    _r("absorptionsplatten", "Absorptionsplatten", "Absorption Plates", 2, 2, 3, 1, 0, False, 500, schwer=True,
       zubehoer=True, hinweis=SCHWER + "; nicht für Panzeranzüge"),
    _r("gelenkschutz", "Gelenkverstärkung", "Joint Reinforcement", 1, 1, 0, 0, 0, True, 250, schwer=True,
       zubehoer=True, hinweis=SCHWER + "; nicht für Panzeranzüge"),
]


def _a(key, name, original, preis, last, getragen=False, hinweis="", stapel=False):
    """last None = beliebig viel ohne Last; getragen = keine Last, solange man es trägt; stapel = Verbrauchsgut, das
    zusammengezählt wird („Patrone (20 Stück)“)."""
    return {"key": key, "typ": "ausruestung", "name": name, "original": original, "preis": preis, "last": last,
            "getragen": getragen, "hinweis": hinweis, "stapel": stapel}


AUSRUESTUNG = [
    _a("gehoerschutz", "Aktiver Gehörschutz", "Active hearing protection", 250, 1, hinweis="Schützt vor Lärm, lässt Sprache durch"),
    _a("magazin", "Leeres Magazin", "Ammunition, empty magazine", 10, 1, stapel=True),
    _a("patrone", "Patrone", "Ammunition, per round", 1, None, stapel=True),
    _a("rucksack", "Rucksack/Gurtzeug", "Backpack or gear harness", 25, 1, getragen=True),
    _a("fernglas", "Fernglas", "Binoculars", 100, 1, hinweis="Restlicht, bis 1 km"),
    _a("buskarte", "Monatskarte Bus", "Bus pass, monthly", 50, None),
    _a("kletterzeug", "Kletterausrüstung", "Climbing kit", 150, 2),
    _a("kleidung_schick", "Schicke Kleidung", "Clothing, fashionable", 500, 1, getragen=True),
    _a("kleidung_haute", "Haute Couture", "Clothing, haute couture", 10000, 1, getragen=True),
    _a("kleidung_normal", "Normale Kleidung (Ersatz)", "Clothing, ordinary", 25, 1, getragen=True),
    _a("gasmaske", "Gasmaske", "Gas mask", 1000, 1, hinweis="Bereit getragen: immun gegen die meisten Gase"),
    _a("blendschutzbrille", "Blendschutzbrille", "Goggles, Anti-Flash", 100, 1, hinweis="Schutz vor Blendgranaten"),
    _a("ir_brille", "IR-Brille", "Goggles, IR", 1000, 1, hinweis="Blendschutz + Infrarotsicht bis 50 m"),
    _a("werkzeug", "Werkzeugkoffer", "Kit, Basic Tools", 100, 2),
    _a("cyberdoc_koffer", "Cyberdoc-Koffer", "Kit, Cyberdoc", 500, 2, hinweis="Medkit + Cyberwartung/Noteinbau"),
    _a("medkit", "Medkit", "Kit, Medkit", 100, 1, hinweis="Erste Hilfe; ohne Medkit Stabilisieren +2 schwerer"),
    _a("ueberlebensset", "Überlebensset", "Kit, Survival", 100, 2, hinweis="Wasserfilter, Feuerzeug & Co. fürs Ödland"),
    _a("dietriche", "Dietriche", "Lockpicks", 100, 1, hinweis="Mechanisch und elektronisch"),
    _a("ration", "Militärration (1 Tag)", "Military ration, per day", 20, 1, stapel=True),
    _a("kamera", "Tragbare Videokamera", "Portable video camera", 300, 1, hinweis="12 Stunden HD"),
    _a("funkgeraet", "Funkgerät", "Radio, handheld", 50, 1, hinweis="1 km in der Stadt, 6 km im Freien"),
    _a("funk_tab", "Ultraleicht-Funk", "Radio, ultralight tab", 500, 0),
    _a("handy_vertrag", "Handyvertrag (Monat)", "Smartphone service plan/month", 10, None),
    _a("handy", "Smartphone", "Smartphone, basic", 50, None),
    _a("handy_schick", "Schickes Smartphone", "Smartphone, fashionable", 2000, None),
    _a("vr_krone", "VR-Krone", "VR crown, cheap", 50, 1, hinweis="Billiger Ersatz für eine Schädelbuchse"),
    _a("lampe", "Ansteck-Lampe", "Wearable light", 25, 1, getragen=True, hinweis="Leuchtet 30 m weit"),
    _a("schrott_deck", "Schrott-Cyberdeck", "Scrap cyberdeck", 1000, 1, hinweis="Einfachstes Hackerdeck"),
]


def _m(key, name, preis, heilen, kurz, kontakt=False, wirkung=None, original=None):
    """heilen = nötige Heilen-Stufe zum Verabreichen (None = kann jeder). wirkung = was der Tisch beim Benutzen
    selbst einträgt: stabil (Sterbender → 1 LP), heilen (Würfel, + Heilen-Stufe des Anwenders), lp (Bonus, auch über
    das Maximum), belastung (Systembelastung), nur_wach (nicht bei 0 LP). Hält sie an: dauer ("szene" = bis zum
    nächsten Szenenwechsel, "frei" = bis jemand sie beendet, Zahl = Kampfrunden), solange (was währenddessen gilt),
    ende_lp/ende_belastung (Folgen beim Abklingen), je_runde (Schaden jede Kampfrunde). Ohne Angabe: nur verbraucht."""
    return {"key": key, "typ": "medikament", "name": name, "original": original or name, "preis": preis, "heilen": heilen,
            "kurz": kurz, "kontakt": kontakt, "last": 1, "wirkung": wirkung or {}}


MEDIKAMENTE = [
    _m("avalanche", "Avalanche", 100, 0, "Kampfdroge: 1 Stunde +10 LP (auch über das Maximum), Verletzungswurf −1.",
       wirkung={"lp": 10, "nur_wach": True, "dauer": "szene", "solange": "+10 LP, Verletzungswurf −1",
                "ende_lp": -10}),
    _m("boneshaker", "Boneshaker", 10, None, "Raserei für eine Szene: +2 auf Treffer, Schaden, Schock und Moral – "
                                             "aber Trauma gegen dich +2; danach 2 Systembelastung.",
       wirkung={"dauer": "szene", "solange": "+2 auf Treffer, Schaden, Schock, Moral; Trauma gegen dich +2",
                "ende_belastung": 2}),
    _m("chokeout", "Chokeout", 50, None, "Gift im Essen: Körper-Rettungswurf oder eine Stunde bewusstlos.",
       wirkung={"dauer": "szene", "solange": "bewusstlos (falls der Rettungswurf misslang)"}),
    _m("control_delete", "Control-Delete", 25, None, "Löscht die Erinnerung bis zum nächsten Schlaf.",
       wirkung={"dauer": "frei", "solange": "Erinnerung gelöscht bis zum nächsten Schlaf"}),
    _m("hellbender", "Hellbender", 100, None, "Gift: Körper-Rettungswurf oder Krämpfe, 1W10 Schaden pro Runde.",
       wirkung={"dauer": "frei", "solange": "Krämpfe", "je_runde": "1W10"}),
    _m("lurch", "Lurch", 25, 0, "Notfall-Aufputscher: heilt 1W10 + Heilen, 1 Systembelastung; nur bei stabilen, "
                                "wachen Verletzten.", wirkung={"heilen": "1W10", "belastung": 1, "nur_wach": True}),
    _m("madeleine", "Madeleine", 100, None, "Lässt eine Erinnerung 1W6 Stunden lang wiedererleben.",
       wirkung={"dauer": "frei", "solange": "erlebt eine Erinnerung wieder (1W6 Stunden)"}),
    _m("rezept", "Rezeptmedikament", 20, None, "Dauermedikament gegen ein chronisches Leiden.",
       original="Medical Prescription"),
    _m("olympus", "Olympus", 100, 0, "Konzern-Kampfdroge für eine Szene: +2 auf Treffer, Moralwurf wiederholen; "
                                     "danach 1 Systembelastung.",
       wirkung={"dauer": "szene", "solange": "+2 auf Treffer, Moralwurf wiederholen", "ende_belastung": 1}),
    _m("panacea", "Panacea", 200, 1, "Bei Erster Hilfe doppelte Heilung, mindestens 6 LP."),
    _m("pillow", "Pillow", 10, 0, "Starkes Beruhigungsmittel: 24 Stunden scheintot.",
       wirkung={"dauer": "frei", "solange": "scheintot (24 Stunden)"}),
    _m("psycho", "Psycho", 10, None, "Eine Stunde +2 auf Moral, keine Skrupel.",
       wirkung={"dauer": "szene", "solange": "+2 auf Moral, keine Skrupel"}),
    _m("reset", "Reset", 1000, None, "Verzweiflungsmittel: Systembelastung kurz weg, danach lebensgefährlich.",
       kontakt=True),
    _m("sand", "Sand", 2, None, "Billigdroge: eine Stunde Rausch, macht schnell kaputt.",
       wirkung={"dauer": "szene", "solange": "Rausch"}),
    _m("traumapflaster", "Traumapflaster", 50, None, "Stabilisiert einen Sterbenden (INT oder GES/Heilen gegen 6, "
                                                     "+1 je Runde seit dem Sturz; nach 6 Runden nutzlos).",
       wirkung={"stabil": True}, original="Trauma Patch"),
    _m("window", "Window", 200, 1, "Hacker-Booster für eine Szene: Bewegung gegen eine Cyberspace-Hauptaktion "
                                   "tauschen, je 1 Systembelastung.",
       wirkung={"belastung": 1, "dauer": "szene", "solange": "Bewegung gegen Cyberspace-Hauptaktion tauschen (je 1 Systembelastung)"}),
]

LEBENSSTIL = [
    {"key": "besetzt", "name": "Hausbesetzer", "original": "Squatter", "preis": 0, "belastung": -2},
    {"key": "slum", "name": "Slum", "original": "Slum living", "preis": 300, "belastung": -1},
    {"key": "mittelschicht", "name": "Mittelschicht", "original": "Middle-class", "preis": 1000, "belastung": 0},
    {"key": "gehoben", "name": "Gehoben", "original": "Fine living", "preis": 5000, "belastung": 1},
    {"key": "luxus", "name": "Luxus", "original": "Luxury", "preis": 20000, "belastung": 2},
]

# Startpakete statt Einkaufen: (Katalog-Schlüssel, Anzahl); Munition als Text-Eintrag
STARTPAKETE = [
    {"key": "revolverheld", "name": "Revolverheld", "original": "Gunslinger", "geld": 0,
     "inhalt": [("schwere_pistole", 1), ("panzerkleidung", 1), ("messer", 1), ("handy", 1), ("traumapflaster", 1)],
     "extra": [("3 Magazine, 24 Patronen", 3)]},
    {"key": "vermittler", "name": "Vermittler", "original": "Face", "geld": 125,
     "inhalt": [("leichte_pistole", 1), ("verstaerkte_kleidung", 1), ("messer", 1), ("handy", 1),
                ("kleidung_schick", 1)],
     "extra": [("3 Magazine, 45 Patronen", 3)]},
    {"key": "oedlaender", "name": "Ödländer", "original": "Badlander", "geld": 0,
     "inhalt": [("gewehr", 1), ("kleidung", 1), ("messer", 1), ("traumapflaster", 1), ("ueberlebensset", 1)],
     "extra": [("3 Magazine, 18 Patronen", 3), ("Bündel: 3 Tage Militärrationen", 1)]},
    {"key": "sanitaeter", "name": "Sanitäter", "original": "Medic", "geld": 50,
     "inhalt": [("leichte_pistole", 1), ("kleidung", 1), ("cyberdoc_koffer", 1), ("traumapflaster", 3),
                ("handy", 1)],
     "extra": [("3 Magazine, 45 Patronen", 3), ("Lurch (6 Dosen)", 0)]},
    {"key": "hacker", "name": "Hacker", "original": "Hacker", "geld": 50,
     "inhalt": [("leichte_pistole", 1), ("kleidung", 1), ("schrott_deck", 1), ("vr_krone", 1), ("handy", 1)],
     "extra": [("3 Magazine, 45 Patronen", 3)]},
    {"key": "techniker", "name": "Techniker", "original": "Tech", "geld": 50,
     "inhalt": [("leichte_pistole", 1), ("kleidung", 1), ("messer", 1), ("werkzeug", 1), ("dietriche", 1),
                ("handy", 1)],
     "extra": [("3 Magazine, 45 Patronen", 3)]},
]

# ---------------------------------------------------------------- Cyberware

TARNUNG = {"medizinisch": "Medizinisch (nur per Scan)", "tastbar": "Tastbar", "sichtbar": "Sichtbar",
           "offensichtlich": "Offensichtlich"}
CYBER_BUDGET = 200_000        # Vorzug „Verdrahtet“
CYBER_MEHRFACH = {"cyberglied", "synthglied", "neoglied", "prothese_1", "prothese_2"}  # dürfen mehrmals rein


def _c(key, name, original, art, preis, tarnung, belastung, kurz, **effekt):
    """effekt: attribut=(Attribut, Mindestwert, Bonus ab Mindestwert | None = fest), ruestung=RK (Fern und Nah),
    trauma=+Trauma-Schwelle, kon_cyber=KON-Wert nur für Systembelastung, waffe=Waffenzeile (wie _w),
    sinne=+WEI-Modifikator bei Bemerken (höchstens +2), probe=(Fertigkeit, Hinweis für den Probe-Dialog),
    patient=(Fertigkeit, Hinweis für alle, die diese Figur behandeln; {name} = die Figur)."""
    return {"key": key, "typ": "cyberware", "name": name, "original": original, "art": art, "preis": preis,
            "tarnung": tarnung, "belastung": belastung, "kurz": kurz, **effekt}


def _klinge(name, schaden, schock, trauma):
    return _w("", name, "", "nah", schaden, "", 0, 0, "str/ges", 0, trauma, "x3", schock=schock,
              hinweis="Implantat; wahlweise mit Nahkampf oder Faustkampf würfeln")


# Reihenfolge wie im Regelwerk: Körper, Kopf, Haut, Gliedmaßen, Sinne, Medizin, Nerven
CYBERWARE = [
    _c("aesthetik", "Ästhetik-Suite", "Aesthetic Augmentation Suite", "Körper", 50_000, "sichtbar", 2,
       "Körper nach Wunsch modelliert, Bonus auf Charisma."),
    _c("gleiter", "Gleitsystem", "Assisted Glide System", "Körper", 50_000, "tastbar", 2,
       "Von hohen Absprungpunkten aus gleiten."),
    _c("banshee", "Banshee-Modul", "Banshee Module", "Körper", 30_000, "medizinisch", 1,
       "Stimmen nachahmen und Gegner mit Schall betäuben."),
    _c("infrastruktur", "Cyber-Grundgerüst", "Cybernetic Infrastructure Baseline", "Körper", 20_000, "medizinisch", 0,
       "Zählt für die Systembelastung als KON 12.", kon_cyber=12),
    _c("totmann", "Totmannschaltung", "Deadman Circuit", "Körper", 10_000, "sichtbar", 0.25,
       "Brennt die eigene Cyberware durch, wenn jemand ohne Code daran will."),
    _c("traumaschild", "Trauma-Abschirmung", "Dermal Armor/Trauma Shielding", "Körper", 100_000, "medizinisch", 1,
       "Trauma-Schwelle +1.", trauma=1),
    _c("notstabilisator", "Not-Stabilisator", "Emergency Stabilization Factor", "Körper", 30_000, "medizinisch", 1,
       "Stabilisiert sich bei 0 LP selbst."),
    _c("fleischmod", "Fleischmod", "Fleshmod", "Körper", 20_000, "medizinisch", 1,
       "Den ganzen Körper umbauen – Aussehen, Geschlecht, Gestalt."),
    _c("vollkonversion", "Vollkörper-Konversion", "Full Body Conversion", "Körper", 6_000_000, "sichtbar", 0,
       "Wird zum Vollcyborg."),
    _c("blutfilter", "Blutfilter", "Hemosynthetic Filter System", "Körper", 25_000, "medizinisch", 1,
       "Immun gegen normale Krankheiten und Gifte."),
    _c("versteck", "Körperversteck", "Holdout Cavity", "Körper", 10_000, "medizinisch", 1,
       "Versteckter Hohlraum für 2 Last."),
    _c("medanzeige", "Med-Anzeige", "Medical Support Readout", "Körper", 10_000, "medizinisch", 0.25,
       "+2 auf Heilen-Würfe an dir.", patient=("heilen", "+2 auf Heilen-Würfe an {name} (Med-Anzeige)")),
    _c("erholung", "Erholungseinheit", "Recovery Support Unit", "Körper", 30_000, "medizinisch", 1,
       "4 Punkte zusätzliche Systembelastung nur für Heilung."),
    _c("redundanz", "Redundante Systeme", "Redundant Systems", "Körper", 15_000, "medizinisch", 1,
       "Einmal opfern, um eine schwere Verletzung abzuwenden."),
    _c("vergeltung", "Vergeltungsschild", "Retribution Shield", "Körper", 50_000, "tastbar", 1,
       "Entladung trifft Nahkämpfer ringsum."),
    _c("daempfer", "Therapie-Dämpfer", "Therapeutic Control Dampers", "Körper", 25_000, "medizinisch", 1,
       "Unterdrückt eine Nebenwirkung eines Implantats."),
    _c("titan", "Titan-Waffensystem", "Titan Gun System", "Körper", 100_000, "sichtbar", 1,
       "Trägt eine schwere Waffe im Körper."),
    _c("viper", "Viper-Stachel", "Viper Sting", "Körper", 25_000, "medizinisch", 0.5,
       "Verstecktes Injektionssystem für Drogen und Gifte."),
    _c("kuriergedaechtnis", "Kurier-Gedächtnis", "Courier Memory", "Kopf", 10_000, "medizinisch", 0.25,
       "Transportiert verschlüsselte Daten im Kopf."),
    _c("schaedelbuchse", "Schädelbuchse", "Cranial Jack", "Kopf", 1_000, "tastbar", 0.25,
       "Direkt in buchsenfähige Technik einstöpseln."),
    _c("diskretion", "Diskretions-Sicherung", "Discretion Insurance Unit", "Kopf", 10_000, "medizinisch", 0.5,
       "Bombe im Schädel mit Fernzünder – für Loyalität."),
    _c("blender", "Augenmod: Blender", "Eye Mod/Dazzler", "Kopf", 15_000, "medizinisch", 0.5,
       "Blendet Gegner im Umkreis von 5 m."),
    _c("flechette", "Augenmod: Flechette-Werfer", "Eye Mod/Flechette Launcher", "Kopf", 20_000, "medizinisch", 0.5,
       "Überraschender Schuss wie eine leichte Pistole."),
    _c("funes", "Funes-Komplex", "Funes Complex", "Kopf", 40_000, "medizinisch", 1, "Fotografisches Gedächtnis."),
    _c("medusa", "Medusa-Implantat", "Medusa Implant", "Kopf", 20_000, "offensichtlich", 0.5,
       "Greiffähige Haarstränge."),
    _c("neuralpuffer", "Neuralpuffer", "Neural Buffer", "Kopf", 40_000, "medizinisch", 1,
       "+3 LP je Stufe gegen Schaden durch Hacker."),
    _c("schaedelzitadelle", "Schädel-Zitadelle", "Skull Citadel", "Kopf", 100_000, "medizinisch", 2,
       "Panzert das Gehirn."),
    _c("skillplug_1", "Skillplug-Buchse I", "Skillplug Jack I", "Kopf", 10_000, "tastbar", 0.25,
       "Geistige Skillplugs bis Stufe 1 nutzen."),
    _c("skillplug_2", "Skillplug-Buchse II", "Skillplug Jack II", "Kopf", 25_000, "tastbar", 0.5,
       "Alle Skillplugs bis Stufe 1 nutzen."),
    _c("dermal_1", "Dermalpanzer I", "Dermal Armor I", "Haut", 40_000, "medizinisch", 1,
       "Grund-RK 16 (Fern und Nah), Trauma-Schwelle +1.", ruestung=16, trauma=1),
    _c("dermal_2", "Dermalpanzer II", "Dermal Armor II", "Haut", 80_000, "tastbar", 2,
       "Grund-RK 18, Trauma-Schwelle +1, ersten Schock pro Runde ignorieren.", ruestung=18, trauma=1),
    _c("dermal_3", "Dermalpanzer III", "Dermal Armor III", "Haut", 200_000, "sichtbar", 3,
       "Grund-RK 20, Trauma-Schwelle +2, ersten Schock pro Runde ignorieren.", ruestung=20, trauma=2),
    _c("poseidon", "Poseidon-Implantate", "Poseidon Implants", "Haut", 30_000, "tastbar", 1,
       "Unter Wasser atmen und leben."),
    _c("versiegelt", "Versiegelungssystem", "Sealed Systems Implant", "Haut", 15_000, "medizinisch", 1,
       "Wird kurzzeitig zum Raumanzug."),
    _c("haihaut", "Haihaut-Elektroden", "Sharkskin Electrodes", "Haut", 20_000, "tastbar", 1,
       "Wer dich packt, bekommt Strom ab (2W6 nicht tödlich je Runde)."),
    _c("skinmod", "Skinmod", "Skinmod", "Haut", 250, "sichtbar", 0,
       "Kosmetik: Neon-Tattoos, Hautfarbe, Struktur."),
    _c("orbitalschutz", "Orbital-Abschirmung", "Skyborn Shielding", "Haut", 40_000, "sichtbar", 2,
       "Angepasst an das Leben im Orbit."),
    _c("klingen_1", "Körperklingen I", "Body Blades I", "Gliedmaßen", 10_000, "medizinisch", 1,
       "Einfahrbare Klingen: 1W8, Schock 2/RK 15, Trauma 1W8 ×3.",
       waffe=_klinge("Körperklingen I", "1W8", "2/RK 15", "1W8")),
    _c("klingen_2", "Körperklingen II", "Body Blades II", "Gliedmaßen", 25_000, "sichtbar", 2,
       "Große Körperwaffen: 2W6, Schock 4/RK 15, Trauma 1W10 ×3.",
       waffe=_klinge("Körperklingen II", "2W6", "4/RK 15", "1W10")),
    _c("cyberglied", "Cyberglied", "Cyberlimb", "Gliedmaßen", 10_000, "tastbar", 0.5,
       "Prothese mit Stauraum (1 Last griffbereit ohne Last)."),
    _c("eisenhand", "Eisenhand-Schild", "Iron Hand Aegis", "Gliedmaßen", 40_000, "tastbar", 1,
       "Lenkt einmal pro Szene einen Fernkampftreffer ab."),
    _c("gliedwaffe", "Gliedwaffe", "Limbgun", "Gliedmaßen", 30_000, "tastbar", 1,
       "Schusswaffe im Arm, immer bereit, +1 auf Treffer (Waffe extra kaufen)."),
    _c("muskel_1", "Muskelfasern I", "Muscle Fiber Replacement I", "Gliedmaßen", 50_000, "tastbar", 1,
       "STÄ wird 14, oder +2 wenn schon 14 oder mehr.", attribut=("str", 14, 2)),
    _c("muskel_2", "Muskelfasern II", "Muscle Fiber Replacement II", "Gliedmaßen", 200_000, "sichtbar", 2,
       "STÄ 18, Türen als Bewegung durchbrechen.", attribut=("str", 18, None)),
    _c("neoglied", "Neoglied", "Neolimb", "Gliedmaßen", 25_000, "sichtbar", 1, "Ein zusätzliches Glied."),
    _c("omnihand", "Omnihand", "Omnihand", "Gliedmaßen", 10_000, "tastbar", 0.25,
       "Werkzeughand, einmal am Tag +1 auf einen Wurf.",
       probe=("reparieren", "Omnihand: einmal am Tag +1, wenn die Werkzeughand hilft")),
    _c("schockfaeuste", "Schockfäuste", "Shock Fists", "Gliedmaßen", 10_000, "tastbar", 1,
       "Für 1 Systembelastung: waffenlose Treffer +1W8 Strom für die Szene."),
    _c("haftpads", "Haftpads", "Stick Pads", "Gliedmaßen", 15_000, "tastbar", 0.5,
       "An senkrechten Wänden und Decken klettern."),
    _c("synthglied", "Synthglied", "Synthlimb", "Gliedmaßen", 25_000, "medizinisch", 0.5,
       "Prothese, die echt aussieht (wie Cyberglied)."),
    _c("sinnesprozessor", "Sinnesprozessor", "Active Sense Processor", "Sinne", 50_000, "medizinisch", 1,
       "+1 auf den WEI-Modifikator für Sinneswürfe.", sinne=1),
    _c("cyberohren", "Cyberohren (Paar)", "Cyberears (pair)", "Sinne", 10_000, "tastbar", 0.25,
       "Künstliche Ohren mit Lärmfilter."),
    _c("cyberaugen", "Cyberaugen (Paar)", "Cybereyes (pair)", "Sinne", 10_000, "sichtbar", 0.25,
       "Künstliche Augen mit Blendschutz."),
    _c("ohr_filter", "Ohrmod: Filter", "Ear Mod/Filter", "Sinne", 10_000, "medizinisch", 0.5,
       "+2 auf Würfe ums Hören.", probe=("bemerken", "Ohrmod: Filter – +2, wenn es ums Hören geht")),
    _c("ohr_ortung", "Ohrmod: Ortung", "Ear Mod/Positional Detection", "Sinne", 15_000, "medizinisch", 0.5,
       "Ortet jede Geräuschquelle in der Nähe."),
    _c("ohr_sonar", "Ohrmod: Sonar", "Ear Mod/Sonar", "Sinne", 20_000, "medizinisch", 0.5,
       "Umgebung „sehen“ wie mit Augen."),
    _c("ohr_lauscher", "Ohrmod: Lauscher", "Ear Mod/Tracer", "Sinne", 10_000, "medizinisch", 0.5,
       "Gezielt einzelne Personen belauschen."),
    _c("auge_hochstapler", "Augenmod: Hochstapler", "Eye Mod/Impostor", "Sinne", 10_000, "medizinisch", 1,
       "Fremde Netzhautmuster vortäuschen."),
    _c("auge_ir", "Augenmod: Infrarot", "Eye Mod/Infrared Vision", "Sinne", 5_000, "medizinisch", 0.5,
       "Wärmebilder sehen."),
    _c("auge_restlicht", "Augenmod: Restlicht", "Eye Mod/Low Light Vision", "Sinne", 5_000, "medizinisch", 0.5,
       "Bei wenig Licht sehen."),
    _c("auge_taktik", "Augenmod: Taktik", "Eye Mod/Tactical View", "Sinne", 10_000, "medizinisch", 0.5,
       "Daten einblenden, besser suchen."),
    _c("auge_zoom", "Augenmod: Zoom", "Eye Mod/Zoom", "Sinne", 10_000, "medizinisch", 0.5,
       "Teleskopblick bis 500 m."),
    _c("gunlink", "Gunlink", "Gunlink", "Sinne", 25_000, "tastbar", 1,
       "Keine Zielabzüge, einmal pro Szene einen Fehlschuss wiederholen."),
    _c("headcomm", "Headcomm", "Headcomm", "Sinne", 1_000, "medizinisch", 0.25,
       "Lautlos funken oder telefonieren."),
    _c("sinnesrekorder", "Sinnesrekorder", "Sensory Recorder", "Sinne", 10_000, "medizinisch", 0.5,
       "Zeichnet 3 Stunden Sinneseindrücke auf."),
    _c("synthohren", "Synthohren (Paar)", "Synthears (pair)", "Sinne", 25_000, "medizinisch", 0.25,
       "Künstliche Ohren, die echt aussehen."),
    _c("synthaugen", "Synthaugen (Paar)", "Syntheyes (pair)", "Sinne", 25_000, "medizinisch", 0.25,
       "Künstliche Augen, die echt aussehen."),
    _c("prothese_1", "Prothese I", "Prosthetic Cyber I", "Medizin", 5_000, "sichtbar", 1,
       "Einfacher Organersatz: mildert eine schwere Verletzung."),
    _c("prothese_2", "Prothese II", "Prosthetic Cyber II", "Medizin", 15_000, "medizinisch", 0.25,
       "Guter Organersatz: mildert eine schwere Verletzung."),
    _c("anagathik", "Anagathik-Substrat", "Regulated Anagathic Substrate", "Medizin", 200_000, "medizinisch", 1,
       "Verlängert das Leben um Jahrzehnte (50.000 $ im Monat)."),
    _c("koordination_1", "Koordinations-Verstärker I", "Coordination Augment I", "Nerven", 50_000, "medizinisch", 2,
       "GES wird 14, oder +2 wenn schon 14 oder mehr.", attribut=("ges", 14, 2)),
    _c("koordination_2", "Koordinations-Verstärker II", "Coordination Augment II", "Nerven", 200_000, "tastbar", 3,
       "GES 18 und +10 m Bewegung.", attribut=("ges", 18, None)),
    _c("reflexe_1", "Reflexbooster I", "Enhanced Reflexes I", "Nerven", 100_000, "medizinisch", 2,
       "Einmal pro Szene eine zusätzliche Hauptaktion."),
    _c("reflexe_2", "Reflexbooster II", "Enhanced Reflexes II", "Nerven", 250_000, "medizinisch", 3,
       "Einmal pro Szene zusätzliche Haupt- und Bewegungsaktion."),
    _c("reflexe_3", "Reflexbooster III", "Enhanced Reflexes III", "Nerven", 750_000, "tastbar", 4,
       "Zweimal pro Szene zusätzliche Haupt- und Bewegungsaktion."),
    _c("reaktion_1", "Reaktionsbeschleuniger I", "Reaction Booster I", "Nerven", 50_000, "medizinisch", 1,
       "+2 Initiative und Vorteile beim Schnellangriff."),
    _c("reaktion_2", "Reaktionsbeschleuniger II", "Reaction Booster II", "Nerven", 100_000, "medizinisch", 2,
       "Gewinnt immer die Initiative."),
    _c("fernsteuerung", "Fernsteuer-Einheit", "Remote Control Unit", "Nerven", 10_000, "tastbar", 2,
       "Drohnen und Fahrzeuge fernsteuern."),
    _c("skillplug_verdrahtung", "Skillplug-Verdrahtung", "Skillplug Wiring", "Nerven", 50_000, "medizinisch", 1,
       "Skillplugs bis Stufe 3."),
    _c("flugbahn", "Flugbahn-Optimierer", "Trajectory Optimization Node", "Nerven", 50_000, "medizinisch", 1,
       "Einmal pro Szene einen Fehlschlag in einen Treffer verwandeln."),
    _c("zombiedraehte", "Zombie-Drähte", "Zombie Wires", "Nerven", 60_000, "medizinisch", 2,
       "Handelt bei 0 LP weiter."),
]
CYBER_NACH_KEY = {x["key"]: x for x in CYBERWARE}
CYBER_NACH_NAME = {regeln.norm(x["name"]): x for x in CYBERWARE}
assert len(CYBER_NACH_KEY) == len(CYBERWARE), "doppelte Cyberware-Schlüssel"

# Beispielpakete zum Vorzug „Verdrahtet“ (Zusammenstellung aus dem Regelwerk)
CYBER_PAKETE = [
    {"key": "klinge", "name": "Klinge", "original": "Cutter", "inhalt": ["klingen_2", "reflexe_1", "dermal_1"],
     "kurz": "Nahkampf: große Klingen, zähere Haut, eine Extra-Aktion pro Kampf."},
    {"key": "schuetze", "name": "Schütze", "original": "Gunner", "inhalt": ["gunlink", "reflexe_1", "cyberaugen", "auge_ir"],
     "kurz": "Fernkampf: Gunlink, Extra-Aktion, Infrarot-Augen."},
    {"key": "hacker_fahrer", "name": "Hacker oder Fahrer", "original": "Hacker or Driver",
     "inhalt": ["schaedelbuchse", "neuralpuffer", "headcomm", "fernsteuerung"],
     "kurz": "Buchse, Schutz gegen Hacker, Funk im Kopf, Drohnensteuerung."},
    {"key": "schleicher", "name": "Schleicher", "original": "Sneak",
     "inhalt": ["cyberaugen", "auge_ir", "haftpads", "cyberohren", "ohr_ortung"],
     "kurz": "Im Dunkeln sehen, Wände hoch, jedes Geräusch orten."},
    {"key": "techniker", "name": "Techniker oder Doc", "original": "Techie or Doc", "inhalt": ["omnihand", "skillplug_2"],
     "kurz": "Werkzeughand und Skillplug-Buchse – viel Budget übrig."},
]


def cyber_zeile(x: dict) -> dict:
    """Cyberware als Zeile für c["cyberware"]."""
    return {"name": x["name"], "kosten": x["preis"], "typ": x["art"], "tarnung": TARNUNG[x["tarnung"]],
            "belastung": x["belastung"], "wirkung": x["kurz"]}


def cyber_grenze(attribute: dict, keys: list[str]) -> int:
    """Höchste dauerhafte Systembelastung: KON – mit Cyber-Grundgerüst mindestens 12."""
    return max([attribute["kon"]] + [CYBER_NACH_KEY.get(k, {}).get("kon_cyber", 0) for k in keys])


KATALOG = WAFFEN + RUESTUNGEN + AUSRUESTUNG + MEDIKAMENTE
NACH_KEY = {x["key"]: x for x in KATALOG}
HINTERGRUND_NACH_KEY = {h["key"]: h for h in HINTERGRUENDE}
VORZUG_NACH_KEY = {v["key"]: v for v in VORZUEGE}
SCHWERPUNKT_NACH_KEY = {x["key"]: x for x in SCHWERPUNKTE}
assert len(NACH_KEY) == len(KATALOG), "doppelte Katalog-Schlüssel"


# ---------------------------------------------------------------- Nachschlagen

def _woerter(s: str) -> set[str]:
    return set(regeln.norm(s).split())


MENGENWORT = {"x", "stueck", "stk", "ladung", "ladungen", "dose", "dosen", "packung", "packungen", "schuss", "tage", "tag"}


def _zusammen(n: str) -> str:
    """Ohne Mengenangaben und Leerzeichen: „3 Trauma-Pflaster“ und „Traumapflaster (2 Stück)“ → traumapflaster."""
    return "".join(w for w in n.split() if w not in MENGENWORT and not w[0].isdigit())


ZUSAMMEN = {}
for _x in KATALOG:
    for _n in (_x["name"], _x["original"]):
        if _z := _zusammen(regeln.norm(_n)):
            ZUSAMMEN.setdefault(_z, _x)
# Mehrzahl und Kurzformen der Verbrauchsgüter, wie die KI sie gern schreibt („20 Patronen“, „2 Rationen“)
for _alias, _key in (("patronen", "patrone"), ("ration", "ration"), ("rationen", "ration"), ("magazin", "magazin"),
                     ("magazine", "magazin"), ("leeremagazine", "magazin"), ("traumapflasters", "traumapflaster")):
    ZUSAMMEN.setdefault(_alias, NACH_KEY[_key])


@functools.lru_cache(maxsize=2048)  # Katalog ist fest – der Bogen fragt bei jedem Senden je Inventarzeile nach
def finden(name: str) -> dict | None:
    """Katalogeintrag zu einem (deutschen oder englischen) Namen: erst exakt (auch anders getrennt geschrieben, mit
    Anzahl), dann der längste Katalogname, dessen Wörter alle im gesuchten Namen vorkommen („schwere Pistole von
    Vargas“ → Schwere Pistole)."""
    n = regeln.norm(name)
    if not n:
        return None
    for x in KATALOG:
        if n in (regeln.norm(x["name"]), regeln.norm(x["original"])):
            return x
    if (z := _zusammen(n)) and (x := ZUSAMMEN.get(z)) is not None:
        return x
    gesucht = set(n.split())
    passend = [(len(w), x) for x in KATALOG for w in (_woerter(x["name"]), _woerter(x["original"]))
               if w and w <= gesucht]
    return max(passend, key=lambda t: t[0])[1] if passend else None


def gleich(a: str, b: str) -> bool:
    """Derselbe Gegenstand? Gleicher Name oder derselbe Katalogeintrag („Trauma-Pflaster“ ↔ „Traumapflaster (2 Stück)“)."""
    if regeln.norm(a) == regeln.norm(b):
        return bool(regeln.norm(a))
    k = finden(a)
    return k is not None and finden(b) is k


def waffen_zeile(w: dict, c: dict | None = None) -> dict:
    """Waffe als Zeile für c["waffen"]; bei STÄ/GES-Waffen das bessere Attribut der Figur."""
    attribut = w["attribut"]
    if "/" in attribut:
        a, b = attribut.split("/")
        mods = regeln.attribut_mods(c) if c else {}  # mit Wunderkind und Naturbelassen
        attribut = a if c and mods[a] > mods[b] else b
    mods = "; ".join(x for x in (w["hinweis"], "Kontakt nötig" if w["kontakt"] else "") if x)
    return {"name": w["name"], "reichweite": w["reichweite"], "schaden": w["schaden"], "schock": w["schock"],
            "trauma_wuerfel": w["trauma_wuerfel"], "trauma_faktor": w["trauma_faktor"],
            "munition": str(w["munition"] or ""), "mods": mods, "attribut": attribut or "ges",
            "fertigkeit": w["fertigkeit"]}


def ruestung_wert(r: dict) -> dict:
    """Rüstung als c["ruestung"] (Trauma-Schwelle 6 + Rüstungsbonus)."""
    return {"name": r["name"], "rk_nah": r["rk_nah"], "rk_fern": r["rk_fern"], "abfangen": r["abfangen"],
            "trauma_schwelle": 6 + r["trauma"]}


def zeigen_preis(preis: int) -> str:
    return f"{preis:,} $".replace(",", ".")


@functools.cache
def preisliste() -> str:
    """Kompakte Liste für die KI: Name (Original) Preis [Schaden] – damit Preise und Werte zum Regelwerk passen."""
    def eintrag(x):
        teile = [f"{x['name']} {zeigen_preis(x['preis'])}"]
        if x["typ"] == "waffe" and x["schaden"]:
            teile.append(x["schaden"])
        if x["typ"] == "ruestung":
            teile.append(f"RK {x['rk_fern']}/{x['rk_nah']}")
        if x.get("kontakt"):
            teile.append("nur über Kontakt")
        return " ".join(teile)
    gruppen = (("Waffen", WAFFEN), ("Rüstung", RUESTUNGEN), ("Ausrüstung", AUSRUESTUNG), ("Medikamente", MEDIKAMENTE))
    zeilen = [f"{titel}: " + "; ".join(eintrag(x) for x in liste) for titel, liste in gruppen]
    zeilen.append("Cyberware (Preis, Systembelastung): " + "; ".join(
        f"{x['name']} {zeigen_preis(x['preis'])} SB {x['belastung']:g}" for x in CYBER_NACH_KEY.values()))
    zeilen.append("Lebensstil pro Monat: " + "; ".join(f"{x['name']} {zeigen_preis(x['preis'])}" for x in LEBENSSTIL))
    return "\n".join(zeilen)


def katalog_json() -> dict:
    """Alles für den Browser (Charaktererstellung, Auswahl im Bogen)."""
    return {"hintergruende": HINTERGRUENDE, "vorzuege": VORZUEGE, "schwerpunkte": SCHWERPUNKTE,
            "waffen": WAFFEN, "ruestungen": RUESTUNGEN, "ausruestung": AUSRUESTUNG, "medikamente": MEDIKAMENTE,
            "lebensstil": LEBENSSTIL, "startpakete": [{**p, "inhalt": [list(i) for i in p["inhalt"]],
                                                       "extra": [list(e) for e in p["extra"]]} for p in STARTPAKETE],
            "standardwerte": STANDARDWERTE, "startgeld": STARTGELD, "startteil_max": STARTTEIL_MAX,
            "cyberware": CYBERWARE, "cyberpakete": CYBER_PAKETE, "cyber_budget": CYBER_BUDGET,
            "cyber_mehrfach": sorted(CYBER_MEHRFACH), "tarnung": TARNUNG}


# ---------------------------------------------------------------- Für die KI-Spielleitung (eigene Kurzfassung)

REGELN_KURZ = """## Regelwerk: Cities Without Number (halte dich daran)
Proben und Würfe:
- Was zum Alltag des Hintergrunds einer Figur gehört, gelingt ohne Probe. Proben nur für Ungewohntes oder Handeln \
unter Druck.
- Passt die Fertigkeit nur am Rand, ist die Schwierigkeit 2 höher. Umstände geben höchstens +2 oder −2.
- Hilft jemand, würfelt er selbst gegen dieselbe Schwierigkeit; bei Erfolg bekommt der Handelnde +1 (nie mehr).
- Bei Duellen (Schleichen gegen Wache, Feilschen) würfeln beide, der höhere gewinnt, bei Gleichstand die Spielerfigur.
Kampf:
- Eine Runde dauert 6 Sekunden: pro Runde eine Hauptaktion (z. B. Angriff, Nachladen, Fertigkeit), eine Bewegung \
(10 m) und Kleinigkeiten.
- Wer völlig überrascht wird, lässt dem Gegner eine freie Runde. Wer aus dem Nahkampf flieht, ohne sich geordnet \
zurückzuziehen, kassiert freie Angriffe.
- Fernkampf über die normale Reichweite hinaus: −2. Nahkampfwaffen machen Schock-Schaden auch bei einem Fehlschlag, \
wenn die RK des Ziels niedrig genug ist.
- Trauma: Bei Treffern mit tödlichen Waffen kann der Trauma-Würfel den Schaden vervielfachen. Das rechnet der Tisch.
- Hinrichtung: Ein Ziel, das sich völlig sicher fühlt, kann nach einer Minute Vorbereitung mit einem einzigen Angriff \
ausgeschaltet werden (Körper-Rettungswurf, sonst tödlich verwundet).
Verletzung und Heilung:
- Bei 0 LP sterben namenlose Nebenfiguren sofort. Spielerfiguren und wichtige Figuren sind tödlich verwundet und \
sterben nach 6 Runden.
- Stabilisieren: Heilen gegen 8 + Runden seit dem Sturz (ohne Medkit +2), oder ein Traumapflaster. Danach geschwächt \
bis zu einer Woche Bettruhe.
- Eine Nacht Schlaf heilt LP in Höhe der Stufe. Erste Hilfe mit Medkit heilt 1W6 + Heilen und kostet 1 \
Systembelastung.
- Systembelastung höchstens so hoch wie KON. Cyberware belastet dauerhaft.
- Gift und Krankheit: Körper-Rettungswurf.
Geld und Ausrüstung:
- Nutze die Preise und Namen der Preisliste. Konzernläden verlangen 20 % mehr. Waren „nur über Kontakt“ gibt es nur \
über einen passenden Kontakt oder Schwarzmarkt.
- Schreib in [GEGENSTAND …] den Namen aus der Liste, dann trägt der Tisch die Spielwerte selbst ein.
- Bestechung kostet ein Vielfaches des Tageslohns (Ganger 15 $, Polizist 100 $, Konzernmanager 250 $): eine Kleinigkeit \
×2, ein kleiner Gefallen ×5, ein riskanter Gefallen ×30 und mehr.
- Ein gelungener Auftrag bringt meist 3 Erfahrungspunkte.
- Cyberware baut ein Cyberdoc ein (Preis laut Liste plus Eingriff); Wartung kostet monatlich 5 % des Preises. \
Gebrauchte Cyberware kostet die Hälfte, hat aber eine Macke. Eingebaute Cyberware tragen die Spieler im Bogen ein – \
nicht per [GEGENSTAND].
"""
