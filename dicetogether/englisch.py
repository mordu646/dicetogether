"""English texts for the parts of Dicetogether that already exist in English (login and character creation).

The rules data lives in German in regelwerk.py / regeln.py; this file only adds the English wording. Names in English
are the original names from Cities Without Number (field `original` in the catalog), all descriptions are our own
short summaries – no book text. Every key of the German catalog must appear here (tests/test_englisch.py checks it).
"""
from __future__ import annotations

import json
import re

ATTRIBUTE = {"str": ["STR", "Strength"], "ges": ["DEX", "Dexterity"], "kon": ["CON", "Constitution"],
             "int": ["INT", "Intelligence"], "wei": ["WIS", "Wisdom"], "cha": ["CHA", "Charisma"]}

FERTIGKEITEN = {
    "verwalten": "Administer", "kontakte": "Connect", "fahren": "Drive", "kraftakt": "Exert", "reparieren": "Fix",
    "heilen": "Heal", "wissen": "Know", "fuehren": "Lead", "bemerken": "Notice", "auftreten": "Perform",
    "programmieren": "Program", "faustkampf": "Punch", "schiessen": "Shoot", "schleichen": "Sneak", "nahkampf": "Stab",
    "ueberleben": "Survive", "reden": "Talk", "handeln": "Trade", "arbeiten": "Work",
}

HINTERGRUENDE = {
    "streuner": "Survived on the street where others went under.",
    "buerokrat": "Kept the machine of a city agency running.",
    "klerus": "Preaches in the slums – with a church behind them or on their own.",
    "coder": "Wrote code for somebody.",
    "konzernschutz": "Was local muscle for a corporation.",
    "konzerner": "A faceless cog in the corporate machine.",
    "krimineller": "Thief, robber or worse.",
    "arzt": "Corporate physician or street doc.",
    "drohnenjockey": "Flew drones as backup for others.",
    "ganger": "Foot soldier of a street gang.",
    "arbeiter": "Did hard work wherever there was work to be had.",
    "gesetz": "A cop – the way police are these days.",
    "manager": "Managed the cogs.",
    "aussenlaender": "Born in the wastelands beyond the city.",
    "kuenstler": "Musician, actor or another kind of artist.",
    "soldat": "Fought for a government.",
    "spion": "Deep undercover – for whoever really pays.",
    "haendler": "Peddler, hawker or middleman.",
    "escort": "Sold themselves – cheap or high-class.",
    "techniker": "Freelance or on a corporate payroll.",
}

VORZUEGE = {
    "gebildet": "One bonus skill of your choice; one extra skill point every time you level up.",
    "vermittler": "Connect as a bonus skill. Once per game week, conjure up a temporary acquaintance of your choice.",
    "fokussiert": "One additional focus (can be taken more than once).",
    "phantom": "Sneak as a bonus skill; retreating in combat costs no main action; once per scene reroll a failed "
               "Sneak check; once per day move 10 m unseen.",
    "hacker": "Program as a bonus skill; start with a cranial jack, a scrap deck and eight program elements; one "
              "extra main action each round for hacking only.",
    "zaeh": "Hit points with 1d6+2 instead of 1d6 per level; Trauma Target +1 (7 instead of 6).",
    "todesstoss": "A combat skill as a bonus; all hit point damage +1 per two levels (rounded up); Trauma Die +1.",
    "meisterhaft": "Once per scene reroll a failed check of a non-combat skill.",
    "treffsicher": "A combat skill as a bonus; attack bonus = full level instead of half.",
    "wunderkind": "One attribute other than CON becomes 18 and gives +3 instead of +2. Not with the outsider rule.",
    "glueckspilz": "Once per session, when misfortune strikes, roll 1d6: 1 nothing, 2–5 averted, 6 it hits an "
                   "enemy instead.",
    "veteranenglueck": "Once per scene turn a hit against you into a miss – or one of your misses into a hit.",
    "stimme_der_strasse": "Known artist or agitator: both levels of the Pop Idol focus and a friend as a contact.",
    "verdrahtet": "Start with cyberware worth up to $200,000 (installation free, two months of maintenance paid).",
}

