"""Re-read every saved guide with the current parser and say what it would lose. Run it before a release.

    python tools/check_guides.py            use each guide's saved source.json
    python tools/check_guides.py --fetch    download each guide again first (needs the internet)
    python tools/check_guides.py -v         also list changes that aren't problems

Exits with 1 when a guide loses something (an act's gems, a rotation, the level-up order) or fails to import.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from poe2helper import guidecheck, maxroll, mobalytics  # noqa: E402


def read_again(folder: Path, fetch: bool) -> dict:
    src = folder / "source.json"
    if fetch:
        url = json.loads((folder / "steps.json").read_text(encoding="utf-8"))["guide"].get("url") or ""
        if "mobalytics" in url:
            return mobalytics.parse(mobalytics.fetch(url))
        if "maxroll" in url:
            return maxroll.parse(maxroll.fetch(url))
        raise ValueError("no Mobalytics or Maxroll link")
    if not src.exists():
        raise ValueError("no source.json here, run with --fetch")
    payload = json.loads(src.read_text(encoding="utf-8"))
    return maxroll.parse(payload) if "maxroll" in str(payload.get("source", "")) else mobalytics.parse(payload)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("-v", "--verbose", action="store_true")
    ap.add_argument("guides", nargs="*", help="guide folder names (default: all)")
    a = ap.parse_args()
    folders = [ROOT / "guide" / g for g in a.guides] or sorted(p.parent for p in (ROOT / "guide").glob("*/steps.json"))
    bad = 0
    for folder in folders:
        saved = json.loads((folder / "steps.json").read_text(encoding="utf-8"))
        try:
            new = read_again(folder, a.fetch)
        except Exception as e:
            print(f"FAIL {folder.name}: the import failed ({e})")
            bad += 1
            continue
        r = guidecheck.compare(saved["acts"], new["acts"], new.get("endgame"))
        print(f"{'FAIL' if r['problems'] else 'ok  '} {folder.name}" + (f": {len(r['changes'])} changes" if r["changes"] else ""))
        for p in r["problems"]:
            print(f"     {p}")
        if a.verbose:
            for c in r["changes"]:
                print(f"     ~ {c}")
        bad += bool(r["problems"])
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
