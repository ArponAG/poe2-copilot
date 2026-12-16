"""Track where you are in the guide and decide what to alert on.

A step's trigger says when it becomes relevant:
  {"level": 10}        once you reach character level 10
  {"area_id": "G1_12"} once you enter that zone
  no trigger           as soon as you're in that act
A "level" step with before_zone and min_level is done by itself once you
reach min_level, and warns you if you get near that zone under-levelled.
Other steps are marked done by hand (the d key in the helper).
"""

import json
import os
from pathlib import Path

from .guide import all_steps
from .logparse import AreaEntered, LevelUp


class Progress:
    def __init__(self, guide: dict, guide_name: str, character: str, path: Path):
        self.guide = guide
        self.path = path
        self.key = f"{character}|{guide_name}"
        self.steps = list(all_steps(guide))
        self.zones = {}  # area_id -> {"name", "act", "prev"}
        for act in guide["acts"]:
            prev = None
            for z in act["zones"]:
                self.zones[z["area_id"]] = {"name": z["name"], "act": act["act"], "prev": prev,
                                            "area_level": z.get("area_level"), "town": z.get("town", False)}
                if not z.get("town"):
                    prev = z["area_id"]
        everything = self._load_all()
        saved = everything.get(self.key, {})
        self.done = list(saved.get("done", []))
        # zones you visited are the character's, whichever guide you followed then
        self.visited = set(saved.get("visited", [])).union(
            *[v.get("visited", []) for k, v in everything.items() if k.split("|")[0] == character])
        self.act = saved.get("act")
        self.level = saved.get("level")
        self.here = None  # area id you're in
        self.extra_done = None  # optional check, e.g. "you own this step's gem"
        self.other = None  # optional check: a step that isn't for you (another ascendancy's node)

    # ---- saving -------------------------------------------------------
    def _load_all(self) -> dict:
        return json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {}

    def save(self):
        data = self._load_all()
        data[self.key] = {"done": self.done, "visited": sorted(self.visited), "act": self.act, "level": self.level}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)

    # ---- reading state ------------------------------------------------
    def sync(self, state: dict):
        """Catch up with the watcher's state, e.g. at start."""
        if state.get("level"):
            self.level = state["level"]
        if state.get("area_id"):
            self.visited.add(state["area_id"])
            self.here = state["area_id"]
        self.act = self.current_act(state)

    def act_for_level(self, level: int) -> int:
        """The last act that starts at or below this level (guides often leave an act's top level out)."""
        best = self.guide["acts"][0]["act"]
        for act in self.guide["acts"]:
            lo = (act.get("level_range") or [None])[0]
            if lo is not None and lo <= level:
                best = act["act"]
        return best

    def current_act(self, state: dict) -> int:
        level = state.get("level") or self.level or 0
        by_level = self.act_for_level(level) if level else None
        act = state.get("act") or self.act  # in a hideout or map: the last act you were in
        # a quick trip back to an old town (a level 64 in act 2) isn't the act you're playing
        if act and by_level and act < by_level - 1:
            return by_level
        return act or by_level or self.act_for_level(1)

    def zone_name(self, area_id: str | None) -> str:
        return self.zones.get(area_id, {}).get("name", area_id or "?")

    def status(self, step: dict) -> str:
        """'done', 'now', 'later', or 'other' for a step that isn't for you (another ascendancy's node)."""
        if step["id"] in self.done or (self.extra_done and self.extra_done(step)):
            return "done"
        if self.other and self.other(step):
            return "other"
        if step.get("act", 0) > (self.act or 1):
            return "later"  # a step of an act you haven't reached
        level = self.level or 0
        if "min_level" in step:
            return "done" if level >= step["min_level"] else "now"
        t = step.get("trigger", {})
        if "level" in t and level < t["level"]:
            return "later"
        if "area_id" in t and not self.passed(t["area_id"]):
            return "later"
        return "now"

    def passed(self, area_id: str) -> bool:
        """Visited, or a zone of an earlier act, or an easier zone of this act than the one you're in."""
        if area_id in self.visited:
            return True
        z = self.zones.get(area_id)
        if not z:
            return False
        if z["act"] < (self.act or 1):
            return True
        here = self.zones.get(self.here, {})
        if z["town"] and z["act"] == here.get("act"):
            return True  # you pass through the act's town early
        return (z["act"] == here.get("act") and z["area_level"] is not None
                and here.get("area_level") is not None and z["area_level"] < here["area_level"])

    def when(self, step: dict) -> str:
        t = step.get("trigger", {})
        if "min_level" in step:
            return f"before {self.zone_name(step['before_zone'])}"
        if "level" in t:
            return f"at level {t['level']}"
        if "area_id" in t:
            return f"in {self.zone_name(t['area_id'])}"
        return ""

    def next_steps(self, n: int = 5) -> list[tuple[dict, str]]:
        """Open steps of the current act, ready ones first, topped up from the next act."""
        act = self.act or 1
        open_steps = [(s, self.status(s)) for s in self.steps if s["act"] >= act]
        open_steps = [(s, st) for s, st in open_steps if st not in ("done", "other")]
        current = [x for x in open_steps if x[0]["act"] == act]
        current.sort(key=lambda x: x[1] != "now")  # stable: keeps guide order
        later = [x for x in open_steps if x[0]["act"] > act]
        return (current + later)[:n]

    def act_data(self) -> dict:
        for act in self.guide["acts"]:
            if act["act"] == (self.act or 1):
                return act
        return self.guide["acts"][0]

    # ---- marking ------------------------------------------------------
    def mark_top_done(self) -> dict | None:
        for step, st in self.next_steps():
            if st == "now" and "min_level" not in step:
                self.done.append(step["id"])
                self.save()
                return step
        return None

    def set_done(self, step_id: str, done: bool) -> bool:
        if not any(s["id"] == step_id for s in self.steps):
            return False
        if done and step_id not in self.done:
            self.done.append(step_id)
        elif not done and step_id in self.done:
            self.done.remove(step_id)
        self.save()
        return True

    def act_steps(self, act: int | None = None) -> list[tuple[dict, str]]:
        act = act or self.act or 1
        return [(s, self.status(s)) for s in self.steps if s["act"] == act]

    def undo(self) -> str | None:
        if self.done:
            sid = self.done.pop()
            self.save()
            return sid
        return None

    # ---- events -------------------------------------------------------
    def on_event(self, event, state: dict) -> list[tuple[str, str]]:
        """Update from a new log event. Returns alerts as (level, text), level 'info' or 'warn'."""
        alerts = []
        old_level, old_act = self.level or 0, self.act
        if isinstance(event, LevelUp):
            self.level = event.level
            alerts.append(("info", f"Level {event.level}"))
            for s in self.steps:
                if s["id"] in self.done or s["act"] < (self.act or 1):
                    continue
                lvl = s.get("trigger", {}).get("level")
                if lvl and old_level < lvl <= event.level:
                    alerts.append(("info", s["text"]))
                if "min_level" in s and old_level < s["min_level"] <= event.level:
                    alerts.append(("info", f"Level {s['min_level']} reached: ready for {self.zone_name(s['before_zone'])}"))
        elif isinstance(event, AreaEntered):
            first_visit = event.area_id not in self.visited
            self.visited.add(event.area_id)
            self.here = event.area_id
            self.act = self.current_act(state)
            if old_act and self.act and self.act > old_act:
                alerts.append(("info", f"Act {self.act} started"))
            for s in self.steps:
                if s["id"] in self.done:
                    continue
                if first_visit and s.get("trigger", {}).get("area_id") == event.area_id:
                    alerts.append(("info", s["text"]))
                if "min_level" in s and (self.level or 0) < s["min_level"]:
                    boss = s["before_zone"]
                    if event.area_id in (boss, self.zones.get(boss, {}).get("prev")):
                        alerts.append(("warn", f"{s['text']}. You're level {self.level}."))
        else:
            return alerts
        self.save()
        return alerts
