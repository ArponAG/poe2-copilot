"""Level and zone history for one character, read from Client.txt.

The log has no character name on zone lines, so a zone counts for the character
whose level-up came last before it. Breaks longer than BREAK between two lines
count as time away: the chart's clock skips them, so it shows play time.
"""

import re
from datetime import datetime
from pathlib import Path

from .logparse import AreaEntered, LevelUp, parse_line

BREAK = 15 * 60  # seconds

# an NPC or boss line, "Beira of the Rotten Pack: ...". Chat lines start with # @ $ or %, so they don't match.
SPEECH = re.compile(r"\[INFO Client \d+\] ([A-Z][^:#@$%\[\]]{1,60}?): ")
# log lines that look like speech but are the client talking
NOT_NPC = ("hash", "passive skill", "adapter", "disconnect", "Freeze actions", "Achivement", "Achievement")


class History:
    def __init__(self, log_path: Path, character: str):
        self.log_path, self.character = log_path, character
        self.offset = 0
        self.events: list[tuple[float, str, dict]] = []  # (unix time, kind, data)
        self.owner = None  # the character the latest level-up belonged to
        self.heard: dict[str, float] = {}  # NPC or boss name -> first time this character heard them
        self.anyone: set[str] = set()  # names any character heard: says which quests the log can show at all

    def _read(self):
        size = self.log_path.stat().st_size
        if size < self.offset:  # the log was cleared
            self.offset, self.events, self.owner, self.heard, self.anyone = 0, [], None, {}, set()
        if size == self.offset:
            return
        with open(self.log_path, "rb") as f:
            f.seek(self.offset)
            data = f.read()
        end = data.rfind(b"\n") + 1  # leave a half written last line for next time
        self.offset += end
        for raw in data[:end].decode("utf-8", "replace").splitlines():
            if "is now level" not in raw and "Generating level" not in raw:
                m = SPEECH.search(raw) if ": " in raw else None
                if m and not any(w in m.group(1) for w in NOT_NPC):
                    self.anyone.add(m.group(1))
                    if self.owner == self.character and m.group(1) not in self.heard:
                        self.heard[m.group(1)] = datetime.strptime(raw[:19], "%Y/%m/%d %H:%M:%S").timestamp()
                continue
            ev = parse_line(raw)
            if ev is None:
                continue
            t = datetime.strptime(ev.time, "%Y/%m/%d %H:%M:%S").timestamp()
            if isinstance(ev, LevelUp):
                self.owner = ev.name
                if ev.name == self.character:
                    self.events.append((t, "level", {"level": ev.level}))
            elif isinstance(ev, AreaEntered) and self.owner == self.character:
                self.events.append((t, "area", {"area_id": ev.area_id, "area_level": ev.area_level, "act": ev.act}))

    def reached_endgame(self) -> bool:
        """True once this character entered a map, the endgame town or any area of level 65 or more."""
        self._read()
        return any(kind == "area" and (d["area_id"].startswith("Map") or "Endgame" in d["area_id"] or (d.get("area_level") or 0) >= 65)
                   for _t, kind, d in self.events)

    def speakers(self) -> tuple[list[str], list[str]]:
        """NPCs and bosses this character heard talk (a boss talks when the fight starts and when it dies),
        and the names any character in the log heard."""
        self._read()
        return list(self.heard), sorted(self.anyone)

    def points(self) -> list[dict]:
        """One point per level-up or zone change, on a play-time clock in minutes."""
        self._read()
        out, clock, last, level = [], 0.0, None, 1
        for t, kind, d in self.events:
            if last is not None:
                gap = t - last
                clock += gap if gap <= BREAK else 0
            last = t
            if kind == "level":
                level = d["level"]
            out.append({"min": round(clock / 60, 1), "at": datetime.fromtimestamp(t).strftime("%b %d %H:%M"),
                        "kind": kind, "level": level, **d})
        return out
