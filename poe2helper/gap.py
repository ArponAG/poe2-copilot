"""What you still need for an act: guide gems, supports and tree points minus what you own."""

import json
from pathlib import Path

from .buildcheck import next_nodes
from .owned import Owned
from .pob import Tree
from . import gamedata
from .granted import granted_by, node_taken, other_ascendancy
from .guide import optional_skills, setup_act


def act_gap(guide: dict, guide_dir: Path, act: int, owned: Owned, tree: Tree, step_status=None) -> dict:
    acts = {a["act"]: a for a in guide["acts"]}
    a = acts.get(act) or guide["acts"][0]
    sa = setup_act(guide, a["act"])  # act 5's placeholder uses act 4's gems
    cls = guide["guide"].get("class", "")
    asc = guide["guide"].get("ascendancy", "")

    def how_to_get(skill):
        for ac in guide["acts"]:
            for s in ac["steps"]:
                if s.get("gem") == skill:
                    return {"step": s["id"], "text": gamedata.step_text(skill, s["text"]), "act": ac["act"],
                            "status": step_status(s["id"]) if step_status else None}
        return None

    skills = []
    for g in sa["gems"]:
        have = g["skill"] in owned.gems or node_taken(g["skill"], owned.nodes, tree)
        sups = [{"name": s, "have": f"{g['skill']}/{s}" in owned.supports} for s in g["supports"]]
        skills.append({"skill": g["skill"], "have": have, "set": g.get("set"), "spirit": g.get("spirit"),
                       "ahead": g.get("ahead"),
                       "level": g.get("level"), "supports": sups, "how": how_to_get(g["skill"]),
                       # granted by another ascendancy than yours: you can't get it
                       "other_asc": other_ascendancy(g["skill"])})

    tree_file = guide_dir / "tree.json"
    t = None
    if tree_file.exists():
        usable = [x for x in json.loads(tree_file.read_text(encoding="utf-8"))["acts"] if x["act"] <= a["act"]]
        t = usable[-1] if usable else None
    guide_nodes = [n for n in (t["nodes"] if t else []) if not tree.is_ascendancy(n)]
    mine = {n for n in owned.nodes if not tree.is_ascendancy(n)}
    start = tree.class_start(cls)
    have_nodes = [n for n in guide_nodes if n in mine]
    nxt = []
    if guide_nodes:
        for nid, toward in next_nodes(mine | ({start} if start else set()), guide_nodes, tree,
                                      allowed=lambda n: not tree.is_ascendancy(n)):
            nxt.append({"id": nid, "name": tree.name(nid, cls), "notable": tree.is_big(nid),
                        "stats": tree.stats(nid, cls), "toward": tree.name(toward, cls) if toward else None})
    asc_missing = []
    for name in (t or {}).get("ascendancy", []):
        ids = tree.ids_by_name(name, asc)
        if ids and not any(i in owned.nodes for i in ids):
            asc_missing.append(name)

    gem_plan = make_gem_plan(guide, guide_dir, sa, owned, how_to_get, tree)

    return {
        "gem_plan": gem_plan,
        "act": a["act"],
        "title": a["title"],
        "skills": skills,
        "missing_skills": [s["skill"] for s in skills if not s["have"]],
        "missing_supports": [{"skill": s["skill"], "supports": [x["name"] for x in s["supports"] if not x["have"]]}
                             for s in skills if s["have"] and any(not x["have"] for x in s["supports"])],
        "tree": {"guide_points": len(guide_nodes), "have": len(have_nodes), "next": nxt,
                 # points you spent (the class start isn't one); quest points aren't known, so free points can't be
                 "spent": len(mine - ({start} if start else set())),
                 "tree_act": t["act"] if t else None},
        "ascendancy_missing": asc_missing,
        "owned_source": owned.source,
        "owned_updated_at": owned.updated_at,
        "tracked": bool(owned.gems or owned.nodes),
    }


def _norm(name: str) -> str:
    return name.lower().replace(" of ", " ").replace("the ", "").strip()


