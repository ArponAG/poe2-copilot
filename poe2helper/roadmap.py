"""Next steps: the build's road from where you are to the endgame, act by act.

Each act lists what changes for the build, in the order you meet it: guide steps, new skills,
supports to add or upgrade, notables on the tree, dagger upgrades and quest rewards. Each entry has
a level it happens around, the zone when the guide names one, and done / now / later.
"""

import re

KIND_ORDER = {"step": 0, "gem": 1, "support": 2, "passive": 3, "gear": 4, "quest": 5}


def _zone_levels(guide: dict) -> dict:
    out = {}
    for a in guide["acts"]:
        for z in a.get("zones", []):
            out[z["area_id"]] = (z["name"], z.get("area_level"))
    return out


def _base(name: str) -> str:
    """'Brutality II' -> 'Brutality'."""
    return re.sub(r"\s+(I|II|III|IV|V)$", "", name)


def roadmap(guide: dict, tree_guide: dict, progress, owned, tree, class_name: str,
            level: int | None, act: int | None) -> dict:
    level = level or 1
    cur_act = act or 1
    zones = _zone_levels(guide)
    tree_acts = {a["act"]: a for a in (tree_guide or {}).get("acts", [])}
    has_node = lambda n: n in owned.nodes  # noqa: E731
    acts_out = []
    prev_gems: dict[str, list[str]] = {}
    prev_named: set[int] = set()
    stepped: set[str] = set()  # skills a guide step already gets, in this act or an earlier one

    for a in guide["acts"]:
        n = a["act"]
        lr = list(a.get("level_range") or []) + [None, None]
        lo, hi = lr[0] or 1, lr[1]
        entries = []
        last_level = lo

        # guide steps, in the guide's order; a step with no level of its own takes the one before it
        steps = [s for s in progress.steps if s["act"] == n]
        for s in steps:
            t = s.get("trigger", {})
            zone = None
            if "level" in t:
                lv = t["level"]
            elif "area_id" in t and t["area_id"] in zones:
                zone, lv = zones[t["area_id"]][0], zones[t["area_id"]][1] or last_level
            elif "min_level" in s:
                lv = s["min_level"]
                zone = "before " + zones.get(s.get("before_zone"), (s.get("before_zone"),))[0]
            else:
                lv = last_level
            last_level = max(last_level, lv or last_level)
            st = progress.status(s)
            if n > cur_act and st == "now":
                st = "later"
            entries.append({"kind": "step", "sub": s["kind"], "id": s["id"], "title": s["text"], "level": lv,
                            "zone": zone, "status": st, "gem": s.get("gem"), "auto": "min_level" in s})

        # skills and supports that change in this act
        gems = {g["skill"]: g.get("supports", []) for g in a.get("gems", [])}
        stepped |= {s.get("gem") for s in steps if s.get("gem")}
        for skill, sups in gems.items():
            if skill not in prev_gems and skill not in stepped and prev_gems:
                entries.append({"kind": "gem", "title": f"Add {skill} to your setup", "level": lo, "skill": skill,
                                "status": "done" if skill in owned.gems else ("now" if n <= cur_act else "later")})
            before = prev_gems.get(skill, [])
            for sup in sups:
                if sup in before:
                    continue
                old = next((b for b in before if _base(b) == _base(sup) and b != sup), None)
                title = f"Upgrade {old} to {sup} in {skill}" if old else f"Socket {sup} in {skill}"
                have = f"{skill}/{sup}" in owned.supports
                entries.append({"kind": "support", "title": title, "level": lo, "skill": skill, "support": sup,
                                "status": "done" if have else ("now" if n <= cur_act and skill in owned.gems else "later")})
        for skill in prev_gems if gems else []:
            if skill not in gems:
                entries.append({"kind": "gem", "title": f"{skill} leaves your setup", "level": lo, "skill": skill,
                                "drop": True, "status": "later" if n > cur_act else "done"})

        # notables the tree adds in this act; you have about one point per level
        ta = tree_acts.get(n)
        named = set()
        if ta:
            order = [x for x in ta["nodes"] if not tree.is_ascendancy(x)]
            taken = sum(1 for x in order if has_node(x))
            for i, nid in enumerate(order):
                if tree.is_big(nid):
                    named.add(nid)
                    if nid in prev_named:
                        continue
                    entries.append({"kind": "passive", "title": f"Passive: {tree.name(nid, class_name)}", "node": nid,
                                    "icon": tree.nodes.get(nid, {}).get("icon"), "stats": tree.stats(nid, class_name),
                                    "level": max(lo, i + 2), "points": i + 1,
                                    "status": "done" if has_node(nid) else ("now" if n <= cur_act and i <= taken else "later")})
            for nid in prev_named - named:
                if not has_node(nid):
                    continue  # nothing to refund
                entries.append({"kind": "passive", "title": f"Refund {tree.name(nid, class_name)}", "node": nid, "drop": True,
                                "icon": tree.nodes.get(nid, {}).get("icon"), "level": hi or lo,
                                "status": "later"})

        # quest rewards in this act
        for q in guide.get("quest_rewards", []):
            if q.get("act") == n:
                zl = next((lv for (nm, lv) in zones.values() if nm == q.get("zone")), None) or lo
                entries.append({"kind": "quest", "title": f"{q['quest']}: " + (f"take {q['pick']}" if q.get("pick") else "reward not picked by the guide yet"),
                                "zone": q.get("zone"), "level": zl, "status": "later" if n >= cur_act else "done"})

        if not entries and not a.get("gems"):
            acts_out.append({"act": n, "title": a.get("title", f"Act {n}"), "levels": [lo, hi], "entries": [],
                             "state": "later" if n > cur_act else ("current" if n == cur_act else "past"), "empty": True})
            continue
        entries.sort(key=lambda e: (e["level"] or 0, KIND_ORDER.get(e["kind"], 9)))
        state = "past" if n < cur_act else "current" if n == cur_act else "later"
        acts_out.append({"act": n, "title": a.get("title", f"Act {n}"), "levels": [lo, hi], "entries": entries, "state": state,
                         "done": sum(e["status"] == "done" for e in entries), "total": len(entries),
                         "setup": [{"skill": k, "supports": v} for k, v in gems.items()],
                         "playstyle": a.get("playstyle")})
        if gems:
            prev_gems = gems
        if named:
            prev_named = named

    # the endgame: the guide's last full setup, the last dagger, and what's still open
    last = next((x for x in reversed(acts_out) if x.get("setup")), None)
    daggers = guide.get("dagger_bases", [])
    asc = guide.get("ascendancy", {})
    endgame = {
        "covered": any(x.get("act", 0) >= 5 and not x.get("empty") for x in acts_out),
        "setup": last["setup"] if last else [],
        "setup_act": last["act"] if last else None,
        "dagger": daggers[-1] if daggers else None,
        "ascendancy_order": asc.get("order", []),
        "ascendancy_options": [c for c in asc.get("candidates", []) if c not in asc.get("order", [])],
        "note": guide["guide"].get("status_note", ""),
    }
    # a guide with its own endgame selector ("Early Map", "Level 75") shows that setup instead
    eg = guide.get("endgame") or {}
    if eg.get("gems"):
        endgame.update(covered=True, setup_act=None, title=eg.get("title"),
                       setup=[{"skill": g["skill"], "supports": g.get("supports", [])} for g in eg["gems"]],
                       ascendancy_order=eg.get("ascendancy_order") or endgame["ascendancy_order"])

    upcoming = [dict(e, act=x["act"]) for x in acts_out for e in x["entries"] if e["status"] != "done" and not e.get("auto")]
    upcoming.sort(key=lambda e: (e["status"] != "now", e["act"], e["level"] or 0))
    return {"level": level, "act": cur_act, "next": upcoming[:4], "acts": acts_out, "endgame": endgame}