SCHWERPUNKTE = {
    "fahrass": ["Vehicles worth your vehicle budget; once per scene reroll a Drive or maintenance check.",
                "Vehicles you drive get Speed +1; one free modification per vehicle."],
    "wachsam": ["Never surprised, no Execution Attacks against you; the group rolls initiative twice.",
                "You always act first each round."],
    "naturbelassen": ["No cyberware possible. One attribute modifier +1 (more at levels 3, 5, 7, 10); no Major "
                      "Injuries."],
    "waffenmeister": ["Draw melee and thrown weapons instantly; add your Stab level to damage and Shock.",
                      "Shock always applies as if against AC 10; +1 to melee and thrown attacks."],
    "attentaeter": ["Hide a knife- or pistol-sized weapon so it cannot be found; surprise shots at point-blank range "
                    "always hit.",
                    "You can also move during an Execution Attack."],
    "autoritaet": ["Once per day make a request of a non-hostile NPC (CHA/Lead against their Morale).",
                   "Your followers get a Morale and hit bonus equal to your Lead level and +1 to rolls."],
    "nahkaempfer": ["Pistols in melee without penalty; Shock from melee attackers doesn't affect you.",
                    "Your melee Shock applies as if against AC 10; retreating costs no main action."],
    "cyberdoc": ["Start with a cyberdoc kit, install with Heal-0 already, +2 on implant surgery; your maintenance "
                 "lowers System Strain by 1.",
                 "Maintenance lowers strain by 2, installation always succeeds; one free modification per patient."],
    "scharfschuetze": ["Draw ranged weapons instantly; rifles in melee at −4; add your Shoot level to damage.",
                       "Fast reload; ranged weapons of any size in melee; once per scene surely hit stationary "
                       "targets."],
    "diplomat": ["Speak all languages of the city; reroll ones when negotiating.",
                 "Once per session improve an NPC's reaction by one step."],
    "drohnenpilot": ["Remote control implant and drones worth your drone budget; repairs without spare parts.",
                     "More drone commands per round; your drones get +2 to hit."],
    "programmierer": ["Extra program elements (level + 2); once per day rewrite a subject program.",
                      "Programs need half the memory; your deck gets a CPU bonus equal to your Program level."],
    "heiler": ["Stabilize one dying person each round on the side; Heal checks with 3d6, drop the lowest.",
               "Medicine heals double; ten minutes of first aid heal the whole group by 1d6+Heal."],
    "anfuehrer": ["Quickly finds henchmen in any area (one per three levels); they only fight in self-defense.",
                  "Your henchmen are loyal, battle-hardened and fight for you."],
    "viele_gesichter": ["Real alternate identities in all databases (one per three levels); replacement within a "
                        "week."],
    "popidol": ["Once per week mobilize about a hundred fans for a harmless action or collect donations.",
                "A hundred fans per level, covertly via fan leaders; more donations; CHA modifier +1."],
    "herumtreiber": ["Speak the languages of the region, never get lost; vehicles worth your vehicle budget.",
                     "Once per scene reroll a check about travel or vehicles."],
    "unterschlupf": ["After a week in a district, a safe hideout including an emergency doc (as many as your level).",
                     "The hideouts are protected by the local power and have a workshop or clinic."],
    "schockangriff": ["Your weapon's Shock always applies as if against AC 10.", "+2 to the Shock of all melee attacks."],
    "scharfes_auge": ["Execution shots and aimed shots with 3d6, drop the lowest.",
                      "Execution shots always hit; the target's saving throw −4, double damage."],
    "spezialist": ["One non-combat skill as a bonus; checks with it use 3d6, drop the lowest.",
                   "Checks with it use 4d6, drop the two lowest."],
    "bastler": ["Double maintenance score; modifications cost only half.",
                "Fix counts one level higher for modifications; advanced mods need one component less."],
    "waffenlos": ["Unarmed 1d6 (rises with Punch up to 1d12+1), Shock from Punch-1; lethal Trauma 1d6 ×2.",
                  "1d6 damage even on a miss; Trauma Die 1d8."],
    "einzigartige_gabe": ["A special ability or cyberware as agreed with the game master."],
    "unregistriert": ["Not listed in any database – accounts and property almost impossible, cash only."],
    "wirbelsturm": ["Once per scene apply your Shock to all enemies in reach.",
                    "Your first kill each round grants another attack right away."],
}