def make_gem_plan(guide: dict, guide_dir: Path, a: dict, owned: Owned, how_to_get, tree=None) -> dict:
    """What to get next, in the guide's order, what you have, and what changes next act."""
    assets_file = guide_dir / "assets.json"
    assets = json.loads(assets_file.read_text(encoding="utf-8")) if assets_file.exists() else {}
    order = next((x.get("gem_order", []) for x in assets.get("acts", []) if x["act"] == a["act"]), [])
    act_skills = {g["skill"]: g for g in a["gems"]}
    by_norm = {_norm(k): k for k in act_skills}

    get_next = []
    # 1. skill gems, in the order the guide has you cut them
    gem_steps = [s for ac in guide["acts"] for s in ac["steps"] if s.get("kind") == "gem" and s.get("gem")]
    for s in gem_steps:
        if s["gem"] in act_skills and s["gem"] not in owned.gems:
            get_next.append({"kind": "gem", "name": s["gem"], "for": None, "why": gamedata.step_text(s["gem"], s["text"])})
    for name in act_skills:
        if name not in owned.gems and not any(x["name"] == name for x in get_next):
            get_next.append({"kind": "gem", "name": name, "for": None, "why": "In the guide's setup for this act"})
    # a skill from an ascendancy node comes from the node, not a gem; once you hold the node it's yours
    get_next = [x for x in get_next if not node_taken(x["name"], owned.nodes, tree) and not other_ascendancy(x["name"])]
    for x in get_next:
        info = granted_by(x["name"])
        src = None if info else gamedata.item_source(x["name"])
        if info:
            x.update(kind="ascendancy", node=info["node"], why=f"Take {info['node']} in your ascendancy. No gem gives it.")
        elif src:
            x.update(kind="item", item=src["what"], why=f"Comes from {gamedata.item_label(src)}. No gem gives it.")
    # the author calls these optional: they go last and the page doesn't count them as missing
    opt = optional_skills(guide, a["act"])
    for x in get_next:
        if x["name"] in opt:
            x.update(optional=True, why="Optional. The guide says to add it once you're comfortable with the rest.")
    get_next.sort(key=lambda x: bool(x.get("optional")))
    # 2. supports, in the guide's support order; ones for skills you have come first
    seen = set()
    sup_items = []
    for i, entry in enumerate(order):
        sup, _, skill = entry.partition(" > ")
        skill = by_norm.get(_norm(skill), skill)
        key = f"{skill}/{sup}"
        if key in seen or skill not in act_skills or key in owned.supports:
            continue
        if act_skills[skill].get("ahead") and sup not in act_skills[skill]["supports"]:
            continue  # this skill already follows a later act's setup
        seen.add(key)
        sup_items.append({"kind": "support", "name": sup, "for": skill, "rank": i + 1,
                          "why": f"Number {i + 1} in the guide's support order"})
    for skill, g in act_skills.items():
        for sup in g["supports"]:
            key = f"{skill}/{sup}"
            if key not in seen and key not in owned.supports:
                seen.add(key)
                sup_items.append({"kind": "support", "name": sup, "for": skill, "rank": 999, "why": "In the guide's setup"})
    sup_items.sort(key=lambda x: (x["for"] not in owned.gems, x["rank"]))
    for x in sup_items:
        if x["for"] not in owned.gems:
            x["why"] += f" (once you have {x['for']})"
    get_next += sup_items

    # what you have, and what the guide doesn't use this act
    have = []
    for skill in sorted(owned.gems):
        sups = sorted(k.split("/", 1)[1] for k in owned.supports if k.startswith(skill + "/"))
        g = act_skills.get(skill)
        have.append({"skill": skill, "in_guide": g is not None, "supports": [
            {"name": x, "in_guide": bool(g and x in (g.get("ok_supports") or g["supports"]))} for x in sups]})

    # changes in the next act
    nxt = next((x for x in guide["acts"] if x["act"] == a["act"] + 1), None)
    changes = []
    if nxt and nxt["gems"]:
        nxt_skills = {g["skill"]: g for g in nxt["gems"]}
        for skill, g in nxt_skills.items():
            if skill not in act_skills:
                h = how_to_get(skill)
                changes.append({"type": "new_skill", "skill": skill, "text": f"New skill: {skill}",
                                "how": h["text"] if h else None})
                continue
            old_s, new_s = act_skills[skill]["supports"], g["supports"]
            added = [x for x in new_s if x not in old_s]
            removed = [x for x in old_s if x not in new_s]
            plain = []
            for x in added:
                # a support with the same base name is an upgrade (Rapid Attacks I -> II)
                base = x.rsplit(" ", 1)[0]
                was = next((r for r in removed if r.rsplit(" ", 1)[0] == base), None)
                if was:
                    removed.remove(was)
                    rank = {"I": 1, "II": 2, "III": 3, "IV": 4}
                    up = rank.get(x.rsplit(" ", 1)[-1], 0) > rank.get(was.rsplit(" ", 1)[-1], 0)
                    changes.append({"type": "upgrade" if up else "swap", "skill": skill,
                                    "text": f"{skill}: {'upgrade' if up else 'swap'} {was} {'to' if up else 'for'} {x}", "from": was, "to": x})
                else:
                    plain.append(x)
            for x in plain:
                if removed:  # one goes in, another comes out: a swap
                    was = removed.pop(0)
                    changes.append({"type": "swap", "skill": skill, "text": f"{skill}: swap {was} for {x}", "from": was, "to": x})
                else:
                    changes.append({"type": "add", "skill": skill, "text": f"{skill}: add {x}", "to": x})
            for x in removed:
                changes.append({"type": "remove", "skill": skill, "text": f"{skill}: drop {x}", "from": x})
        for skill in act_skills:
            if skill not in nxt_skills:
                changes.append({"type": "drop_skill", "skill": skill, "text": f"{skill} is not in the act {nxt['act']} setup"})

    return {"get_next": get_next, "have": have, "next_act": nxt["act"] if nxt else None,
            "next_act_changes": changes}
