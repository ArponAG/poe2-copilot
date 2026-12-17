"""Polls the running game's memory (poe2helper/memread.py) and hands the helper a Build
whenever your gems, supports, passives or gear change. Read-only, every 2 seconds.

It reopens the game when you restart it, and waits quietly while the game is closed or
on a loading screen. On a game version the offsets weren't checked on, it checks the first
reads (name, level, gem names). If they're wrong, live sync stops and the status says the
game was patched. The game log and the PoB2 sync keep working as before.
"""

import json
import re
import threading
import time
from pathlib import Path

from . import memread
from .memread import Game, MemError
from .pob import Build, SkillGroup

# item paths of things you can wear (not gems, flasks, currency or quest items)
GEAR_PATH = re.compile(r"/(Armours|Weapons|Rings|Amulets|Belts)/")
FAILS_BEFORE_HINT = 30  # about a minute of failed reads with the game open
STASH_PATH = Path(__file__).resolve().parent.parent / "data" / "stash_seen.json"
FINDER_HINT = "Offsets may have moved after a patch. Put updated offsets in data/offsets.json."
VERSIONS_PATH = Path(__file__).resolve().parent.parent / "data" / "live_versions.json"
CHECK_FAILS_TO_STOP = 3   # wrong reads in a row on a new game version before live sync stops
PATTERN_FAILS_TO_STOP = 3
MEM_FAILS_TO_WARN = 90    # about 3 minutes of failed reads on a new version (longer than a character select)
NAME_OK = re.compile(r"^[A-Za-z][A-Za-z0-9_]{2,23}$")

# memread slot names -> Path of Building 2 slot names (what pob.parse_items gives)
POB_SLOTS = {"Weapon 1": "Weapon 1", "Offhand 1": "Weapon 2", "Weapon 2": "Weapon 1 Swap", "Offhand 2": "Weapon 2 Swap",
             "Helmet": "Helmet", "Body Armour": "Body Armour", "Gloves": "Gloves", "Boots": "Boots",
             "Amulet": "Amulet", "Ring 1": "Ring 1", "Ring 2": "Ring 2", "Belt": "Belt"}


def game_version(log_path, cache: dict | None = None) -> str | None:
    """The running game's version from Client.txt, like "1.0.0b 334262": the patch tag and the build revision
    the game writes each time it starts. Reads back from the end, and only the new part on later calls."""
    cache = cache if cache is not None else {}
    try:
        size = Path(log_path).stat().st_size
    except (OSError, TypeError):
        return cache.get("ver")
    start = cache.get("pos", 0)
    if size < start:  # a new log file
        start, cache["ver"] = 0, None
    try:
        with open(log_path, "rb") as f:
            if start:
                f.seek(start)
                found = _version_in(f.read())
            else:
                found, end, buf = None, size, b""
                while end > 0 and not found:  # back from the end in 4 MB steps
                    n = min(4 << 20, end)
                    end -= n
                    f.seek(end)
                    buf = f.read(n) + buf[:4096]
                    found = _version_in(buf)
    except OSError:
        return cache.get("ver")
    cache["pos"] = size
    if found:
        cache["ver"] = found
    return cache.get("ver")


def _version_in(data: bytes) -> str | None:
    builds = list(re.finditer(rb"\[ENGINE\] Build Revision: (\d+)", data))
    if not builds:
        return None
    b = builds[-1]
    tags = re.findall(rb"User agent: PoE \S*?/tags/(\S+)", data[:b.start()])
    tag = tags[-1].decode("ascii", "replace") if tags else "?"
    return f"{tag} {b.group(1).decode()}"


def version_label(ver: str | None) -> str:
    """ "1.0.0b 334262" -> "1.0.0b, build 334262" for the page."""
    if not ver:
        return ""
    tag, _, build = ver.partition(" ")
    return f"{tag}, build {build}" if build else tag


def patch_message(ver: str | None, trying: bool = False) -> str:
    v = f" ({version_label(ver)})" if ver else ""
    if trying:
        return (f"The game was patched{v} and Copilot can't read it yet. It keeps trying. "
                "Your progress still comes from the game log and PoB.")
    return (f"The game was patched{v}. Live sync is off until Copilot is updated. "
            "Your progress still comes from the game log and PoB. Copilot updates itself when a fixed version is out.")