CYBER_ARTEN = {"Körper": "Body", "Kopf": "Head", "Haut": "Skin", "Gliedmaßen": "Limbs", "Sinne": "Senses",
               "Medizin": "Medical", "Nerven": "Nerves"}

CYBERWARE = {
    "aesthetik": "Body sculpted as you wish, bonus to Charisma.",
    "gleiter": "Glide down from high jump-off points.",
    "banshee": "Imitate voices and stun enemies with sound.",
    "infrastruktur": "Counts as CON 12 for System Strain.",
    "totmann": "Burns out your own cyberware if someone tampers with it without the code.",
    "traumaschild": "Trauma Target +1.",
    "notstabilisator": "Stabilizes itself at 0 HP.",
    "fleischmod": "Rebuild the whole body – looks, sex, shape.",
    "vollkonversion": "Become a full-body cyborg.",
    "blutfilter": "Immune to ordinary diseases and poisons.",
    "versteck": "Hidden cavity for 2 encumbrance.",
    "medanzeige": "+2 to Heal checks on you.",
    "erholung": "4 extra points of System Strain, for healing only.",
    "redundanz": "Sacrifice once to avert a Major Injury.",
    "vergeltung": "A discharge hits melee attackers all around.",
    "daempfer": "Suppresses one side effect of an implant.",
    "titan": "Carries a heavy weapon inside the body.",
    "viper": "Hidden injection system for drugs and poisons.",
    "kuriergedaechtnis": "Carries encrypted data in your head.",
    "schaedelbuchse": "Plug directly into jack-capable tech.",
    "diskretion": "A bomb in the skull with a remote trigger – for loyalty.",
    "blender": "Blinds enemies within 5 m.",
    "flechette": "Surprise shot like a light pistol.",
    "funes": "Photographic memory.",
    "medusa": "Prehensile strands of hair.",
    "neuralpuffer": "+3 HP per level against damage from hackers.",
    "schaedelzitadelle": "Armors the brain.",
    "skillplug_1": "Use mental skillplugs up to level 1.",
    "skillplug_2": "Use all skillplugs up to level 1.",
    "dermal_1": "Base AC 16 (ranged and melee), Trauma Target +1.",
    "dermal_2": "Base AC 18, Trauma Target +1, ignore the first Shock each round.",
    "dermal_3": "Base AC 20, Trauma Target +2, ignore the first Shock each round.",
    "poseidon": "Breathe and live underwater.",
    "versiegelt": "Briefly turns you into a space suit.",
    "haihaut": "Anyone grabbing you gets shocked (2d6 non-lethal per round).",
    "skinmod": "Cosmetics: neon tattoos, skin color, texture.",
    "orbitalschutz": "Adapted to life in orbit.",
    "klingen_1": "Retractable blades: 1d8, Shock 2/AC 15, Trauma 1d8 ×3.",
    "klingen_2": "Large body weapons: 2d6, Shock 4/AC 15, Trauma 1d10 ×3.",
    "cyberglied": "Prosthesis with storage (1 encumbrance ready to hand without counting).",
    "eisenhand": "Deflects one ranged hit per scene.",
    "gliedwaffe": "Gun in the arm, always ready, +1 to hit (buy the weapon separately).",
    "muskel_1": "STR becomes 14, or +2 if already 14 or more.",
    "muskel_2": "STR 18, break through doors as a move action.",
    "neoglied": "An additional limb.",
    "omnihand": "Tool hand, once per day +1 to a check.",
    "schockfaeuste": "For 1 System Strain: unarmed hits +1d8 electric damage for the scene.",
    "haftpads": "Climb vertical walls and ceilings.",
    "synthglied": "Prosthesis that looks real (like a cyberlimb).",
    "sinnesprozessor": "+1 to the WIS modifier for perception checks.",
    "cyberohren": "Artificial ears with noise filter.",
    "cyberaugen": "Artificial eyes with glare protection.",
    "ohr_filter": "+2 to hearing checks.",
    "ohr_ortung": "Locates any nearby sound source.",
    "ohr_sonar": "\"See\" your surroundings as if with eyes.",
    "ohr_lauscher": "Eavesdrop on specific people.",
    "auge_hochstapler": "Fake other people's retina patterns.",
    "auge_ir": "See thermal images.",
    "auge_restlicht": "See in low light.",
    "auge_taktik": "Overlay data, search better.",
    "auge_zoom": "Telescopic sight up to 500 m.",
    "gunlink": "No aiming penalties, once per scene reroll a missed shot.",
    "headcomm": "Silent radio or phone calls.",
    "sinnesrekorder": "Records 3 hours of sensory impressions.",
    "synthohren": "Artificial ears that look real.",
    "synthaugen": "Artificial eyes that look real.",
    "prothese_1": "Simple organ replacement: mitigates one Major Injury.",
    "prothese_2": "Good organ replacement: mitigates one Major Injury.",
    "anagathik": "Extends life by decades ($50,000 per month).",
    "koordination_1": "DEX becomes 14, or +2 if already 14 or more.",
    "koordination_2": "DEX 18 and +10 m movement.",
    "reflexe_1": "Once per scene an extra main action.",
    "reflexe_2": "Once per scene an extra main and move action.",
    "reflexe_3": "Twice per scene an extra main and move action.",
    "reaktion_1": "+2 initiative and advantages on quick attacks.",
    "reaktion_2": "Always wins initiative.",
    "fernsteuerung": "Remote control drones and vehicles.",
    "skillplug_verdrahtung": "Skillplugs up to level 3.",
    "flugbahn": "Once per scene turn a miss into a hit.",
    "zombiedraehte": "Keeps acting at 0 HP.",
}

