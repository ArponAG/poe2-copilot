"""Check a guide import: read the guide again with the current parser and compare it with what's saved.

A parser change or a change on the guide site can quietly drop parts of a guide (an act's gems, a rotation).
compare() lists what got lost, in words the Guides page can show ("act 5 lost its gems"), and what only changed.
webui.py runs it at start and every 6 hours; tools/check_guides.py runs it before a release.
"""


def _skills(steps):
    return [s.get("skill") for s in steps or [] if s.get("skill")]


def summary(acts: list[dict]) -> dict[int, dict]:
    """The parts worth checking, per act: levels, gems, rotations and the level-up order."""
    out = {}
    for a in acts or []:
        if a.get("endgame"):
            continue
        sec = a.get("sections") or {}
        rot = sec.get("rotation") or {}
        out[a["act"]] = {
            "levels": a.get("level_range"),
            "gems": [g["skill"] for g in a.get("gems") or []],
            "pack": _skills(rot.get("pack")),
            "boss": _skills(rot.get("boss")),
            "boss_alt": len(rot.get("boss_alt") or []),
            "level_order": list((sec.get("upgrades") or {}).get("level_order") or []),
            "has_sections": bool(sec) and not sec.get("draft"),
        }
    return out


def compare(saved_acts: list[dict], new_acts: list[dict], new_endgame: dict | None = None) -> dict:
    """{"problems": [text], "changes": [text]}. A problem is something the saved guide has and the new read lost.
    A change is a difference that an author update can explain (other gems, a new rotation)."""
    old, new = summary(saved_acts), summary(new_acts)
    titles = {a["act"]: (a.get("title") or "").strip() for a in saved_acts or []}
    problems, changes = [], []
    for n in sorted(old):
        o, w = old[n], new.get(n)
        if w is None:
            end_titles = {(x.get("title") or "").strip() for x in [new_endgame or {}] + list((new_endgame or {}).get("stages") or [])}
            if titles.get(n) and titles[n] in end_titles:
                changes.append(f"act {n} ({titles[n]}) is read as the endgame now")
            else:
                problems.append(f"act {n} is gone")
            continue
        if o["gems"] and not w["gems"]:
            problems.append(f"act {n} lost its gems")
        elif set(o["gems"]) != set(w["gems"]):
            add = [g for g in w["gems"] if g not in o["gems"]]
            rem = [g for g in o["gems"] if g not in w["gems"]]
            changes.append(f"act {n} gems: " + ", ".join([f"+{g}" for g in add] + [f"-{g}" for g in rem]))
        if o["levels"] and not w["levels"]:
            problems.append(f"act {n} lost its level range")
        elif o["levels"] and w["levels"] and list(o["levels"]) != list(w["levels"]):
            changes.append(f"act {n} levels {_lv(o['levels'])} now {_lv(w['levels'])}")
        # rotations and the level-up order only count when the saved guide has the author's text at all
        if o["has_sections"]:
            if not w["has_sections"]:
                problems.append(f"act {n} lost the author's notes")
                continue
            for k, word in (("pack", "pack rotation"), ("boss", "boss rotation"), ("level_order", "level-up order")):
                if o[k] and not w[k]:
                    problems.append(f"act {n} lost its {word}")
                elif o[k] != w[k] and w[k]:
                    changes.append(f"act {n} {word}: {' > '.join(w[k])}")
            if o["boss_alt"] > w["boss_alt"]:
                problems.append(f"act {n} lost a boss rotation variant")
    for n in sorted(set(new) - set(old)):
        changes.append(f"act {n} is new")
    return {"problems": problems, "changes": changes}


def _lv(r):
    return f"{r[0]}-{r[1]}" if r and r[1] else f"{r[0]}+" if r else "?"
