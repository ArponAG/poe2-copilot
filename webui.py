"""Local web UI for the helper. Follows Client.txt and serves a page at http://localhost:8765

    python webui.py            only this PC can open it
    python webui.py --lan      phones and other PCs on your home network can open it too
    python webui.py --port 9000

Uses Python's built-in web server, nothing to install beyond requirements.txt.
"""

import argparse
import json
import os
import re
import shutil
import socket
import sys
import threading
import time
import webbrowser
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import requests
from dotenv import load_dotenv

from poe2helper.buildcheck import base_class, compare, guide_act_for_level, guide_build
from poe2helper import granted
from poe2helper.gap import act_gap
from poe2helper.guide import GUIDE_DIR, GuideError, ahead_setups, available_guides, guide_for_level, load_guide, stage_for, setup_act, with_ahead
from poe2helper.logparse import LevelUp, parse_line
from poe2helper import mobalytics
from poe2helper import gearscore
from poe2helper import guidecheck
from poe2helper.owned import Owned
from poe2helper.pob import TREE_PATH, PobError, Tree, decode_code, parse_build
from poe2helper.pobsync import PobSync
from poe2helper.memsync import MemSync
from poe2helper.advisor import next_actions, wishlist as gem_wishlist, tier_of, attr_warnings, tiers as gem_tier_data
from poe2helper.bagcheck import check as bag_check, weapon_dps
from poe2helper.actprep import act_prep
from poe2helper import trade
from poe2helper.progress import Progress
from poe2helper.treeview import tree_map, tree_view
from poe2helper.roadmap import roadmap
from poe2helper.history import History
from poe2helper import maxroll
from poe2helper.watcher import LogWatcher

ROOT = Path(__file__).parent
WEB = ROOT / "web"
DATA = Path(os.getenv("POE2_DATA_DIR") or ROOT / "data")  # POE2_DATA_DIR is for testing
UI_SETTINGS = DATA / "ui_settings.json"
LAST_BUILD = DATA / "last_build.json"
LAST_LIVE = DATA / "last_live.json"  # your gear and skills from the last game read, for when the game is closed
GUIDE_CHECKS = DATA / "guide_checks.json"
ICON_CACHE = DATA / "icon_cache"
ICON_BASE = "https://cdn.mobalytics.gg/assets/poe-2/images/game/"
ICON_PATH = re.compile(r"^(Art/[\w/ .'-]+\.(webp|png|avif)|classes/header/[a-z-]+\.jpg)$")
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".webp": "image/webp",
         ".png": "image/png", ".avif": "image/avif", ".jpg": "image/jpeg"}