CYBER_PAKETE = {
    "klinge": "Melee: large blades, tougher skin, one extra action per fight.",
    "schuetze": "Ranged: gunlink, extra action, infrared eyes.",
    "hacker_fahrer": "Jack, protection against hackers, radio in the head, drone control.",
    "schleicher": "See in the dark, climb walls, locate every sound.",
    "techniker": "Tool hand and skillplug jack – lots of budget left.",
}

# Extra items of the starting packages (ammunition, rations …), in the order of regelwerk.STARTPAKETE[…]["extra"]
STARTPAKET_EXTRA = {
    "3 Magazine, 24 Patronen": "3 magazines, 24 rounds",
    "3 Magazine, 45 Patronen": "3 magazines, 45 rounds",
    "3 Magazine, 18 Patronen": "3 magazines, 18 rounds",
    "Bündel: 3 Tage Militärrationen": "Bundle: 3 days of military rations",
    "Lurch (6 Dosen)": "Lurch (6 doses)",
}

# Saving throws, skill descriptions, difficulties and note boxes of the sheet
RETTUNGSWUERFE = {"koerper": "Physical", "ausweichen": "Evasion", "geist": "Mental", "glueck": "Luck"}
SCHWIERIGKEITEN = {6: "easy", 8: "challenging", 10: "hard", 12: "very hard", 14: "almost impossible"}
FERTIGKEIT_TEXT = {
    "verwalten": "Organizing, paperwork, seeing through companies and agencies, budgets, logistics.",
    "kontakte": "Knowing people, calling in favors, digging up rumors and the right contact.",
    "fahren": "Cars, bikes, drones – chases, stunts, getaways.",
    "kraftakt": "Lifting, climbing, jumping, swimming, kicking in doors, stamina.",
    "reparieren": "Building, repairing, modifying and sabotaging tech; maintaining vehicles and cyberware.",
    "heilen": "First aid, stabilizing the dying, giving drugs, installing cyberware (with the right gear).",
    "wissen": "Education and expertise: history, science, law, the culture of the city.",
    "fuehren": "Guiding and inspiring others, keeping up morale, giving orders, organizing groups.",
    "bemerken": "Perceiving, finding tracks and traps, seeing through lies and ambushes.",
    "auftreten": "Acting, music, public speaking, disguise, putting on a show as a distraction.",
    "programmieren": "Hacking, cracking systems, writing programs, working in cyberspace and with cyberdecks.",
    "faustkampf": "Fighting without a weapon – punches, kicks, grapples, cyber fists.",
    "schiessen": "Using pistols, rifles, shotguns, heavy and thrown weapons.",
    "schleichen": "Moving unnoticed, hiding, picking locks, picking pockets.",
    "nahkampf": "Wielding knives, blades, clubs and other melee weapons.",
    "ueberleben": "Getting by outdoors and on the street: tracking, shelter, food, finding your way.",
    "reden": "Persuading, lying, negotiating, intimidating, charming.",
    "handeln": "Buying and selling, haggling, judging goods and the black market.",
    "arbeiten": "A job or craft (cook, bartender, mechanic …) – the work and its jargon.",
}
FREITEXTE = {
    "unbelastet": "Unencumbered", "eingelagert": "In storage", "cyberdeck": "Cyberdeck & hacking",
    "fahrzeuge": "Vehicles & drones", "aussehen": "Appearance (for images)", "freunde": "Friends & acquaintances",
    "decknamen": "Aliases & IDs", "sprachen": "Languages", "ziele": "Current goals", "besitz": "Possessions & real estate",
    "auftraege": "Notable jobs", "notizen": "Notes",
}

