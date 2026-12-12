"""Follow Client.txt live and keep the character's level and zone in a JSON file.

The watcher only reads the log file. It remembers how far it read (the byte
offset), so a restart picks up where it stopped instead of re-reading 80 MB.
"""

import json
import os
import time
from dataclasses import asdict
from pathlib import Path

from .logparse import AreaEntered, LevelUp, ZoneName, parse_line

# With no saved offset, read only the end of the log to find the current state.
CATCH_UP_BYTES = 5 * 1024 * 1024
POLL_SECONDS = 0.5


def load_state(path: Path) -> dict:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {}


def save_state(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def recent_characters(log_path: Path) -> dict[str, str]:
    """Names and classes that levelled up near the end of the log. Includes other players."""
    found = {}
    for line in _read_tail(log_path):
        ev = parse_line(line)
        if isinstance(ev, LevelUp):
            found[ev.name] = ev.cls
    return found


def _read_tail(log_path: Path):
    size = log_path.stat().st_size
    with open(log_path, "rb") as f:
        f.seek(max(0, size - CATCH_UP_BYTES))
        if f.tell():
            f.readline()  # skip the partial first line
        for raw in f:
            yield raw.decode("utf-8", errors="replace")


class LogWatcher:
    def __init__(self, log_path: Path, state_path: Path, character: str, on_event=None):
        self.log_path = log_path
        self.state_path = state_path
        self.character = character
        self.on_event = on_event or (lambda event, state: None)
        self.state = load_state(state_path)
        if self.state.get("character") != character:
            # A different character: keep the read position, reset the rest.
            self.state = {"log_offset": self.state.get("log_offset")}
        self.state["character"] = character

    def _start_offset(self, f) -> int:
        size = os.fstat(f.fileno()).st_size
        offset = self.state.get("log_offset")
        if offset is None or offset > size:  # first run, or the log was cleared
            offset = max(0, size - CATCH_UP_BYTES) if offset is None else 0
            f.seek(offset)
            if offset:
                f.readline()
            return f.tell()
        return offset

    def _apply(self, event) -> bool:
        s = self.state
        if isinstance(event, LevelUp):
            if event.name != self.character:
                return False
            s["class"] = event.cls
            s["level"] = event.level
            s["last_level_up"] = {"level": event.level, "time": event.time}
        elif isinstance(event, AreaEntered):
            s.update(area_id=event.area_id, area_level=event.area_level, act=event.act,
                     zone=event.area_id, entered_at=event.time)
        elif isinstance(event, ZoneName):
            if s.get("zone") == event.name:
                return False
            s["zone"] = event.name
        return True

    def run(self, follow: bool = True) -> dict:
        """Read new lines. With follow=False, stop at the end of the file."""
        with open(self.log_path, "rb") as f:
            f.seek(self._start_offset(f))
            # Lines already in the log at start only update the state; only new ones are announced.
            live_from = os.fstat(f.fileno()).st_size
            buf = b""
            while True:
                chunk = f.read(65536)
                if not chunk:
                    if not follow:
                        break
                    if os.path.getsize(self.log_path) < f.tell():  # log cleared while running
                        f.seek(0)
                        buf = b""
                    time.sleep(POLL_SECONDS)
                    continue
                buf += chunk
                *lines, buf = buf.split(b"\n")
                changed = False
                pos = f.tell() - len(buf) - sum(len(r) + 1 for r in lines)
                for raw in lines:
                    pos += len(raw) + 1
                    event = parse_line(raw.decode("utf-8", errors="replace").rstrip("\r"))
                    if event and self._apply(event):
                        changed = True
                        if pos > live_from:
                            self.on_event(event, self.state)
                self.state["log_offset"] = f.tell() - len(buf)
                if changed:
                    self.state["updated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
                    save_state(self.state_path, self.state)
        save_state(self.state_path, self.state)
        return self.state


def event_to_dict(event) -> dict:
    return {"type": type(event).__name__, **asdict(event)}