class App:
    def __init__(self, log_path: Path, character: str, guide_name: str):
        self.lock = threading.RLock()
        self.character = character
        self.alerts = deque(maxlen=50)
        self.alert_id = 0
        self.tree = Tree()
        self.guide_status_cache = {}
        self.search_cache: dict = {}
        self.favs_cache: tuple[float, dict] = (0, {})
        self.update_lock = threading.Lock()
        try:
            self.guide_checks = json.loads(GUIDE_CHECKS.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.guide_checks = {}
        self.last_build = json.loads(LAST_BUILD.read_text(encoding="utf-8")) if LAST_BUILD.exists() else None
        try:
            ui = json.loads(UI_SETTINGS.read_text(encoding="utf-8"))
            self.stage_pick = ui.get("stage")
            self.setup_picks_all = ui.get("setups") or {}  # {guide folder: {act: the guide setup you follow}}
        except (OSError, ValueError, AttributeError):
            self.stage_pick, self.setup_picks_all = None, {}
        self.owned = Owned(DATA / "owned.json", character)
        self.watcher = LogWatcher(log_path, DATA / "state.json", character, on_event=self.on_event)
        self.history = History(log_path, character)
        self.history_lock = threading.Lock()
        self.watcher.run(follow=False)  # catch up, no alerts for old lines
        self.use_guide(guide_name)
        threading.Thread(target=self.watcher.run, kwargs={"follow": True}, daemon=True).start()
        self.pobsync = PobSync(self.on_pob_file, want_class=lambda: self.watcher.state.get("class") or "",
                               last_mtime=(self.last_build or {}).get("source_mtime", 0))
        self.pobsync.check()  # pick up a save made while the helper was off
        self.pobsync.start()
        # live sync from the running game's memory (read-only), every 2 seconds
        self.memsync = MemSync(self.on_mem_build, character=lambda: self.character,
                               class_name=lambda: self.watcher.state.get("class") or "", tree=self.tree,
                               level=lambda: self.watcher.state.get("level") or 0, log_path=log_path)
        self.memsync.on_character = self.switch_character
        if memory_sync_on():
            self.memsync.start()
        else:
            self.memsync.status.update(error="Live sync is off. Copilot uses your PoB saves instead")
        if os.getenv("POE2_GUIDE_UPDATES", "1").strip() != "0":
            threading.Thread(target=self._update_loop, daemon=True).start()
        # the installed app keeps itself up to date from GitHub releases (poe2helper/selfupdate.py)
        from poe2helper.selfupdate import Updater
        self.updater = Updater(ROOT, DATA)
        self.updater.start()

    def switch_character(self, name: str) -> bool:
        """You're playing another character than the saved one: follow it. A name in .env stays."""
        if os.getenv("POE2_CHARACTER", "").strip():
            return False
        from poe2helper.firstrun import save_character
        from poe2helper.watcher import _read_tail
        with self.lock:
            self.character = name
            w = self.watcher
            w.character = name
            keep = {k: w.state[k] for k in ("log_offset", "area_id", "area_level", "act", "zone", "entered_at") if k in w.state}
            w.state = {**keep, "character": name}
            for line in _read_tail(w.log_path):  # the new character's level and class from the log
                ev = parse_line(line)
                if isinstance(ev, LevelUp) and ev.name == name:
                    w.state.update({"class": ev.cls, "level": ev.level, "last_level_up": {"level": ev.level, "time": ev.time}})
            self.owned = Owned(DATA / "owned.json", name)
            self.history = History(w.log_path, name)
            self.use_guide(self.guide_name)
        save_character(DATA, name)
        self.add_alert("info", f"Following {name}, the character you're playing")
        return True

    # ---- guide and progress ------------------------------------------
    def use_guide(self, name: str):
        guide = load_guide(name)
        with self.lock:
            self.guide_name, self.guide = name, guide
            self.guide_loaded = time.time()  # the page reloads the guide when this changes
            self.progress = Progress(guide, name, self.character, DATA / "progress.json")
            # a "cut this gem" step is done once you own the gem
            self.progress.extra_done = self.step_done_by_itself
            # a step for another ascendancy's node isn't yours (an Assassin following an Infiltrator guide)
            self.progress.other = lambda st: bool(st.get("kind") == "ascendancy" and st.get("node")
                                                  and granted.other_ascendancy(node=st["node"]))
            self.update_ascendancy()
            self.progress.sync(self.watcher.state)
            self.progress.save()
        DATA.mkdir(exist_ok=True)
        try:
            cur = json.loads(UI_SETTINGS.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            cur = {}
        UI_SETTINGS.write_text(json.dumps({**cur, "guide": name}), encoding="utf-8")
        # the build check compares with the guide you follow, so compare the last build again
        mine = getattr(self, "last_mine", None)
        if mine is not None:
            try:
                self.use_build(mine, None, source=(self.last_build or {}).get("source") or "Game",
                               source_mtime=(self.last_build or {}).get("source_mtime", 0))
            except GuideError:
                pass

    def update_ascendancy(self) -> dict:
        """Your ascendancy from the game (the log and memory name it as the class, "Assassin") against the guide's."""
        cls = self.watcher.state.get("class") or (self.last_build or {}).get("class") or ""
        mine = cls if cls and base_class(cls).lower() != cls.lower() else ""
        granted.MINE["ascendancy"] = mine
        theirs = self.guide["guide"].get("ascendancy") or ""
        return {"mine": mine, "guide": theirs, "mismatch": bool(mine and theirs and mine.lower() != theirs.lower())}

    def step_done_by_itself(self, step: dict) -> bool:
        """A step the game shows done: you own its gem, both daggers are at least the base it names,
        or you hold an ascendancy node for the first ascendancy."""
        if step.get("gem"):
            from poe2helper.granted import node_taken
            in_bag = {g["name"] for g in ((self.memsync.live or {}).get("bag_gems") or [])}  # cut, not socketed yet
            return step["gem"] in self.owned.gems or step["gem"] in in_bag or node_taken(step["gem"], self.owned.nodes, self.tree)
        if step.get("kind") == "ascendancy" and "first" in step.get("text", "").lower():
            return any(self.tree.is_ascendancy(n) for n in self.owned.nodes)
        if step.get("kind") == "gear":
            bases = self.guide.get("dagger_bases") or []
            named = [b for b in bases if b["base"].lower() in step.get("text", "").lower()]
            live = self.memsync.live if self.memsync.status.get("running") else {}
            worn = [(live.get("gear") or {}).get(s) for s in ("Weapon 1", "Weapon 2")]
            if named and all(worn):
                from poe2helper.bagcheck import _base_ok
                return all(_base_ok(w, bases, named[0]["level"]) for w in worn)
        return False

    def gear_priorities(self, act: int) -> list:
        """What to look for on each slot: the author's list for this act (or the newest earlier act
        that has one), else the guide-wide list in assets.json."""
        for a in sorted((a for a in self.guide.get("acts", []) if a["act"] <= (act or 1)), key=lambda a: -a["act"]):
            sec = a.get("sections") or {}
            slots = None if sec.get("draft") else (sec.get("gear") or {}).get("slots")
            if slots:
                return [{"slot": x["slot"], "note": x.get("note", ""), "stats": x["stats"]} for x in slots]
        return (self.guide_data().get("assets") or {}).get("gear_priorities") or []

    def guide_data(self) -> dict:
        folder = GUIDE_DIR / self.guide_name
        read = lambda f: json.loads((folder / f).read_text(encoding="utf-8")) if (folder / f).exists() else None
        assets = read("assets.json") or {}
        # gems the guide has no picture for (new or renamed): the bundled icons, else poe2db's art from gem_ids.json
        from poe2helper import gamedata
        try:
            old_icons = json.loads((ROOT / "poe2helper" / "gem_ids.json").read_text(encoding="utf-8")).get("icons", {})
        except (OSError, ValueError):
            old_icons = {}
        icon_for = lambda n: gamedata.icon(n) or old_icons.get(n)
        skills, sups = assets.setdefault("skills", {}), assets.setdefault("supports", {})
        # every skill the guide has, had, or that you own (a gem the author dropped still needs its picture)
        names = {g["skill"] for a in self.guide.get("acts", []) for g in a.get("gems", [])}
        names |= set(skills) | set(self.owned.gems) | {s.get("gem") for a in self.guide.get("acts", []) for s in a.get("steps", []) if s.get("gem")}
        # and every skill the game lists, so item skills like Release Toxins get their picture too
        live = self.memsync.live or self.live_view() or {}
        names |= set(live.get("gem_from") or {}) | set(live.get("gem_order") or [])
        names.discard(None)
        for name in names:
            art = skills.setdefault(name, {})
            if not art.get("icon") and icon_for(name):
                art["icon"] = icon_for(name)
            if not art.get("gem_icon") and icon_for(name):
                art["gem_icon"] = icon_for(name)
        sup_names = {s for a in self.guide.get("acts", []) for g in a.get("gems", []) for s in g.get("supports", [])}
        sup_names |= {sp for v in (live.get("gem_supports") or {}).values() for sp in v}  # supports you have socketed
        for name in sup_names:
            if not sups.get(name) and icon_for(name):
                sups[name] = icon_for(name)
        # what each gem is (type, tags, a short line), so pages know it with the game closed
        info = assets.setdefault("gem_info", {})
        for name in names | sup_names:
            s = gamedata.skill(name)
            if s:
                info[name] = {k: s[k] for k in ("kind", "type", "tags", "desc", "supports", "weapons") if s.get(k)}
        # every skill and support Copilot knows, name -> icon: the page falls back to it for anything the guide lacks
        icons = {n: v["icon"] for n, v in gamedata.data().get("skills", {}).items() if v.get("icon")}
        return {"folder": self.guide_name, "steps": self.guide, "assets": assets, "tree": read("tree.json"), "icons": icons}

    def add_alert(self, kind: str, text: str):
        self.alert_id += 1
        self.alerts.append({"id": self.alert_id, "time": time.strftime("%H:%M"), "kind": kind, "text": text})

    def on_event(self, event, state):
        with self.lock:
            for kind, text in self.progress.on_event(event, state):
                self.add_alert(kind, text)
            if isinstance(event, LevelUp) and event.name == self.character:
                nxt = self.gap()["tree"]["next"]
                if nxt and self.owned.nodes:
                    self.add_alert("info", f"Passive point: take {nxt[0]['name']}")

    # ---- the stage every page shows: an act, or an endgame stage as act 7, 8...
    END_ACT = 7

    def end_stages(self) -> list[dict]:
        e = self.guide.get("endgame") or {}
        return [{**x, "act": self.END_ACT + i, "zones": [], "steps": [], "endgame": True}
                for i, x in enumerate(e.get("stages") or ([e] if e.get("gems") else []))]

    def auto_stage(self) -> int:
        """Your act, or the first endgame stage once the campaign is done."""
        try:
            # a party can take you to a friend's endgame hideout early, so your own level must reach the last act too
            last_lo = (self.guide["acts"][-1].get("level_range") or [None])[0] or 60
            level = self.watcher.state.get("level") or 0
            if self.end_stages() and level >= last_lo and self.history.reached_endgame():
                return self.END_ACT
        except Exception:
            pass
        return self.progress.act or 1

    def stage(self) -> int:
        pick = getattr(self, "stage_pick", None)
        last = self.END_ACT + len(self.end_stages()) - 1
        return pick if pick and 1 <= pick <= last else self.auto_stage()

    def _save_ui(self):
        try:
            cur = json.loads(UI_SETTINGS.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            cur = {}
        cur["stage"] = self.stage_pick
        cur["setups"] = self.setup_picks_all
        UI_SETTINGS.write_text(json.dumps(cur), encoding="utf-8")

    def set_stage(self, act: int | None):
        self.stage_pick = act or None
        self._save_ui()

    def setup_picks(self) -> dict:
        """The guide setups you chose to follow in this guide, by act ("1": "Level 1 - 22 (Maces)")."""
        return (getattr(self, "setup_picks_all", None) or {}).get(self.guide_name) or {}

    def set_setup(self, act: int, title: str | None):
        """Follow one of the guide's setups for an act; None goes back to picking by your level."""
        picks = dict(self.setup_picks())
        if title:
            picks[str(act)] = title
        else:
            picks.pop(str(act), None)
        self.setup_picks_all = {**(getattr(self, "setup_picks_all", None) or {}), self.guide_name: picks}
        self._save_ui()

    def stage_setups(self) -> dict:
        """The act setups Copilot follows instead of the act's own, by act: your picks, and for the act
        you're in, the stage your level is in."""
        level, game_act = self.watcher.state.get("level"), self.progress.act_data()["act"]
        picks, out = self.setup_picks(), {}
        for a in self.guide.get("acts", []):
            st = stage_for(self.guide, a["act"], level if a["act"] == game_act else None, picks.get(str(a["act"])))
            if st:
                out[str(a["act"])] = {"title": st["title"].strip(), "level_range": st.get("level_range"),
                                      "picked": str(a["act"]) in picks}
        return out

    # ---- the in-game GameHelper plugin: which version talks to us, and the newest one on GitHub
    def plugin_seen(self, version: str) -> None:
        self.plugin_version = re.sub(r"[^\d.]", "", version)[:20] or "1.0.0"
        self.plugin_at = time.time()
        if time.time() - getattr(self, "plugin_checked", 0) > 6 * 3600:
            self.plugin_checked = time.time()
            threading.Thread(target=self._plugin_release, daemon=True).start()

    def _plugin_release(self) -> None:
        try:
            r = requests.get("https://api.github.com/repos/ArponAG/poe2-copilot/releases?per_page=20", timeout=20,
                             headers={"User-Agent": "poe2-copilot", "Accept": "application/vnd.github+json"})
            r.raise_for_status()
            rel = next((x for x in r.json() if not x.get("draft") and (x.get("tag_name") or "").startswith("plugin-v")), None)
            if rel:
                self.plugin_latest = {"version": rel["tag_name"].removeprefix("plugin-v"), "url": rel.get("html_url")}
        except Exception:
            self.plugin_checked = time.time() - 5 * 3600  # try again in an hour

    def plugin_info(self) -> dict | None:
        """{version, latest, url, update} once the plugin has talked to Copilot in the last day, else None."""
        v = getattr(self, "plugin_version", None)
        if not v or time.time() - getattr(self, "plugin_at", 0) > 86400:
            return None
        lt = getattr(self, "plugin_latest", None) or {}
        num = lambda s: tuple(int(x) for x in re.findall(r"\d+", s or "")[:3]) or (0,)
        return {"version": v, "latest": lt.get("version"), "url": lt.get("url"),
                "update": bool(lt.get("version")) and num(lt["version"]) > num(v)}

    def sup_tiers(self) -> dict:
        """{support: lowest uncut support gem level it's cut from} for every support in the guide."""
        names = {sp for a in self.guide.get("acts", []) for g in a.get("gems") or [] for sp in g.get("supports") or []}
        return {n: t for n in sorted(names) if (t := tier_of(n, "support"))}

    def gem_tiers(self) -> dict:
        """{skill or spirit gem: lowest uncut gem level it's cut from} for every gem in the guide."""
        names = {g["skill"] for a in self.guide.get("acts", []) for g in a.get("gems") or [] if g.get("skill")}
        spirit = gem_tier_data().get("spirit") or {}
        return {n: {"tier": t, "kind": "spirit" if n in spirit else "skill"} for n in sorted(names) if (t := tier_of(n, "skill"))}

    def phys_build(self) -> bool:
        """The guide's main attacks use Brutality, which turns off their elemental damage, so a weapon's
        elemental damage does nothing for them."""
        try:
            lg, act = self.level_guide(), self.stage()
            gems = next((a.get("gems") or [] for a in lg.get("acts", []) if a.get("act") == act), [])
        except Exception:
            return False
        hits = sum(1 for g in gems if any(str(s).startswith("Brutality") for s in g.get("supports") or []))
        return hits >= 2

    def level_guide(self, act: int | None = None) -> dict:
        """The guide as it applies at your level: an act's earlier stage while you're still in its levels.
        An endgame stage comes as one more act at the end."""
        act = act or self.stage()
        if act >= self.END_ACT:
            return {**self.guide, "acts": self.guide["acts"] + self.end_stages()}
        ga, level = self.progress.act_data()["act"], self.watcher.state.get("level")
        lg = guide_for_level(self.guide, ga, level, self.setup_picks())
        return with_ahead(lg, ga, self.ahead(lg))

    def ahead(self, lg: dict | None = None) -> dict:
        """Skills you've set up the way a later act wants, so they count as ahead, not wrong."""
        ga, level = self.progress.act_data()["act"], self.watcher.state.get("level")
        lg = lg or guide_for_level(self.guide, ga, level, self.setup_picks())
        live = self.memsync.live if self.memsync.status.get("running") else {}
        socketed = dict((live or {}).get("gem_supports") or {})
        if not socketed:
            for k in self.owned.supports:
                sk, _, sp = k.partition("/")
                socketed.setdefault(sk, []).append(sp)
        return ahead_setups(lg, ga, level, socketed)

    def gap(self, act: int | None = None) -> dict:
        with self.lock:
            return act_gap(self.level_guide(act), GUIDE_DIR / self.guide_name, act or self.stage(),
                           self.owned, self.tree, lambda sid: self.progress.status(
                               next(s for s in self.progress.steps if s["id"] == sid)))

    def set_owned(self, kind: str, key, owned: bool):
        with self.lock:
            self.owned.set(kind, key, owned)

    def step_json(self, step, status):
        p = self.progress
        out = {"id": step["id"], "act": step["act"], "kind": step["kind"], "text": step["text"],
               "status": status, "when": p.when(step), "auto": "min_level" in step}
        if status == "other":
            out["other_asc"] = granted.other_ascendancy(node=step.get("node", ""))
        for k in ("gem", "trigger", "before_zone", "min_level", "short"):
            if k in step:
                out[k] = step[k]
        # an older auto step says "Get Shrapnel Trap": only an item gives it, so say which
        if step.get("gem"):
            from poe2helper import gamedata
            txt = gamedata.step_text(step["gem"], out["text"])
            if txt != out["text"]:
                out["text"], out["short"] = txt, txt.split(" to get ")[0]
        return out

    # with the game closed, what stays true until you play again: your gear and skills. Not the bag or stash.
    OFFLINE_KEYS = ("gear", "gem_from", "gem_order", "gem_supports", "gem_sockets", "gem_levels", "attributes", "resistances", "stats")

    def live_view(self) -> dict:
        live = self.memsync.live or {}
        keep = {k: live[k] for k in self.OFFLINE_KEYS if k in live}
        if self.memsync.status.get("running"):
            if keep and keep != getattr(self, "_last_live_saved", None):  # remembered for when the game is closed
                self._last_live_saved = keep
                try:
                    LAST_LIVE.write_text(json.dumps({**keep, "read_at": live.get("read_at"),
                                                     "day": time.strftime("%Y-%m-%d")}), encoding="utf-8")
                except OSError:
                    pass
            return live
        if not keep:
            try:
                saved = json.loads(LAST_LIVE.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return {}
            keep, read = {k: saved[k] for k in self.OFFLINE_KEYS if k in saved}, f"{saved.get('day', '')} {saved.get('read_at') or ''}".strip()
        else:
            read = live.get("read_at")
        return {**keep, "offline": True, "last_read": read} if keep else {}

    def skill_sources(self) -> dict:
        """{skill: {"from": "spirit" | "ascendancy" | "item", "what": node or item name}} for skills that
        aren't a plain skill gem, so the Skills page can mark them."""
        from poe2helper import gamedata
        from poe2helper.advisor import tiers
        from poe2helper.granted import granted_by
        live = self.memsync.live or self.live_view() or {}  # the game now, else your last game read
        gear = live.get("gear") or (self.last_build or {}).get("items") or {}  # else your last saved build
        # your gems, the guide's, and every skill the game lists (item skills like Release Toxins included)
        names = set(self.owned.gems) | {g["skill"] for a in self.guide.get("acts", []) for g in a.get("gems", [])} \
            | set(live.get("gem_from") or {})
        spirit = set(tiers().get("spirit", {}))
        out = {}
        for nm in names:
            # the bundled data first, the game read second
            info, src = granted_by(nm) or gamedata.ascendancy(nm), (live.get("gem_from") or {}).get(nm)
            from_item = gamedata.item_source(nm)
            if info or src == "ascendancy":
                out[nm] = {"from": "ascendancy", "what": (info or {}).get("node")}
            elif from_item or src == "item":
                # the worn item that shows "Grants Skill: <name>", if you wear one
                key = "ImplicitDisplay" + nm.replace(" ", "").replace("'", "")
                worn = next((it.get("base") for it in gear.values() if any(key in (m.get("id") or "") for m in it.get("implicit") or [])), None)
                worn = worn or next((it.get("base") for it in gear.values() if it.get("base") in (from_item or {}).get("items", [])), None)
                if worn:
                    out[nm] = {"from": "item", "what": worn, "worn": True}
                elif from_item:
                    out[nm] = {"from": "item", "what": from_item["what"], "label": gamedata.item_label(from_item),
                               "items": from_item["items"][:8], "worn": False}
                else:
                    out[nm] = {"from": "item", "what": (gear.get("Weapon 1 Swap") or {}).get("base")}
            elif nm in spirit or gamedata.is_spirit(nm):
                out[nm] = {"from": "spirit"}
        return out

    def state(self) -> dict:
        with self.lock:
            asc = self.update_ascendancy()
            st, p = dict(self.watcher.state), self.progress
            act = p.act_data()
            level, area_level = st.get("level"), st.get("area_level")
            # towns and hideouts have no monsters, so being under their level means nothing
            aid = st.get("area_id") or ""
            safe = aid.endswith("_town") or aid.startswith("Hideout") or p.zones.get(aid, {}).get("town", False)
            out = {
                "character": self.character,
                "class": st.get("class"),
                "portrait": portrait_for(st.get("class")),
                "ascendancy": asc,
                "skill_sources": self.skill_sources(),
                "app_update": {k: self.updater.state.get(k) for k in ("status", "current", "latest")} if self.updater.enabled else None,
                "plugin": self.plugin_info(),
                # the act's earlier setup the advice follows at your level ("lvl 1-5"), if any
                "early_setup": (lambda e: e and {"title": e["title"].strip(), "level_range": e["level_range"]})(
                    stage_for(self.guide, act["act"], level, self.setup_picks().get(str(act["act"])))),
                # every act whose setup comes from another of the guide's tabs, and the ones you picked
                "stage_setups": self.stage_setups(),
                # the uncut support gem level each of the guide's supports is cut from
                "sup_tiers": self.sup_tiers(),
                "gem_tiers": self.gem_tiers(),
                # skills already on a later act's setup: {act: the setup act they replace, skills: {...}}
                "ahead": {"act": setup_act(self.guide, act["act"])["act"], "skills": self.ahead()},
                "setup_picks": self.setup_picks(),
                "level": level,
                "zone": st.get("zone"),
                "area_id": st.get("area_id"),
                "area_level": area_level,
                "area_act": st.get("act"),
                "level_gap": (level - area_level) if level and area_level and not safe else None,
                # the stage every page shows (picked at the top right, or your progress); game_act is the act you're in
                "act": self.stage(),
                "game_act": act["act"],
                "stage_auto": self.auto_stage(),
                "stage_pick": getattr(self, "stage_pick", None),
                "next": [self.step_json(s, stt) for s, stt in p.next_steps(6)],
                "act_steps": [self.step_json(s, stt) for s, stt in p.act_steps()],
                "visited": sorted(p.visited),
                "alerts": list(self.alerts),
                "guide_folder": self.guide_name,
                # changes when the author updates the guide and when the helper rewrites its files
                "guide_version": f'{self.guide["guide"].get("guide_updated_at")}|{self.guide_loaded:.0f}',
                "guides": available_guides(),
                "build": self.build_summary(),
                "gap": self.gap(),
                "owned": self.owned.as_json(),
                "sync": self.sync_status(),
                "live_sync_on": memory_sync_on(),
                "live": self.live_view(),
            }
            try:
                lg = self.level_guide(out["act"])
                out["actions"] = next_actions(lg, out["act"], self.owned, out["gap"], out["live"], out, self.tree)
                out["gem_wishlist"] = gem_wishlist(lg, out["act"], self.owned, out["gap"], out["live"] or {})
                # gems your Strength, Dexterity or Intelligence can't hold, now or at the guide's level
                out["gem_attrs"] = attr_warnings(lg, out["act"], out["live"] or {})
            except Exception as e:  # the advisor must never break the page
                out["actions"] = []
                out["actions_error"] = str(e)
            # what later acts ask for that you can already do, and a preview of the next act once yours is done
            try:
                ga = act["act"]
                gd = GUIDE_DIR / self.guide_name
                af = gd / "assets.json"
                orders = {x.get("act"): x.get("gem_order") or [] for x in
                          (json.loads(af.read_text(encoding="utf-8")).get("acts") or [])} if af.exists() else {}
                out["act_prep"] = act_prep(self.level_guide(ga), ga, self.owned, out["live"] or {}, level,
                                           p.act_steps(), p.status, self.tree, orders, gd) if ga < self.END_ACT else None
            except Exception as e:
                out["act_prep"], out["act_prep_error"] = None, str(e)
            # gear in your bag: equip, identify, wait or sell; equips and identifies join "Do this next"
            try:
                live = out["live"] or {}
                out["bag_check"] = bag_check(live.get("bag_gear") or [], live.get("gear") or {},
                                             self.gear_priorities(out["act"]),
                                             self.guide.get("dagger_bases") or [], level or 1)
            except Exception as e:
                out["bag_check"], out["bag_check_error"] = [], str(e)
            # gear in stash tabs you've opened: only the pieces worth wearing
            try:
                rows = bag_check(live.get("stash_gear") or [], live.get("gear") or {},
                                 self.gear_priorities(out["act"]),
                                 self.guide.get("dagger_bases") or [], level or 1)
                src = {(x.get("path"), x.get("base")): x for x in live.get("stash_gear") or []}
                for r in rows:
                    x = src.get((r.get("path"), r.get("base"))) or {}
                    r["tab"], r["seen_at"], r["where"] = x.get("tab"), x.get("seen_at"), "stash"
                    if r["verdict"] == "equip":
                        r["title"] = r["title"].replace("Equip the ", "Get the ", 1) + " from your stash"
                out["stash_check"] = [r for r in rows if r["verdict"] in ("equip", "wait")]
                out["stash_seen"] = len({x.get("tab") for x in live.get("stash_gear") or []})
            except Exception as e:
                out["stash_check"], out["stash_check_error"] = [], str(e)
            bag_acts = [{"id": f"bag-{i}", "kind": "gear", "title": r["title"], "detail": r["detail"], "pos": r.get("pos"), "grid": r.get("grid"),
                         "icon": {"type": "item", "slot": r["slot"]}, "slot": r["slot"], "bag": True, "unsure": False}
                        for i, r in enumerate(out["bag_check"]) if r["verdict"] in ("equip", "identify")][:3]
            # an upgrade in the stash joins too, unless the bag already has one for that slot
            bag_slots = {a["slot"] for a in bag_acts}
            bag_acts += [{"id": f"stash-{i}", "kind": "gear", "title": r["title"], "detail": r["detail"], "seen_at": r.get("seen_at"),
                          "pos": r.get("pos"), "grid": r.get("grid"),
                          "icon": {"type": "item", "slot": r["slot"]}, "slot": r["slot"], "stash": True, "unsure": False}
                         for i, r in enumerate(out.get("stash_check") or []) if r["verdict"] == "equip" and r["slot"] not in bag_slots][:2]
            if bag_acts:
                at = next((i for i, a in enumerate(out["actions"]) if a["kind"] == "gear"), len(out["actions"]))
                out["actions"][at:at] = bag_acts
            return out

    def build_summary(self):
        b = self.last_build
        if not b:
            return None
        r = b["report"]
        return {
            "saved_at": b["saved_at"],
            "level": r["mine"]["level"],
            "label": r["label"],
            "missing_skills": [s["skill"] for s in r["skills"] if not s["have"]],
            "missing_supports": [{"skill": s["skill"], "supports": s["missing_supports"]}
                                 for s in r["skills"] if s["have"] and s["missing_supports"]],
            "have_skills": [s["skill"] for s in r["skills"] if s["have"]],
            "tree_have": r["tree"]["have"],
            "tree_total": r["tree"]["guide_points"],
            "next_points": r["tree"]["next"],
            "ascendancy_missing": r["ascendancy_missing"],
            "items": b.get("items", {}),
        }

    # ---- build check -------------------------------------------------
    def check_build(self, body: dict) -> dict:
        mine = parse_build(decode_code(body.get("code", "")))
        if body.get("guide_code", "").strip():
            target = parse_build(decode_code(body["guide_code"]))
            report = compare(mine, target, "the second PoB code", self.tree)
            report["items"] = mine.items
            return report
        act = int(body["act"]) if str(body.get("act", "")).isdigit() else None
        return self.use_build(mine, act, source="code")

    def use_build(self, mine, act=None, source="code", source_mtime=0) -> dict:
        """Compare a build of mine with the guide and remember what I own."""
        self.last_mine = mine
        if act is None:  # the act you're in, like every other page; your level decides only when the zone doesn't say
            here = self.watcher.state.get("act")
            act = here if here in {a["act"] for a in self.guide.get("acts", [])} else None
        target, label, act = guide_build(self.guide_name, act, mine.level, self.tree)
        report = compare(mine, target, label, self.tree)
        report["items"] = mine.items
        report["act"], report["source"] = act, source
        with self.lock:
            self.owned.from_build(mine)
            self.last_build = {"saved_at": time.strftime("%Y-%m-%d %H:%M"), "act": act, "report": report,
                               "nodes": mine.nodes, "items": mine.items, "class": mine.class_name,
                               "source": source, "source_mtime": source_mtime}
            DATA.mkdir(exist_ok=True)
            LAST_BUILD.write_text(json.dumps(self.last_build), encoding="utf-8")
        return report

    def on_pob_file(self, build, file, mtime):
        first = not self.last_build
        self.use_build(build, None, source=f"PoB2: {file.stem}", source_mtime=mtime)
        if not first:
            self.add_alert("sync", f"Synced from PoB2 ({file.stem}, level {build.level or '?'})")

    def on_mem_build(self, build, first):
        """A change read from the game. Alert what's new, then use it like a PoB2 save."""
        with self.lock:
            before_gems, before_sup, before_nodes = set(self.owned.gems), set(self.owned.supports), set(self.owned.nodes)
        self.use_build(build, None, source="Game")
        if first:
            self.add_alert("sync", f"Reading your character live from the game (level {build.level})")
            return
        with self.lock:
            news = [f"gem {g}" for g in sorted(self.owned.gems - before_gems)]
            news += [f"support {s.replace('/', ' on ')}" for s in sorted(self.owned.supports - before_sup)]
            cls = build.class_name or self.watcher.state.get("class") or ""
            news += [f"passive {self.tree.name(n, cls)}" for n in sorted(self.owned.nodes - before_nodes)]
        if news:
            self.add_alert("sync", "Got " + ", ".join(news))

    def sync_status(self) -> dict:
        st = dict(self.pobsync.status)
        st["game"] = dict(self.memsync.status)
        st["game"]["admin"] = is_admin()  # error 5 with admin False: the game runs as administrator, Copilot doesn't
        st["game"]["can_restart"] = bool(getattr(sys, "frozen", False))
        b = self.last_build or {}
        st.update(source=b.get("source"), saved_at=b.get("saved_at"))
        return st

    def ascendancy(self) -> dict:
        g = self.guide["guide"]
        asc = g.get("ascendancy", "")
        info = self.guide.get("ascendancy", {})
        nodes = []
        # the author's reason for each pick, from the newest act's tree text that mentions it
        why = {}
        for a in sorted(self.guide.get("acts", []), key=lambda a: a["act"]):
            for r in ((a.get("sections") or {}).get("tree") or {}).get("ascendancy") or []:
                why[r["name"]] = r["why"]
        for nid, n in self.tree.nodes.items():
            if n.get("ascendancy") == asc and (n.get("notable") or n.get("keystone")):
                nodes.append({"id": nid, "name": n["name"], "icon": n.get("icon"), "stats": n.get("stats", []),
                              "taken": nid in self.owned.nodes,
                              "pick": info.get("order", []).index(n["name"]) + 1 if n["name"] in info.get("order", []) else None,
                              "candidate": n["name"] in info.get("candidates", []), "why": why.get(n["name"])})
        nodes.sort(key=lambda x: (x["pick"] is None, x["pick"] or 0, not x["candidate"], x["name"]))
        banner = f"classes/header/{g.get('class', '').lower()}-{asc.lower().replace(' ', '-')}.jpg" if asc else None
        return {"class": g.get("class"), "ascendancy": asc, "banner": banner, "nodes": nodes,
                "note": info.get("note"), "quest_rewards": self.guide.get("quest_rewards", [])}

    # ---- guide re-pull (data copied with the bookmark) -----------------
    def guide_import(self, raw) -> dict:
        # a Mobalytics or Maxroll link is fetched; anything else is the Mobalytics bookmark's JSON
        text = raw.strip() if isinstance(raw, str) else ""
        if text and not text.startswith("{"):
            if "mobalytics" in text:
                payload = mobalytics.fetch(text)
                new = mobalytics.parse(payload)
            else:
                payload = maxroll.fetch(text)
                new = maxroll.parse(payload)
        else:
            payload = json.loads(raw) if isinstance(raw, str) else raw
            new = mobalytics.parse(payload)
        # a guide Copilot can't find any acts in would break every page: say so instead of saving it
        if not new.get("acts"):
            raise ValueError("Copilot couldn't find any acts or levels in this guide, so it can't follow it yet. "
                             "Try another guide, or report the link so it can be supported.")
        target = None
        for name in available_guides():
            try:
                if load_guide(name)["guide"].get("url") == new["url"]:
                    target = name
                    break
            except GuideError:
                continue
        target = target or re.sub(r"[^a-z0-9-]+", "-", new["slug"].lower()).strip("-")[:60] or "guide"
        self.pending_import = {"folder": target, "new": new, "payload": payload}
        d = mobalytics.diff(GUIDE_DIR / target, new)
        d["folder"] = target
        return d

    def guide_import_apply(self, use: bool = True) -> dict:
        p = getattr(self, "pending_import", None)
        if not p:
            raise ValueError("Paste the guide data first.")
        mobalytics.apply(GUIDE_DIR / p["folder"], p["new"], p["payload"])
        self.pending_import = None
        if use or p["folder"] == self.guide_name:
            self.use_guide(p["folder"])
        return {"ok": True, "folder": p["folder"]}

    def history_json(self) -> dict:
        with self.history_lock:
            points = self.history.points()
            heard, anyone = self.history.speakers()
        acts = [{"act": a["act"], "levels": a.get("level_range"), "title": a.get("title")} for a in self.guide.get("acts", [])]
        return {"points": points, "acts": acts, "character": self.history.character, "heard": heard, "heard_any": anyone}

    def roadmap_json(self) -> dict:
        path = GUIDE_DIR / self.guide_name / "tree.json"
        tree_guide = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        with self.lock:
            level = self.watcher.state.get("level")
            act = min(self.stage(), self.guide["acts"][-1]["act"])
            return roadmap(self.guide, tree_guide, self.progress, self.owned, self.tree,
                           self.guide["guide"].get("class", ""), level, act)

    def tree_json(self, act: int | None) -> dict:
        if act is None:
            act = self.stage()
        act = min(act, self.guide["acts"][-1]["act"])  # the endgame uses the last act's tree
        # your class from the game (it names the ascendancy once you have one), the guide's until then
        game = self.watcher.state.get("class") or (self.last_build or {}).get("class") or ""
        cls = base_class(game) if game else self.guide["guide"].get("class", "")
        mine = sorted(self.owned.nodes)
        asc = self.update_ascendancy()
        out = tree_view(self.tree, TREE_PATH, GUIDE_DIR / self.guide_name / "tree.json", act, cls, mine,
                        asc["mine"] or (asc["guide"] if cls == self.guide["guide"].get("class", "") else ""))
        out["asc_own"] = asc["mine"]
        return out

    def skills_overlay_json(self) -> dict:
        """Small read-only view for the in-game skills panel (GameHelper2 Copilot plugin): what to fix in your
        skills and supports. "marks" says what to draw on each skill's row (by socket), "groups" is the same
        advice as short lines for a list."""
        st = self.state()
        live = st.get("live") or {}
        tiers = st.get("sup_tiers") or {}
        socketed = live.get("gem_supports") or {}
        sockets = live.get("gem_sockets") or {}
        bag = {g["name"] for g in live.get("bag_gems") or [] if g.get("kind") == "support"}

        def where_sup(name):
            if not name:
                return None
            if name in bag:
                return "in bag"
            t = tiers.get(name) or tier_of(name, "support")
            return f"Lv {t}+ uncut" if t else None

        def where_uncut(a):
            lv, w = a.get("gem_level"), a.get("gem_where")
            if not lv:
                return None
            return f"Lv {lv} uncut" + (f" in {w}" if w else "")

        groups, done, marks = {}, set(), {}

        def mark(skill):
            return marks.setdefault(skill, {"skill": skill, "slots": [], "fill": [], "level_to": None,
                                            "level_where": None, "socket_for": [], "drop": None})

        def slot_of(skill, sup):
            have = socketed.get(skill) or []
            return have.index(sup) if sup in have else None

        def add(group, text, skill=None, support=None, where=None, note=None, panel=False):
            groups.setdefault(group, []).append({"text": text, "skill": skill, "support": support,
                                                 "where": where, "note": note, "on_panel": panel})

        for a in st.get("actions") or []:
            k = a.get("kind")
            if k == "swap_support":
                sup, skill, to = a["icon"]["name"], a.get("for"), a.get("to")
                slot = slot_of(skill, sup)
                if a.get("move_to"):
                    label, kind = f"move to {a['move_to']}", "move"
                    add("Fix", f"Move {sup} from {skill} to {a['move_to']}", skill, sup, None, None, slot is not None)
                    done.add((a["move_to"], sup))
                elif to:
                    label, kind = f"swap: {to}", "swap"
                    add("Fix", f"Swap {sup} for {to} on {skill}", skill, to, where_sup(to), None, slot is not None)
                    done.add((skill, to))
                else:
                    label, kind = "remove", "remove"
                    add("Fix", f"Take {sup} out of {skill}", skill, sup, None, "the guide runs it without", slot is not None)
                if slot is not None:
                    mark(skill)["slots"].append({"slot": slot, "kind": kind, "support": sup, "label": label,
                                                 "where": where_sup(to) if kind == "swap" else None})
            elif k == "drop_skill":
                moves = ", ".join(f"{m['name']} to {m['to']}" for m in a.get("moves") or [])
                note = f"move {moves} first" if moves else f"the guide dropped it in act {a.get('drop_act')}"
                add("Fix", f"Remove {a['gem']}", a["gem"], None, None, note, True)
                mark(a["gem"])["drop"] = note
            elif k == "socket_support":
                add("Add", a["title"], a.get("for"), a.get("support"), "in bag", None, True)
                mark(a.get("for"))["fill"].append({"support": a.get("support"), "where": "in bag"})
                done.add((a.get("for"), a.get("support")))
            elif k == "socket_gem":
                add("Add", a["title"], a.get("gem"), None, "in bag")
            elif k == "cut_support" and not a["title"].startswith("Keep "):
                for c in a.get("cuts") or []:
                    add("Add", f"Cut {c['name']} for {c['for']}", c["for"], c["name"], where_uncut(a), None, True)
                    mark(c["for"])["fill"].append({"support": c["name"], "where": where_uncut(a)})
                    done.add((c["for"], c["name"]))
            elif k in ("cut_gem", "level_gem") and not a["title"].startswith("Keep "):
                on = k == "level_gem" and a.get("gem") and a.get("to_level")
                add("Level", a["title"], a.get("gem"), None, where_uncut(a), None, bool(on))
                if on:
                    m = mark(a["gem"])
                    m["level_to"], m["level_where"] = a["to_level"], where_uncut(a)

        gap = st.get("gap") or {}
        for sk in gap.get("missing_skills") or []:
            add("Missing", f"Get {sk}", sk)
        for ms in gap.get("missing_supports") or []:
            for sup in ms.get("supports") or []:
                if (ms["skill"], sup) not in done:
                    add("Missing", f"{sup} on {ms['skill']}", ms["skill"], sup, where_sup(sup), None, True)
                    mark(ms["skill"])["fill"].append({"support": sup, "where": where_sup(sup)})
                    done.add((ms["skill"], sup))

        prep = st.get("act_prep") or {}
        later = 0
        for it in prep.get("items") or []:
            if not it.get("now"):
                later += 1
                continue
            k = it.get("kind")
            if k == "support":
                skill, name, old = it.get("for"), it.get("name"), it.get("replaces")
                where = "you have it" if it.get("held") else where_sup(name)
                slot = slot_of(skill, old) if old else None
                if slot is not None:
                    up = it["title"].startswith("Upgrade")
                    mark(skill)["slots"].append({"slot": slot, "kind": "upgrade" if up else "later",
                                                 "support": old, "label": name, "where": where})
                elif it.get("fits") and (skill, name) not in done:
                    mark(skill)["fill"].append({"support": name, "where": where})
                elif not it.get("fits"):
                    mark(skill)["socket_for"].append(name)
                add("Can do now", it["title"], skill, name, where, it.get("detail"), skill in socketed)
            elif k == "socket":
                mark(it["name"])["socket_for"].append(None)
                add("Can do now", it["title"], it.get("name"), None, None, it.get("detail"), it.get("name") in socketed)
            elif k == "level":
                for part in it.get("parts") or []:
                    if part.get("now") and part["name"] in socketed and not mark(part["name"])["level_to"]:
                        mark(part["name"])["level_to"] = part["to"]
                add("Can do now", it["title"], None, None, None, it.get("detail"), all(
                    p["name"] in socketed for p in it.get("parts") or [] if p.get("now")))
            elif k == "currency":
                add("Can do now", it["title"], None, None, None, it.get("detail"))

        # supports to put in empty sockets go in order; more than the skill has free makes it want a socket
        for skill, m in marks.items():
            free = list(range(len(socketed.get(skill) or []), sockets.get(skill) or 0))
            seen, fills = set(), []
            for f in m["fill"]:
                if f["support"] in seen:
                    continue
                seen.add(f["support"])
                if free:
                    fills.append({**f, "slot": free.pop(0)})
                else:
                    m["socket_for"].append(f["support"])
            m["fill"] = fills
            m["add_socket"] = bool(m["socket_for"])
            m["socket_for"] = [x for x in dict.fromkeys(m["socket_for"]) if x]

        order = ["Fix", "Missing", "Add", "Level", "Can do now"]
        return {"guide_name": self.guide_name, "act": st.get("act"), "level": st.get("level"),
                "prep_title": prep.get("title") if groups.get("Can do now") else None, "prep_later": later,
                "groups": [{"title": g, "lines": groups[g]} for g in order if g in groups],
                "marks": [m for m in marks.values() if m["slots"] or m["fill"] or m["level_to"] or m["add_socket"] or m["drop"]]}

    def tree_overlay_json(self, count: int = 10) -> dict:
        """Small read-only view for the in-game overlay (GameHelper2 CopilotTree plugin):
        the next nodes in the order to take them, with names, plus taken and guide ids."""
        act = min(self.stage(), self.guide["acts"][-1]["act"])
        game = self.watcher.state.get("class") or (self.last_build or {}).get("class") or ""
        cls = base_class(game) if game else self.guide["guide"].get("class", "")
        t = tree_view(self.tree, TREE_PATH, GUIDE_DIR / self.guide_name / "tree.json", act, cls,
                      sorted(self.owned.nodes), count=max(1, min(count, 40)))
        attr = {i["id"]: i.get("attr") for i in t["next_info"]}
        lead = {i["id"]: i.get("leads_to") for i in t["next_info"]}
        # "from" is the taken (or earlier) node each step hangs off, so the overlay can draw the path
        have = set(t["mine"]) | ({t["start"]} if t["start"] else set())
        nxt = []
        for n in t["next"]:
            links = self.tree.nodes.get(n, {}).get("links", [])
            src = next((x for x in links if x in have), None)
            have.add(n)
            nxt.append({"id": n, "name": self.tree.name(n, cls), "big": self.tree.is_big(n), "attr": attr.get(n),
                        "from": src, "leads_to": lead.get(n),
                        "leads_to_name": self.tree.name(lead[n], cls) if lead.get(n) else None})
        return {"guide_name": self.guide["guide"].get("name") or self.guide_name, "act": t["act"],
                "tree_act": t["tree_act"], "cls": cls, "next": nxt, "mine": t["mine"], "guide": t["guide"],
                "off": t["off"], "start": t["start"],
                "goals": [{"id": g["id"], "name": g["name"], "points": g["points"]} for g in t["goals"]]}

    def tree_map_json(self, cls: str) -> dict:
        return tree_map(self.tree, TREE_PATH, cls or self.tree_json(None)["cls"])

    # ---- guide update -------------------------------------------------
    def _fetch_guide(self, url: str) -> tuple[dict, dict]:
        if "mobalytics" in url:
            payload = mobalytics.fetch(url)
            return mobalytics.parse(payload), payload
        payload = maxroll.fetch(url)
        return maxroll.parse(payload), payload

    def update_guide(self, name: str | None = None, check: bool = True) -> dict:
        """Download the guide again and apply it when the author changed it. Old files go to data/guide_backups.
        The new read is compared with the saved guide first (poe2helper/guidecheck.py): an update that would lose
        an act's gems, a rotation or the level-up order isn't applied, and the Guides page shows why.
        check=False (the hourly rounds between checks) keeps the last check's result instead of a new one."""
        name = name or self.guide_name
        prev = self.guide_checks.get(name) or {}
        with self.update_lock:
            try:
                g = load_guide(name)["guide"]
            except GuideError as e:
                return {"folder": name, "error": str(e)}
            url = g.get("url") or ""
            if not re.search(r"mobalytics|maxroll", url):
                res = {"folder": name, "error": "This guide has no Mobalytics or Maxroll link, so it can't update."}
            else:
                try:
                    new, payload = self._fetch_guide(url)
                    d = mobalytics.diff(GUIDE_DIR / name, new)
                    changed = [a["act"] for a in d.get("acts", []) if a.get("changed")]
                    saved = json.loads((GUIDE_DIR / name / "steps.json").read_text(encoding="utf-8"))
                    chk = guidecheck.compare(saved.get("acts", []), new.get("acts", []), new.get("endgame"))
                    if (changed or d.get("changed")) and chk["problems"]:
                        # applying would lose part of the guide: keep the saved one and say what's wrong
                        res = {"folder": name, "updated": False, "held": True, "updated_at": new.get("updated_at")}
                    elif changed or d.get("changed"):
                        stamp = time.strftime("%Y%m%d-%H%M%S")
                        back = DATA / "guide_backups" / name / stamp
                        back.mkdir(parents=True, exist_ok=True)
                        for f in ("steps.json", "tree.json", "assets.json"):
                            if (GUIDE_DIR / name / f).exists():
                                shutil.copy2(GUIDE_DIR / name / f, back / f)
                        mobalytics.apply(GUIDE_DIR / name, new, payload)
                        res = {"folder": name, "updated": True, "acts": changed, "updated_at": new.get("updated_at"),
                               # the author saved a new version, or the app read the same one differently
                               "by_author": (d.get("updated") or {}).get("old") != new.get("updated_at")}
                        if name == self.guide_name:
                            self.use_guide(name)
                    else:
                        res = {"folder": name, "updated": False, "updated_at": new.get("updated_at")}
                    if check or res.get("held") or res.get("updated"):
                        res["import"] = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "problems": chk["problems"],
                                         "changes": len(chk["changes"])}
                except Exception as e:
                    res = {"folder": name, "error": f"Couldn't download the guide: {e}"}
                    if check:
                        res["import"] = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "problems": [f"the import failed: {e}"], "changes": 0}
            if "import" not in res and prev.get("import"):
                res["import"] = prev["import"]  # between checks, the last check's result stays on the Guides page
            res["checked_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
            self.guide_checks[name] = res
            self.guide_status_cache.clear()
            DATA.mkdir(exist_ok=True)
            GUIDE_CHECKS.write_text(json.dumps(self.guide_checks, indent=1), encoding="utf-8")
            return res

    CHECK_EVERY = 6 * 3600

    def _update_loop(self):
        """Every hour, update each saved guide that has a link. At start and every 6 hours the round is also an
        import check: the new read is compared with what's saved, and problems show on the Guides page."""
        time.sleep(60)
        last_check = 0.0
        while True:
            check = time.time() - last_check >= self.CHECK_EVERY
            for name in available_guides():
                res = self.update_guide(name, check=check)
                if res.get("updated"):
                    acts = ", ".join(str(a) for a in res.get("acts", []))
                    with self.lock:
                        what = f"Guide {name} updated by its author" if res.get("by_author") else f"Guide {name} read again with changes"
                        self.add_alert("guide", what + (f" (act {acts})" if acts else ""))
                probs = (res.get("import") or {}).get("problems") if check else None
                if probs:
                    with self.lock:
                        self.add_alert("guide", f"Guide {name} has import problems: {probs[0]}" + (f" and {len(probs) - 1} more" if len(probs) > 1 else ""))
            if check:
                last_check = time.time()
            time.sleep(3600)

    def _trade_ctx(self, body: dict) -> dict:
        """What a trade search for one slot needs: your level, the weapon type, armour type and damage to beat."""
        slot = str(body.get("slot") or "")
        cats = [c for c in body.get("cats") or [] if c in trade.STATS][:6]
        league = str(body.get("league") or "") or trade.leagues()[0]
        level = int(self.watcher.state.get("level") or 1)
        live = self.memsync.live if self.memsync.status.get("running") else {}
        mine = ((live or {}).get("gear") or {}).get(slot)
        # at 20% quality, the way the trade site lists every weapon's damage
        dps = weapon_dps(mine, gearscore.TRADE_QUALITY) if mine and slot.startswith("Weapon") else None
        last = getattr(self, "last_weapon_dps", {})
        if dps:
            last[slot] = dps
            self.last_weapon_dps = last
        elif slot.startswith("Weapon") and last.get(slot):
            dps = last[slot]  # the game is closed: the damage of the dagger you wore last
        if slot.startswith("Weapon") and not dps:
            # game closed: beat a plain copy of the dagger base the guide wants for your level
            from poe2helper.bagcheck import _load
            bases = _load()[1]
            want = [d for d in self.guide.get("dagger_bases", []) if d.get("level", 99) <= level]
            if want:
                path = next((p for p, b in bases.items() if b.get("n") == want[-1]["base"] and b.get("dmg")), None)
                plain = weapon_dps({"path": path}, gearscore.TRADE_QUALITY) if path else None
                dps = plain / 1.1 if plain else None  # the cheap preset adds 10%; a plain base is the floor
        cls = self.guide["guide"].get("class") or self.watcher.state.get("class") or ""  # the base class, not "Assassin"
        # the weapon type: what you hold, else the guide's item for the slot, else its dagger path
        from poe2helper.bagcheck import _load, base_of
        bases = _load()[1]
        by_name = {b.get("n"): b for b in bases.values()}
        weapon_class, defence = "", ""
        if mine:
            b = base_of(mine) or by_name.get(mine.get("base"), {})
            if slot.startswith("Weapon"):
                weapon_class = b.get("c", "")
            else:  # the armour type you already wear
                defence = next((k for k, f in (("ev", "evasion"), ("ar", "armour"), ("es", "energy_shield")) if b.get(f)), "")
        if slot.startswith("Weapon"):
            # the guide's weapon type for your act wins over what you hold: a trap build searches for traps
            eq_key = "mainHand" if slot == "Weapon 1" else "offHand"
            assets = self.guide_data().get("assets") or {}
            here = int(self.watcher.state.get("act") or 1)
            acts = sorted(assets.get("acts", []), key=lambda a: -a.get("act", 0))
            for a in [x for x in acts if x.get("act", 0) <= here] or acts:
                it = (a.get("equipment") or {}).get(eq_key) or {}
                cls_ = by_name.get(it.get("name"), {}).get("c")
                if cls_:
                    if weapon_class and cls_ != weapon_class:
                        dps = None  # your dagger's damage says nothing about a trap's
                    weapon_class = cls_
                    break
            if not weapon_class and self.guide.get("dagger_bases"):
                weapon_class = "Dagger"
        if slot.startswith("Weapon") and weapon_class and not dps:
            # no dagger path and no worn weapon: beat the best plain base of this weapon type at your level
            plain = [weapon_dps({"path": p}, gearscore.TRADE_QUALITY) for p, b in bases.items()
                     if b.get("c") == weapon_class and b.get("dmg") and (b.get("l") or 1) <= level]
            plain = [x for x in plain if x]
            if plain:
                dps = max(plain) / 1.1
        return {"slot": slot, "cats": cats, "league": league, "level": level, "dps": dps, "cls": cls,
                "weapon_class": weapon_class, "defence": defence}

    EQ_KEY = {"Weapon 1": "mainHand", "Weapon 2": "offHand", "Helmet": "helmet", "Body Armour": "body", "Gloves": "gloves",
              "Boots": "boots", "Ring 1": "leftRing", "Ring 2": "rightRing", "Amulet": "amulet", "Belt": "belt"}

    def slot_values(self, slot: str) -> dict:
        """{trade stat: {"have": your item's number, "guide": the guide item's number}} for one slot.
        Your item is the last one read from the game; the guide's is for your act, or the latest act before it with one."""
        worn = (((self.memsync.live or {}).get("gear") or {}) or self._pob_gear()).get(slot)
        have = gearscore.trade_values(gearscore.lines_of(worn)) if worn else {}
        here = int(self.watcher.state.get("act") or 1)
        acts = sorted((self.guide_data().get("assets") or {}).get("acts", []), key=lambda a: -a.get("act", 0))
        item = next(((a.get("equipment") or {}).get(self.EQ_KEY.get(slot, "")) for a in acts
                     if a.get("act", 0) <= here and (a.get("equipment") or {}).get(self.EQ_KEY.get(slot, ""))), None)
        guide = gearscore.trade_values(item.get("mods") or []) if item else {}
        return {c: {"have": have.get(c), "guide": guide.get(c)} for c in set(have) | set(guide)}, (item or {}).get("name")

    def trade_plan(self, body: dict) -> dict:
        """The Gear page's starting filters for a slot and preset (poe2helper/trade.py)."""
        c = self._trade_ctx(body)
        values, guide_item = self.slot_values(c["slot"])
        p = trade.plan(c["slot"], c["cats"], c["level"], c["dps"], c["cls"], c["weapon_class"], c["defence"],
                       str(body.get("tier") or "cheap"), values)
        p["guide_item"] = guide_item
        p["league"], p["weapon_class"], p["your_dps"] = c["league"], c["weapon_class"], round(c["dps"] * 1.1) if c["dps"] else None
        # your numbers, so a manual search can aim at what's missing
        res, char, attrs = self.res_totals(), self.char_stats(), self.char_attrs()
        p["you"] = {"res": {el: {"total": round(v["total"]), "cap": round(v["cap"])} for el, v in (res or {}).items()},
                    "attrs": {k: attrs.get(k) for k in ("str", "dex", "int") if attrs.get(k) is not None},
                    "life": char.get("life"), "spirit_free": char.get("spirit_free")}
        # what the trade site can list first; physical DPS first for weapons, Brutality-style builds waste elemental damage
        if p["category"].startswith("weapon"):
            p["sorts"] = [["pdps", "Physical DPS"], ["dps", "Total DPS"], ["", "Cheapest"]]
        else:
            first = next((r["cat"] for r in p["rows"] if r["cat"] in trade.STATS and r["cat"] != "evasion"), None)
            opts = [first, "life", "res"] + (["move"] if c["slot"] == "Boots" else []) + (["spirit"] if c["slot"] == "Amulet" else [])
            p["sorts"] = [[k, trade.LABEL.get(k, k)] for k in dict.fromkeys(o for o in opts if o)] + [["", "Cheapest"]]
        return p

    def gear_targets(self) -> dict:
        """What each stat should be at your level, for the Gear page's "Your numbers" table:
        min is the trade builder's Cheap preset (fine while levelling), good is its Solid preset.
        Weapons get damage per second: a plain copy of the guide's weapon base for your level is the floor."""
        level = int(self.watcher.state.get("level") or 1)
        cats = [c for c in trade.STATS if trade.STATS[c][0][1]]
        lo = {r["cat"]: r["min"] for r in trade.plan("Amulet", cats, level, tier="cheap")["rows"]}
        hi = {r["cat"]: r["min"] for r in trade.plan("Amulet", cats, level, tier="solid")["rows"]}
        stats = {c: {"min": lo.get(c), "good": hi.get(c)} for c in cats if lo.get(c)}
        for k in ("melee", "trap"):  # +2 skill levels is rare while levelling: +1 is already good
            if k in stats:
                stats[k]["good"] = stats[k]["min"]
        # % increased physical damage on a weapon: the second phys stat's minimum
        ph = trade.STATS["phys"][1][1](level)
        stats["phys_pct"] = {"min": round(ph * trade.TIERS["cheap"]["stat"]), "good": round(ph * trade.TIERS["solid"]["stat"])}
        from poe2helper.bagcheck import _load
        bases = _load()[1]
        want = [d for d in self.guide.get("dagger_bases", []) if d.get("level", 99) <= level]
        plain, base_name = None, None
        if want:
            base_name = want[-1]["base"]
            path = next((p for p, b in bases.items() if b.get("n") == base_name and b.get("dmg")), None)
            plain = weapon_dps({"path": path}) if path else None
        live = self.memsync.live if self.memsync.status.get("running") else {}
        gear = (live or {}).get("gear") or {}
        weapons = {s: weapon_dps(gear.get(s)) for s in ("Weapon 1", "Weapon 2") if gear.get(s)}
        cls = self.guide["guide"].get("class") or ""
        d = trade.CLASS_DEFENCE.get(cls)
        return {"level": level, "stats": stats,
                "dps": {"base": base_name, "min": round(plain * trade.TIERS["cheap"]["dps"]) if plain else None,
                        "good": round(plain * trade.TIERS["solid"]["dps"]) if plain else None, "have": weapons},
                "defence": {"want": d, "label": trade.DEFENCE_LABEL.get(d)} if d else None}

    def _live_gear(self) -> dict:
        """Worn gear from the game, or from the last PoB sync when the game is closed."""
        live = self.memsync.live if self.memsync.status.get("running") else {}
        return (live or {}).get("gear") or self._pob_gear()

    def gear_source(self) -> str:
        live = self.memsync.live if self.memsync.status.get("running") else {}
        return "game" if (live or {}).get("gear") else "pob" if self._pob_gear() else "none"

    def _pob_gear(self) -> dict:
        """The last PoB sync's items in the game's format: "ColdResist1 9" -> {"id": "ColdResist1", "values": [9]}."""
        items = (self.last_build or {}).get("items") or {}
        if not items:
            return {}
        from poe2helper.bagcheck import _load
        by_name = {b.get("n"): p for p, b in _load()[1].items()}
        out = {}
        for slot, it in items.items():
            mods = []
            for m in it.get("mods") or []:
                parts = str(m).split()
                vals = []
                for x in parts[1:]:
                    try:
                        vals.append(float(x))
                    except ValueError:
                        pass
                if parts:
                    mods.append({"id": parts[0], "values": vals})
            out[slot] = {"base": it.get("base"), "rarity": it.get("rarity"), "path": by_name.get(it.get("base")), "explicit": mods}
        return out

    def gear_report(self) -> dict:
        """Everything you wear as numbers, against the guide and your level, for mcp_server.py."""
        st = self.watcher.state
        act = int(st.get("act") or 1)
        pri = self.gear_priorities(act)
        targets = self.gear_targets()
        live = self.memsync.live if self.memsync.status.get("running") else {}
        src = "game" if (live or {}).get("gear") else "pob" if self._pob_gear() else "none"
        gear = self._live_gear()
        tot = gearscore.totals(gear)
        res = {k: tot.get(k, 0) for k in ("fire", "cold", "lightning", "chaos")}
        return {"character": st.get("character"), "class": st.get("class"), "level": targets["level"], "act": act,
                "guide": self.guide["guide"].get("name"), "guide_class": self.guide["guide"].get("class"),
                "guide_ascendancy": self.guide["guide"].get("ascendancy"), "source": src,
                "targets_for_your_level": targets,
                "resistances_now": self.res_line(self.res_totals()) if (self.live_view() or {}).get("resistances") else None,
                "totals_from_gear": {"life": tot.get("life", 0), "resistances": res, "movement_speed": tot.get("move", 0),
                                     "spirit": tot.get("spirit", 0), "melee_skill_levels": tot.get("melee", 0),
                                     "note": "From worn items only. Quest rewards, passives and buffs add more. Resistances cap at 75%."},
                "slots": [gearscore.worn_report(gear.get(sl), sl, pri, targets) for sl in gearscore.SLOTS],
                "weapon_set_2": gearscore.worn_report(gear.get("Weapon 1 Swap"), "Weapon 1 Swap", pri, targets) if gear.get("Weapon 1 Swap") else None,
                "guide_dagger_path": self.guide.get("dagger_bases") or []}

    SLOT_NAMES = {"main hand": "Weapon 1", "weapon": "Weapon 1", "mainhand": "Weapon 1", "dagger": "Weapon 1", "off hand": "Weapon 2",
                  "offhand": "Weapon 2", "body": "Body Armour", "chest": "Body Armour", "helm": "Helmet", "ring": "Ring 1",
                  "rings": "Ring 1", "left ring": "Ring 1", "right ring": "Ring 2", "boot": "Boots", "glove": "Gloves"}

    def _slot(self, name) -> str:
        names = {s.lower(): s for s in gearscore.SLOTS}
        names.update(self.SLOT_NAMES)
        slot = names.get(str(name or "").strip().lower())
        if not slot:
            raise ValueError("Slot must be one of: " + ", ".join(gearscore.SLOTS))
        return slot

    def _worn_for(self, slot: str, pri: list, targets: dict, level: int, exact: bool = False) -> dict | None:
        """The item a listing would replace: for rings and daggers the weaker of the two you wear."""
        gear = self._live_gear()
        worn = gear.get(slot)
        if slot == "Ring 1" and not exact:
            r2 = gear.get("Ring 2")
            if r2 is not None and (worn is None or gearscore.score(gearscore.lines_of(r2), None, None, slot, pri, targets, level)["score"]
                                   < gearscore.score(gearscore.lines_of(worn), None, None, slot, pri, targets, level)["score"]):
                worn = r2
        if slot == "Weapon 1" and not exact:
            w2 = gear.get("Weapon 2")
            if w2 and gearscore.weapon_dps(w2) and gearscore.weapon_dps(worn or {}) and gearscore.weapon_dps(w2) < gearscore.weapon_dps(worn):
                worn = w2
        return worn

    def res_totals(self, extra=None) -> dict | None:
        """Resistances to score against: {"fire": {"total": 11, "cap": 75, "from": "game"}, ...}.
        The character panel's numbers from live sync (gear, passives and quest rewards together) unless the caller
        gives res_other; then worn gear's totals plus that. None when there's neither."""
        live = (self.live_view() or {}).get("resistances")
        if live and not extra:
            return {el: {"total": v.get("uncapped", v.get("now")) or 0, "cap": v.get("max") or gearscore.RES_CAP, "from": "game"}
                    for el, v in live.items() if el in (*gearscore.ELEMENTS, "chaos") and isinstance(v, dict)}
        gear = self._live_gear()
        if not gear:
            return None
        tot = gearscore.totals(gear)
        return {el: {"total": tot.get(el, 0) + float(extra or 0), "cap": gearscore.RES_CAP, "from": "gear"} for el in gearscore.ELEMENTS}

    def char_stats(self) -> dict:
        """The character panel from live sync: life, spirit_free, evasion... ({} when it hasn't been read)."""
        return (self.live_view() or {}).get("stats") or {}

    def char_attrs(self) -> dict:
        """{"str", "dex", "int"} from live sync ({} when it hasn't been read)."""
        return (self.live_view() or {}).get("attributes") or {}

    @staticmethod
    def res_line(res: dict | None) -> dict | None:
        """{"fire": "11/75", ...} for output."""
        return {el: f"{v['total']:g}/{v['cap']:g}" for el, v in res.items()} if res else None

    @staticmethod
    def compact_pick(p: dict, with_id: bool = False) -> dict:
        """One listing in a few short fields, so an agent can read many cheaply."""
        pr = p.get("price") or {}
        gains = [c for c in p["changes"] if (c.get("useful", c["change"])) > 0]
        losses = [c for c in p["changes"] if (c.get("useful", c["change"])) < 0 or c["change"] < 0]
        fmt = lambda c: (f"{c['stat']} {c['change']:+g} ({c['note']})" if c.get("note") else
                         f"{c['stat']} {c['change']:+g}" + (f" (useful {c['useful']:+g})" if "useful" in c and c["useful"] != c["change"] else ""))
        out = {"score": p["upgrade_score"], "price": f"{pr.get('amount'):g} {pr.get('currency')}" if pr.get("amount") is not None else "no price",
               "ex": p.get("price_ex"), "per_ex": p.get("per_ex"), "item": " ".join(x for x in (p.get("name"), p.get("base")) if x),
               "level": p.get("level"), "mods": "; ".join(p["mods"]), "gains": ", ".join(map(fmt, gains)) or "none",
               "losses": ", ".join(map(fmt, losses)) or "none", "band": p.get("band"), "seller": p.get("account")}
        if p.get("item_url"):
            out["item_url"] = p["item_url"]
        if p.get("dps"):
            out["dps"] = p["dps"]
        if p.get("corrupted"):
            out["corrupted"] = True
        if p.get("cant_wear"):
            out["cant_wear"] = p["cant_wear"]
        if p.get("sockets"):
            out["sockets"] = p["sockets"]  # empty rune sockets
        if p.get("ev"):
            out["ev"] = p["ev"]
        if with_id:
            out["id"] = p.get("id")
        return {k: v for k, v in out.items() if v is not None}

    def _budget_ex(self, amount, currency, league: str) -> float | None:
        """A budget in exalted orbs: "2" with currency "divine" -> about 430."""
        if not amount:
            return None
        cur = {"ex": "exalted", "exalt": "exalted", "div": "divine", "c": "chaos"}.get(str(currency or "exalted").lower(), str(currency or "exalted").lower())
        if cur == "exalted":
            return float(amount)
        ex = trade.to_ex(float(amount), cur, league)
        if ex is None:
            raise ValueError(f"Copilot has no exchange rate for {currency}. Give the budget in exalted orbs.")
        return ex

    def trade_find(self, body: dict) -> dict:
        """A link that opens one listing from the last ranking (one search)."""
        x = (getattr(self, "last_picks", {}) or {}).get(str(body.get("id") or ""))
        if not x:
            raise ValueError("Rank again: Copilot no longer has that listing.")
        got = trade.link(x["league"], trade.item_query(x["category"], x))
        if not got["total"]:
            raise ValueError("Sold: it's gone from the trade site, or the seller changed the price.")
        return {"url": got["url"]}

    def trade_pick(self, body: dict) -> dict:
        """Search the trade site for one slot and rank listings by how much they improve on what you wear.
        With a budget (in exalted orbs) it searches a few price ranges up to it, so cheap junk doesn't crowd
        out real upgrades, and converts every price to exalted orbs for score per exalt."""
        slot = self._slot(body.get("slot"))
        act = int(self.watcher.state.get("act") or 1)
        pri = self.gear_priorities(act)
        cats = sorted({f for w in gearscore.wants(slot, pri) for f in w["families"]} & set(trade.STATS)) or ["life", "res"]
        c = self._trade_ctx({"slot": slot, "cats": cats, "league": body.get("league") or ""})
        tier = str(body.get("tier") or "cheap")
        values, _ = self.slot_values(slot)  # "Better than mine" and "Like the guide's item" need your and the guide's numbers
        p = trade.plan(slot, cats, c["level"], c["dps"], c["cls"], c["weapon_class"], c["defence"], tier, values)
        rows = p["rows"]
        if isinstance(body.get("rows"), list):  # the Gear page sends its filters as shown, added stats included
            rows = [{"cat": r.get("cat"), "min": r.get("min"), "on": bool(r.get("on")), "req": bool(r.get("req"))}
                    for r in body["rows"] if r.get("cat") in trade.STATS or r.get("cat") in ("dps", "pdps", "edps")]
        for r in rows:  # the caller can change a minimum or switch a stat off: {"life": 50, "spirit": 0}
            if r["cat"] in (body.get("stats") or {}):
                v = body["stats"][r["cat"]]  # true keeps the stat on with no minimum change
                r["on"], r["min"] = bool(v), (float(v) if v and v is not True else r["min"])
            if r["cat"] in (body.get("required") or []):
                r["on"] = r["req"] = True
        defence = body["defence"] if "defence" in body else p["defence"]
        budget = self._budget_ex(body.get("budget"), body.get("budget_currency"), c["league"])
        # inside a price range the cheapest are all near its floor: list the strongest in the guide's first stat instead
        on = {r["cat"] for r in rows if r["on"] and r["cat"] in trade.STATS and r["cat"] != "evasion"}
        guide_order = [f for w in gearscore.wants(slot, pri) for f in w["families"]]
        first = next((f for f in guide_order if f in on), None) or next(iter(sorted(on)), None)
        phys = slot.startswith("Weapon") and self.phys_build()
        sort_by = body.get("sort_by") or (((("pdps" if phys else "dps") if slot.startswith("Weapon") else first) if budget else None))
        q = trade.query_from(p["category"], rows, int(body.get("min_stats") or body.get("count_stats") or p["count"]),
                             body.get("level_max") or p["level_max"], defence,
                             None if budget else body.get("price_max"), None if budget else body.get("currency") or None,
                             bool(body.get("instant")), str(body.get("rarity") or "nonunique"), sort_by,
                             {k: v + 20 for k, v in (self.char_attrs() or {}).items()} if not body.get("any_attributes") else None)
        bands = body.get("bands")
        if isinstance(bands, list) and bands:
            ranges = [(b[0] or None, b[1] or None) for b in bands][:4]
        elif budget and bands is not False:
            ranges = trade.bands_for(budget)
        elif budget:
            ranges = [(None, budget)]
        else:
            ranges = [None]  # the old way: price_max and currency as given
        count = max(1, min(int(body.get("count") or 20), 40))  # each 10 is one more call to the site
        searches, items, seen, notes = [], [], set(), []
        for rg in ranges:
            qq = q if rg is None else trade.with_price(q, *rg)
            label = "any price" if rg is None else (f"under {rg[1]:g} ex" if not rg[0] else f"{rg[0]:g} to {rg[1]:g} ex" if rg[1] else f"over {rg[0]:g} ex")
            try:
                got = trade.listings(c["league"], qq, count)
            except trade.TradeError as e:
                if not searches:
                    raise
                notes.append(f"Skipped the {label} range: {e}")
                break
            searches.append({"band": label, "trade_url": got["url"], "total_listed": got["total"], "fetched": len(got["items"])})
            for it in got["items"]:
                if it.get("id") in seen:
                    continue
                seen.add(it.get("id"))
                items.append({**it, "band": label, "trade_url": got["url"]})
        targets = self.gear_targets()
        worn = self._worn_for(slot, pri, targets, c["level"], bool(body.get("exact")))
        res = self.res_totals(body.get("res_other"))
        char, attrs = self.char_stats(), self.char_attrs()
        picks = []
        for it in items:
            if budget and (it.get("price_ex") is None or it["price_ex"] > budget * 1.001):
                continue  # over budget, or a currency with no known rate
            sc = gearscore.score(it["mods"], it.get("dps"), worn, slot, pri, targets, c["level"], res, c["cls"],
                                 {"ev": it.get("ev"), "pdps": it.get("pdps"), "sockets": it.get("sockets"), "phys_only": phys}, char)
            cant = gearscore.wear_check(it.get("reqs") or {}, it["mods"], worn, attrs, c["cls"])
            ex = it.get("price_ex")
            per_ex = round(sc["score"] / max(ex, 0.25), 1) if ex is not None and sc["score"] > 0 and not cant else None
            picks.append({**it, "upgrade_score": sc["score"], "per_ex": per_ex, "changes": sc["changes"], "cant_wear": cant})
        sort = str(body.get("sort") or "score")
        if sort == "value":  # items you can't wear after the swap go last
            picks.sort(key=lambda x: (bool(x["cant_wear"]), -(x["per_ex"] or -1e9), -x["upgrade_score"]))
        elif sort == "price":
            picks.sort(key=lambda x: (bool(x["cant_wear"]), x["price_ex"] if x["price_ex"] is not None else 1e9, -x["upgrade_score"]))
        else:
            picks.sort(key=lambda x: (bool(x["cant_wear"]), -x["upgrade_score"], x["price_ex"] if x["price_ex"] is not None else 1e9))
        upgrades = sum(1 for x in picks if x["upgrade_score"] > 0 and not x["cant_wear"])
        top = picks[:int(body.get("top") or 8)]
        # a link that opens just this listing, for the best few (one search each, so at most 5)
        want_links = [x for x in top if x["upgrade_score"] > 0][:max(0, min(int(body.get("item_links") or 0), 5))]
        for x in want_links:
            try:
                got = trade.link(c["league"], trade.item_query(p["category"], x))
                if got["total"]:  # 0 means it sold since
                    x["item_url"] = got["url"]
            except trade.TradeError as e:
                notes.append(f"No item links for the rest: {e}")
                break
        compact = bool(body.get("compact"))
        mine = {x["id"]: {**x, "category": p["category"], "league": c["league"]} for x in picks[:30] if x.get("id")}
        # a scan keeps every slot's listings, so Find works for each of them
        self.last_picks = {**(getattr(self, "last_picks", {}) or {}), **mine} if body.get("keep_picks") else mine
        out = {"slot": slot, "league": c["league"], "tier": tier, "budget_ex": budget, "sort": sort,
               "filters": [{"stat": r["cat"], "min": r["min"]} for r in rows if r["on"]] if compact else [r for r in rows if r["on"]],
               "defence": p["defence_label"], "searches": searches, "trade_url": searches[0]["trade_url"],
               "total_listed": sum(s["total_listed"] for s in searches), "fetched": len(items), "scored": len(picks), "upgrades": upgrades,
               "compared_with": {"base": (worn or {}).get("base"), "from": self.gear_source(), "mods": gearscore.lines_of(worn) if worn else [],
                                 "dps": gearscore.weapon_dps(worn, gearscore.TRADE_QUALITY) if worn and slot.startswith("Weapon") else None,
                                 "evasion": gearscore.evasion_of(worn) if worn and slot in gearscore.ARMOUR_SLOTS else None},
               "your_resistances": self.res_line(res), "your_attributes": attrs or None,
               "your_life": char.get("life"), "spirit_free": char.get("spirit_free"), "resistances_from": (res or {}).get("fire", {}).get("from"), "searches_left": trade.searches_left(), "notes": notes,
               "how_scored": ("upgrade_score: +100 means every stat the guide wants in this slot goes up by a full 'good' amount for "
                              "your level, weighted by the guide's order (first stat counts most). Resistances count only the part "
                              "below 75% from your gear totals ('useful'), and losing them counts even where the guide doesn't ask "
                              "for them. Bonded rune lines count only for the Druid. Weapons count damage per second first, both at 20% quality "
                              "like the trade site. Armour counts its evasion (at 20% quality). An empty rune socket counts as a basic rune. "
                              "ex is the price in exalted orbs (poe.ninja rates, an hour old at most); per_ex is score per exalt."),
               "sort_by": sort_by, "rows": rows if body.get("ids") else None,
               "picks": [self.compact_pick(x, bool(body.get("ids"))) for x in top] if compact else top}
        return out

    def trade_scan(self, body: dict) -> dict:
        """The best upgrade per slot within a budget: one search per slot (rings and daggers once), each sorted by the
        stat the guide ranks first there so the strongest items under the budget come back, not the cheapest.
        Ranked across slots by score per exalt."""
        league = str(body.get("league") or "") or trade.leagues()[0]
        budget = self._budget_ex(body.get("budget"), body.get("budget_currency"), league) or 0
        if budget <= 0:
            raise ValueError("Give a budget in exalted orbs.")
        act = int(self.watcher.state.get("act") or 1)
        pri = self.gear_priorities(act)
        slots = [self._slot(s) for s in body.get("slots") or []] or ["Weapon 1", "Helmet", "Body Armour", "Gloves", "Boots", "Ring 1", "Amulet", "Belt"]
        slots = list(dict.fromkeys("Weapon 1" if s == "Weapon 2" and self._trade_ctx({"slot": "Weapon 2"})["weapon_class"] == "Dagger"
                                   else "Ring 1" if s == "Ring 2" else s for s in slots))
        wait = trade.search_wait(len(slots))
        if wait > 30:
            raise trade.TradeError(f"A scan needs {len(slots)} searches. Copilot can send them in {int(wait) + 1} seconds; try then.")
        per_slot, notes, best = [], [], []
        for slot in slots:
            first = next((f for w in gearscore.wants(slot, pri) for f in w["families"] if f in trade.STATS and f != "evasion"), None)
            sort_by = ("pdps" if self.phys_build() else "dps") if slot.startswith("Weapon") else first
            try:
                r = self.trade_pick({"slot": slot, "budget": budget, "bands": [[None, budget]], "count": int(body.get("count") or 10),
                                     "top": int(body.get("per_slot") or 2), "compact": True, "ids": bool(body.get("ids")), "keep_picks": True, "sort": "score", "sort_by": sort_by, "league": league,
                                     "res_other": body.get("res_other"), "instant": body.get("instant")})
            except (trade.TradeError, ValueError) as e:
                notes.append(f"{slot}: {e}")
                if "pacing" in str(e) or "wait" in str(e):
                    break
                continue
            ups = [x for x in r["picks"] if x["score"] > 0 and not x.get("cant_wear")]  # attributes you can't meet
            per_slot.append({"slot": slot, "compared_with": r["compared_with"]["base"], "trade_url": r["trade_url"],
                             "sorted_by": sort_by, "scored": r["scored"], "upgrades": r["upgrades"], "best": ups})
            best.extend({**x, "slot": slot} for x in ups)
        best.sort(key=lambda x: -(x.get("per_ex") or 0))
        return {"budget_ex": budget, "slots": per_slot, "best_per_exalt": best[:int(body.get("top") or 6)], "notes": notes,
                "searches_left": trade.searches_left(),
                "how": ("One search per slot with the price capped at the budget, sorted by the stat the guide ranks first "
                        "(damage per second for weapons). per_ex is upgrade_score per exalted orb.")}

    def trade_spend(self, body: dict) -> dict:
        """Spend a budget across the whole build: the set of upgrades, at most one per slot (rings and daggers once),
        that adds the most upgrade score for a total price within the budget. One search per slot, like the scan,
        then the best mix of each slot's top few upgrades."""
        league = str(body.get("league") or "") or trade.leagues()[0]
        budget = self._budget_ex(body.get("budget"), body.get("budget_currency"), league) or 0
        if budget <= 0:
            raise ValueError("Give a budget in exalted orbs.")
        scan = self.trade_scan({**body, "league": league, "budget": budget, "budget_currency": "exalted",
                                "per_slot": int(body.get("per_slot") or 4), "top": 99})
        # each slot's upgrades with a known price; a 0.1 ex grid keeps the mix exact enough
        opts = [[{**x, "slot": s["slot"]} for x in s["best"] if x.get("ex") is not None and x["score"] > 0 and not x.get("cant_wear")]
                for s in scan["slots"]]
        best = {0: (0, [])}  # total cost in tenths of an exalt -> (total score, picks)
        cap = int(round(budget * 10))
        for slot_opts in opts:
            nxt = dict(best)
            for cost, (score, picks) in best.items():
                for x in slot_opts:
                    c = cost + int(round(x["ex"] * 10))
                    if c <= cap and (c not in nxt or nxt[c][0] < score + x["score"]):
                        nxt[c] = (score + x["score"], picks + [x])
            best = nxt
        cost, (score, picks) = max(best.items(), key=lambda kv: (kv[1][0], -kv[0]))
        picks.sort(key=lambda x: -x["score"])
        spent = round(sum(x["ex"] for x in picks), 2)
        return {"budget_ex": budget, "spent_ex": spent, "left_ex": round(budget - spent, 2), "total_score": score,
                "buy": picks, "slots": scan["slots"], "notes": scan["notes"], "searches_left": trade.searches_left(),
                "how": ("One search per slot with the price capped at the budget, then the mix of upgrades (one per slot, "
                        "rings and daggers once) with the highest total upgrade_score whose prices add up to the budget or less.")}

    def trade_compare(self, body: dict) -> dict:
        """Score an item the user pasted (copied with Ctrl+C) against what they wear in that slot."""
        it = gearscore.parse_item_text(str(body.get("text") or ""))
        slot = self._slot(body["slot"]) if body.get("slot") else it["slot"]
        if not slot:
            raise ValueError(f"Copilot can't tell which slot a {it['item_class'] or 'this item'} goes in. Give the slot.")
        act = int(self.watcher.state.get("act") or 1)
        pri = self.gear_priorities(act)
        level = int(self.watcher.state.get("level") or 1)
        targets = self.gear_targets()
        worn = self._worn_for(slot, pri, targets, level, bool(body.get("exact")))
        res = self.res_totals(body.get("res_other"))
        cls = self.guide["guide"].get("class") or ""
        phys = slot.startswith("Weapon") and self.phys_build()
        sc = gearscore.score(it["mods"], it["dps"], worn, slot, pri, targets, level, res, cls,
                             {"ev": it.get("ev"), "pdps": it.get("pdps"), "sockets": it.get("sockets"), "phys_only": phys}, self.char_stats())
        it["cant_wear"] = gearscore.wear_check(it.get("reqs") or {}, it["mods"], worn, self.char_attrs(), cls)
        ex = None
        m = re.match(r"\s*([\d.]+)\s*([a-z-]+)", str(body.get("price") or ""), re.I)
        if m:
            cur = {"ex": "exalted", "exalt": "exalted", "exalts": "exalted", "div": "divine", "divines": "divine", "c": "chaos"}.get(m.group(2).lower(), m.group(2).lower())
            try:
                league = str(body.get("league") or "") or trade.leagues()[0]
                ex = trade.to_ex(float(m.group(1)), cur, league)
            except trade.TradeError:
                ex = None  # no league name while the trade site is down: score without the exalt price
        pick = self.compact_pick({**it, "upgrade_score": sc["score"], "changes": sc["changes"], "price_ex": ex,
                                  "per_ex": round(sc["score"] / max(ex, 0.25), 1) if ex is not None and sc["score"] > 0 else None,
                                  "price": {"amount": float(m.group(1)), "currency": m.group(2)} if m else None})
        return {"slot": slot, "item": it, "too_high_level": bool(it["level"] and it["level"] > level), "your_level": level,
                "compared_with": {"base": (worn or {}).get("base"), "from": self.gear_source(), "mods": gearscore.lines_of(worn) if worn else [],
                                  "dps": gearscore.weapon_dps(worn, gearscore.TRADE_QUALITY) if worn and slot.startswith("Weapon") else None,
                                  "evasion": gearscore.evasion_of(worn) if worn and slot in gearscore.ARMOUR_SLOTS else None},
                "result": pick, "changes": sc["changes"]}

    def trade_link(self, body: dict) -> dict:
        """Send your filters to the trade site and return the link that opens the search."""
        q = trade.query_from(str(body.get("category") or ""), body.get("rows") or [], int(body.get("count") or 0),
                             body.get("level_max"), body.get("defence"), body.get("price_max"), body.get("currency") or None,
                             bool(body.get("instant")), str(body.get("rarity") or "nonunique"), body.get("sort_by") or None)
        if not q["query"]["filters"]["type_filters"]["filters"]["category"]["option"]:
            raise trade.TradeError("Pick a slot first.")
        league = str(body.get("league") or "") or trade.leagues()[0]
        url = trade.url_for(league, q)
        if len(url) < 7000:  # the site runs it when the page opens, so this works during a block too
            return {"url": url, "total": None}
        return trade.link(league, q)  # too long for a link: ask the site for a search id

    def guides_json(self) -> dict:
        out = []
        for name in available_guides():
            try:
                g = load_guide(name)["guide"]
            except GuideError:
                continue
            out.append({"folder": name, "name": g.get("name") or name, "author": g.get("author"), "class": g.get("class"),
                        "ascendancy": g.get("ascendancy"), "url": g.get("url"), "updated_at": g.get("guide_updated_at"),
                        "copied_on": g.get("copied_on"), "current": name == self.guide_name,
                        "check": self.guide_checks.get(name)})
        return {"guides": out}

    def guide_search(self, text: str, cls: str, sort: str, asc: str = "", btype: str = "", patch: str = "", mode: str = "") -> dict:
        """Featured Mobalytics guides, cached 10 minutes per search."""
        key = (text.strip().lower(), cls.strip().lower(), sort, asc.lower(), btype, patch, mode)
        hit = self.search_cache.get(key)
        if hit and time.time() - hit[0] < 600:
            return hit[1]
        try:
            data = mobalytics.search(text, cls, sort, asc=asc, btype=btype, patch=patch, mode=mode)
        except mobalytics.ImportError_ as e:
            return {"error": str(e), "guides": []}
        self.search_cache[key] = (time.time(), data)
        return data

    def guide_favorites(self) -> dict:
        """Favourite counts for the saved Mobalytics guides, cached an hour."""
        if time.time() - self.favs_cache[0] < 3600:
            return self.favs_cache[1]
        out = {}
        for name in available_guides():
            try:
                url = load_guide(name)["guide"].get("url") or ""
            except GuideError:
                continue
            if "mobalytics" in url:
                try:
                    out[name] = mobalytics.favorites(url)
                except mobalytics.ImportError_:
                    pass
        self.favs_cache = (time.time() if out else 0, out)
        return out

    def guide_status(self) -> dict:
        """Ask Mobalytics when the guide was last updated (cached 30 minutes)."""
        url = self.guide["guide"].get("url", "")
        cached = self.guide_status_cache.get(url)
        if cached and time.time() - cached["at"] < 1800:
            return cached["data"]
        copied = self.guide["guide"].get("guide_updated_at")
        try:
            sys.path.insert(0, str(ROOT / "updater"))
            from check_guides import fetch
            live = fetch(url)["updated_at"]
            data = {"live_updated_at": live, "copied_updated_at": copied, "changed": bool(copied and live != copied)}
        except Exception as e:
            data = {"error": str(e), "copied_updated_at": copied}
        self.guide_status_cache[url] = {"at": time.time(), "data": data}
        return data


def get_icon(path: str) -> tuple[bytes, str] | None:
    """Game art from the guide's CDN, downloaded once and kept in data/icon_cache."""
    path = path.replace(".png", ".webp").split("?")[0]
    if not ICON_PATH.match(path) or ".." in path:
        return None
    bundled = ROOT / "web" / "data" / "icons" / path  # skill icons that ship with the app
    if bundled.exists():
        return bundled.read_bytes(), TYPES.get(bundled.suffix, "image/webp")
    local = ICON_CACHE / path
    if not local.exists():
        try:
            r = requests.get(ICON_BASE + path, timeout=15)
        except requests.RequestException:
            return None
        body = r.content
        is_image = (body[:4] == b"RIFF" and body[8:12] == b"WEBP" or body[:8] == b"\x89PNG\r\n\x1a\n"
                    or body[4:12] == b"ftypavif" or body[:3] == b"\xff\xd8\xff")
        if r.status_code != 200 or not is_image:  # the CDN labels some images as octet-stream
            return None
        local.parent.mkdir(parents=True, exist_ok=True)
        local.write_bytes(r.content)
    return local.read_bytes(), TYPES.get(local.suffix, "image/webp")


def make_handler(app: App):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass  # keep the terminal quiet

        def send(self, code: int, body: bytes, ctype: str, cache: bool = False):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "max-age=604800" if cache else "no-store")
            self.end_headers()
            self.wfile.write(body)

        def send_json(self, data, code: int = 200):
            self.send(code, json.dumps(data).encode("utf-8"), "application/json")

        def do_GET(self):
            url = urlparse(self.path)
            path, q = url.path, parse_qs(url.query)
            try:
                if path == "/api/state":
                    return self.send_json(app.state())
                if path == "/api/guide-data":
                    return self.send_json(app.guide_data())
                if path == "/api/tree":
                    act = q.get("act", [""])[0]
                    return self.send_json(app.tree_json(int(act) if act.isdigit() else None))
                if path in ("/api/skills-overlay", "/api/tree-overlay"):
                    # the in-game plugin says its version (plugin 1.0.0 didn't), so Copilot can say when it's old
                    app.plugin_seen(self.headers.get("X-Copilot-Plugin") or "1.0.0")
                    if path == "/api/skills-overlay":
                        out = app.skills_overlay_json()
                    else:
                        count = q.get("count", [""])[0]
                        out = app.tree_overlay_json(int(count) if count.isdigit() else 10)
                    up = app.plugin_info()
                    if up and up["update"]:
                        out = {**out, "plugin_update": {"latest": up["latest"], "url": up["url"]}}
                    return self.send_json(out)
                if path == "/api/tree-map":
                    return self.send_json(app.tree_map_json(q.get("cls", [""])[0]))
                if path == "/api/gap":
                    act = q.get("act", [""])[0]
                    return self.send_json(app.gap(int(act) if act.isdigit() else None))
                if path == "/api/bookmarklet":
                    js = (WEB / "bookmarklet.js").read_text(encoding="utf-8")
                    js = "\n".join(ln for ln in js.splitlines() if not ln.strip().startswith("//"))
                    host = self.headers.get("Host") or f"localhost:{self.server.server_address[1]}"
                    js = js.replace("HELPER_URL", json.dumps(f"http://{host}"))
                    return self.send_json({"href": "javascript:" + " ".join(js.split())})
                if path == "/api/last-report":
                    lb = app.last_build or {}
                    rep = lb.get("report")
                    if rep:
                        rep = {**rep, "act": lb.get("act"), "source": lb.get("source"), "saved_at": lb.get("saved_at")}
                    return self.send_json(rep)
                if path == "/api/history":
                    return self.send_json(app.history_json())
                if path == "/api/roadmap":
                    return self.send_json(app.roadmap_json())
                if path == "/api/act-steps":
                    with app.lock:
                        return self.send_json({str(a["act"]): [app.step_json(s, st) for s, st in app.progress.act_steps(a["act"])]
                                               for a in app.guide["acts"]})
                if path == "/api/ascendancy":
                    return self.send_json(app.ascendancy())
                if path == "/api/guide-status":
                    return self.send_json(app.guide_status())
                if path == "/api/trade/leagues":
                    try:
                        return self.send_json({"leagues": trade.leagues()})
                    except trade.TradeError as e:
                        return self.send_json({"error": str(e), "leagues": []})
                if path == "/api/guides":
                    return self.send_json(app.guides_json())
                if path == "/api/guides/search":
                    one = lambda k: (q.get(k) or [""])[0]
                    return self.send_json(app.guide_search(one("q"), one("cls"), one("sort") or "popular", one("asc"),
                                                           one("type"), one("patch"), one("mode")))
                if path == "/api/app-update":
                    return self.send_json({**app.updater.state, "enabled": app.updater.enabled})
                if path == "/api/gear/report":
                    return self.send_json(app.gear_report())
                if path == "/api/trade/limits":
                    return self.send_json(trade.limits())
                if path == "/api/gear/targets":
                    return self.send_json(app.gear_targets())
                if path == "/api/guides/favorites":
                    return self.send_json(app.guide_favorites())
                if path.startswith("/icon/"):
                    got = get_icon(unquote(path[len("/icon/"):]))
                    return self.send(200, *got, cache=True) if got else self.send(404, b"", "text/plain")
            except (GuideError, ValueError) as e:
                return self.send_json({"error": str(e)}, 400)
            name = "index.html" if path == "/" else path.lstrip("/")
            file = (WEB / name).resolve()
            if WEB.resolve() in file.parents and file.is_file():
                body = file.read_bytes()
                if file.name == "index.html":  # stamp script and style links so the browser never runs an old copy
                    for asset in sorted(WEB.glob("*.js")) + sorted(WEB.glob("*.css")):
                        stamp = int(asset.stat().st_mtime)
                        body = body.replace(f'"/{asset.name}"'.encode(), f'"/{asset.name}?v={stamp}"'.encode())
                return self.send(200, body, TYPES.get(file.suffix, "application/octet-stream"))
            self.send(404, b"Not found", "text/plain")

        def do_POST(self):
            try:
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length) or b"{}"
                body = json.loads(raw)
                if self.path == "/api/guide-import" and "data" not in body:
                    body = {"data": body}
            except (ValueError, json.JSONDecodeError):
                return self.send_json({"error": "Bad request"}, 400)
            try:
                if self.path == "/api/step":
                    with app.lock:
                        ok = app.progress.set_done(str(body.get("id")), bool(body.get("done")))
                    return self.send_json({"ok": ok}, 200 if ok else 404)
                if self.path == "/api/owned":
                    app.set_owned(str(body.get("kind")), body.get("key"), bool(body.get("owned")))
                    return self.send_json({"ok": True})
                if self.path == "/api/guide-import":
                    return self.send_json(app.guide_import(body.get("data")))
                if self.path == "/api/guide-import/apply":
                    return self.send_json(app.guide_import_apply(use=body.get("use", True) is not False))
                if self.path in ("/api/trade/pick", "/api/trade/scan", "/api/trade/compare", "/api/trade/find", "/api/trade/spend"):
                    fn = {"/api/trade/pick": app.trade_pick, "/api/trade/scan": app.trade_scan, "/api/trade/compare": app.trade_compare,
                          "/api/trade/find": app.trade_find, "/api/trade/spend": app.trade_spend}[self.path]
                    try:
                        return self.send_json(fn(body))
                    except (trade.TradeError, ValueError) as e:
                        return self.send_json({"error": str(e)}, 400)
                if self.path in ("/api/trade/plan", "/api/trade/link"):
                    try:
                        return self.send_json(app.trade_plan(body) if self.path.endswith("plan") else app.trade_link(body))
                    except trade.TradeError as e:
                        return self.send_json({"error": str(e)})
                if self.path == "/api/stage":  # the stage every page shows; null goes back to your progress
                    with app.lock:
                        app.set_stage(body.get("act"))
                    return self.send_json({"ok": True, "act": app.stage()})
                if self.path == "/api/stage-setup":  # follow one of the guide's setups for an act; null picks by level
                    with app.lock:
                        app.set_setup(int(body.get("act") or 0), body.get("title"))
                    return self.send_json({"ok": True, "picks": app.setup_picks()})
                if self.path == "/api/restart-admin":
                    ok = restart_as_admin()
                    if ok:  # the new copy takes over once this one is gone
                        threading.Timer(1.0, lambda: os._exit(0)).start()
                    return self.send_json({"ok": ok})
                if self.path == "/api/memory-sync":  # the Live sync switch in the sidebar, kept in data/settings.ini
                    on = bool(body.get("on"))
                    set_memory_sync(on)
                    app.memsync.pause(not on)
                    if on:
                        app.memsync.start()
                    return self.send_json({"ok": True, "on": memory_sync_on()})
                if self.path == "/api/app-update/check":
                    return self.send_json({**app.updater.check_now(), "enabled": app.updater.enabled})
                if self.path == "/api/app-update/apply":
                    ok = app.updater.apply()
                    if ok:  # the installer replaces this app and reopens it
                        threading.Timer(1.5, lambda: os._exit(0)).start()
                    return self.send_json({"ok": ok})
                if self.path == "/api/guide-update":
                    name = body.get("name") or None
                    if name and name not in available_guides():
                        raise ValueError("No such guide.")
                    return self.send_json(app.update_guide(name))
                if self.path == "/api/stash/check":
                    return self.send_json(app.memsync.check_stash())
                if self.path == "/api/stash/forget":
                    app.memsync.forget_stash()
                    return self.send_json({"ok": True})
                if self.path == "/api/sync":
                    live = memory_sync_on()
                    with app.memsync.lock:
                        mem_ok = live and app.memsync.check(force=True)
                    ok = mem_ok or app.pobsync.check(force=True)
                    return self.send_json({"ok": ok, "sync": app.sync_status()})
                if self.path == "/api/check":
                    return self.send_json(app.check_build(body))
                if self.path == "/api/guide":
                    app.use_guide(str(body.get("name", "")))
                    return self.send_json({"ok": True})
            except (PobError, GuideError, ValueError, mobalytics.ImportError_) as e:
                return self.send_json({"error": str(e)}, 400)
            self.send_json({"error": "Not found"}, 404)

    return Handler


def lan_address() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
    except OSError:
        return "your-pc-ip"


def memory_sync_on() -> bool:
    """Live sync from game memory: off with POE2_MEMORY_SYNC=0 in .env, or when the installer's
    "Live sync" box was left unticked (it writes data/settings.ini)."""
    if os.getenv("POE2_MEMORY_SYNC", "1").strip() == "0":
        return False
    import configparser
    ini = configparser.ConfigParser()
    ini.read(DATA / "settings.ini", encoding="utf-8")
    return ini.get("copilot", "memory_sync", fallback="1").strip() != "0"


def is_admin() -> bool:
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def restart_as_admin() -> bool:
    """Start the installed Copilot again as administrator (Windows asks first). True if it started;
    the new copy waits for this one to close."""
    if not getattr(sys, "frozen", False):
        return False
    import ctypes
    r = ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, "--after-restart", None, 1)
    return r > 32  # 32 or less: it didn't start, e.g. No on the Windows prompt