# Notes on weapons, armor and gear (German text → English), short descriptions of drugs by key
HINWEISE = {
    "Nachladen als Bewegung (ab Schießen-1 nebenbei)": "Reload as a Move Action (from Shoot-1 on the side)",
    "Feuerstoß: 3 Schuss für +2 auf Treffer und Schaden": "Burst fire: 3 rounds for +2 to hit and damage",
    "Flintenlaufgeschosse: doppelte Reichweite, −1 auf Treffer": "Slugs: double range, −1 to hit",
    "Nur aufgelegt; sonst Werte wie ein Gewehr": "Only when braced; otherwise works like a rifle",
    "Nicht tödlich, kein Trauma": "Non-lethal, no Trauma",
    "Sperrfeuer möglich (abgestützt oder liegend); Schuss kostet 50 $":
        "Suppressive fire possible (braced or prone); one shot costs $50",
    "Nicht tödlich, außer gewollt; Faustkampf-Stufe auf den Schaden":
        "Non-lethal unless intended; add your Punch level to damage",
    "Nicht tödlich, außer gewollt": "Non-lethal unless intended",
    "Zweihändig": "Two-handed",
    "Zweihändig; nicht tödlich, außer gewollt": "Two-handed; non-lethal unless intended",
    "Ohne Augen-/Ohrenschutz Körper-Rettungswurf, sonst Hauptaktion weg und −2 für 1W6 Runden":
        "Without eye/ear protection: Physical save or lose your Main Action and take −2 for 1W6 rounds",
    "5 m Radius, Ausweichen halbiert; Nahkampf-RK über 14 senkt den Schaden":
        "5 m radius, Evasion save halves; melee AC above 14 reduces the damage",
    "Nicht tödlich, 10-m-Wolke, Körper-Rettungswurf halbiert; nutzlos gegen Atemschutz":
        "Non-lethal, 10 m cloud, Physical save halves; useless against breathing protection",
    "10-m-Rauchkuppel als Deckung": "10 m dome of smoke as cover",
    "Nur aufgelegt; Trauma auch gegen Maschinen": "Only when braced; Trauma applies to machines, too",
    "Trauma auch gegen Maschinen": "Trauma applies to machines, too",
    "Nur aufgelegt; Sperrfeuer von Fahrzeug oder Stellung":
        "Only when braced; suppressive fire from a vehicle or emplacement",
    "2 m Radius, Ausweichen halbiert": "2 m radius, Evasion save halves",
    "5 m Radius, nur durch Fahrzeuge ausgelöst": "5 m radius, triggered by vehicles only",
    "−1 auf Schleichen und Kraftakt": "−1 to Sneak and Exert",
    "In einer Hand bereit; schluckt den ersten Nahkampf-Schock pro Runde":
        "Ready in one hand; absorbs the first melee Shock each round",
    "−1 auf Schleichen und Kraftakt; nicht für Panzeranzüge": "−1 to Sneak and Exert; not for armored suits",
    "Schützt vor Lärm, lässt Sprache durch": "Protects against noise, lets speech through",
    "Restlicht, bis 1 km": "Low light, up to 1 km",
    "Bereit getragen: immun gegen die meisten Gase": "Worn ready: immune to most gases",
    "Schutz vor Blendgranaten": "Protects against flash grenades",
    "Blendschutz + Infrarotsicht bis 50 m": "Flash protection + infrared vision up to 50 m",
    "Medkit + Cyberwartung/Noteinbau": "Medkit + cyberware maintenance/emergency installation",
    "Erste Hilfe; ohne Medkit Stabilisieren +2 schwerer": "First aid; stabilizing is +2 harder without a medkit",
    "Wasserfilter, Feuerzeug & Co. fürs Ödland": "Water filter, lighter & co. for the wasteland",
    "Mechanisch und elektronisch": "Mechanical and electronic",
    "12 Stunden HD": "12 hours of HD",
    "1 km in der Stadt, 6 km im Freien": "1 km in the city, 6 km outdoors",
    "Billiger Ersatz für eine Schädelbuchse": "Cheap substitute for a cranial jack",
    "Leuchtet 30 m weit": "Lights up 30 m",
    "Einfachstes Hackerdeck": "The simplest hacker deck",
}
MEDIKAMENTE = {
    "avalanche": "Combat drug: +10 HP for 1 hour (even above the maximum), −1 on the Major Injury roll.",
    "boneshaker": "Rage for one scene: +2 to hit, damage, Shock and Morale – but Trauma against you is +2; "
                  "2 System Strain afterwards.",
    "chokeout": "Poison in the food: Physical save or unconscious for an hour.",
    "control_delete": "Erases your memory until you next sleep.",
    "hellbender": "Poison: Physical save or convulsions, 1W10 damage per round.",
    "lurch": "Emergency stimulant: heals 1W10 + Heal, 1 System Strain; only for wounded who are stable and awake.",
    "madeleine": "Lets you relive a memory for 1W6 hours.",
    "rezept": "Long-term medication for a chronic condition.",
    "olympus": "Corp combat drug for one scene: +2 to hit, reroll Morale; 1 System Strain afterwards.",
    "panacea": "Double healing with first aid, at least 6 HP.",
    "pillow": "Strong sedative: seemingly dead for 24 hours.",
    "psycho": "+2 Morale and no scruples for an hour.",
    "reset": "Act of desperation: System Strain gone for a short time, life-threatening afterwards.",
    "sand": "Cheap drug: high for an hour, ruins you fast.",
    "traumapflaster": "Stabilizes someone dying (INT or DEX/Heal against 6, +1 per round since they went down; "
                      "useless after 6 rounds).",
    "window": "Hacker booster for one scene: trade a move for a cyberspace Main Action, 1 System Strain each time.",
}
TARNUNG = {"medizinisch": "Medical (scan only)", "tastbar": "Touch", "sichtbar": "Sight", "offensichtlich": "Obvious"}

