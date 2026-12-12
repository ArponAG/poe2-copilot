"""Follow PoE 2's Client.txt and print level-ups and zone changes.

    python watch_log.py           follow live (Ctrl+C to stop)
    python watch_log.py --once    read up to the end of the log, print the state, exit
"""

import argparse
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

from poe2helper.logparse import AreaEntered, LevelUp, ZoneName
from poe2helper.watcher import LogWatcher, recent_characters

ROOT = Path(__file__).parent
STATE_PATH = ROOT / "data" / "state.json"


def print_event(event, state):
    if isinstance(event, LevelUp):
        print(f"[{event.time}] LEVEL UP  {event.name} is now level {event.level}")
    elif isinstance(event, AreaEntered):
        act = f"act {event.act}" if event.act else "no act"
        print(f"[{event.time}] AREA      {event.area_id} (area level {event.area_level}, {act})")
    elif isinstance(event, ZoneName):
        print(f"[{event.time}] ZONE      {event.name}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--once", action="store_true", help="read to the end of the log and exit")
    args = ap.parse_args()

    load_dotenv(ROOT / ".env")
    log_path = Path(os.getenv("POE2_LOG_PATH", ""))
    character = os.getenv("POE2_CHARACTER", "").strip()

    if not log_path.is_file():
        sys.exit(f"Can't find the log at '{log_path}'. Set POE2_LOG_PATH in .env.")
    if not character:
        names = recent_characters(log_path)
        listed = "\n".join(f"  {n} ({c})" for n, c in names.items()) or "  (none yet, level up once first)"
        sys.exit("Set POE2_CHARACTER in .env to your character's name.\n"
                 "Names that levelled up recently (other players show up too):\n" + listed)

    watcher = LogWatcher(log_path, STATE_PATH, character, on_event=print_event)
    if args.once:
        print(json.dumps(watcher.run(follow=False), indent=2))
        return
    print(f"Watching {log_path} for {character}. Ctrl+C to stop.")
    try:
        watcher.run(follow=True)
    except KeyboardInterrupt:
        print("\nStopped. State saved to", STATE_PATH)


if __name__ == "__main__":
    main()
