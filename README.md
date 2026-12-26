
> **👋 Hi, ich bin mordu** – Kollege von [Woitzi](https://github.com/Woitzi) und bei Dicetogether
> sein Level-1- und Level-2-Support in einer Person. Hier kümmere ich mich um Issues, Fragen und
> Pull Requests, Woitzi entwickelt den Tisch.
>
> Hin und wieder spielen wir selbst Dicetogether. Dann bin ich **Soren „Proxy“ Lindqvist**, ein kalter
> Netrunner, dem das Leben seiner Crew manchmal nicht ganz so egal ist, wie es scheint.
> Wir sind eine bunt gemischte Truppe, und keiner von uns will meistern. Genau deshalb gibt es dieses Projekt. 🎲
>
> **Gefällt euch der Tisch?** Unterstützt Woitzi mit einem [☕ Kaffee](https://buymeacoffee.com/woitzi)
> oder schaut einfach bei ihm auf [Twitch](https://www.twitch.tv/woitzi) vorbei.
>
> 🚀 **Loslegen ohne Docker:** Auf [dice-together.bid](https://dice-together.bid/) gibt es einen Launcher für
> Linux (64 Bit), der Dicetogether installiert, startet und aktualisiert. Windows ist in Arbeit.
> Lieber auf einem Server? Dann hilft die [Docker-Anleitung](https://dice-together.bid/#server).
>
> 🐛 [Fehler melden](https://github.com/mordu646/dicetogether/issues/new?template=bug.yml) · ❓ [Frage stellen](https://github.com/mordu646/dicetogether/issues/new?template=frage.yml) · 💡 [Wunsch äußern](https://github.com/mordu646/dicetogether/issues/new?template=wunsch.yml)

---

# Dicetogether – digitaler Pen-&-Paper-Spieltisch

[![Tests](https://github.com/mordu646/dicetogether/actions/workflows/tests.yml/badge.svg)](https://github.com/mordu646/dicetogether/actions/workflows/tests.yml)

**🌍 Sprache:** Deutsch · [English](README.en.md)

[![Discord](https://img.shields.io/badge/Discord-Dice%20Together-5865F2?logo=discord&logoColor=white)](https://dice-together.bid/discord)
[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-woitzi-FFDD00?logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/woitzi)

**Dicetogether** ist ein digitaler Spieltisch für Pen-&-Paper-Rollenspiele, der im Browser läuft. Die Spielleitung
installiert ihn auf ihrem eigenen Rechner oder Server, die Mitspieler öffnen einfach eine Adresse und melden sich an.
Jeder wählt seine Sprache selbst, Deutsch und Englisch gehen auch gemischt an einem Tisch.
Es gibt keine App, kein Konto bei einem Anbieter und keine Cloud. Alles bleibt bei euch.

> **📚 Regelwerk – das ist erst der Anfang:** Aktuell ist **Cities Without Number** eingebaut, ein
> Cyberpunk-Rollenspiel, und zwar mit den Regeln der [kostenlosen Version](https://www.drivethrurpg.com/product/449873/Cities-Without-Number-Free-Version). Dicetogether ist aber von Anfang an
> so gebaut, dass **weitere Regelwerke** dazukommen sollen. Welches als Nächstes kommt, **entscheidet ihr**: Wünsche
> gern als Issue. Zusatzregeln aus der gekauften Deluxe-Ausgabe sind bewusst nicht enthalten.

## Was es kann

### 🎲 Am Tisch: Charaktere, Würfel, Regeln

- **Geführte Charaktererstellung:** Ein Assistent führt Schritt für Schritt durch Attribute, Hintergrund, Vorzüge,
  Schwerpunkte, Fertigkeiten, Ausrüstung und Cyberware. Gewürfelt wird offen, für alle sichtbar.
- **Digitaler Charakterbogen:** Lebenspunkte, Rüstung, Rettungswürfe und Angriffswerte rechnet der Tisch automatisch
  aus. Ändert sich etwas, etwa durch neue Cyberware, passen sich alle Werte sofort an.
- **Würfeln mit einem Klick:** Verlangt die Spielleitung eine Probe, erscheint bei der Figur ein Knopf mit
  Schwierigkeit und allen Plus- und Minuspunkten aus dem Bogen. Angriffe samt Schaden würfelt ebenfalls der Tisch.
  Jeder Wurf landet im Würfelprotokoll, das alle sehen.
- **Regelcheck:** Der Tisch prüft jeden Bogen gegen das Regelwerk und zeigt Fehler mit Begründung und der passenden
  Seite im Regelbuch.
- **Inventar und Einkauf:** Waffen, Rüstung, Ausrüstung und Cyberware aus dem Regelwerk kaufen, tragen und benutzen,
  z. B. ein Medkit an einer verletzten Figur.
- **Kampf:** Initiative, Gegner mit eigenen Werten und eine Hauptaktion je Runde. Wer dran ist, sieht man auf einen
  Blick.
- **Erfahrung und Aufstieg:** Die Spielleitung vergibt Erfahrungspunkte, und beim Levelaufstieg führt der Tisch durch
  neue Lebenspunkte und Fertigkeitspunkte.
- **Hitze:** Wie sehr Konzerne und Stadt der Gruppe auf den Fersen sind. Die Spielleitung kann die Regel je Kampagne
  ein- oder ausschalten.
- **PDF-Bögen:** Jeder Charakter wird automatisch auch als druckbares PDF gespeichert.

### 👥 Gemeinsam spielen, live

- **Alle sehen alles sofort:** Würfe, Bögen, Erzählung und Kampf werden live an alle Browser verteilt.
- **Klare Rollen:** Die Spielleitung verwaltet Konten, leitet und darf Bögen berichtigen. Spieler handeln nur für ihre
  eigenen Figuren.
- **Gruppenrunde:** Alle Spieler sagen in Ruhe an, was sie tun. Wenn alle fertig sind, geht die Geschichte weiter.

### 🤖 KI-Spielleitung (optional)

- Ein **lokales Sprachmodell** über Ollama erzählt die Geschichte, spielt Nichtspielerfiguren, fordert Proben an und
  führt Kämpfe.
- **Die KI würfelt nie selbst.** Alle Würfe macht der Tisch oder die Spieler, die KI erzählt nur das Ergebnis.
- **Regie:** Die Spielleitung gibt der KI Hinweise und einen Plan für das Abenteuer vor und kann Antworten vor dem
  Senden prüfen.
- **Kampagnen-Gedächtnis:** Personen, Orte, Fraktionen, offene Handlungsfäden und wichtige Entscheidungen merkt sich
  der Tisch wie in einem Wiki. Die KI greift darauf zurück, damit nichts vergessen wird.
- **Archiv und Rückblick:** Vergangene Sitzungen und Abenteuer bleiben erhalten und lassen sich nachlesen.

### 🗣 Extras (optional)

- **Vorlesestimme:** Die Erzählung wird vorgelesen, lokal auf dem eigenen Rechner (Piper).
- **Diktierfunktion (Transkription):** Statt zu tippen auf 🎤 drücken und sprechen. Das Gesprochene wird in Text
  umgewandelt und landet direkt im Eingabefeld, z. B. für die eigene Aktion in der Erzählung oder für Regie-Hinweise
  und den Abenteuer-Plan der Spielleitung. Die Umwandlung läuft komplett lokal auf eurem Rechner (Whisper), nichts
  geht an fremde Dienste. ⚠ **Funktioniert nur über HTTPS** (siehe unten).
- **Szenenbilder:** Bei jedem Szenenwechsel entsteht ein Stimmungsbild mit ComfyUI, gesammelt in einer Galerie.

Ohne KI, Stimme und Bilder funktionieren Bögen, Würfel, Kampf und Regeln vollständig.

## Wie es funktioniert (kurz)

- **Ein Python-Programm im Docker-Container** liefert die Webseite und hält per WebSocket alle Browser live gleich.
- **Daten** (Charaktere, Konten, Kampagnen, Protokoll) liegen in einem Docker-Volume – JSON-Dateien und eine
  SQLite-Datenbank.
- **Stimme (Piper) und Spracherkennung (Whisper)** stecken schon im Image und laufen lokal auf der CPU – keine Cloud.
- **Für die KI** spricht der Tisch mit einem **Ollama**-Server, für Bilder optional mit **ComfyUI** – beide laufen
  getrennt, gern auf einem Rechner mit starker Grafikkarte. Ohne sie funktionieren Bögen und Würfel trotzdem.

## Installation mit dem Launcher (Linux)

Der einfachste Weg, ohne Docker und ohne Vorkenntnisse: den Launcher von [dice-together.bid](https://dice-together.bid)
herunterladen und öffnen. Er installiert, startet und aktualisiert Dicetogether, auf Deutsch oder Englisch. Auf Wunsch
richtet er auch die **KI-Spielleitung** ein: Er prüft Grafikkarte und Speicher, schlägt ein passendes Sprachmodell vor
und lädt es automatisch oder zeigt die Schritte für „Von Hand“. Ein Windows-Launcher ist geplant; mitspielen geht dort
schon jetzt im Browser.

## Installation mit Docker

**Voraussetzungen:** Docker mit Compose. Für die KI zusätzlich [Ollama](https://ollama.com), für Bilder ComfyUI.

```bash
# 1. Code holen
git clone <adresse-dieses-repos> dicetogether
cd dicetogether

# 2. Optional: eigene Adressen in eine Datei .env schreiben (Beispiel)
cat > .env <<'EOF'
SPIELLEITER_OLLAMA=http://<ollama-rechner>:11434
SPIELLEITER_MODELL=gemma4:26b-a4b
DICETOGETHER_COMFYUI=
TZ=Europe/Berlin
EOF

# 3. Bauen und starten
docker compose up -d --build

# 4. Einrichtungslink ablesen (Zeile „/einrichten?code=…“)
docker logs dicetogether
```

Dann `http://<server>:8940/einrichten?code=…` im Browser öffnen und die **Spielleitung** anlegen.

| Einstellung (`.env`) | Bedeutung | Standard |
|---|---|---|
| `SPIELLEITER_OLLAMA` | Adresse von Ollama | Ollama auf demselben Rechner (`http://host.docker.internal:11434`) |
| `SPIELLEITER_MODELL` | Sprachmodell | `gemma4:26b-a4b` |
| `DICETOGETHER_COMFYUI` | Adresse von ComfyUI für Szenenbilder | leer = keine Bilder |
| `TZ` | Zeitzone | `Europe/Berlin` |
| `FORWARDED_ALLOW_IPS` | Adresse eines HTTPS-Proxys (siehe unten) | leer |

- Die `.env` wird von Docker Compose automatisch gelesen und überschreibt die Standardwerte – `compose.yaml` selbst
  bleibt unverändert, Updates gehen dadurch ohne Konflikte. Werte ohne Anführungszeichen schreiben.
- **Sprachmodell laden** (einmalig, auf dem Ollama-Rechner): `ollama pull gemma4:26b-a4b`. Es braucht eine Grafikkarte
  mit etwa 24 GB Speicher. Für 12 GB passt `gemma4:12b`, dann `SPIELLEITER_MODELL` entsprechend setzen.
- **Läuft Ollama auf demselben Rechner**, muss es auch für Container erreichbar sein: Ollama mit
  `OLLAMA_HOST=0.0.0.0` starten (Standard ist nur `127.0.0.1`).
- **Szenenbilder** brauchen in ComfyUI das Modell `flux1-dev-fp8.safetensors` (änderbar über `DICETOGETHER_FLUX`).

**Regelwerk-PDF (optional):** Die PDF liegt aus rechtlichen Gründen nicht im Repo – ladet sie kostenlos bei
[DriveThruRPG](https://www.drivethrurpg.com/product/449873/Cities-Without-Number-Free-Version) herunter. Legt ihr sie ins Volume, öffnen Regelcheck und Regel-Links genau die
passende Seite:

    docker run --rm -v dicetogether-daten:/d -v "$PWD":/q alpine sh -c \
      'mkdir -p /d/regelwerk && cp /q/CitiesWithoutNumber_FreeVersion.pdf /d/regelwerk/ && chown -R 10001 /d/regelwerk'

**Update:** `git pull && docker compose up -d --build` – die Daten im Volume bleiben erhalten.

**Sicherung:** `docker run --rm -v dicetogether-daten:/d -v $PWD:/z alpine tar czf /z/dicetogether.tgz -C /d .`

**Ohne Docker (Podman, zum Entwickeln):** `./start.sh` → `http://127.0.0.1:8940` – liest dieselbe `.env`.

## Anmeldung

Beim ersten Start gibt es noch kein Konto: `docker logs dicetogether` zeigt den Link `…/einrichten?code=…`.
Dort legst du die **Spielleitung** an.
Spieler legt die Spielleitung in Dicetogether unter **„Spieler“** an (Name + Start-Passwort weitergeben).

- Spieler sehen die Bögen der Gruppe, bearbeiten/würfeln/schreiben aber nur für ihre eigenen Figuren.
- Figuren weist die Spielleitung im Bogen über „Gehört: …“ zu.
- Kampagnen-Gedächtnis, Szene, Spielleitungs-Knöpfe und Konten sind nur für die Spielleitung.
- Passwörter werden mit scrypt gespeichert; nach 5 Fehlversuchen ist 10 Minuten Pause.

## KI-Spielleitung

Reiter **„Erzählung“**: Haben alle geschrieben, was ihre Figuren tun, prüft das Sprachmodell zuerst, wer worauf
würfeln muss (Knöpfe im Würfelbereich und im Text). Erst mit allen Ergebnissen erzählt es weiter. Dabei führt es ein
Kampagnen-Gedächtnis. **Kampf:** Die KI legt Gegner an und lässt sie angreifen – Initiative, Angriffe und Schaden
würfelt der Tisch. **Stimme:** Haken „🗣 Stimme“ (nur Spielleitung) – die Erzählung wird lokal vorgelesen.
**Sprache:** „🌐 Erzählt auf“ stellt je Kampagne ein, ob die KI auf Deutsch oder Englisch erzählt.
**Szenenbilder:** Haken „🖼 Bilder“ – bei jedem Szenenwechsel ein Stimmungsbild aus ComfyUI (gesammelt in der „Galerie“).
**Zusatzregeln:** Die Grundregel „Hitze“ (wie sehr Konzerne und Stadt der Gruppe auf den Fersen sind) schaltet die
Spielleitung je Kampagne an oder aus.

> **Diktierfunktion (🎤) nur über HTTPS:** Browser geben das Mikrofon nur auf sicheren Seiten frei – also über
> `https://…` oder direkt auf dem eigenen Rechner unter `http://localhost`. Über eine einfache `http://`-Adresse im
> Netzwerk funktioniert die Diktierfunktion nicht (der Tisch weist dann darauf hin). Lösung: Tisch hinter einen
> HTTPS-Proxy stellen (siehe „Mitspieler von außen“).

## Mitspieler von außen

Den Tisch über einen Reverse-Proxy mit HTTPS freigeben (das Sitzungs-Cookie ist dann automatisch `Secure`).
Damit der Tisch die echte Adresse der Spieler sieht, die Proxy-Adresse in `FORWARDED_ALLOW_IPS` eintragen
(z. B. `FORWARDED_ALLOW_IPS=172.17.0.1`); die Sperre nach Fehlversuchen gilt ohnehin je Adresse *und* Name.
Das braucht es auch für HTTPS über einen Proxy: Erst dann erkennt der Tisch `https` und setzt das Anmelde-Cookie
„secure“. Und nur über HTTPS (oder `localhost`) funktioniert die Diktierfunktion.
Vorsicht: Nur eine Adresse eintragen, über die *ausschließlich* der Proxy kommt (z. B. die IP des Proxy-Containers in einem
gemeinsamen Docker-Netz). Das Gateway des Compose-Netzes ist ungeeignet, denn über Dockers Port-Weiterleitung kommen
auch alle LAN-Geräte von dort – sie könnten dann ihre Adresse fälschen und die Sperre nach Fehlversuchen umgehen.

## Ziele für Version 1.0

Aktuelle Version: **0.8.1** ([was sich geändert hat](CHANGELOG.md)). Bis zur 1.0 soll Dicetogether …

- ✅ 🌍 **auch auf Englisch** laufen – seit 0.8.0, jeder wählt seine Sprache selbst.
- 📱 **auf Tablet und Handy** gut bedienbar sein – Bögen und Würfel auch auf kleinen Bildschirmen.
- 📚 **weitere Regelwerke** unterstützen – Cities Without Number ist nur der Anfang. **Welches als Nächstes
  kommt, entscheidet ihr!** Wünsche gern als Issue.
- 🧭 **eine geführte Installation** bekommen:
  - ✅ **Linux** – Launcher mit Installation, Start, Updates und Sicherung, auf Deutsch und Englisch.
  - ✅ **KI-Spielleitung** – der Launcher prüft den PC, schlägt ein Modell vor und richtet es ein.
  - ⬜ **Windows** – als Nächstes geplant.
- 📺 **ein OBS-Overlay** bekommen – Bögen, Würfe und Erzählung direkt im Stream.

## Tests

    podman build --build-arg TESTS=1 -t localhost/dicetogether-test . && podman run --rm localhost/dicetogether-test python -m pytest -q tests

## Rechtliches

Inoffizielles Fanprojekt, nicht mit Sine Nomine Publishing verbunden. *Cities Without Number* und das Regelwerk
gehören Sine Nomine Publishing. Bezeichnungen und Bogen sind eigene deutsche Übersetzungen und Gestaltung, alle
Beschreibungen eigene Kurzfassungen – kein Buchtext.

## Lizenz

Dicetogether – Copyright (C) 2026 Woitzi. Veröffentlicht unter der
[PolyForm Noncommercial License 1.0.0](LICENSE): **Für private und nicht-kommerzielle Zwecke frei** – nutzen,
verändern und weitergeben ist erlaubt, solange der Copyright-Hinweis erhalten bleibt. **Kommerzielle Nutzung ist nur
nach Absprache mit mir erlaubt.** Ohne jede Gewährleistung.

| ✅ Frei erlaubt | 💬 Nur nach Absprache |
|---|---|
| Mit Freunden oder der eigenen Gruppe spielen | Dicetogether als bezahlten Dienst anbieten (z. B. Spieltisch-Hosting) |
| Auf dem eigenen Server installieren und anpassen | Bezahlte Spielrunden oder Events damit leiten |
| Für die eigene Runde erweitern und Änderungen teilen | In ein Produkt oder eine App einbauen, die verkauft wird |
| In Vereinen, Schulen oder gemeinnützigen Gruppen nutzen | In einem Unternehmen einsetzen oder mit Werbung/Abos Geld verdienen |
| Streamen, ohne damit Geld zu verdienen | Teile des Codes in einem kommerziellen Projekt verwenden |

**Kommerzielle Nutzung oder ein bezahltes Projekt geplant?** Melde dich vorher bei mir über
[GitHub](https://github.com/Woitzi) – dann finden wir gemeinsam eine Lösung.

## Community

Fragen, Ideen und Mitspieler findet ihr auf unserem Discord-Server (Deutsch und Englisch): 💬 https://dice-together.bid/discord

## Unterstützen

Gefällt dir Dicetogether? Über einen Kaffee freue ich mich: ☕ https://buymeacoffee.com/woitzi
