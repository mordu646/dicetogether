# Dicetogether – digital pen & paper tabletop

**🌍 Language:** [Deutsch](README.md) · English

[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-woitzi-FFDD00?logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/woitzi)

**Dicetogether** is a digital game table for the pen & paper roleplaying game **Cities Without Number**, running in
the browser. The game master hosts it on their own computer or server; players simply log in with their browser.

> **Please note:** The user interface is currently **German only**. An English interface is one of the goals for
> version 1.0 (see below).

> **Note:** Dicetogether contains **only the rules of the free version** of *Cities Without Number*
> ([Free Version](https://www.drivethrurpg.com/product/449873/Cities-Without-Number-Free-Version), available for free
> from Sine Nomine Publishing). Optional rules that only exist in the paid Deluxe edition (e.g. magic, cyber
> alienation, manufacturer quirks) are deliberately **not** included.

## Features

- 🎲 **Character sheets and dice by the rules** – the table calculates checks, attacks and saving throws; guided
  character creation, rule check, inventory, combat with initiative, experience and leveling, the group's Heat.
- 👥 **Live for everyone** – every change is visible to everyone instantly. Players only edit their own characters.
- 🤖 **AI game master (optional)** – a local language model narrates, asks for checks and keeps a campaign memory.
  **The AI never rolls dice** – only the table and the players do.
- 🗣 **Extras (optional)** – read-aloud voice, voice input via microphone (**HTTPS only**, see below), scene images,
  archive with recaps of past sessions.
- 📄 **PDF sheets** – every character is automatically saved as a PDF as well.

## How it works (short version)

- **A Python program in a Docker container** serves the web page and keeps all browsers in sync via WebSocket.
- **Data** (characters, accounts, campaigns, log) lives in a Docker volume – JSON files and an SQLite database.
- **Voice (Piper) and speech recognition (Whisper)** are already part of the image and run locally on the CPU – no
  cloud.
- **For the AI**, the table talks to an **Ollama** server, and optionally to **ComfyUI** for images – both run
  separately, ideally on a machine with a strong graphics card. Sheets and dice work without them.

## Installation with Docker

**Requirements:** Docker with Compose. For the AI also [Ollama](https://ollama.com), for images ComfyUI.

```bash
# 1. Get the code
git clone <address-of-this-repo> dicetogether
cd dicetogether

# 2. Optional: put your own addresses into a .env file (example)
cat > .env <<'EOF'
SPIELLEITER_OLLAMA=http://<ollama-host>:11434
SPIELLEITER_MODELL=gemma4:26b-a4b
DICETOGETHER_COMFYUI=
TZ=Europe/Berlin
EOF

# 3. Build and start
docker compose up -d --build

# 4. Read the setup link (line "/einrichten?code=…")
docker logs dicetogether
```

Then open `http://<server>:8940/einrichten?code=…` in your browser and create the **game master** account.

| Setting (`.env`) | Meaning | Default |
|---|---|---|
| `SPIELLEITER_OLLAMA` | Address of Ollama | Ollama on the same machine (`http://host.docker.internal:11434`) |
| `SPIELLEITER_MODELL` | Language model | `gemma4:26b-a4b` |
| `DICETOGETHER_COMFYUI` | Address of ComfyUI for scene images | empty = no images |
| `TZ` | Time zone | `Europe/Berlin` |
| `FORWARDED_ALLOW_IPS` | Address of an HTTPS proxy (see below) | empty |

- Docker Compose reads `.env` automatically and it overrides the defaults – `compose.yaml` itself stays untouched,
  so updates work without conflicts. Write values without quotes.
- **Download the language model** (once, on the Ollama machine): `ollama pull gemma4:26b-a4b`
- **If Ollama runs on the same machine**, it must be reachable for containers: start Ollama with
  `OLLAMA_HOST=0.0.0.0` (the default is only `127.0.0.1`).
- **Scene images** need the model `flux1-dev-fp8.safetensors` in ComfyUI (can be changed with `DICETOGETHER_FLUX`).

**Rulebook PDF (optional):** For legal reasons the PDF is not part of this repo – download it for free from
[DriveThruRPG](https://www.drivethrurpg.com/product/449873/Cities-Without-Number-Free-Version). If you put it into
the volume, the rule check and rule links open exactly the right page:

    docker run --rm -v dicetogether-daten:/d -v "$PWD":/q alpine sh -c \
      'mkdir -p /d/regelwerk && cp /q/CitiesWithoutNumber_FreeVersion.pdf /d/regelwerk/ && chown -R 10001 /d/regelwerk'

**Update:** `git pull && docker compose up -d --build` – the data in the volume is kept.

**Backup:** `docker run --rm -v dicetogether-daten:/d -v $PWD:/z alpine tar czf /z/dicetogether.tgz -C /d .`

**Without Docker (Podman, for development):** `./start.sh` → `http://127.0.0.1:8940` – reads the same `.env`.

## Login

On first start there is no account yet: `docker logs dicetogether` shows the link `…/einrichten?code=…`.
There you create the **game master**. The game master then creates players in Dicetogether under **"Spieler"**
(Players) – name plus a starting password to pass on.

- Players see the group's sheets, but only edit, roll and write for their own characters.
- The game master assigns characters on the sheet via "Gehört: …" (Belongs to).
- Campaign memory, scene, game master buttons and accounts are for the game master only.
- Passwords are stored with scrypt; after 5 failed attempts there is a 10 minute pause.

## AI game master

Tab **"Erzählung"** (Story): the language model narrates, asks for checks (buttons to roll) and keeps a campaign
memory. **Combat:** the AI creates enemies and lets them attack – the table rolls initiative, attacks and damage.
**Voice:** checkbox "🗣 Stimme" (game master only) – the story is read aloud locally.
**Scene images:** checkbox "🖼 Bilder" – a mood image from ComfyUI on every scene change (collected in the
"Galerie").
**Optional rules:** the game master turns the core rule "Heat" (how hard corporations and the city are hunting the
group) on or off per campaign.

> **Voice input (🎤) only via HTTPS:** browsers only allow the microphone on secure pages – i.e. via `https://…` or
> directly on your own machine at `http://localhost`. Over a plain `http://` address in your network, dictation does
> not work (the table tells you so). Solution: put the table behind an HTTPS proxy (see "Players from outside").

## Players from outside

Expose the table through a reverse proxy with HTTPS (the session cookie then automatically becomes `Secure`).
So that the table sees the players' real addresses, enter the proxy address in `FORWARDED_ALLOW_IPS`
(e.g. `FORWARDED_ALLOW_IPS=172.17.0.1`); the lockout after failed attempts applies per address *and* name anyway.
This is also needed for HTTPS through a proxy: only then does the table recognize `https` and set the login cookie
as "secure". And voice input only works via HTTPS (or `localhost`).
Caution: only enter an address that is used *exclusively* by the proxy (e.g. the IP of the proxy container in a
shared Docker network). The gateway of the Compose network is not suitable, because Docker's port forwarding makes
all LAN devices come from there too – they could then fake their address and bypass the lockout.

## Goals for version 1.0

Current version: **0.6.1**. By 1.0, Dicetogether should …

- 🌍 **also run in English** – a second interface language next to German.
- 📱 **work well on tablets and phones** – sheets and dice on small screens, too.
- 📚 **support as many rulebooks as possible** – **you decide which one comes next!** Feel free to open an issue.
- 🧭 **get a guided installation** that adapts to your operating system and can be configured step by step.
- 📺 **get an OBS overlay** – sheets, rolls and story directly in your stream.

## Tests

    podman build --build-arg TESTS=1 -t localhost/dicetogether-test . && podman run --rm localhost/dicetogether-test python -m pytest -q tests

## Legal

Unofficial fan project, not affiliated with Sine Nomine Publishing. *Cities Without Number* and its rules belong to
Sine Nomine Publishing. Terms and sheet are our own German translations and design; all descriptions are our own
summaries – no text from the book.

## License

Dicetogether – Copyright (C) 2026 Woitzi. Released under the
[PolyForm Noncommercial License 1.0.0](LICENSE): **free for personal and noncommercial use** – you may use, modify
and share it as long as the copyright notice is kept. **Commercial use is only allowed after talking to me.** No
warranty of any kind.

| ✅ Allowed for free | 💬 Only by arrangement |
|---|---|
| Playing with friends or your own group | Offering Dicetogether as a paid service (e.g. table hosting) |
| Installing and customizing it on your own server | Running paid game sessions or events with it |
| Extending it for your group and sharing your changes | Building it into a product or app that is sold |
| Using it in clubs, schools or non-profit groups | Using it in a company or making money with ads/subscriptions |
| Streaming, as long as you don't earn money with it | Using parts of the code in a commercial project |

**Planning commercial use or a paid project?** Please get in touch with me first via
[GitHub](https://github.com/Woitzi) – we'll find a solution together.

## Support

Do you like Dicetogether? I'd be happy about a coffee: ☕ https://buymeacoffee.com/woitzi
