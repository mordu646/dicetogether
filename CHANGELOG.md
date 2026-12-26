# Änderungen

**Deutsch** · [English](CHANGELOG.en.md)

Neues zuerst. Die Kurzfassung für alle am Tisch steht in der App unter 📣 „Was ist neu?“.

## 0.8.1 – 26.12.2026: Proben auch mit kleinerem KI-Modell

- KI-Spielleitung: Das Modell gemma4:12b (für Grafikkarten ab 12 GB) verlangt Proben jetzt zuverlässig. Vorher ließ es
  viele einfach ausfallen, etwa beim Schleichen oder Lügen. Das große Modell war nicht betroffen.

## 0.8.0 – 26.12.2026: Dicetogether auf Englisch

- Englisch: Kopfleiste, Charakterbogen, Proben, Würfelbereich, „Meine Figur“, Gruppe, Kampf, Hitze, Zusatzregeln,
  Regelcheck, Regelkatalog, Erzählung, Wiki, Galerie, Archiv, Sitzungsende, PDF-Bogen und alle Fehlermeldungen gibt es
  jetzt auch auf Englisch. Damit ist der ganze Tisch zweisprachig.
- PDF-Bogen: „PDF ↗“ öffnet ihn in der eigenen Sprache. Die automatisch gespeicherten PDFs richten sich nach dem Konto,
  dem die Figur gehört. Beschriftungen ragen nicht mehr aus ihren Kästchen.
- Archiv: Würfe sehen dort jetzt aus wie in der Erzählung, mit Ergebnis und Farbe.
- Erzählsprache: Die Spielleitung stellt im Reiter „Erzählung“ ein, ob die KI auf Deutsch oder Englisch erzählt. Das gilt
  für alle am Tisch und bleibt für das nächste Abenteuer. Auch Rückblick, Gedächtnis, Vorlesestimme und Diktat richten
  sich danach. Knöpfe und Meldungen des Tisches sieht weiterhin jeder in seiner eigenen Sprache.
- Deutsch und Englisch an einem Tisch: Jeder sieht Waffen, Vorzüge, Würfe und Wirkungen in seiner Sprache. Aus
  „Schwere Pistole“ wird „Heavy Pistol“; eigene Namen bleiben, wie sie sind.
- Würfelprotokoll: Der Trauma-Faktor steht nicht mehr doppelt da („×x3“).
- Kopfleiste: Auf schmaleren Bildschirmen bricht sie um. Vorher schrumpften die Felder für die Szene fast auf null.
- Sprache wechseln lädt die Seite neu, damit alles in der neuen Sprache erscheint.

## 0.7.2 – 25.12.2026: Erzählung ohne Zwischenrufe, Discord

- Erzählung: Kommentare der KI an den Tisch, etwa „(Tisch, …)“, werden weder angezeigt noch vorgelesen.
- Proben: In längeren Szenen prüft die KI die neuen Taten und nicht mehr versehentlich die vorigen.
- Neues Abenteuer: Die Hitze steht bei allen sofort wieder auf 0.
- Unser Discord-Server ist da, für Hilfe, Ideen und Mitspieler: 💬 oben in der Leiste und auf der Anmeldeseite.

## 0.7.1 – 16.12.2026: Korrekturen bei der Erschaffung

- Charaktererschaffung, „Naturbelassen“: Das Attribut wird gleich abgefragt. Wer Konstitution wählt, bekommt das +1
  damit schon auf die Lebenspunkte zum Start.
- Charaktererschaffung, „Spezialist“ mehrfach: Jede Wahl hat ihre eigene Fertigkeit, mit Bonusfertigkeit und 3W6. Zweimal
  dieselbe Fertigkeit ist Stufe 2 (4W6).

## 0.7.0 – 15.12.2026: Würfelsystem neu, Schwerpunkte, Englisch

**Ablauf einer Runde**

- Erst schreiben alle ihre Aktion, dann prüft die KI alle Aktionen in einem Durchgang: Braucht es eine Probe, worauf,
  wie schwer, welche Umstände (höchstens ±2)?
- Wer würfeln muss, bekommt einen Knopf im Würfelbereich und unter dem Text, mit Schwierigkeit, Plus/Minus und Grund.
  Die Ansage wird auch vorgelesen.
- Erzählt wird erst, wenn alle Ergebnisse da sind; ohne Probe sofort. „Weiter – nicht warten“ bleibt.

**Würfeln**

- Alle Werte kommen aus dem Bogen. Spieler tragen keinen Bonus mehr ein, auch nicht bei Angriffen.
- Freie Würfe hat nur noch die Spielleitung; sie zählen nie als Probe.
- Wiederholen geht nur über Fähigkeiten, einmal pro Szene.
- „Ausweichen“ ist ein Rettungswurf, keine Probe. Proben von Nebenfiguren würfelt der Tisch.
- Die Spielleitung kann selbst Proben verlangen und erlassen.
- Die Gruppenansicht zeigt, wer noch würfeln muss, und die Zustände der Figuren.

**Schwerpunkte und Vorzüge**

- Wirken jetzt beim Würfeln nach Regelwerk, z. B. Spezialist, Heiler, Scharfes Auge, Wunderkind, Naturbelassen,
  Waffenmeister, Kunstschütze, Todesstoß und Wachsam. Im Bogen gibt es dafür die Spalte „Wahl“.

**Englisch**

- Anmeldung und geführte Charaktererstellung gibt es auch auf Englisch, einstellbar je Konto über 🌐. Der Rest folgt
  nach und nach.

**Behoben**

- Hängte die KI einen Zusatz an die Zeile mit der Probe, erschien kein Würfelknopf.
- Würfelaufrufe landen nicht mehr als Handlung im Kampagnen-Gedächtnis.

**Außerdem**

- 📣 „Was ist neu?“ erscheint nach Neuerungen einmal je Konto und lässt sich jederzeit wieder öffnen.

## 0.6.1 – 10.12.2026

- Lizenz: PolyForm Noncommercial 1.0.0 statt AGPL-3.0. Privat und nicht-kommerziell frei.
- README auf Deutsch und Englisch mit ausführlicher Funktionsübersicht.

## 0.6.0 – 10.12.2026

- Erste installierbare Version mit den Regeln der kostenlosen Fassung von Cities Without Number.