def set_memory_sync(on: bool):
    import configparser
    ini = configparser.ConfigParser()
    ini.read(DATA / "settings.ini", encoding="utf-8")
    if not ini.has_section("copilot"):
        ini.add_section("copilot")
    ini.set("copilot", "memory_sync", "1" if on else "0")
    DATA.mkdir(exist_ok=True)
    with open(DATA / "settings.ini", "w", encoding="utf-8") as f:
        ini.write(f)


_CLASSES = None


def portrait_for(name: str | None) -> str | None:
    """The class or ascendancy art for the sidebar card: /data/tree/class<Base>_Class<n>.webp (0 is the base class)."""
    global _CLASSES
    if not name:
        return None
    if _CLASSES is None:
        try:
            _CLASSES = json.loads(TREE_PATH.read_text(encoding="utf-8")).get("classes") or []
        except (OSError, ValueError):
            _CLASSES = []
    for c in _CLASSES:
        ascs = [a.get("name") if isinstance(a, dict) else a for a in c.get("ascendancies") or []]
        idx = 0 if c.get("name") == name else (ascs.index(name) + 1 if name in ascs else None)
        if idx is not None:
            f = WEB / "data" / "tree" / f"class{c['name'].replace(' ', '')}_Class{idx}.webp"
            return f"/data/tree/{f.name}" if f.exists() else None
    return None


