"""Compare a PoB2 build with a guide. Returns plain data, used by check_build.py and the web UI."""

import json
from pathlib import Path

from .guide import GuideError, load_guide
from .pob import Build, SkillGroup, Tree
from .granted import granted_by, node_taken

GUIDE_DIR = Path(__file__).parent.parent / "guide"


def _base_classes() -> dict[str, str]:
    """Ascendancy name to base class, from gem_ids.json ("Shadow1": "Assassin")."""
    try:
        m = json.loads((Path(__file__).parent / "gem_ids.json").read_text(encoding="utf-8"))["ascendancies"]
    except (OSError, KeyError, ValueError):
        return {}
    return {asc.lower(): key.rstrip("0123456789b") for key, asc in m.items()}


_BASE = _base_classes()


def base_class(name: str | None) -> str:
    """The base class for a class or ascendancy name: Assassin gives Shadow, Shadow stays Shadow."""
    return _BASE.get((name or "").strip().lower(), (name or "").strip())


def guide_act_for_level(guide: dict, level: int | None) -> int:
    for a in guide["acts"]:
        lo, hi = a["level_range"]
        if hi is None or (level or 1) < hi:
            return a["act"]
    return guide["acts"][-1]["act"]


def guide_build(guide_name: str, act: int | None, level: int | None, tree: Tree) -> tuple[Build, str, int]:
    """The guide's target build for an act, from guide/<name>/steps.json and tree.json."""
    guide = load_guide(guide_name)
    if act is None:
        act = guide_act_for_level(guide, level)
    acts = {a["act"]: a for a in guide["acts"]}
    if act not in acts:
        raise GuideError(f"The guide has no act {act}")
    b = Build(class_name=guide["guide"].get("class", ""), ascendancy=guide["guide"].get("ascendancy", ""))
    b.skills = [SkillGroup([g["skill"]], list(g["supports"])) for g in acts[act]["gems"]]
    label = f"{guide['guide']['name']}, {acts[act]['title']}"
    tree_file = GUIDE_DIR / guide_name / "tree.json"
    if tree_file.exists():
        trees = [t for t in json.loads(tree_file.read_text(encoding="utf-8"))["acts"] if t["act"] <= act]
        if trees:
            t = trees[-1]
            b.nodes = list(t["nodes"])
            for name in t.get("ascendancy", []):
                b.nodes += tree.ids_by_name(name, b.ascendancy)[:1]
            if t["act"] != act:
                label += f" (tree from act {t['act']}, the guide has none for act {act} yet)"
    return b, label, act


def split_nodes(b: Build, tree: Tree):
    weapon = {n for nodes in b.weapon_set_nodes.values() for n in nodes}
    asc = [n for n in b.nodes if tree.is_ascendancy(n)]
    main = [n for n in b.nodes if not tree.is_ascendancy(n) and n not in weapon]
    return main, asc, weapon


def next_nodes(have: set[int], wanted: list[int], tree: Tree, count: int = 3, allowed=None) -> list[tuple[int, int | None]]:
    """The next points to spend: (node, the guide node it leads to, or None if it is one)."""
    have, out = set(have), []
    todo = [n for n in wanted if n not in have]
    while todo and len(out) < count:
        best = None
        for target in todo:
            path = tree.path_to(have, target, allowed)
            if path and (best is None or len(path) < len(best[1])):
                best = (target, path)
                if len(path) == 1:
                    break  # the earliest guide node you can take right now
        if not best:
            break
        target, path = best
        step = path[0]
        out.append((step, None if step == target else target))
        have.add(step)
        todo = [n for n in todo if n not in have]
    return out


def _node_list(ids, tree: Tree, cls: str) -> dict:
    ids = list(ids)
    notables = [tree.name(n, cls) for n in ids if tree.is_big(n)]
    notable_icons = [{"name": tree.name(n, cls), "icon": tree.nodes.get(n, {}).get("icon")} for n in ids if tree.is_big(n)]
    small = {}
    for n in ids:
        if not tree.is_big(n):
            name = tree.name(n, cls)
            small[name] = small.get(name, 0) + 1
    return {"count": len(ids), "notables": notables, "notable_icons": notable_icons, "small": [{"name": k, "count": v} for k, v in small.items()]}


def compare(mine: Build, target: Build, label: str, tree: Tree) -> dict:
    cls = mine.class_name or target.class_name
    my_main, my_asc, my_weapon = split_nodes(mine, tree)
    t_main, t_asc, _ = split_nodes(target, tree)

    mine_by_skill = {}
    for g in mine.skills:
        for a in g.actives:
            mine_by_skill.setdefault(a, set()).update(g.supports)
    # the game can name the ascendancy as the class ("Assassin"), with no separate ascendancy
    my_ascendancy = mine.ascendancy or (mine.class_name if mine.class_name and
                                        base_class(mine.class_name).lower() != mine.class_name.lower() else "")
    skills, guide_skills, other_asc = [], [], []
    for g in target.skills:
        for a in g.actives:
            guide_skills.append(a)
            g_asc = (granted_by(a) or {}).get("ascendancy")
            if g_asc and my_ascendancy and g_asc.lower() != my_ascendancy.lower() and a not in mine_by_skill:
                other_asc.append(a)  # another ascendancy's skill: not yours to get, so not counted
                continue
            have = mine_by_skill.get(a)
            if have is None and node_taken(a, mine.nodes, tree):
                have = set()  # granted by an ascendancy node you hold, not socketed yet
            skills.append({
                "skill": a,
                "have": have is not None,
                "missing_supports": [s for s in g.supports if not have or s not in have],
                "extra_supports": sorted(have - set(g.supports)) if have else [],
            })

    start = tree.class_start(cls)
    missing = [n for n in t_main if n not in my_main]
    steps = []
    if t_main:
        have = set(my_main) | ({start} if start else set())
        for nid, toward in next_nodes(have, t_main, tree, allowed=lambda n: not tree.is_ascendancy(n)):
            steps.append({"id": nid, "name": tree.name(nid, cls), "notable": tree.is_big(nid),
                          "icon": tree.nodes.get(nid, {}).get("icon"),
                          "toward": tree.name(toward, cls) if toward else None})

    return {
        "label": label,
        "mine": {"class": mine.class_name, "ascendancy": my_ascendancy, "level": mine.level,
                 "points": len(mine.nodes), "tree_version": mine.tree_version},
        "guide": {"class": target.class_name, "ascendancy": target.ascendancy},
        "class_mismatch": bool(mine.class_name and target.class_name
                               and base_class(mine.class_name).lower() != base_class(target.class_name).lower()),
        "ascendancy_mismatch": bool(target.ascendancy and my_ascendancy and my_ascendancy != target.ascendancy),
        "ascendancy_missing": [tree.name(n, cls) for n in t_asc if n not in my_asc and tree.is_big(n)],
        "ascendancy_extra": [tree.name(n, cls) for n in my_asc if n not in t_asc and tree.is_big(n)],
        "skills": skills,
        "skills_other_ascendancy": other_asc,
        "skills_extra": [a for a in mine_by_skill if a not in guide_skills],
        "tree": {
            "guide_points": len(t_main),
            "have": len(t_main) - len(missing),
            "missing": _node_list(missing, tree, cls),
            "different": _node_list([n for n in my_main if n not in t_main and n != start], tree, cls),
            "weapon_set_points": len(my_weapon),
            "next": steps,
        },
    }
