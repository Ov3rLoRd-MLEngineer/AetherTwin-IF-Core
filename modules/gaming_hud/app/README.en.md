# WoW Assistant (English)

*Version française : [README.md](README.md).* · Presentation page: [`docs/wow-assistant/en/`](../../../docs/wow-assistant/en/index.html).

A Python (Pygame) companion app for World of Warcraft. It reads the game files and the data written by its addon,
**HermesAssistant**, through the SavedVariables. **Read-only: it never automates anything in the game.**

## What it does

WoW Assistant has two parts:

- **The Pygame app** (this folder, started with `Lancer WoW Assistant.bat`). It shows your character, bags, quests,
  professions, auction house data, the weekly routine, combat reports and the Hermes coach. It can also run as an
  overlay on top of the game (windowed mode only).
- **The HermesAssistant addon** (copied into `Interface/AddOns` of each game version). It writes the data the app
  cannot read on its own (bags, quests, professions, achievements, fights...) to the SavedVariables file on every
  `/ha save`. It changes nothing in the game.
  Two companion addons sit next to it: **Aether Quest** (quests, planner, leveling routes) and **Orihime** (combat
  alerts, voice packs, link with Hermes).

Five game versions are handled, each in its own folder: **Retail**, **Classic Era**, **Anniversary / TBC**,
**MoP Classic** and **Forever**. Pick yours in Settings > Game; the app only shows what exists in that version.

## Installation

The Windows installer (`.exe`) is **not signed yet**: a free code-signing certificate for open-source projects
has been requested and is **pending**. Until then Windows SmartScreen may show "Windows protected your PC":
click *More info* > *Run anyway*. Check the file against the SHA-256 checksum published next to it.
*(This paragraph will be updated once the certificate is granted.)*

The installer puts the app in `%LOCALAPPDATA%\Programs\WoW Assistant`, without administrator rights, with its own
Python. The addons are copied into every game version found: a checkbox in the installer, or later
**Settings > Game > "Install / update the addons"** (only changed files are copied; nothing is deleted;
`AetherQuest_Data` and `Orihime_Regles` are never touched). Without the installer: `python addon_install.py`
(or `--dry-run` to see what would be copied).

## Reporting a problem

Settings > Game > "Report a problem" copies a draft to the clipboard (app, addon and game versions; no folder
path, character or account name) and opens the GitHub Issues form: bug, idea or quest data. You read it, complete
it and send it yourself; the app sends nothing. To see Lua errors in game: `/console scriptErrors 1` then `/reload`.
No GitHub account: write to **aethertwinwowassistant@gmail.com** (project address) and paste the draft.

"Prepare my quest data" (same page) writes an anonymised file to `exports/` with what Aether Quest learned in game:
quests, NPCs, positions, game version; no account, character, realm or path, and nothing from the GPL data packs.
The folder opens: you read the file and, if you wish, attach it to the "Quest data" form (Apache-2.0 licence).
The app sends nothing.

## Language

- App: Settings > Game > **Language**: Français or English, applied at once and kept in `settings.json`
  (`ui.language`). Ready-made questions sent to Hermes or the assistant ask for an answer in English.
- Addons: they follow the language of the game client. On a non-French client their messages, windows and
  tooltips are in English (`HermesAssistant/Locale.lua`); on a French client nothing changes.
- Names of items, quests, zones and spells always come from the game client, in its own language.
- Chat commands keep their French words (`/ha aide`, `/aq parcours`...); English aliases exist for the main ones
  (`/ha help`, `/aq help`, `/ori help`).

## In-game commands

- `/ha`: status · `/ha save`: writes the file now (does a `/reload`)
- `/ha scan [...]`: full scans (achievements, mounts, pets, toys...), split so they do not slow the game
- `/ha auto <minutes>` / `/ha auto off`: careful automatic `/reload` (out of combat, outside instances)
- `/ha combatlog on|off`: the game's combat log, used by the Focus mode and the combat reports
- `/ha help`, `/aq help`, `/ori help`: every command with its details

## Overlay

"Overlay mode" button (Character tab) or the global **F9** key: a borderless, transparent window on top of the
game. Only the widgets are visible; clicks go through empty areas. The game must run in *Windowed* or
*Windowed (fullscreen)* mode. Default keys: **F9** show/hide, **F10** lock/unlock, **F11** manual Focus mode
(Settings > Overlay).

## AI assistant (Hermes)

Settings (Character tab): **Hermes Agent** (recommended) or any OpenAI-compatible server (Ollama, LM Studio,
Open WebUI...). Everything can run on your own PC; no account or key is needed for local models.
In the Hermes tab, the ‹ › arrows of the « Model » row pick one of the models on Hermes's server for each question,
without changing Hermes's own `config.yaml`.

## Known limits

- In-game tests were only done on **Retail** (free trial). Classic Era, Anniversary / TBC, MoP Classic and Forever
  are checked by simulation (WowDevSandbox) and by reading the game files, not in game.
- The English addon texts were checked in the simulated game only, not yet on a real English client.
- Some information (quest text, quest giver, MoP spellbook) only appears after a `/ha save` with the latest addon.
- The 3D view and icons are read from your installed game; they are never shipped with the project.
- Forever is not in the Battle.net API: no online auction house prices for that version.

## Privacy

The app reads local files. It only goes online for what you turn on yourself: an online AI server, or the
optional Battle.net API (auction house prices, with your own client key). Your game data is never uploaded.
