"""Level and zone history for one character, read from Client.txt.

The log has no character name on zone lines, so a zone counts for the character
whose level-up came last before it. Breaks longer than BREAK between two lines
count as time away: the chart's clock skips them, so it shows play time.
"""

from datetime import datetime
from pathlib import Path

from .logparse import AreaEntered, LevelUp, parse_line

BREAK = 15 * 60  # seconds


class History:
    def __init__(self, log_path: Path, character: str):
        self.log_path, self.character = log_path, character
        self.offset = 0
        self.events: list[tuple[float, str, dict]] = []  # (unix time, kind, data)
        self.owner = None  # the character the latest level-up belonged to

    def _read(self):
        size = self.log_path.stat().st_size
        if size < self.offset:  # the log was cleared
            self.offset, self.events, self.owner = 0, [], None
        if size == self.offset:
            return
        with open(self.log_path, "rb") as f:
            f.seek(self.offset)
            data = f.read()
        end = data.rfind(b"\n") + 1  # leave a half written last line for next time
        self.offset += end
        for raw in data[:end].decode("utf-8", "replace").splitlines():
            if "is now level" not in raw and "Generating level" not in raw:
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
