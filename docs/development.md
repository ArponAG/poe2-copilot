# Development

PoE2 Copilot is a local Python web app (no framework) plus a plain-JS frontend. It follows a Path of Exile 2 build guide and tells the player what to do next. Everything it does is read-only: it reads the game log, Path of Building 2 save files, public guide pages, and optionally the game's memory. It never writes to the game or sends it input. Keep it that way.

## Run and check

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
copy .env.example .env          # optional: POE2_LOG_PATH, POE2_CHARACTER (found by itself otherwise)
.venv\Scripts\python webui.py   # http://localhost:8765, --no-browser to skip opening a tab
.venv\Scripts\python -m poe2helper.memread   # print what live sync reads from the running game
```

Build the Windows installer with `installer\build.ps1` (needs Inno Setup 6: `winget install JRSoftware.InnoSetup`). It makes `build\venv`, bundles `copilot_app.py` with PyInstaller (`installer/copilot.spec`, one folder, no console) and packs it with Inno Setup (`installer/copilot.iss`) into `dist\PoE2-Copilot-Setup-<VERSION>.exe`. The version comes from `VERSION`.

There is no test suite. Check a change by running `webui.py`, opening each page (`#skills`, `#gear`, `#tree`, `#build`, `#overview`, `#guide`, `#guides`) and watching the browser console for errors. For backend changes, call the JSON route directly, for example `curl localhost:8765/api/roadmap`.

## Module map

| File | What it does |
|---|---|
| `copilot_app.py` | The installed app: starts `webui.start()` with no console, a tray icon (Open, Quit) and the browser. A second start only opens the page. Logs go to `data/copilot.log`. |
| `poe2helper/firstrun.py` | Finds `Client.txt` (Steam libraries, standalone install) and the character (running game, else the log) on first start; saves them to `data/config.json`. |
| `poe2helper/gearscore.py` | Gear as numbers: mod text to stat totals, the guide's wants per slot, and the upgrade score for trade listings (`/api/gear/report`, `/api/trade/pick`, MCP `poe2_my_gear`, `poe2_trade_search`). |
| `webui.py` | HTTP server and app state. Serves `web/`, the `/api/*` routes and `/icon/*` (game icons, cached in `data/icon_cache`). Owns the watcher, PoB2 sync and memory sync threads. |
| `mcp_server.py` | MCP server for AI assistants. Each tool is a thin wrapper over a `/api/*` route, so the web app must be running. |
| `poe2helper/watcher.py`, `logparse.py` | Follow `Client.txt` for level-ups and zone changes. |
| `poe2helper/progress.py` | Guide step status (done, now, later), zone order, alerts. Saved in `data/progress.json`. |
| `poe2helper/guide.py` | Loads `guide/<name>/steps.json` and checks its shape. |
| `poe2helper/owned.py` | What the character has: gems, supports as `Skill/Support`, passive node ids. `data/owned.json`. |
| `poe2helper/memread.py` | Reads the running client with `ReadProcessMemory`: player, gems with supports and levels, passives, bag, gear. Offsets live in the `OFF` dict. |
| `poe2helper/memsync.py` | Polls `memread` every 2 s and turns it into a `pob.Build`. Also exposes `live` (uncut gems, gem levels, raw gear). |
| `poe2helper/pobsync.py`, `pob.py` | PoB2 save files and export codes, plus the passive tree (`tree_data.json`, path finding). |
| `poe2helper/buildcheck.py`, `gap.py` | Compare a build with the guide for an act; what's missing. |
| `poe2helper/advisor.py` | The ranked actions (Skills page, notice bar, `poe2_next_actions`) and the uncut gem wishlist. Uses `gem_tiers.json`, live socket counts (`live.gem_sockets`) and `granted.py`. Spirit gems only match uncut spirit gems. |
| `poe2helper/granted.py` | Skills an ascendancy node grants (Bloodstalker from First Blood), from `tree_data.json`. These are never "cut a gem" advice. |
| `poe2helper/guide_sections.py` | Reads the author's per-act text (arrival notes, level-up order, rotation, gear focus, tree reasons) into `sections` on each act. |
| `poe2helper/trade.py` | Trade site searches for a gear slot. `plan()` gives the starting filters for a preset (cheap, solid, top) from the guide's stats, your level, class armour type and weapon damage; `query_from()` turns the Gear page's edited filters into a trade query; `link()` POSTs it to `/api/trade2/search/poe2/<league>` and returns the trade site link. Routes: `/api/trade/plan`, `/api/trade/link`. Searches are cached 10 minutes and spaced 2.2 s apart (IP rate limit). |
| `poe2helper/roadmap.py` | Per act, every build change in order, plus the endgame. Feeds the Guide page's endgame card and the `poe2_next_steps` MCP tool. |
| `poe2helper/history.py` | Level and zone history for one character from `Client.txt`, on a play-time clock (breaks over 15 minutes skipped). Feeds `/api/history` and the pace chart. |
| `poe2helper/bagcheck.py` | Checks gear in your bag and in stash tabs you've opened against what you wear: equip, identify or sell. |
| `poe2helper/maxroll.py` | Imports a Maxroll build planner (public JSON at `planners.maxroll.gg/profiles/poe2/<id>`) into the same shape as `mobalytics.parse`, so `mobalytics.diff`/`apply` write the guide folder. |
| `poe2helper/treeview.py` | The slice of the tree the Passive tree page draws, the next points and goals. |
| `poe2helper/mobalytics.py` | Downloads a Mobalytics guide (its public GraphQL API) or reads the bookmarklet's copy, turns it into a guide folder and diffs updates. |
| `poe2helper/gem_ids.json` | Gem game id to name, gem name to icon, ascendancy id to name. Made by `tools/make_gem_ids.py` from Path of Building and poe2db; rerun after a patch. |
| `web/core.js` | Shared state (`S`, `G`), polling `/api/state` every second, helpers (`img`, `pairArt`, `infoBtn`, `copyText`), toasts for game changes, bar animation, the notice bar and nav counts. |
| `web/help.js` | Help for new players: `howTo(action)` turns an advisor action into picture steps (keys, mouse buttons), hover text for game words, and the first-visit welcome tour. |
| `web/shared.css` | Styles every page uses: buttons, gem and support icons, chains, rotation chips, Ask buttons. |
| `web/overview.js` + `.css` | The Overview page: numbers, the acts in order, each act's zone route (optional zones from `web/data/optional_zones.json`, taken from the wiki's quest pages), permanent quest buffs, time per act and the pace chart. |
| `web/play.js` + `.css` | Shared drawings from the guide's text: rotation, level-up order, gear focus. |
| `web/guides.js` + `.css` | The Guides page: saved guides, follow one, add one from a link, update now. |
| `web/<page>.js` + `.css` | One file pair per page. Each page injects its own markup into `#page-<name>` and pushes a draw function onto `PAGES`. |
| `tools/guide_snapshot.py` | Saves the guide's raw data per act in `guide/<name>/raw/` (git-ignored) to compare acts. |
| `tools/make_*.py` | Rebuild data files: tree (`tree_data.json`), gem tiers (`gem_tiers.json`, from poe2db), item mods and bases (`web/data/*.json`). |
| `updater/` | Optional Docker job that checks guide pages on a schedule and posts changes to a Discord webhook. |

