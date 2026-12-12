# PoE2 Copilot

<img src="web/icons/copilot.svg" width="64" align="right" alt="">

A local web app for Path of Exile 2 that follows a build guide while you play and tells you what to do next: which gem to cut, which support goes where, which passive to take, and what to upgrade. It reads your character from the game log, Path of Building 2 saves, and (optionally) the running game's memory.

> Live sync reads game memory, read-only. GGG has banned accounts for tools that do this. Turn it off with `POE2_MEMORY_SYNC=0` in `.env`.

## Run it

Needs Windows and Python 3.11 or newer.

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
copy .env.example .env
```

Open `.env`, set `POE2_LOG_PATH` to the game's `logs\Client.txt` and `POE2_CHARACTER` to your character's name. Then run `start.bat` and open http://localhost:8765.

## More

- [docs/guide.md](docs/guide.md): every page, live sync, PoB2 sync, guide updates and the Claude MCP server.
- [AGENTS.md](AGENTS.md): how the code fits together, for people and AI agents changing it.

Offsets for the game's memory come from [GameHelper2](https://github.com/Gordin/GameHelper2). The included build guide is based on Scorpius's Shadow guide on [Mobalytics](https://mobalytics.gg/poe-2/builds/scorpius-shadow-league-starter). Not affiliated with Grinding Gear Games.