class StartError(RuntimeError):
    pass


def start(port: int = 8765, lan: bool = False, ask: bool = True):
    """Set up the app and its web server: (server, url). Finds the log and character by itself
    (poe2helper/firstrun.py) when .env doesn't name them."""
    load_dotenv(ROOT / ".env")
    from poe2helper.firstrun import resolve
    log_path, character = resolve(DATA, ask=ask)
    if not log_path:
        raise StartError("Copilot can't find the Path of Exile 2 log (logs/Client.txt). Start the game once, then try again.")
    if not character:
        raise StartError("Copilot doesn't know your character yet. Level up once in the game, then start Copilot again.")
    saved = json.loads(UI_SETTINGS.read_text(encoding="utf-8")).get("guide") if UI_SETTINGS.exists() else None
    guides = available_guides()
    guide_name = saved if saved in guides else os.getenv("GUIDE", "").strip()
    if guide_name not in guides:
        guide_name = guides[0] if guides else guide_name
    try:
        app = App(log_path, character, guide_name)
    except GuideError as e:
        raise StartError(str(e))
    server = ThreadingHTTPServer(("0.0.0.0" if lan else "127.0.0.1", port), make_handler(app))
    return server, f"http://localhost:{port}"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=int(os.getenv("WEBUI_PORT", "8765")))
    ap.add_argument("--lan", action="store_true", help="let other devices on your network open it")
    ap.add_argument("--no-browser", action="store_true", help="don't open the page on start")
    args = ap.parse_args()
    try:
        server, url = start(args.port, args.lan)
    except StartError as e:
        sys.exit(str(e))
    print(f"PoE2 Copilot running at {url}")
    if args.lan:
        print(f"On your phone (same Wi-Fi): http://{lan_address()}:{args.port}")
    print("Ctrl+C to stop.")
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
