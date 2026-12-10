# Dicetogether – digitaler Pen-&-Paper-Spieltisch

**🌍 Sprache:** Deutsch · [English](README.en.md)

[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-woitzi-FFDD00?logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/woitzi)

**Dicetogether** ist ein digitaler Spieltisch für das Pen-&-Paper-Rollenspiel **Cities Without Number** – mit
deutscher Oberfläche, im Browser. Die Spielleitung betreibt ihn auf dem eigenen Rechner oder Server, die Mitspieler
melden sich einfach im Browser an.

> **Hinweis:** Dicetogether enthält **nur die Regeln der kostenlosen Version** von *Cities Without Number*
> ([Free Version](https://www.drivethrurpg.com/product/449873/Cities-Without-Number-Free-Version), bei Sine Nomine Publishing kostenlos erhältlich). Zusatzregeln, die es nur in der gekauften
> Deluxe-Ausgabe gibt (z. B. Magie, Cyber-Entfremdung, Hersteller-Eigenheiten), sind bewusst **nicht** dabei.

## Was es kann

- 🎲 **Charakterbögen und Würfel nach Regeln** – Proben, Angriffe, Rettungswürfe rechnet der Tisch; geführte
  Charaktererstellung, Regelcheck, Inventar, Kampf mit Initiative, Erfahrung und Aufstieg, Hitze der Gruppe.
- 👥 **Live für alle** – jede Änderung sehen alle sofort. Spieler bearbeiten nur ihre eigenen Figuren.
- 🤖 **KI-Spielleitung (optional)** – ein lokales Sprachmodell erzählt, fordert Proben an und führt ein
  Kampagnen-Gedächtnis. **Gewürfelt wird nie von der KI**, nur vom Tisch bzw. den Spielern.
- 🗣 **Extras (optional)** – Vorlesestimme, Spracheingabe per Mikrofon (**nur über HTTPS**, siehe unten),
  Szenenbilder, Archiv mit Rückblick auf gespielte Sitzungen.
- 📄 **PDF-Bögen** – jeder Charakter wird automatisch auch als PDF gespeichert.

## Wie es funktioniert (kurz)

- **Ein Python-Programm im Docker-Container** liefert die Webseite und hält per WebSocket alle Browser live gleich.
- **Daten** (Charaktere, Konten, Kampagnen, Protokoll) liegen in einem Docker-Volume – JSON-Dateien und eine
  SQLite-Datenbank.
- **Stimme (Piper) und Spracherkennung (Whisper)** stecken schon im Image und laufen lokal auf der CPU – keine Cloud.
- **Für die KI** spricht der Tisch mit einem **Ollama**-Server, für Bilder optional mit **ComfyUI** – beide laufen
  getrennt, gern auf einem Rechner mit starker Grafikkarte. Ohne sie funktionieren Bögen und Würfel trotzdem.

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
- **Sprachmodell laden** (einmalig, auf dem Ollama-Rechner): `ollama pull gemma4:26b-a4b`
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

Reiter **„Erzählung“**: Das Sprachmodell erzählt, fordert Proben an (Knöpfe zum Würfeln) und führt ein
Kampagnen-Gedächtnis. **Kampf:** Die KI legt Gegner an und lässt sie angreifen – Initiative, Angriffe und Schaden
würfelt der Tisch. **Stimme:** Haken „🗣 Stimme“ (nur Spielleitung) – die Erzählung wird lokal vorgelesen.
**Szenenbilder:** Haken „🖼 Bilder“ – bei jedem Szenenwechsel ein Stimmungsbild aus ComfyUI (gesammelt in der „Galerie“).
**Zusatzregeln:** Die Grundregel „Hitze“ (wie sehr Konzerne und Stadt der Gruppe auf den Fersen sind) schaltet die
Spielleitung je Kampagne an oder aus.

> **Spracheingabe (🎤) nur über HTTPS:** Browser geben das Mikrofon nur auf sicheren Seiten frei – also über
> `https://…` oder direkt auf dem eigenen Rechner unter `http://localhost`. Über eine einfache `http://`-Adresse im
> Netzwerk funktioniert das Diktat nicht (der Tisch weist dann darauf hin). Lösung: Tisch hinter einen
> HTTPS-Proxy stellen (siehe „Mitspieler von außen“).

## Mitspieler von außen

Den Tisch über einen Reverse-Proxy mit HTTPS freigeben (das Sitzungs-Cookie ist dann automatisch `Secure`).
Damit der Tisch die echte Adresse der Spieler sieht, die Proxy-Adresse in `FORWARDED_ALLOW_IPS` eintragen
(z. B. `FORWARDED_ALLOW_IPS=172.17.0.1`); die Sperre nach Fehlversuchen gilt ohnehin je Adresse *und* Name.
Das braucht es auch für HTTPS über einen Proxy: Erst dann erkennt der Tisch `https` und setzt das Anmelde-Cookie
„secure“. Und nur über HTTPS (oder `localhost`) funktioniert die Spracheingabe.
Vorsicht: Nur eine Adresse eintragen, über die *ausschließlich* der Proxy kommt (z. B. die IP des Proxy-Containers in einem
gemeinsamen Docker-Netz). Das Gateway des Compose-Netzes ist ungeeignet, denn über Dockers Port-Weiterleitung kommen
auch alle LAN-Geräte von dort – sie könnten dann ihre Adresse fälschen und die Sperre nach Fehlversuchen umgehen.

## Ziele für Version 1.0

Aktuelle Version: **0.6.1**. Bis zur 1.0 soll Dicetogether …

- 🌍 **auch auf Englisch** laufen – zweite Oberflächensprache neben Deutsch.
- 📱 **auf Tablet und Handy** gut bedienbar sein – Bögen und Würfel auch auf kleinen Bildschirmen.
- 📚 **so viele Regelwerke wie möglich** unterstützen – **welches als Nächstes kommt, entscheidet ihr!**
  Wünsche gern als Issue.
- 🧭 **eine geführte Installation** bekommen, die sich an euer Betriebssystem anpasst und Schritt für Schritt
  einstellbar ist.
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

## Unterstützen

Gefällt dir Dicetogether? Über einen Kaffee freue ich mich: ☕ https://buymeacoffee.com/woitzi
