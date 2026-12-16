# PoE2 Copilot

<img src="web/icons/copilot.svg" width="64" align="right" alt="">

A local app for Path of Exile 2 that follows a build guide while you play and tells you what to do next: which gem to cut, which support goes where, which passive to take and what to upgrade. It reads your character from the game log, Path of Building 2 saves and, if you turn it on, the running game's memory.

> Live sync reads game memory, read-only. GGG has banned accounts for tools that do this. The installer asks whether to turn it on; without it, Copilot uses your Path of Building 2 saves.

## Install

1. Download `PoE2-Copilot-Setup-<version>.exe` from [Releases](https://github.com/ArponAG/poe2-copilot/releases).
2. Run it. Windows may say "Windows protected your PC" because the app isn't signed: click **More info**, then **Run anyway**.
3. Copilot opens in your browser and puts an icon in the tray. It finds the game and your character by itself, and updates itself when a new version is out.
4. Pick a guide on the **Guides** page, or search Mobalytics from there.

## Screenshots

**Skills.** How to fight, the level-up order, and what to do with each uncut gem in your bag.

![Skills page](docs/screenshots/skills.jpg)

**Gear.** What to upgrade first, your items against the guide's, and upgrades from the trade site at your budget.

![Gear page](docs/screenshots/gear.jpg)

**Passive tree.** The guide's path on the real tree, your next point, and your ascendancy.

![Passive tree page](docs/screenshots/tree.jpg)

**Overview.** The act's route, quest rewards worth taking, and your pace.

![Overview page](docs/screenshots/overview.jpg)

## More

- [docs/guide.md](docs/guide.md): every page, live sync, PoB2 sync, guide updates and the MCP server.
- [docs/development.md](docs/development.md): running from the code, how it fits together, building the installer and troubleshooting.

Found a bug or have an idea? [Open an issue](https://github.com/ArponAG/poe2-copilot/issues).

## Credits

- The passive tree data and art (node icons, class and ascendancy art, the centre ring) come from [Path of Building Community](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2), MIT licensed. `tools/make_tree_data.py` and `tools/make_tree_art.py` rebuild them, and the app ships them, so the tree needs no downloads.
- The skill data that ships with the app (every skill, spirit and support gem, item skills and which bases and uniques grant them) comes from [Path of Building Community](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2), MIT licensed. `tools/make_game_data.py` rebuilds it, and `tools/make_gem_icons.py` bundles the skill icons.
- [poe2db.tw](https://poe2db.tw) gives the gem lists, skill and gem art for what Path of Building doesn't have, and some zone data.
- Offsets for the game's memory come from [GameHelper2](https://github.com/Gordin/GameHelper2).
- The included build guide is based on Scorpius's Shadow guide on [Mobalytics](https://mobalytics.gg/poe-2/builds/scorpius-shadow-league-starter).

Path of Exile 2 and its art belong to Grinding Gear Games. Not affiliated with Grinding Gear Games.
