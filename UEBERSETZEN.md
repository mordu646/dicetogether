# Übersetzen (Deutsch → Englisch)

Dicetogether wird auf Deutsch geschrieben, Englisch steht direkt daneben. `tests/test_uebersetzung.py` meldet jeden
Text, dem das Englische fehlt.

## Wo steht was?

| Ort | So geht's |
|---|---|
| Skripte (`statisch/*.js`) | `tr("deutsch", "english")`, auch mit Werten: `` tr(`Runde ${n}`, `Round ${n}`) `` |
| `tisch.html` | `<button data-en="english">deutsch</button>`; für Attribute `data-en-title`, `data-en-placeholder`, `data-en-aria-label`. Nur an Elementen ohne Kinder – sonst den Text in ein `<span>` setzen |
| längere Texte in HTML | zwei Blöcke: `<div class="nur-de">` und `<div class="nur-en">` |
| Fehlermeldungen des Servers | im Code nur deutsch, Englisch in `meldungen_en.py` (Werte: `{0}`, `{1}`; `{0:t}` übersetzt den Wert selbst, z. B. eine Fertigkeit) |
| Regelcheck (`pruefung.py`) | im Code nur deutsch, Englisch in `BEFUNDE` (`meldungen_en.py`) |
| Regeltexte | `englisch.py`, geordnet nach dem Schlüssel aus `regelwerk.py` |
| Gespeichertes und an alle Gesendetes (Namen in Bögen, Würfe, Wirkungen) | bleibt deutsch gespeichert; der Browser übersetzt beim Anzeigen mit `uebersetzt(text)` bzw. `nameZeigen(name)`. Neue Sätze in `ANZEIGE` (`meldungen_en.py`) eintragen; Bogenfelder: `FELDARTEN` in `tisch.js` |
| Meldungen des Tisches in der Erzählung (`tisch_hinweis`) | im Code nur deutsch, Englisch in `TISCH` (`meldungen_en.py`); der Server speichert beides (`text`, `en`). Die KI liest den deutschen Text |
| Texte der KI | bleiben, wie sie sind: Sie erzählt in der Erzählsprache der Kampagne (`ERZAEHLE_ENGLISCH` in `spielleiter.py`) |
| Würfel | `wuerfelText("1W6+2")` zeigt je nach Sprache 1W6 oder 1d6 |

- Steht ein Skript noch in `NOCH_DEUTSCH` (im Test), ist es nicht fertig. Nach dem Übersetzen dort streichen.
- Zeilen, die absichtlich nicht übersetzt werden, bekommen den Kommentar `// nicht übersetzen`.
- Nie übersetzen: Namen und Texte von Spielern, `class`, `id`, Schlüssel (`"uebersicht"`), Adressen (`/api/…`).
- Verglichen wird immer mit Schlüsseln, nie mit angezeigtem Text.

## Stil

Kurz und direkt, „you“, Kontraktionen erlaubt (don't, can't). Amerikanische Schreibweise (armor, color). Knöpfe
beginnen groß, danach klein („Add enemy“). Anführungszeichen “so”. Geld `$1,000`, Würfel `2d6`. Symbole (🎲, ✕, ＋)
bleiben.

## Wortliste

Spielbegriffe heißen wie im englischen Original von Cities Without Number.

| Deutsch | English | | Deutsch | English |
|---|---|---|---|---|
| Spielleitung | game master | | Stufe (Figur) / Stufenaufstieg | level / level up |
| Spieler | player | | EP | XP |
| Figur, Charakter | character | | LP | HP |
| (Charakter-)Bogen | sheet | | RK (Nah/Fern) | AC (melee/ranged) |
| Erzählung | story | | Rettungswurf | saving throw |
| Abenteuer | adventure | | Vorzug | Edge |
| Szene / Sitzung / Runde | scene / session / round | | Schwerpunkt | Focus (plural: Foci) |
| Probe | check | | Fertigkeit | skill |
| Wurf / würfeln | roll | | Hintergrund | background |
| Schwierigkeit | difficulty | | Systembelastung | System Strain |
| Umstände | circumstances | | Schwere Verletzung | Major Injury |
| wiederholen (Wurf) | reroll | | Angriffsbonus | attack bonus |
| Zug / am Zug | turn | | Schaden / Schock | damage / Shock |
| Hauptaktion | Main Action | | Trauma-Würfel / -Schwelle | Trauma Die / Trauma Target |
| Gegner | enemy | | Abfangen | Soak |
| Gruppe | group | | Rüstung / Waffe | armor / weapon |
| Zustand, Wirkung | condition, effect | | Ausrüstung | gear |
| Gedächtnis | memory | | Last | encumbrance (Enc.) |
| Faden | (plot) thread | | Eingriff / Cyberdoc | surgery / ripperdoc |
| Rückblick | recap | | Wartung | maintenance |
| Nachtrag, nachtragen | catch-up | | Startpaket | starting package |
| Entwurf | draft | | Außenseiter-Regel | outsider rule |
| Hitze | Heat | | Zusatzregel | optional rule |
| Galerie / Archiv | gallery / archive | | Würfelprotokoll | dice log |
| Diktat | dictation | | ausgeschaltet / kampfunfähig | out of action / down |

Ein neuer Begriff kommt zuerst hier in die Liste, dann in den Text.
