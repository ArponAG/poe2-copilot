# PoE2 Copilot

<img src="web/icons/copilot.svg" width="64" align="right" alt="">

A local web app for Path of Exile 2 that follows a build guide while you play and tells you what to do next: which gem to cut, which support goes where, which passive to take, and what to upgrade. It reads your character from the game log, Path of Building 2 saves, and (optionally) the running game's memory.

> Live sync reads game memory, read-only. GGG has banned accounts for tools that do this. The installer asks whether to turn it on; without it, Copilot uses your Path of Building 2 saves.

## Install

1. Download `PoE2-Copilot-Setup-<version>.exe` from [Releases](https://github.com/ArponAG/poe2-copilot/releases/latest).
2. Run it. Windows may say "Windows protected your PC" because the app isn't signed: click **More info**, then **Run anyway**.
3. Copilot opens in your browser and puts an icon in the tray (right-click it to open the page again or quit). It finds the game and your character by itself.
4. Pick a guide on the **Guides** page, or search Mobalytics from there.

Found a bug or have an idea? [Open an issue](https://github.com/ArponAG/poe2-copilot/issues).

## Run from the code

Needs Windows and Python 3.11 or newer.

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python webui.py
```

It finds `logs\Client.txt` and your character by itself. To pick them yourself, copy `.env.example` to `.env` and set `POE2_LOG_PATH` and `POE2_CHARACTER`. To build the installer, run `installer\build.ps1` (needs Inno Setup 6).

## More

- [docs/guide.md](docs/guide.md): every page, live sync, PoB2 sync, guide updates and the MCP server.
- [docs/development.md](docs/development.md): how the code fits together, building the installer and troubleshooting.

Offsets for the game's memory come from [GameHelper2](https://github.com/Gordin/GameHelper2). The included build guide is based on Scorpius's Shadow guide on [Mobalytics](https://mobalytics.gg/poe-2/builds/scorpius-shadow-league-starter). Not affiliated with Grinding Gear Games.
