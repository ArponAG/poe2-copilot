"""Polls the running game's memory (poe2helper/memread.py) and hands the helper a Build
whenever your gems, supports, passives or gear change. Read-only, every 2 seconds.

It reopens the game when you restart it, and waits quietly while the game is closed or
on a loading screen. When a patch breaks the offsets, the status says so and the PoB2
sync keeps working as before.
"""

import json
import re
import threading
import time
from pathlib import Path

from .memread import Game, MemError
from .pob import Build, SkillGroup

# item paths of things you can wear (not gems, flasks, currency or quest items)
GEAR_PATH = re.compile(r"/(Armours|Weapons|Rings|Amulets|Belts)/")
FAILS_BEFORE_HINT = 30  # about a minute of failed reads with the game open
STASH_PATH = Path(__file__).resolve().parent.parent / "data" / "stash_seen.json"
FINDER_HINT = "Offsets may have moved after a patch. Put updated offsets in data/offsets.json."

# memread slot names -> Path of Building 2 slot names (what pob.parse_items gives)
POB_SLOTS = {"Weapon 1": "Weapon 1", "Offhand 1": "Weapon 2", "Weapon 2": "Weapon 1 Swap", "Offhand 2": "Weapon 2 Swap",
             "Helmet": "Helmet", "Body Armour": "Body Armour", "Gloves": "Gloves", "Boots": "Boots",
             "Amulet": "Amulet", "Ring 1": "Ring 1", "Ring 2": "Ring 2", "Belt": "Belt"}


def _item(it: dict) -> dict:
    mods = []
    for kind in ("implicit", "explicit", "enchant"):
        for m in it.get(kind, []):
            vals = "/".join(str(v) for v in m["values"])
            mods.append(f"{m['id']} {vals}".strip())
    base = it.get("base") or it["path"].rsplit("/", 1)[-1]
    return {"rarity": it.get("rarity", "Normal"), "name": base, "base": base, "mods": mods[:8]}


class MemSync:
    def __init__(self, on_build, character=lambda: "", class_name=lambda: "", tree=None, every: float = 2):
        self.on_build, self.character, self.class_name, self.tree, self.every = on_build, character, class_name, tree, every
        self.game = None
        self.last_sig = None
        self.status = {"running": False, "error": None, "read_at": None}
        self.live = {}  # what the Build can't hold: uncut gems in the bag, raw gear mods, unknown nodes
        self.fails = 0  # failed reads in a row while the game is open
        self.lock = threading.Lock()  # the poll thread and the "Check now" button share one reader
        try:
            self.stash = json.loads(STASH_PATH.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.stash = {}

    def read(self) -> Build | None:
        if self.game is None:
            try:
                self.game = Game()
            except MemError as e:
                self.status.update(running=False, error=_hint(str(e), "pattern" in str(e).lower()))
                return None
        g = self.game
        try:
            player = g.player()
            want = (self.character() or "").strip()
            if want and player["name"] != want:
                self.status.update(running=True, error=f"in game as {player['name']}, not {want}")
                return None
            b = Build(class_name=self.class_name() or "", level=player["level"])
            b.nodes = g.passives()
            start = self.tree.class_start(b.class_name) if self.tree and b.class_name else None
            if start and start not in b.nodes:
                b.nodes.append(start)
            gems = g.gems()
            b.skills = [SkillGroup([x["name"]], x["supports"]) for x in gems]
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
                "bag_gems": [{"name": it["base"], "kind": "support" if "/SupportGem" in it["path"] else "skill", "level": it.get("level")}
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
        except MemError as e:
            # loading screen, or the game closed: try again next time, reopen if it's gone
            if "isn't running" in str(e) or "can't open" in str(e) or not _alive(g):
                g.close()
                self.game = None
                self.fails = 0
                self.status.update(running=False, error=str(e))
                return None
            self.fails += 1
            self.status.update(error=_hint(str(e), self.fails >= FAILS_BEFORE_HINT))
            return None
        self.fails = 0
        self.status.update(running=True, error=None, read_at=time.strftime("%H:%M:%S"))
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
            try:
                with self.lock:
                    self.check()
            except Exception as e:  # keep polling whatever one read does
                self.status["error"] = str(e)
            time.sleep(self.every)

    def start(self):
        threading.Thread(target=self.loop, daemon=True).start()


def _hint(error: str, broken: bool) -> str:
    return f"{error}. {FINDER_HINT}" if broken else error


def _alive(g: Game) -> bool:
    try:
        g.read(g.base, 8)
        return True
    except MemError:
        return False
