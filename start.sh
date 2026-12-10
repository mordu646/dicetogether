#!/usr/bin/env bash
# Lokal starten (Bazzite, Podman): ./start.sh  →  http://127.0.0.1:8940  und  /overlay für OBS
# PDFs zusätzlich in einen Ordner kopieren: EXPORT=~/Dokumente/Charaktere ./start.sh
# Eigene Adressen (Ollama, ComfyUI): Datei .env wie bei Docker Compose – siehe README
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p daten
podman build -q -t localhost/dicetogether . >/dev/null
OPTS=(-v "$PWD/daten:/daten:z")
# Einstellungen wie bei Docker Compose: Datei .env, beim Aufruf gesetzte Variablen haben Vorrang (-e schlägt --env-file)
if [ -f .env ]; then OPTS+=(--env-file .env); fi
for name in SPIELLEITER_OLLAMA SPIELLEITER_MODELL DICETOGETHER_COMFYUI; do
  if [ -n "${!name:-}" ]; then OPTS+=(-e "$name"); fi
done
# Ohne Angabe (oder leer): Ollama auf diesem Rechner (host.containers.internal = der Rechner, auf dem Podman läuft)
if [ -z "${SPIELLEITER_OLLAMA:-}" ] && ! grep -qs '^SPIELLEITER_OLLAMA=.' .env; then
  OPTS+=(-e SPIELLEITER_OLLAMA=http://host.containers.internal:11434)
fi
if [ -n "${EXPORT:-}" ]; then mkdir -p "$EXPORT"; OPTS+=(-v "$EXPORT:/export:z" -e DICETOGETHER_EXPORT=/export); fi
podman rm -f dicetogether >/dev/null 2>&1 || true
podman run -d --name dicetogether --userns=keep-id:uid=10001,gid=10001 -p 127.0.0.1:8940:8940 "${OPTS[@]}" localhost/dicetogether >/dev/null
echo "Dicetogether läuft: http://127.0.0.1:8940"
# Beim allerersten Start: Spielleitung mit dem Einrichtungscode anlegen (die Datei verschwindet danach)
for _ in 1 2 3 4 5; do [ -f daten/einrichtung.txt ] && break; sleep 1; done
if [ -f daten/einrichtung.txt ]; then
  echo "Erster Start – Spielleitung anlegen: http://127.0.0.1:8940/einrichten?code=$(cat daten/einrichtung.txt)"
fi
echo "OBS-Overlay-Link: in Dicetogether unter „Spieler & Overlay“"