_WUERFEL = re.compile(r"(\d*)W(\d+)")


def wuerfel(text: str) -> str:
    """German dice notation to English: „1W6+2“ → „1d6+2“."""
    return _WUERFEL.sub(r"\1d\2", text) if isinstance(text, str) else text


def katalog(deutsch: dict) -> dict:
    """The catalog for the browser in English: names = original names, descriptions from this file. Takes the
    German catalog as the server builds it (it may carry more entries, e.g. from optional rules) – whatever has no
    English text here keeps its German one."""
    k = json.loads(json.dumps(deutsch))  # deep copy, tuples → lists like in the response
    for liste in ("hintergruende", "vorzuege", "schwerpunkte", "waffen", "ruestungen", "ausruestung", "medikamente",
                  "cyberware", "cyberpakete", "startpakete"):
        for x in k.get(liste, []):
            if x.get("original"):
                x["name"] = x["original"]
    for liste, texte, feld in (("hintergruende", HINTERGRUENDE, "kurz"), ("vorzuege", VORZUEGE, "kurz"),
                               ("schwerpunkte", SCHWERPUNKTE, "stufen"), ("cyberware", CYBERWARE, "kurz"),
                               ("cyberpakete", CYBER_PAKETE, "kurz")):
        for x in k.get(liste, []):
            x[feld] = texte.get(x["key"], x.get(feld))
    for m in k.get("medikamente", []):
        m["kurz"] = wuerfel(MEDIKAMENTE.get(m["key"], m.get("kurz")))
    for x in k.get("waffen", []) + k.get("ruestungen", []) + k.get("ausruestung", []):
        x["hinweis"] = wuerfel(HINWEISE.get(x.get("hinweis"), x.get("hinweis")))
    k["tarnung"] = {t: TARNUNG.get(t, name) for t, name in k.get("tarnung", {}).items()}
    for c in k.get("cyberware", []):
        c["art"] = CYBER_ARTEN.get(c["art"], c["art"])
    for p in k.get("startpakete", []):
        p["extra"] = [[STARTPAKET_EXTRA.get(t, t), n] for t, n in p["extra"]]
    for w in k.get("waffen", []):
        w["schaden"], w["trauma_wuerfel"] = wuerfel(w["schaden"]), wuerfel(w["trauma_wuerfel"])
        w["schock"] = w["schock"].replace("RK", "AC")
    return k


