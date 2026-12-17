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


def _contains(lv, level) -> bool:
    return bool(lv) and lv[0] is not None and lv[0] <= level and (lv[1] is None or level <= lv[1])


def stage_for(guide: dict, act: int, level: int | None, pick: str | None = None) -> dict | None:
    """The guide's other setup for this act that applies now, or None for the act's own setup.
    One you picked wins ("Level 1 - 22 (Maces)"). Otherwise your level picks it: Fubgun's act 2 follows
    "lvl 28-40", but at level 20 its "lvl 15-27" setup is the one to play."""
    a = next((x for x in guide.get("acts", []) if x["act"] == act), None)
    if not a or not a.get("stages"):
        return None
    if pick:
        hit = next((s for s in a["stages"] if s.get("title", "").strip() == pick.strip()), None)
        if hit:
            return None if hit.get("used") else (hit if hit.get("gems") else None)
    if not level:
        return None
    used = next((s for s in a["stages"] if s.get("used")), None)
    ulv = (used or {}).get("level_range")
    if _contains(ulv, level):
        return None
    fits = [s for s in a["stages"] if not s.get("used") and s.get("gems") and _contains(s.get("level_range"), level)]
    if fits:
        # the stage made for these levels: the narrowest, then the latest start
        return min(fits, key=lambda s: ((s["level_range"][1] or 99) - s["level_range"][0], -s["level_range"][0]))
    # below every stage's range: the earliest stage that ends before the act's own one starts
    start = ulv[0] if ulv else None
    early = [s for s in a["stages"] if not s.get("used") and s.get("gems") and s.get("level_range")
             and s["level_range"][1] is not None and level <= s["level_range"][1] and (start is None or s["level_range"][1] < start)]
    return min(early, key=lambda s: s["level_range"][1]) if early else None


def early_stage(guide: dict, act: int, level: int | None) -> dict | None:
    return stage_for(guide, act, level)


def guide_for_level(guide: dict, act: int, level: int | None, picks: dict | None = None) -> dict:
    """The guide with each act's setup swapped for the stage that applies: the one you picked for any act,
    and for the act you're in, the one your level is in."""
    picks = picks or {}
    acts, changed = [], False
    for x in guide["acts"]:
        st = stage_for(guide, x["act"], level if x["act"] == act else None, picks.get(str(x["act"])))
        if st:
            x = dict(x, gems=st["gems"], stage=st["title"], early=st["title"],
                     **({"sections": st["sections"]} if st.get("sections") else {}),
                     **({"requirements": st["requirements"]} if st.get("requirements") else {}))
            changed = True
        acts.append(x)
    return {**guide, "acts": acts} if changed else guide


def ahead_setups(guide: dict, act: int, level: int | None, socketed: dict) -> dict:
    """Skills you've already set up the way a later act wants: {skill: {"act", "supports", "ok"}}.
    A later act counts when it's the next one or your level has reached it. The act whose list matches
    more of your socketed supports wins (a tie goes to the later act if you hold one of its own supports). ok is every support any of those acts
    uses on the skill, so none of them counts as wrong."""
    cur = setup_act(guide, act)
    later = [a for a in sorted(guide.get("acts", []), key=lambda a: a["act"])
             if a["act"] > cur["act"] and a.get("gems") and setup_act(guide, a["act"]) is a
             and (a["act"] == act + 1 or (level and (a.get("level_range") or [None])[0] is not None
                                           and level >= a["level_range"][0]))]
    out = {}
    for g in cur.get("gems") or []:
        sk, have = g["skill"], set(socketed.get(g["skill"]) or [])
        if not have:
            continue
        best, score = None, len(have & set(g.get("supports") or []))
        ok = set(g.get("supports") or [])
        for a in later:
            lg = next((x for x in a["gems"] if x["skill"] == sk), None)
            if not lg:
                continue
            ok |= set(lg.get("supports") or [])
            s = len(have & set(lg.get("supports") or []))
            # a tie goes to the later act when you hold one of its own supports: you're moving to it
            if s > score or (s == score and s and have & (set(lg.get("supports") or []) - set(g.get("supports") or []))):
                best, score = (a["act"], lg), s
        if best:
            out[sk] = {"act": best[0], "supports": list(best[1].get("supports") or []), "ok": sorted(ok)}
        elif ok != set(g.get("supports") or []):
            out[sk] = {"act": None, "supports": list(g.get("supports") or []), "ok": sorted(ok)}
    return out


def with_ahead(guide: dict, act: int, ahead: dict) -> dict:
    """The guide with your act's setup following each skill's later-act setup from ahead_setups."""
    if not ahead:
        return guide
    sa = setup_act(guide, act)["act"]
    acts = []
    for a in guide["acts"]:
        if a["act"] == sa:
            gems = []
            for g in a.get("gems") or []:
                x = ahead.get(g["skill"])
                gems.append(dict(g, supports=x["supports"], ok_supports=x["ok"], **({"ahead": x["act"]} if x["act"] else {}))
                            if x else g)
            a = dict(a, gems=gems)
        acts.append(a)
    return {**guide, "acts": acts}
