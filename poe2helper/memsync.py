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
            uncut = {}
            for it in bag:
                if it["base"].startswith("Uncut"):
                    kind = "support" if "Support" in it["base"] else "spirit" if "Spirit" in it["base"] else "skill"
                    key = (kind, it["level"])
                    uncut[key] = uncut.get(key, 0) + 1
            self._live = {
                "uncut": [{"kind": k, "level": lv, "count": n} for (k, lv), n in sorted(uncut.items(), key=lambda x: (x[0][0], x[0][1] or 0))],
                "gear": {POB_SLOTS[s]: it for s, it in gear.items() if s in POB_SLOTS},
                "flasks": [x.get("base") for x in gear.get("Flasks", [])] if isinstance(gear.get("Flasks"), list) else [],
                # gear you carry but don't wear, for the "equip or sell" check (poe2helper/bagcheck.py)
                "bag_gear": [it for it in bag if GEAR_PATH.search(it["path"])],
                "gem_levels": {x["name"]: x["level"] for x in gems if x["level"]},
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

    def check(self, force: bool = False) -> bool:
        b = self.read()
        if not b:
            return False
        self.live = {**self._live, "read_at": self.status["read_at"]}
        sig = json.dumps([b.level, sorted(b.nodes), [(s.actives, s.supports) for s in b.skills], b.items,
                          self._live["uncut"], self._live["gem_levels"], self._live["bag_gear"]], sort_keys=True)
        if not force and sig == self.last_sig:
            return False
        first = self.last_sig is None
        self.last_sig = sig
        self.on_build(b, first)
        return True

    def loop(self):
        while True:
            try:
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