## Patterns

- Frontend globals are shared across script files. Prefix page-local names (`bp-`, `gd-`, `ns-`, `tp-`, `g-`, `sk-`) in both JS and CSS so pages don't clash.
- A page redraws only when its own key changes. `core.js` builds the main key from the state; pages that fetch more data keep their own key.
- UI text: sentence case, short plain sentences, no em dashes.
- Status words are always `done`, `now`, `later`.
- The backend returns plain dicts. Keep new data on an existing route when it belongs there, or add a GET route next to the others in `webui.py`.

## Data

- `guide/<name>/steps.json`: acts, zones, steps (with triggers), gem setups per act, tree priorities, dagger bases, ascendancy, quest rewards.
- `guide/<name>/tree.json`: passive node ids per act. `assets.json`: icon paths.
- In the installed app, everything lives under `%LOCALAPPDATA%\Programs\PoE2 Copilot\_internal\` (per-user install, so the app can write there). An upgrade replaces only the shipped files and keeps `data/` and added guides.
- `data/settings.ini`: written by the installer, `memory_sync = 0` turns live sync off (same as `POE2_MEMORY_SYNC=0`).
- `data/` (git-ignored): progress, owned items, the last build, icon cache, `guide_checks.json` (last update check per guide) and `guide_backups/` (guide files before each automatic update). Delete a file to reset it.
- The public `steps.json` has no author text (`notes`, `sections`). The hourly guide update downloads it on first run, about a minute after start.

## Outside services

- Official trade site API (no login): `GET /api/trade2/data/leagues`, `POST /api/trade2/search/poe2/<league>`, `GET /api/trade2/fetch/<ids>`. Send a User-Agent. The search limit is 5 per 10 s per IP; a 429 has `Retry-After`.
- Guide updates: every hour `webui.py` (`App._update_loop`) downloads each saved guide that has a Mobalytics or Maxroll link and applies changes. `POE2_GUIDE_UPDATES=0` turns it off.

- `poe2db.tw` and the RePoE PoE2 export, only from `tools/` when rebuilding data.
- Game icons from the PoE CDN through `/icon/*`.
- Mobalytics pages: read by the bookmarklet in the user's own browser, and by `updater/` if they run it.
- Maxroll planners: `GET https://planners.maxroll.gg/profiles/poe2/<id>` (no auth), when the user pastes a Maxroll link on the Guide page.

## Troubleshooting

1. **It can't find the log.** `firstrun.py` looks in Steam libraries and the standalone install, then asks with a file picker. Check what it saved in `data/config.json`, or set `POE2_LOG_PATH` in `.env`. Steam installs keep it under `steamapps\common\Path of Exile 2\logs\`.
2. **Wrong character or level never changes.** The character is the one logged in to the game at start, else the last one that levelled up in the log. Fix it in `data/config.json` (`character`) or set `POE2_CHARACTER` in `.env`; the name must match exactly.
3. **The installed app doesn't open.** Read `data/copilot.log` in the install folder. Windows SmartScreen or an antivirus may block an unsigned app that reads another process's memory: allow it, or untick Live sync when installing.
4. **Live sync shows an error.** Run `python -m poe2helper.memread` with the game open and a character loaded.
   - "process not found": the game isn't running, or its exe name differs from `PathOfExileSteam.exe` / `PathOfExile.exe`.
   - A pattern or offset error after a game patch: update `OFF` in `memread.py` from GameHelper2's `GameOffsets/`. Passive and socket offsets aren't in GameHelper2 and may need re-finding.
5. **Port 8765 is taken.** Set `WEBUI_PORT` in `.env`.
6. **The MCP tools don't show up.** Start `webui.py` first, then restart your MCP client after adding or updating the MCP server.

## Adding a feature

1. Put the logic in a `poe2helper/` module that returns plain data.
2. Expose it on a `/api/*` route in `webui.py` (and an MCP tool in `mcp_server.py` if an AI assistant should use it).
3. Draw it in the page's JS file, styles in the page's CSS file, then check every page for console errors.
4. Describe it in `docs/guide.md`.
