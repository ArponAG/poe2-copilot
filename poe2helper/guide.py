"""Load a guide from guide/<name>/steps.json and check its shape.

Each guide lives in its own folder, so friends can add other guides and pick
one with GUIDE=<folder name> in .env.

    python -m poe2helper.guide            summary of the guide in .env
    python -m poe2helper.guide <name>     summary of another guide
"""

import json
import os
import sys
from pathlib import Path

GUIDE_DIR = Path(__file__).parent.parent / "guide"
STEP_KINDS = {"gem", "gear", "level", "ascendancy", "tip", "quest"}


class GuideError(ValueError):
    pass


def available_guides() -> list[str]:
    return sorted(p.parent.name for p in GUIDE_DIR.glob("*/steps.json"))


def load_guide(name: str) -> dict:
    path = GUIDE_DIR / name / "steps.json"
    if not path.is_file():
        raise GuideError(f"No guide '{name}'. Guides found: {', '.join(available_guides()) or 'none'}")
    try:
        guide = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise GuideError(f"{path} is not valid JSON: {e}") from e
    check_guide(guide, path)
    return guide


def check_guide(guide: dict, path) -> None:
    problems = []
    if not guide.get("guide", {}).get("name"):
        problems.append("guide.name is missing")
    ids = set()
    for act in guide.get("acts", []):
        a = act.get("act")
        if not isinstance(a, int):
            problems.append(f"an act has no number: {act.get('title')}")
        for step in act.get("steps", []):
            sid = step.get("id")
            if not sid or sid in ids:
                problems.append(f"act {a}: step id missing or repeated: {sid}")
            ids.add(sid)
            if step.get("kind") not in STEP_KINDS:
                problems.append(f"{sid}: kind must be one of {sorted(STEP_KINDS)}")
            if not step.get("text"):
                problems.append(f"{sid}: text is missing")
    if problems:
        raise GuideError(f"{path} has problems:\n  " + "\n  ".join(problems))


def setup_act(guide: dict, act: int) -> dict:
    """The act whose gem setup applies at this act: the act itself, or for an act with no gems yet
    (the author's placeholder, "ACT 5 & 6" today) the newest earlier act that has them."""
    acts = sorted(guide["acts"], key=lambda a: a["act"])
    here = next((a for a in acts if a["act"] == act), None)
    if here and here.get("gems"):
        return here
    earlier = [a for a in acts if a["act"] <= act and a.get("gems")]
    return earlier[-1] if earlier else (here or acts[0])


def optional_skills(guide: dict, act: int) -> set[str]:
    """Skills the author calls optional by this act ("use Duplicity only once you're comfortable")."""
    out = set()
    for a in guide.get("acts", []):
        sec = a.get("sections") or {}
        if a["act"] <= act and not sec.get("draft"):
            out |= set(sec.get("optional") or [])
    return out


def all_steps(guide: dict):
    """Every step in order, with its act number added.

    A gem step for a skill the guide no longer uses in that act or any later one is left out:
    a hand-written step can outlive the guide's skill list after an update."""
    used = {}  # skill -> the last act whose setup has it
    for act in guide["acts"]:
        for g in act.get("gems", []):
            used[g["skill"]] = max(used.get(g["skill"], 0), act["act"])
    for act in guide["acts"]:
        for step in act.get("steps", []):
            if used and step.get("kind") == "gem" and step.get("gem") and used.get(step["gem"], 0) < act["act"]:
                continue
            yield {**step, "act": act["act"]}


def main():
    from dotenv import load_dotenv
    load_dotenv(GUIDE_DIR.parent / ".env")
    name = sys.argv[1] if len(sys.argv) > 1 else os.getenv("GUIDE", "").strip()
    if not name:
        sys.exit(f"Set GUIDE in .env. Guides found: {', '.join(available_guides())}")
    try:
        guide = load_guide(name)
    except GuideError as e:
        sys.exit(str(e))
    g = guide["guide"]
    print(f"{g['name']} by {g.get('author', '?')} ({g.get('class')} / {g.get('ascendancy')})")
    print(f"Guide updated {g.get('guide_updated_at', '?')}, copied {g.get('copied_on', '?')}\n")
    for act in guide["acts"]:
        lo, hi = act["level_range"]
        print(f"Act {act['act']}  levels {lo}-{hi or '?'}  {len(act['zones'])} zones, "
              f"{len(act['steps'])} steps, {len(act['gems'])} gem setups")
        for s in act["steps"]:
            t = s.get("trigger", {})
            when = (f"lvl {t['level']}" if "level" in t else f"in {t['area_id']}" if "area_id" in t
                    else f"before {s['before_zone']}" if "before_zone" in s else "when you can")
            print(f"    [{s['kind']:<10}] {when:<14} {s['text']}")
    print(f"\nAscendancy order: {', '.join(guide['ascendancy']['order'])}")


if __name__ == "__main__":
    main()


def early_stage(guide: dict, act: int, level: int | None) -> dict | None:
    """The guide's earlier setup for this act when your level is still in it: Fubgun's act 1 follows
    "lvl 6-14", but at level 3 its "lvl 1-5" setup is the one to play."""
    a = next((x for x in guide.get("acts", []) if x["act"] == act), None)
    if not a or not level:
        return None
    used = next((s for s in a.get("stages", []) if s.get("used")), None)
    start = (used or {}).get("level_range", [None])[0] if used and used.get("level_range") else None
    for s in a.get("stages", []):
        lv = s.get("level_range")
        if s.get("used") or not s.get("gems") or not lv or lv[1] is None:
            continue
        if level <= lv[1] and (start is None or lv[1] < start):
            return s
    return None


def guide_for_level(guide: dict, act: int, level: int | None) -> dict:
    """The guide with this act's setup swapped for its earlier stage while your level is in that stage."""
    st = early_stage(guide, act, level)
    if not st:
        return guide
    acts = [dict(x, gems=st["gems"], early=st["title"]) if x["act"] == act else x for x in guide["acts"]]
    return {**guide, "acts": acts}
