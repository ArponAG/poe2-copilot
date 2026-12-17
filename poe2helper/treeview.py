"""Pick the part of the passive tree to draw: the guide's path, your points, and what's around them."""

import json
import math
from pathlib import Path

from .buildcheck import next_nodes
from .pob import Tree

def node_type(n: dict) -> str:
    if n.get("class_start"):
        return "start"
    if n.get("keystone"):
        return "keystone"
    if n.get("notable"):
        return "notable"
    if n.get("jewelsocket"):
        return "jewel"
    if n.get("attribute"):
        return "attribute"
    return "small"


def _arc(a: dict, b: dict, aid: int, bid: int, radii: list, groups: dict):
    """The circle a link curves along, as [cx, cy, r], or None for a straight line.
    Follows Path of Building (Classes/PassiveTree.lua BuildConnector): the node that owns the link
    gives it a curve number. 0 between two nodes on the same orbit of a group is an arc around the
    group; another number is an arc of that orbit's radius, bending to the side its sign says;
    a number with no radius (the game uses 2147483647) is a straight line."""
    o = a.get("arcs", {}).get(str(bid))
    first, second = a, b
    if o is None:
        o = b.get("arcs", {}).get(str(aid))
        first, second = b, a
    if not o:
        if a.get("group") == b.get("group") and a.get("orbit") == b.get("orbit") and a.get("orbit"):
            g = groups.get(str(a["group"]))
            if g:
                return [g[0], g[1], radii[a["orbit"]]]
        return None
    if not 0 < abs(o) < len(radii):
        return None
    r = radii[abs(o)]
    dx, dy = second["x"] - first["x"], second["y"] - first["y"]
    dist = math.hypot(dx, dy)
    if not dist or dist >= r * 2:
        return None
    perp = math.sqrt(r * r - dist * dist / 4) * (1 if o > 0 else -1)
    return [round(first["x"] + dx / 2 + perp * (dy / dist), 1), round(first["y"] + dy / 2 - perp * (dx / dist), 1), r]


_maps: dict = {}


def tree_map(tree: Tree, tree_data_path: Path, class_name: str) -> dict:
    """The whole tree for one class: every node, every line, and where the class and ascendancy art goes.
    Lines follow PoB (PassiveTree.lua): none between an ascendancy and the main tree, and none into a
    class start."""
    key = (class_name, tree_data_path.stat().st_mtime)
    if key in _maps:
        return _maps[key]
    data = json.loads(tree_data_path.read_text(encoding="utf-8"))
    radii, groups = data["orbit_radii"], data["groups"]
    start = tree.class_start(class_name)
    nodes = {}
    for nid, n in tree.nodes.items():
        if "x" not in n:
            continue
        e = {"x": n["x"], "y": n["y"], "t": node_type(n), "name": tree.name(nid, class_name),
             "stats": tree.stats(nid, class_name), "icon": n.get("icon")}
        for k in ("ascendancy", "unlock", "alt"):
            if n.get(k):
                e[k] = n[k]
        if n.get("ascendancystart"):
            e["t"] = "ascstart"
        if n.get("class_start"):
            e["classes"] = n["class_start"]
        nodes[nid] = e
    edges = []
    for nid, n in nodes.items():
        for other in tree.nodes[nid]["links"]:
            if other not in nodes or other <= nid:
                continue
            a, b = tree.nodes[nid], tree.nodes[other]
            if a.get("ascendancy") != b.get("ascendancy"):
                continue
            if a.get("class_start") or b.get("class_start"):
                continue  # the start marker on the ring stands in for these, like in the game
            e = [nid, other]
            arc = _arc(a, b, nid, other, radii, groups)
            if arc:
                e.append(arc)
            edges.append(e)
    out = {"cls": class_name, "start": start, "classes": data.get("classes", []), "nodes": nodes, "edges": edges}
    _maps.clear()
    _maps[key] = out
    return out