_GEM_NAMES = None


def known_gem_names() -> set[str]:
    global _GEM_NAMES
    if _GEM_NAMES is None:
        try:
            ids = json.loads((Path(__file__).parent / "gem_ids.json").read_text(encoding="utf-8"))["gems"]
            _GEM_NAMES = {v["name"] for v in ids.values() if isinstance(v, dict) and v.get("name")}
        except (OSError, ValueError, KeyError):
            _GEM_NAMES = set()
    return _GEM_NAMES


def _item(it: dict) -> dict:
    mods = []
    for kind in ("implicit", "explicit", "enchant"):
        for m in it.get(kind, []):
            vals = "/".join(str(v) for v in m["values"])
            mods.append(f"{m['id']} {vals}".strip())
    base = it.get("base") or it["path"].rsplit("/", 1)[-1]
    return {"rarity": it.get("rarity", "Normal"), "name": base, "base": base, "mods": mods[:8]}


class MemSync:
    def __init__(self, on_build, character=lambda: "", class_name=lambda: "", tree=None, every: float = 2,
                 level=lambda: 0, log_path=None):
        self.on_build, self.character, self.class_name, self.tree, self.every = on_build, character, class_name, tree, every
        self.on_character = None  # set by the app: switch to the character in game, True if it did
        self.level, self.log_path = level, log_path
        self.game = None
        self.last_sig = None
        self.status = {"running": False, "error": None, "read_at": None, "patched": None, "game_version": None}
        self.version = None     # the running game's version, read from the log when the game opens
        self._ver_cache = {}
        self.verified = False   # this game session's reads passed the checks, or its version is known
        self.check_fails = self.pattern_fails = 0
        self.tried_defaults = False
        self.stopped = None     # (pid, offsets.json mtime) while live sync is off after a patch
        self.live = {}  # what the Build can't hold: uncut gems in the bag, raw gear mods, unknown nodes
        self.fails = 0  # failed reads in a row while the game is open
        self.lock = threading.Lock()  # the poll thread and the "Check now" button share one reader
        try:
            self.stash = json.loads(STASH_PATH.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.stash = {}

    # ---- game versions and patches
    def known_versions(self) -> set[str]:
        try:
            ok = set(json.loads(VERSIONS_PATH.read_text(encoding="utf-8")).get("ok", {}))
        except (OSError, ValueError, AttributeError):
            ok = set()
        return ok | {v for v in (memread.OFFSETS_GAME, memread.OVERRIDES_GAME) if v}

    def _remember_version(self):
        if not self.version:
            return
        try:
            data = json.loads(VERSIONS_PATH.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        data.setdefault("ok", {})[self.version] = time.strftime("%Y-%m-%d %H:%M")
        try:
            VERSIONS_PATH.parent.mkdir(exist_ok=True)
            VERSIONS_PATH.write_text(json.dumps(data, indent=1), encoding="utf-8")
        except OSError:
            pass

    def _opened(self, g):
        """A new game session: find its version and whether its reads need checking."""
        self.version = game_version(self.log_path, self._ver_cache) if self.log_path else None
        self.verified = bool(self.version and self.version in self.known_versions())
        self.check_fails = 0
        self.status.update(game_version=self.version)

    @staticmethod
    def _overrides_mtime():
        try:
            return memread.OVERRIDES_PATH.stat().st_mtime
        except OSError:
            return None

    def _stop(self, why: str):
        """Live sync is off: the offsets don't fit this game version. Read nothing until the game restarts or
        data/offsets.json changes, so nothing wrong reaches the page."""
        if not self.tried_defaults and memread.OVERRIDES:
            # an older data/offsets.json may be what's wrong: try the built-in offsets first
            memread.reload_offsets(use_overrides=False)
            self.tried_defaults, self.check_fails, self.pattern_fails = True, 0, 0
            return
        pid = self.game.pid if self.game else (memread.find_game() or (None,))[0]
        if self.game:
            self.game.close()
            self.game = None
        self.stopped = (pid, self._overrides_mtime())
        self.live = {}
        self.status.update(running=False, error=None, why=why,
                           patched={"version": self.version, "label": version_label(self.version),
                                    "message": patch_message(self.version)})

    def _still_stopped(self) -> bool:
        if not self.stopped:
            return False
        pid, mtime = self.stopped
        found = memread.find_game()
        if (found and found[0] == pid) or (not found and pid is None):
            if self._overrides_mtime() == mtime:
                return True
        # the game restarted, or new offsets arrived: try again
        memread.reload_offsets()
        self.stopped, self.tried_defaults, self.check_fails, self.pattern_fails = None, False, 0, 0
        self.status.update(patched=None, why=None)
        return False

    def _check(self, player: dict, gems: list[dict] | None = None) -> str | None:
        """What looks wrong in a read on a new game version, or None. The name and level are checked first,
        the gem names once the gems are read."""
        if gems is None:
            want = (self.character() or "").strip()
            name = player.get("name") or ""
            if not NAME_OK.match(name):
                return f"the name reads as {name!r}"
            lv, log_lv = player.get("level") or 0, self.level() or 0
            if not 1 <= lv <= 100:
                return f"the level reads as {lv}"
            if want and name == want and log_lv and abs(lv - log_lv) > 1:
                return f"the level reads as {lv}, the log says {log_lv}"
            return None
        names = [x["name"] for x in gems] + [s for x in gems for s in x["supports"]]
        known = known_gem_names()
        if names and known and sum(n in known for n in names) < 0.6 * len(names):
            return "the gem names aren't known gems"
        return None

    def _check_failed(self, why: str):
        self.check_fails += 1
        self.status.update(running=False, error=None)
        if self.check_fails >= CHECK_FAILS_TO_STOP:
            self._stop(why)

    def read(self) -> Build | None:
        if self._still_stopped():
            return None
        if self.game is None:
            try:
                self.game = Game()
                self.pattern_fails = 0
            except MemError as e:
                if "pattern" in str(e).lower():
                    self.pattern_fails += 1
                    self.version = game_version(self.log_path, self._ver_cache) if self.log_path else None
                    if self.pattern_fails >= PATTERN_FAILS_TO_STOP:
                        self._stop(str(e))
                        return None
                self.status.update(running=False, error=_hint(str(e), "pattern" in str(e).lower()))
                return None
            self._opened(self.game)
        g = self.game
        try:
            player = g.player()
            want = (self.character() or "").strip()
            if not self.verified:
                bad = self._check(player)
                if bad:
                    self._check_failed(bad)
                    return None
            if want and player["name"] != want and NAME_OK.match(player.get("name") or ""):
                # the app follows the character you're playing, unless .env names one
                if self.on_character and self.on_character(player["name"]):
                    want = player["name"]
                else:
                    self.status.update(running=True, error=f"in game as {player['name']}, not {want}")
                    return None
            b = Build(class_name=self.class_name() or "", level=player["level"])
            b.nodes = g.passives()
            start = self.tree.class_start(b.class_name) if self.tree and b.class_name else None
            if start and start not in b.nodes:
                b.nodes.append(start)
            gems = g.gems()
            # weapon-specific skill ids the data doesn't list get their usual name ("Parry Sword Two Hand" -> "Parry")
            from poe2helper.gamedata import known_name, support_by_path
            for x in gems:
                x["name"] = known_name(x["name"])
                x["supports"] = [known_name(sp) for sp in x.get("supports") or []]
            if not self.verified:
                bad = self._check(player, gems)
                if bad:
                    self._check_failed(bad)
                    return None
                # a good read on this version: remember it, so the next start doesn't check again
                self.verified, self.check_fails = True, 0
                if want and player["name"] == want:
                    self._remember_version()
            b.skills = [SkillGroup([x["name"]], x["supports"]) for x in gems]
            try:
                st = g.stats()
                attrs = g.attributes()
                # a level 1 character has 7 or more of each, and no one has thousands
                attrs = attrs if all(0 < v < 2000 for v in attrs.values()) else None
                res = g.resistances(st)
                res = res if all(-500 < r["now"] <= r["max"] <= 100 for r in res.values()) else None
                panel = g.panel(st)
                panel = panel if 0 < panel["life"] + panel["energy_shield"] < 100000 else None
            except MemError:
                attrs = res = panel = None
            gear = g.gear()
            b.items = {POB_SLOTS[s]: _item(it) for s, it in gear.items() if s in POB_SLOTS}
            bag = g.bag()
            self._remember_stash(g)
            uncut, first_pos = {}, {}
            for it in bag:
                if it["base"].startswith("Uncut"):
                    kind = "support" if "Support" in it["base"] else "spirit" if "Spirit" in it["base"] else "skill"
                    key = (kind, it["level"])
                    uncut[key] = uncut.get(key, 0) + 1
                    first_pos.setdefault(key, (it.get("pos"), it.get("grid")))
            self._live = {
                "uncut": [{"kind": k, "level": lv, "count": n, "where": "bag", "pos": first_pos[(k, lv)][0], "grid": first_pos[(k, lv)][1]}
                          for (k, lv), n in sorted(uncut.items(), key=lambda x: (x[0][0], x[0][1] or 0))],
                "gear": {POB_SLOTS[s]: it for s, it in gear.items() if s in POB_SLOTS},
                "flasks": [x.get("base") for x in gear.get("Flasks", [])] if isinstance(gear.get("Flasks"), list) else [],
                # gear you carry but don't wear, for the "equip or sell" check (poe2helper/bagcheck.py)
                "bag_gear": [it for it in bag if GEAR_PATH.search(it["path"])],
                # cut gems you carry but haven't socketed (a Grim Bargain you cut, a support you took out)
                "bag_gems": [{"name": support_by_path(it["path"]) or known_name(it["base"]), "kind": "support" if "/SupportGem" in it["path"] else "skill", "level": it.get("level")}
                             for it in bag if re.search(r"/(SkillGem|SupportGem)", it["path"]) and "Uncut" not in it["path"]],
                # gear in stash tabs you've opened (remembered across restarts in data/stash_seen.json)
                "stash_gear": [dict(it, tab=iid, seen_at=t["seen_at"]) for iid, t in self.stash.items() for it in t["items"] if not it.get("uncut")],
                "stash_uncut": self._stash_uncut(),
                "gem_levels": {x["name"]: x["level"] for x in gems if x["level"]},
                "gem_sockets": {x["name"]: x["sockets"] for x in gems if x.get("sockets")},
                # where a skill comes from: a gem, an ascendancy node (Bloodstalker) or a worn item (Shrapnel Trap)
                "gem_from": {x["name"]: "ascendancy" if x["granted"] == "ascendancy" else "item" if x["granted"] else "gem" for x in gems},
                # the order the game's skill panel shows: item and ascendancy skills, then your gems in socket order
                "gem_order": [x["name"] for x in gems if x["granted"]] + [x["name"] for x in gems if not x["granted"]],
                "gem_supports": {x["name"]: x["supports"] for x in gems},
                "xp": player["xp"],
                "area_level": player["area_level"],
                "unknown_nodes": [n for n in b.nodes if self.tree and n not in self.tree.nodes],
            }
            # strength, dexterity and intelligence, for gem and gear requirement checks: {"str": n, "dex": n, "int": n}
            attrs = attrs or (self.live or {}).get("attributes")
            if attrs:
                self._live["attributes"] = attrs
            # resistances as the character panel shows them: {"fire": {"now": 11, "uncapped": 11, "max": 75}, ...}
            res = res or (self.live or {}).get("resistances")
            if res:
                self._live["resistances"] = res
            # the character panel's other numbers: life, energy_shield, mana, spirit, armour, evasion, block...
            panel = panel or (self.live or {}).get("stats")
            if panel:
                self._live["stats"] = panel
        except MemError as e:
            # loading screen, or the game closed: try again next time, reopen if it's gone
            if "isn't running" in str(e) or "can't open" in str(e) or not _alive(g):
                g.close()
                self.game = None
                self.fails = 0
                self.status.update(running=False, error=str(e), patched=None)
                return None
            self.fails += 1
            self.status.update(error=_hint(str(e), self.fails >= FAILS_BEFORE_HINT))
            if not self.verified and self.fails >= MEM_FAILS_TO_WARN and not self.status.get("patched"):
                # reads keep failing on a new version: say so, but keep trying (it may be a long character select)
                self.status.update(patched={"version": self.version, "label": version_label(self.version),
                                            "message": patch_message(self.version, trying=True), "trying": True})
            return None
        self.fails = 0
        self.status.update(running=True, error=None, read_at=time.strftime("%H:%M:%S"), patched=None, why=None)
        return b

    def _stash_uncut(self) -> list[dict]:
        """Uncut gems in stash tabs you've opened, counted like the bag's, with where the first one sits."""
        out = {}
        for iid, t in self.stash.items():
            for it in t["items"]:
                if not it.get("uncut"):
                    continue
                k = (it["uncut"], it.get("level"))
                if k not in out:
                    grid = it.get("grid")
                    # a special tab (the gem tab is 250 x 2) has its own layout, so no grid picture for it
                    special = bool(grid and grid[0] > 24)
                    out[k] = {"kind": k[0], "level": k[1], "count": 0, "where": "stash", "tab": iid, "gem_tab": special,
                              "pos": None if special else it.get("pos"), "grid": None if special else grid, "seen_at": t["seen_at"]}
                out[k]["count"] += 1
        return sorted(out.values(), key=lambda x: (x["kind"], x["level"] or 0))

    def _remember_stash(self, g):
        """Save gear from stash tabs the game has loaded. A tab you open again replaces what we saved."""
        try:
            found = g.stash_gear(GEAR_PATH)
        except MemError:
            return
        if not found:
            return
        now = time.strftime("%Y-%m-%d %H:%M")
        for iid, items in found.items():
            self.stash[str(iid)] = {"items": items, "seen_at": now}
        # drop saved tabs that are now empty, so the count only shows tabs with something in them
        self.stash = {k: v for k, v in self.stash.items() if v["items"]}
        try:
            STASH_PATH.parent.mkdir(exist_ok=True)
            STASH_PATH.write_text(json.dumps(self.stash), encoding="utf-8")
        except OSError:
            pass

    def check_stash(self) -> dict:
        """Read the stash right now, for the "Check now" button. Returns what's saved."""
        with self.lock:
            self.check(force=True)
        tabs = len(self.stash)
        gear = sum(1 for t in self.stash.values() for it in t["items"] if not it.get("uncut"))
        gems = sum(1 for t in self.stash.values() for it in t["items"] if it.get("uncut"))
        return {"tabs": tabs, "gear": gear, "gems": gems, "running": bool(self.status.get("running"))}

    def forget_stash(self):
        """Drop every saved tab, for when items moved and the saved copy is out of date."""
        self.stash = {}
        try:
            STASH_PATH.unlink(missing_ok=True)
        except OSError:
            pass

    def check(self, force: bool = False) -> bool:
        b = self.read()
        if not b:
            return False
        self.live = {**self._live, "read_at": self.status["read_at"]}
        sig = json.dumps([b.level, sorted(b.nodes), [(s.actives, s.supports) for s in b.skills], b.items,
                          self._live["uncut"], self._live["gem_levels"], self._live.get("gem_sockets"), self._live["bag_gear"], self._live.get("bag_gems")], sort_keys=True)
        if not force and sig == self.last_sig:
            return False
        first = self.last_sig is None
        self.last_sig = sig
        self.on_build(b, first)
        return True

    def loop(self):
        while True:
            if getattr(self, "paused", False):  # turned off in the app: read nothing until it's on again
                time.sleep(self.every)
                continue
            try:
                with self.lock:
                    self.check()
            except Exception as e:  # keep polling whatever one read does
                self.status["error"] = str(e)
            time.sleep(self.every)

    def pause(self, off: bool):
        """Stop or resume reading the game, without restarting Copilot."""
        self.paused = off
        if off:
            self.status.update(running=False, error="Live sync is off. Copilot uses your PoB saves instead")
        else:
            self.status.update(error=None)

    def start(self):
        if getattr(self, "started", False):
            return
        self.started = True
        threading.Thread(target=self.loop, daemon=True).start()


def _hint(error: str, broken: bool) -> str:
    return f"{error}. {FINDER_HINT}" if broken else error


def _alive(g: Game) -> bool:
    try:
        g.read(g.base, 8)
        return True
    except MemError:
        return False
