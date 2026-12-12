"""Live guide helper: follows Client.txt and shows what to do next.

    python helper.py

Keys (Windows): d = mark the top ready step done, u = undo, q = quit.
"""

import os
import sys
import threading
import time
from collections import deque
from pathlib import Path

from dotenv import load_dotenv
from rich.console import Console, Group
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from poe2helper.guide import GuideError, load_guide
from poe2helper.progress import Progress
from poe2helper.watcher import LogWatcher

try:
    import msvcrt  # Windows only
except ImportError:
    msvcrt = None

ROOT = Path(__file__).parent
KIND_STYLE = {"gem": "cyan", "gear": "yellow", "level": "magenta", "ascendancy": "green", "tip": "dim", "quest": "blue"}


def level_gap(level, area_level) -> Text:
    if not level or not area_level:
        return Text("")
    gap = level - area_level
    if gap <= -3:
        return Text(f"  {-gap} levels under the area", style="bold red")
    if gap < 0:
        return Text(f"  {-gap} under the area", style="yellow")
    return Text(f"  +{gap} over the area" if gap else "  same as the area", style="green")


def render(state: dict, progress: Progress, alerts: deque, has_keys: bool):
    level = state.get("level")
    head = Text()
    head.append(f"{state.get('character', '?')}", style="bold")
    head.append(f"  {state.get('class', '')}  ")
    head.append(f"Level {level or '?'}", style="bold magenta")
    head.append("    ")
    head.append(f"{state.get('zone') or '?'}", style="bold cyan")
    act = progress.act_data()
    head.append(f"  ({act['title']}")
    if state.get("area_level"):
        head.append(f", area level {state['area_level']}")
    head.append(")")
    head.append_text(level_gap(level, state.get("area_level")))

    nxt = Table.grid(padding=(0, 1))
    nxt.add_column(width=2)
    nxt.add_column()
    nxt.add_column(style="dim")
    steps = progress.next_steps(6)
    for step, st in steps:
        mark = Text(">", style="bold green") if st == "now" else Text("-", style="dim")
        text = Text(step["text"], style=KIND_STYLE.get(step["kind"], "") if st == "now" else "dim")
        when = progress.when(step) if st == "later" or "min_level" in step else ""
        if step["act"] != (progress.act or 1):
            when = f"act {step['act']} " + when
        nxt.add_row(mark, text, when)
    if not steps:
        nxt.add_row("", Text("Nothing left for this act in the guide.", style="dim"), "")

    gems = Table(box=None, pad_edge=False, show_header=True, header_style="bold")
    gems.add_column("Skill")
    gems.add_column("Supports", style="dim")
    gems.add_column("Set", style="dim")
    for g in act["gems"]:
        gems.add_row(g["skill"], ", ".join(g["supports"]) or "-", g.get("set") or ("spirit" if g.get("spirit") else ""))
    if not act["gems"]:
        gems.add_row("(the guide has no gems for this act yet)", "", "")

    log = Text()
    for t, kind, msg in list(alerts)[-6:]:
        log.append(f"{t}  ", style="dim")
        log.append(msg + "\n", style="bold red" if kind == "warn" else "white")

    keys = "d = done with top step   u = undo   q = quit" if has_keys else "Ctrl+C to quit"
    return Group(
        Panel(head, title="PoE2 Copilot", subtitle=progress.guide["guide"]["name"], subtitle_align="right"),
        Panel(nxt, title="Next up"),
        Panel(gems, title=f"Gems for {act['title']}"),
        Panel(log or Text("Nothing yet. Level up or change zones.", style="dim"), title="Alerts"),
        Text(keys, style="dim"),
    )


def main():
    load_dotenv(ROOT / ".env")
    log_path = Path(os.getenv("POE2_LOG_PATH", ""))
    character = os.getenv("POE2_CHARACTER", "").strip()
    guide_name = os.getenv("GUIDE", "").strip()
    if not log_path.is_file():
        sys.exit(f"Can't find the log at '{log_path}'. Set POE2_LOG_PATH in .env.")
    if not character:
        sys.exit("Set POE2_CHARACTER in .env (run watch_log.py to see names).")
    try:
        guide = load_guide(guide_name)
    except GuideError as e:
        sys.exit(str(e))

    progress = Progress(guide, guide_name, character, ROOT / "data" / "progress.json")
    alerts: deque = deque(maxlen=20)
    lock = threading.Lock()
    console = Console()

    def on_event(event, state):
        with lock:
            for kind, msg in progress.on_event(event, state):
                alerts.append((time.strftime("%H:%M"), kind, msg))
                console.bell()

    watcher = LogWatcher(log_path, ROOT / "data" / "state.json", character, on_event=on_event)
    watcher.run(follow=False)  # catch up first, without alerts
    progress.sync(watcher.state)
    progress.save()
    threading.Thread(target=watcher.run, kwargs={"follow": True}, daemon=True).start()

    has_keys = msvcrt is not None and sys.stdin.isatty()
    with Live(render(watcher.state, progress, alerts, has_keys), console=console, refresh_per_second=4, screen=False) as live:
        try:
            while True:
                if has_keys and msvcrt.kbhit():
                    key = msvcrt.getwch().lower()
                    with lock:
                        if key == "q":
                            break
                        if key == "d" and (step := progress.mark_top_done()):
                            alerts.append((time.strftime("%H:%M"), "info", f"Done: {step['text']}"))
                        if key == "u" and progress.undo():
                            alerts.append((time.strftime("%H:%M"), "info", "Undid the last done step"))
                with lock:
                    live.update(render(watcher.state, progress, alerts, has_keys))
                time.sleep(0.25)
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