def tree_view(tree: Tree, tree_data_path: Path, guide_tree_file: Path, act: int, class_name: str,
              mine: list[int] | None, asc: str = "", count: int = 5) -> dict:
    guide_acts = json.loads(guide_tree_file.read_text(encoding="utf-8"))["acts"] if guide_tree_file.exists() else []
    usable = [a for a in guide_acts if a["act"] <= act]
    gt = usable[-1] if usable else None
    guide_nodes = [n for n in (gt["nodes"] if gt else []) if not tree.is_ascendancy(n)]
    all_mine = set(mine or [])
    unknown = sorted(n for n in all_mine if n not in tree.nodes)
    ascendancy = []
    for name in (gt.get("ascendancy", []) if gt else []):
        ids = tree.ids_by_name(name)
        node = next((tree.nodes[i] for i in ids if tree.nodes.get(i, {}).get("ascendancy")), None) or (tree.nodes.get(ids[0]) if ids else None) or {}
        ascendancy.append({"name": name, "taken": any(i in all_mine for i in ids),
                           "icon": node.get("icon"), "stats": node.get("stats") or []})
    mine = [n for n in (mine or []) if n in tree.nodes and not tree.is_ascendancy(n)]
    start = tree.class_start(class_name)

    have = set(mine) | ({start} if start else set())
    not_asc = lambda n: not tree.is_ascendancy(n)  # noqa: E731
    steps = next_nodes(have, guide_nodes, tree, count=count, allowed=not_asc) if guide_nodes else []
    nxt = [nid for nid, _ in steps]
    attr_names = {"dex": "Dexterity", "str": "Strength", "int": "Intelligence", "any": "any attribute"}
    guide_attr = {int(k): attr_names.get(v, v) for k, v in (gt.get("attribute_nodes", {}) if gt else {}).items()}
    next_info = [{"id": nid, "leads_to": to, "attr": guide_attr.get(nid)} for nid, to in steps]

    # the next big nodes on the guide's path, and how many points away each is
    goals = []
    for nid in guide_nodes:
        if nid not in have and tree.is_big(nid):
            path = tree.path_to(have, nid, not_asc)
            goals.append({"id": nid, "name": tree.name(nid, class_name), "stats": tree.stats(nid, class_name),
                          "icon": tree.nodes[nid].get("icon"), "points": len(path) if path else None})
            if len(goals) == 2:
                break

    # what the next act's tree changes
    later = [a for a in guide_acts if gt and a["act"] > gt["act"]]
    next_act = None
    if later:
        na = later[0]
        cur, new = set(guide_nodes), {n for n in na["nodes"] if not tree.is_ascendancy(n)}
        big = lambda ids: [tree.name(n, class_name) for n in ids if tree.is_big(n)]  # noqa: E731
        next_act = {"act": na["act"], "points": len(new), "more": len(new - cur), "add": big(new - cur),
                    "drop": big(cur - new), "drop_count": len(cur - new), "ascendancy": na.get("ascendancy", [])}

    # the guide's ascendancy picks as node ids, in your ascendancy (or the guide's)
    asc_name = asc
    asc_guide = []
    for name in (gt.get("ascendancy", []) if gt else []):
        ids = [i for i in tree.ids_by_name(name) if tree.nodes[i].get("ascendancy")]
        pick = [i for i in ids if tree.nodes[i]["ascendancy"] == asc_name] or ids[:1]
        asc_guide += pick
    if not asc_name and asc_guide:
        asc_name = tree.nodes[asc_guide[0]]["ascendancy"]
    mine_asc = sorted(n for n in all_mine if tree.is_ascendancy(n))
    if not asc_name and mine_asc:
        asc_name = tree.nodes[mine_asc[0]]["ascendancy"]

    return {
        "act": act,
        "tree_act": gt["act"] if gt else None,
        "cls": class_name,
        "asc": asc_name,
        "asc_guide": asc_guide,
        "asc_mine": mine_asc,
        "guide": guide_nodes,
        "mine": mine,
        "next": nxt,
        "start": start,
        "ascendancy": ascendancy,
        "next_info": next_info,
        "goals": goals,
        "off": [n for n in mine if n not in set(guide_nodes) and n != start],
        "unknown": unknown,
        "next_act": next_act,
        "named": {str(k): v for k, v in (gt.get("named", {}) if gt else {}).items()},
    }
