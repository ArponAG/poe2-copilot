# PoE2 Copilot: full guide

A personal helper for Path of Exile 2 (1.0) that follows a Shadow Assassin build guide while you play.

It is read-only. It reads the game's `logs/Client.txt` file, public guide pages, and your character from the running game's memory (see "Live sync from the game"). It never asks for your POESESSID cookie, never writes to the game and never sends it input.

GGG has banned accounts for tools that read game memory, even read-only ones. Live sync is on by default. To turn it off, set `POE2_MEMORY_SYNC=0` in `.env`.

## Guides

- Main: [Scorpius Shadow league starter](https://mobalytics.gg/poe-2/builds/scorpius-shadow-league-starter)
- Backup campaign guide: [Lazy Exile Shadow Eclipse Assassin](https://mobalytics.gg/poe-2/builds/lazy-exile-shadow-eclipse-assassin-league-starter)

## Setup

Needs Python 3.11 or newer.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

Then open `.env` and set `POE2_LOG_PATH` to your `Client.txt` and `POE2_CHARACTER` to your character's name. If you leave the name empty, `watch_log.py` lists the names it saw level up.

## Log watcher

```powershell
python watch_log.py          # follow live, Ctrl+C to stop
python watch_log.py --once   # read to the end of the log, print the state, exit
```

It prints level-ups, area changes and zone names as they happen, and keeps the current state in `data/state.json` (level, class, zone, area id, area level, act, last level-up). It ignores other players' level-ups and chat lines. On the first run it reads the last 5 MB of the log to find where you are, and after that it resumes from where it stopped.

## What to do next (advisor)

`poe2helper/advisor.py` builds the "Do this next" list. An Uncut Skill Gem (Level N) cuts a gem of tier N or lower, so the advisor needs each gem's tier. `poe2helper/gem_tiers.json` holds them, made from poe2db's gem lists. Refresh it after a patch:

```powershell
python tools/make_gem_tiers.py
```

## Guide data

`guide/scorpius-shadow/steps.json` holds the guide per act: zones (real area ids and names from the game log), steps with what triggers them (a character level, entering a zone, or a level to reach before a zone), gem setups with supports, tree priorities, dagger bases, the vendor regex, ascendancy order and quest rewards.

```powershell
python -m poe2helper.guide   # check the file and print a summary
```

To add another guide, copy the folder, rename it and edit `steps.json`.

## Web UI (recommended)

```powershell
python webui.py          # opens http://localhost:8765
```

Or double-click `start.bat`. Keep it open on a second screen while you play. The pages:

- **Now.** "Do this next": one ranked list built from the guide and the live game. It says what to do with each uncut gem in your bag (cut a new guide gem, or level up a gem you have when nothing new fits), which support to cut and where to socket it, passive points to spend, supports the guide doesn't use, the guide's current step, area level warnings and gear upgrades. Cards the guide doesn't settle are marked "your call" and have an Ask Claude button that copies a question for Claude. Next to it are your level for the act, the guide's next steps, the act's route zone by zone, your build at a glance (skills with gem levels, tree progress, gear rarity per slot), how to fight, and alerts.
- **Next steps.** Your build's road from where you are to the endgame. "Right now" shows the top 3 cards from the Now page. Below it is one section per act with every change to your build, in the order you meet it and grouped by level: guide steps (with the zone, tick them off here), skills that join or leave your setup, supports to socket or upgrade (I to II), notables on the tree (with the guide point number), dagger upgrades and quest rewards. A line marks where your level is. The endgame card shows the guide's last skill setup, the last dagger and the ascendancy picks, and has an Ask Claude button while the guide doesn't cover the endgame. Built by `poe2helper/roadmap.py`.
- **Skills.** A card per skill for each act: art, weapon set, how to get it, and its supports, marked if you're missing any. Below are the uncut gem plan, the support gem order and the level-up priority.
- **Gear.** Every slot: the guide's item with its mods, or the stats to look for. Your own items show under each slot after a build check. Also the dagger upgrade path against your level, and the vendor regex.
- **Passive tree.** The real tree around the guide's path. Your points are gold, guide points you don't have are outlined, the next 5 are green and numbered, and off-guide points are red. Scroll to zoom, drag to move, hover for stats. The side panel shows the next point with its stats and the notable it leads to, the 4 points after it, the next notable to aim for, points the guide doesn't take (with an Ask Claude button), and what the next act's tree adds or drops. The strip at the bottom shows the path's notables with the small points between them as dots. A chip at the top says whether your points come live from the game.
- **Build check.** How your build matches the guide. A match score with bars for skill gems, supports, passive points and gear, then a numbered "Fix these" list (wrong supports first, then missing supports, the next passive, off-path points, missing skills, empty and white gear slots), then each skill with its supports marked socketed, missing or not in the guide. It reads your build live from the game. The "Where your build comes from" panel at the bottom also has PoB2 auto-sync (below) and a box to paste a PoB code.
- **Guide.** The guide at a glance: the golden rule, a card per act with its levels and your progress, and the open act's steps (tick them off here), skills, tree points, how to fight and the author's notes. Below that are the ascendancy picks with their stats, the author's undecided options, and the quest rewards. Switching guides and updating a guide are in the "Guides and updates" panel at the bottom.

**Tracking what you have.** The log doesn't record gems or passives, so you tick them: the gem and support ticks on Skills, "I have it" in What's missing, and a click on a tree node (or "I took ...") to mark it taken. A PoB code in Build check replaces all ticks with the code's gems and points. Saved per character in `data/owned.json`.

Icons come from the game art on the guide site's CDN. Each one is downloaded the first time it's shown and kept in `data/icon_cache`. A gem the guide has no art for shows as a hexagon with its initials.

`python webui.py --lan` opens it to your home network (phone or a second PC). Only use that at home.

## Live sync from the game

While the web UI runs, `poe2helper/memsync.py` reads your character from the game every 2 seconds: level, socketed skill gems with their levels and supports, skills from items, allocated passives, equipped gear and the uncut gems in your bag. When something changes, the helper updates every page and posts an alert like "Got support Brutality I on Viper Strike". The Build check page shows "Live from the game" with the last read time.

It opens the game process with read access only (`PROCESS_VM_READ`). It skips reads while you're on a loading screen and picks the game up again when you restart it. If you're logged in on another character, it waits.

```powershell
python -m poe2helper.memread   # print what it reads right now
```

Where the data lives, in `poe2helper/memread.py`:

- Character, skills and gear use GameHelper2's offsets (github.com/Gordin/GameHelper2, `GameOffsets/`).
- Passives: the object at player server data + 0x7910, then a list at + 0x1B8. Each entry is 4 bytes and the low 16 bits are the node id.
- Skill gems are items in inventory 47, and skills from items are in 75. A gem's `Sockets` component holds its supports from + 0x20 to + 0x58, and its `SkillGem` component has the gem level at + 0x24.
- Your bag is inventory 1. Uncut gems show their level in the base name.

The last two aren't in GameHelper2. They came from diffing memory before and after spending a passive point, on 2026-12-12. A game patch can move any of these. When reads fail after a patch, the Build check page shows the error. Check GameHelper2 for new offsets, and redo the passive and socket finds if they moved. PoB2 sync keeps working in the meantime.

## Auto-sync from Path of Building 2

GGG's public profile only lists PoE1 characters. PoE2 characters are only reachable through GGG's OAuth login, which PoB2 has. So the helper lets PoB2 do the GGG part and reads what PoB2 saves:

1. Install Path of Building 2 and sign in to your PoE account in its Import tab (once).
2. After playing, press Import for your character, then Save (Ctrl+S).
3. Within a few seconds the helper syncs your gems, supports, tree and gear, and shows "Synced from PoB2" in the alerts.

It watches `Documents\Path of Building (PoE2)\Builds` (or the build folder set in PoB2's settings) and takes the newest saved build of your character's class. Set `POB_BUILDS_DIR` in `.env` for another folder, or `POB_BUILD_FILE` (a file name inside it) to always use one build. The Build check page shows the sync state and has a Sync now button.

## Updating a guide, or adding one

The guide page blocks scripts, so updates go through a bookmark. On the Guide page, drag "PoE2 Copilot: copy guide" to your bookmarks bar once. Then open the guide on Mobalytics and click the bookmark. It reads the build data your browser already loaded and opens the helper with it (nothing goes anywhere else). The helper shows what changed per act (skills, supports, tree points, gear, new lines in the notes) and you press Apply.

Apply updates gems, supports, the tree, gear and the support order, and keeps the hand-made parts (zones, steps with their triggers, short labels, skill roles and rotations). A skill with no step gets a "Get ..." step. Opening any other Mobalytics PoE 2 build and clicking the bookmark adds it as a new guide. If a pop-up blocker stops the bookmark, it copies the data instead, and you paste it under "Or paste the copied data".

## Ask Claude (MCP server)

`mcp_server.py` lets Claude read your live progress and the guide, so you can ask it things like "what should I do next?" or "which support should I cut first?". Start the helper first, then add the server to Claude Code once:

```powershell
claude mcp add poe2-helper -s user -- "C:\path\to\poe2-copilot\.venv\Scripts\python.exe" "C:\path\to\poe2-copilot\mcp_server.py"
```

Its tools: `poe2_status`, `poe2_next_actions` (the same "Do this next" list as the Now page), `poe2_next_steps` (the Next steps page: the plan act by act, and the endgame), `poe2_live_build` (everything read from the game), `poe2_whats_missing`, `poe2_gem_plan`, `poe2_guide_act`, `poe2_mark_step`, `poe2_set_owned` and `poe2_check_build`. Claude only changes your progress when you ask it to. Restart Claude Code after updating the helper so it sees new tools.

## Live helper (terminal)

```powershell
python helper.py
```

Shows your level and zone, how far you are over or under the area level, the next steps of the guide for your act, the gem setup for the act, and alerts with a beep when a level or zone matters (for example "Check vendors for a Crone Knife" at level 5, or a warning near Count Geonor if you're under level 14). Steps you've passed show a `>`. Press `d` to mark the top one done, `u` to undo, `q` to quit. Progress is saved per character and guide in `data/progress.json`.

## Build checker

Export your build from Path of Building PoE2 (Import/Export, then Generate, then Copy), paste it into a text file, and run:

```powershell
python check_build.py samples\mine.txt             # compare with the guide, for your act
python check_build.py samples\mine.txt --act 2     # compare with a given act
python check_build.py samples\mine.txt guide.txt   # compare with another PoB2 code
```

It shows your ascendancy against the guide's, each guide skill with missing supports and supports the guide doesn't use, the passive points you're missing or have different, and the next 3 points to take, in the guide's order and through the shortest path. Without a second code it compares with `guide/<name>/tree.json` and the gems in `steps.json`.

Node names come from `poe2helper/tree_data.json`, made from Path of Building PoE2's tree. When the game's tree changes, download the new `tree.lua` from PoB2's `src/TreeData/<version>/` and run `python tools/make_tree_data.py path\to\tree.lua`.

## Guide update checker

`updater/check_guides.py` checks each guide in `GUIDE_URL`, `BACKUP_GUIDE_URL` (or `GUIDE_URLS`) and posts to `DISCORD_WEBHOOK_URL` when a guide's "updated at" time changes. The first run posts "Now watching ..." so you can see the webhook works. A failed check is posted once, not every time.

```powershell
python updater/check_guides.py --dry-run   # print the message instead of posting
```

The guide pages sit behind a Cloudflare challenge, so it reads the name and update time from Mobalytics' public API, the same values the page shows. It doesn't read the changelog text yet.

On a server, copy `updater/`, `docker-compose.yml` and `.env` into a folder, then:

```sh
docker compose up -d --build
docker compose logs -f
```

It checks at `CHECK_TIMES` (default 09:00 and 21:00) in `TZ` (default UTC) and keeps its snapshot in `./data`.

## Folders

| Folder | What goes in it |
|---|---|
| `poe2helper/` | Shared Python code |
| `guide/<name>/` | One folder per guide, with its `steps.json`. Pick one with `GUIDE=` in `.env`. |
| `updater/` | The guide update checker and its Dockerfile |
| `tools/` | Scripts for upkeep, like rebuilding the tree data |
| `samples/` | Real log lines and PoB codes used to write the parsers. Not committed. |
| `data/` | Saved state, like your current level and zone. Not committed. |

## Status

1. Project setup: done
2. Log watcher: done
3. Guide data: done
4. Live progress helper: done
5. Build checker: done
6. Guide update checker: done (Docker, on a server)
7. Live sync from game memory: done
8. Official GGG API (optional)