def tisch(d: dict) -> dict:
    """What the table gets from /api/regeln, in English. Edges and Foci stay keyed by their German name – that is what
    the sheets store."""
    from . import regelwerk
    edges = {v["name"]: VORZUEGE[v["key"]] for v in regelwerk.VORZUEGE if v["key"] in VORZUEGE}
    foci = {x["name"]: SCHWERPUNKTE[x["key"]] for x in regelwerk.SCHWERPUNKTE if x["key"] in SCHWERPUNKTE}
    return {**d,
            "attribute": [(k, *ATTRIBUTE.get(k, (kurz, name))) for k, kurz, name in d["attribute"]],
            "fertigkeiten": [(k, FERTIGKEITEN.get(k, name), attr) for k, name, attr in d["fertigkeiten"]],
            "schwierigkeiten": [(z, SCHWIERIGKEITEN.get(z, wort)) for z, wort in d["schwierigkeiten"]],
            "rettungswuerfe": [(k, RETTUNGSWUERFE.get(k, name)) for k, name in d["rettungswuerfe"]],
            "freitexte": [(k, FREITEXTE.get(k, titel), reiter) for k, titel, reiter in d["freitexte"]],
            "fertigkeit_text": {**d["fertigkeit_text"], **FERTIGKEIT_TEXT},
            "vorzuege": {**d["vorzuege"], **edges}, "schwerpunkte": {**d["schwerpunkte"], **foci}}
