> **👋 Hi, I'm mordu**, a friend of [Woitzi](https://github.com/Woitzi) and his level 1 and level 2
> support for Dicetogether, all in one person. I take care of issues, questions and pull requests
> here, while Woitzi builds the table.
>
> Every now and then we play Dicetogether ourselves. Then I'm **Soren "Proxy" Lindqvist**, a cold
> netrunner who sometimes cares more about his crew than he lets on.
> We're a mixed bunch of players and none of us wants to be the GM. That's why this project exists. 🎲
>
> **Enjoy the table?** Support Woitzi with a [☕ coffee](https://buymeacoffee.com/woitzi)
> or just drop by his [Twitch](https://www.twitch.tv/woitzi) channel.
>
> 🚀 **Get started without Docker:** [dice-together.bid](https://dice-together.bid/) (in German) offers a launcher
> for Linux (64-bit) that installs, starts and updates Dicetogether. A Windows version is in the works.
> Prefer a server? See the [Docker guide](https://dice-together.bid/#server) (also in German).
>
> 🐛 [Report a bug](https://github.com/mordu646/dicetogether/issues/new?template=bug.yml) · ❓ [Ask a question](https://github.com/mordu646/dicetogether/issues/new?template=frage.yml) · 💡 [Suggest a feature](https://github.com/mordu646/dicetogether/issues/new?template=wunsch.yml)

---

# Dicetogether – digital pen & paper tabletop

[![Tests](https://github.com/mordu646/dicetogether/actions/workflows/tests.yml/badge.svg)](https://github.com/mordu646/dicetogether/actions/workflows/tests.yml)

**🌍 Language:** [Deutsch](README.md) · English

[![Discord](https://img.shields.io/badge/Discord-Dice%20Together-5865F2?logo=discord&logoColor=white)](https://dice-together.bid/discord)
[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-woitzi-FFDD00?logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/woitzi)

**Dicetogether** is a digital game table for pen & paper roleplaying games that runs in the browser. The game master
installs it on their own computer or server; players simply open an address and log in. Everyone picks their own
language, and German and English can be mixed at one table. No app, no account with a
provider, no cloud. Everything stays with you.

> **📚 Rulebooks – this is just the beginning:** Currently **Cities Without Number** is built in, a cyberpunk
> roleplaying game, using the rules of the [free version](https://www.drivethrurpg.com/product/449873/Cities-Without-Number-Free-Version). But Dicetogether is designed from the start so that
> **more rulebooks** can be added. **You decide** which one comes next – feel free to open an issue. Optional rules
> from the paid Deluxe edition are deliberately not included.

## Features

### 🎲 At the table: characters, dice, rules

- **Guided character creation:** a wizard leads you step by step through attributes, background, edges, foci,
  skills, gear and cyberware. Rolls are made openly, visible to everyone.
- **Digital character sheet:** the table calculates hit points, armor, saving throws and attack values
  automatically. If something changes, e.g. new cyberware, all values update instantly.
- **Roll with one click:** when the game master asks for a check, a button appears for that character with the
  difficulty and every bonus and penalty from the sheet. Attacks including damage are rolled by the table too. Every
  roll goes into the dice log that everyone can see.
- **Rule check:** the table checks every sheet against the rulebook and shows mistakes with an explanation and the
  matching page in the rulebook.
- **Inventory and shopping:** buy, carry and use weapons, armor, gear and cyberware from the rulebook, e.g. use a
  medkit on an injured character.
- **Combat:** initiative, enemies with their own stats and one main action per round. You see at a glance whose turn
  it is.
- **Experience and leveling:** the game master awards experience points, and on level-up the table guides you
  through new hit points and skill points.
- **Heat:** how hard corporations and the city are hunting the group. The game master can turn this rule on or off
  per campaign.
- **PDF sheets:** every character is automatically saved as a printable PDF as well.

### 👥 Playing together, live

- **Everyone sees everything instantly:** rolls, sheets, story and combat are sent live to all browsers.
- **Clear roles:** the game master manages accounts, runs the game and may correct sheets. Players only act for their
  own characters.
- **Group round:** all players calmly announce what they do. Once everyone is done, the story continues.

### 🤖 AI game master (optional)

- A **local language model** via Ollama tells the story, plays non-player characters, asks for checks and runs
  combat.
- **The AI never rolls dice itself.** All rolls are made by the table or the players; the AI only narrates the
  result.
- **Direction:** the game master gives the AI hints and a plan for the adventure and can review answers before they
  are sent.
- **Campaign memory:** the table remembers people, places, factions, open plot threads and important decisions like
  a wiki. The AI draws on it so nothing gets forgotten.
- **Archive and recap:** past sessions and adventures are kept and can be read again.

### 🗣 Extras (optional)

- **Read-aloud voice:** the story is read aloud, locally on your own machine (Piper).
- **Dictation (transcription):** instead of typing, press 🎤 and speak. Your speech is turned into text and lands
  directly in the input field, e.g. for your own action in the story or for the game master's directions and
  adventure plan. The transcription runs entirely locally on your machine (Whisper); nothing is sent to outside
  services. ⚠ **Only works via HTTPS** (see below).
- **Scene images:** on every scene change a mood image is created with ComfyUI, collected in a gallery.

Sheets, dice, combat and rules work fully without AI, voice and images.

## How it works (short version)

- **A Python program in a Docker container** serves the web page and keeps all browsers in sync via WebSocket.
- **Data** (characters, accounts, campaigns, log) lives in a Docker volume – JSON files and an SQLite database.
- **Voice (Piper) and speech recognition (Whisper)** are already part of the image and run locally on the CPU – no
  cloud.
- **For the AI**, the table talks to an **Ollama** server, and optionally to **ComfyUI** for images – both run
  separately, ideally on a machine with a strong graphics card. Sheets and dice work without them.

## Installation with the launcher (Linux)

The easiest way, without Docker or technical knowledge: download the launcher from
[dice-together.bid](https://dice-together.bid/en/) and open it. It installs, starts and updates Dicetogether, in German
or English. If you like, it also sets up the **AI game master**: it checks your graphics card and memory, suggests a
suitable language model, and downloads it automatically or shows you the steps to do it yourself. A Windows launcher is
planned; you can already join a game there in your browser.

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
- **Download the language model** (once, on the Ollama machine): `ollama pull gemma4:26b-a4b`. It needs a graphics card with
  about 24 GB of memory. For 12 GB, use `gemma4:12b` and set `SPIELLEITER_MODELL` accordingly.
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
There you create the **game master**. The game master then creates players in Dicetogether under
**“Players”** – name plus a starting password to pass on.

- Players see the group's sheets, but only edit, roll and write for their own characters.
- The game master assigns characters on the sheet via “Belongs to: …”.
- Campaign memory, scene, game master buttons and accounts are for the game master only.
- Passwords are stored with scrypt; after 5 failed attempts there is a 10 minute pause.

## AI game master

Tab **“Story”**: once everyone has written what their characters do, the language model first decides
who has to roll for what (buttons in the dice area and in the text). It only continues the story when all results are
in. It also keeps a campaign memory. **Combat:** the AI creates enemies and lets them attack – the table rolls initiative, attacks and damage.
**Voice:** checkbox “🗣 Voice” (game master only) – the story is read aloud locally.
**Language:** "🌐 Story in" sets whether the AI tells this campaign's story in German or English.
**Scene images:** checkbox “🖼 Pictures” – a mood image from ComfyUI on every scene change (collected in the
“Gallery”).
**Optional rules:** the game master turns the core rule "Heat" (how hard corporations and the city are hunting the
group) on or off per campaign.

> **Dictation (🎤) only via HTTPS:** browsers only allow the microphone on secure pages – i.e. via `https://…` or
> directly on your own machine at `http://localhost`. Over a plain `http://` address in your network, dictation does
> not work (the table tells you so). Solution: put the table behind an HTTPS proxy (see "Players from outside").

## Players from outside

Expose the table through a reverse proxy with HTTPS (the session cookie then automatically becomes `Secure`).
So that the table sees the players' real addresses, enter the proxy address in `FORWARDED_ALLOW_IPS`
(e.g. `FORWARDED_ALLOW_IPS=172.17.0.1`); the lockout after failed attempts applies per address *and* name anyway.
This is also needed for HTTPS through a proxy: only then does the table recognize `https` and set the login cookie
as "secure". And dictation only works via HTTPS (or `localhost`).
Caution: only enter an address that is used *exclusively* by the proxy (e.g. the IP of the proxy container in a
shared Docker network). The gateway of the Compose network is not suitable, because Docker's port forwarding makes
all LAN devices come from there too – they could then fake their address and bypass the lockout.

## Goals for version 1.0

Current version: **0.8.1** ([changelog](CHANGELOG.en.md)). By 1.0, Dicetogether should …

- ✅ 🌍 **also run in English** – done with 0.8.0; everyone picks their own language.
- 📱 **work well on tablets and phones** – sheets and dice on small screens, too.
- 📚 **support more rulebooks** – Cities Without Number is just the beginning. **You decide which one comes next!**
  Feel free to open an issue.
- 🧭 **get a guided installation**:
  - ✅ **Linux** – launcher with installation, start, updates and backups, in German and English.
  - ✅ **AI game master** – the launcher checks your PC, suggests a model and sets it up.
  - ⬜ **Windows** – planned next.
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

## Community

Find help, share ideas and meet other players on our Discord server (German and English): 💬 https://dice-together.bid/discord

## Support

Do you like Dicetogether? I'd be happy about a coffee: ☕ https://buymeacoffee.com/woitzi
