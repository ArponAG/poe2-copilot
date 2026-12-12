"""Check Mobalytics guides for updates and post changes to a Discord webhook.

    python check_guides.py           check once
    python check_guides.py --loop    check at CHECK_TIMES every day (for Docker)
    python check_guides.py --dry-run check once, print the Discord message instead of sending it

Settings come from the environment (or ../.env):
  GUIDE_URL, BACKUP_GUIDE_URL   guide pages to watch (or GUIDE_URLS, comma separated)
  DISCORD_WEBHOOK_URL           where to post
  CHECK_TIMES                   e.g. 09:00,21:00 (default), in the TZ time zone
  DATA_DIR                      where the snapshot is kept (default ../data)

The guide page itself sits behind a Cloudflare challenge, so this asks the
site's public API for the guide's name and "updated at" time, the same values
the page shows.
"""

import argparse
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import requests
from dotenv import load_dotenv

API = "https://mobalytics.gg/api/poe-2/v1/graphql/query"
QUERY = """query Q($input: Poe2UserGeneratedDocumentInputBySlug!) {
  game: poe2 { documents { userGeneratedDocumentBySlug(input: $input) {
    error data { updatedAt data { name } } } } } }"""
URL_RE = re.compile(r"mobalytics\.gg/poe-2/(?P<type>[\w-]+)/(?P<slug>[\w-]+)")

HERE = Path(__file__).resolve().parent
load_dotenv(HERE.parent / ".env")
DATA_DIR = Path(os.getenv("DATA_DIR", HERE.parent / "data"))
SNAPSHOT = DATA_DIR / "guide_snapshots.json"


def guide_urls() -> list[str]:
    raw = os.getenv("GUIDE_URLS") or ",".join(filter(None, [os.getenv("GUIDE_URL"), os.getenv("BACKUP_GUIDE_URL")]))
    return [u.strip() for u in raw.split(",") if u.strip()]


def fetch(url: str) -> dict:
    m = URL_RE.search(url)
    if not m:
        raise ValueError(f"Not a Mobalytics PoE 2 guide link: {url}")
    r = requests.post(API, timeout=30, json={
        "query": QUERY, "variables": {"input": {"slug": m["slug"], "type": m["type"]}}})
    r.raise_for_status()
    body = r.json()
    if body.get("errors"):
        raise RuntimeError(body["errors"][0].get("message", "API error"))
    doc = body["data"]["game"]["documents"]["userGeneratedDocumentBySlug"]
    if doc.get("error") or not doc.get("data"):
        raise RuntimeError(f"Mobalytics says {doc.get('error') or 'no data'}")
    return {"name": doc["data"]["data"]["name"], "updated_at": doc["data"]["updatedAt"]}


def nice_time(iso: str) -> str:
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).strftime("%b %d, %Y %H:%M UTC")


def post(text: str, dry_run: bool):
    hook = os.getenv("DISCORD_WEBHOOK_URL", "").strip()
    if dry_run or not hook:
        print(("[dry run] " if dry_run else "[no DISCORD_WEBHOOK_URL] ") + text)
        return
    r = requests.post(hook, json={"content": text, "username": "PoE 2 guide watch"}, timeout=30)
    r.raise_for_status()


def check_once(dry_run: bool = False):
    snap = json.loads(SNAPSHOT.read_text(encoding="utf-8")) if SNAPSHOT.exists() else {}
    for url in guide_urls():
        old = snap.get(url, {})
        try:
            now = fetch(url)
        except Exception as e:
            msg = f"Couldn't check {url}: {e}"
            print(msg)
            if old.get("last_error") != str(e):  # report each new error once
                post(f"{msg}", dry_run)
            snap[url] = {**old, "last_error": str(e)}
            continue
        if not old.get("updated_at"):
            post(f"Now watching **{now['name']}** (last updated {nice_time(now['updated_at'])})\n<{url}>", dry_run)
        elif now["updated_at"] != old["updated_at"]:
            post(f"**{now['name']}** was updated: {nice_time(old['updated_at'])} -> "
                 f"{nice_time(now['updated_at'])}\n<{url}>", dry_run)
        else:
            print(f"No change: {now['name']} ({now['updated_at']})")
        snap[url] = {**now, "checked_at": datetime.now().isoformat(timespec="seconds")}
    if not dry_run:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        SNAPSHOT.write_text(json.dumps(snap, indent=2), encoding="utf-8")


def next_run(times: list[str]) -> datetime:
    now = datetime.now()
    options = []
    for t in times:
        h, m = map(int, t.split(":"))
        run = now.replace(hour=h, minute=m, second=0, microsecond=0)
        options.append(run if run > now else run + timedelta(days=1))
    return min(options)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--loop", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    if not guide_urls():
        sys.exit("Set GUIDE_URL (or GUIDE_URLS) in .env")
    if not args.loop:
        check_once(args.dry_run)
        return
    times = [t.strip() for t in os.getenv("CHECK_TIMES", "09:00,21:00").split(",") if t.strip()]
    print(f"Watching {len(guide_urls())} guides, checking at {', '.join(times)}", flush=True)
    check_once(args.dry_run)
    while True:
        run = next_run(times)
        print(f"Next check at {run:%Y-%m-%d %H:%M}", flush=True)
        time.sleep(max(1, (run - datetime.now()).total_seconds()))
        check_once(args.dry_run)


if __name__ == "__main__":
    main()
