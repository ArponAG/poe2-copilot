"""Make poe2helper/tree_data.json from Path of Building PoE2's tree.lua.

    python tools/make_tree_data.py path/to/tree.lua

Get tree.lua from
https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/tree/dev/src/TreeData
(the folder for the game version, e.g. 1_0). The file is a plain Lua table, so
this reads it with a small parser instead of running it.
"""

import json
import math
import re
import sys
from pathlib import Path

TOKEN = re.compile(r'\s*(?:(--[^\n]*)|(\[\[.*?\]\])|"((?:[^"\\]|\\.)*)"|(-?\d+(?:\.\d+)?(?:[eE]-?\d+)?)|([A-Za-z_]\w*)|(.))', re.S)


def tokens(text):
    for m in TOKEN.finditer(text):
        comment, long_str, string, number, name, sym = m.groups()
        if comment:
            continue
        if long_str is not None:
            yield ("str", long_str[2:-2])
        elif string is not None:
            yield ("str", bytes(string, "utf-8").decode("unicode_escape").encode("latin-1").decode("utf-8"))
        elif number is not None:
            yield ("num", float(number) if "." in number or "e" in number.lower() else int(number))
        elif name is not None:
            yield ("name", name)
        elif sym and not sym.isspace():
            yield ("sym", sym)


class Parser:
    def __init__(self, text):
        self.toks = list(tokens(text))
        self.i = 0

    def peek(self, k=0):
        return self.toks[self.i + k] if self.i + k < len(self.toks) else (None, None)

    def next(self):
        tok = self.toks[self.i]
        self.i += 1
        return tok

    def value(self):
        kind, v = self.next()
        if kind in ("str", "num"):
            return v
        if kind == "name":
            return {"true": True, "false": False, "nil": None}.get(v, v)
        if (kind, v) == ("sym", "{"):
            return self.table()
        if (kind, v) == ("sym", "-"):
            return -self.value()
        raise ValueError(f"unexpected {kind} {v!r} at token {self.i}")

    def table(self):
        d, arr = {}, []
        while True:
            kind, v = self.peek()
            if (kind, v) == ("sym", "}"):
                self.next()
                break
            if (kind, v) == ("sym", "["):
                self.next()
                key = self.value()
                self.next()  # ]
                self.next()  # =
                d[key] = self.value()
            elif kind == "name" and self.peek(1) == ("sym", "="):
                self.next()
                self.next()
                d[v] = self.value()
            else:
                arr.append(self.value())
            if self.peek() in (("sym", ","), ("sym", ";")):
                self.next()
        if arr and not d:
            return arr
        for n, item in enumerate(arr, 1):
            d[n] = item
        return d


def as_list(t):
    if isinstance(t, list):
        return t
    if isinstance(t, dict):
        return [t[k] for k in sorted(t)]
    return []


def art_name(image):
    # "classShadow:Class1" is cropped to web/data/tree/classShadow_Class1.webp by make_tree_art.py
    return image.replace(":", "_") if image else None


def classes(tree, nodes):
    """Each class with its start node, centre art and ascendancies. An ascendancy's art is drawn
    3000 wide, centred on its x and y, the way PoB's PassiveTreeView does."""
    out = []
    for c in as_list(tree["classes"]):
        name = c["name"]
        start = next((nid for nid, n in nodes.items() if name in n.get("class_start", [])), None)
        ascs = []
        for a in as_list(c.get("ascendancies")):
            bg = a.get("background") or {}
            ascs.append({"id": a["id"], "name": a["name"], "internal": a.get("internalId"),
                         "x": round(bg.get("x", 0), 1), "y": round(bg.get("y", 0), 1), "art": art_name(bg.get("image")),
                         "start": next((nid for nid, n in nodes.items() if n.get("ascendancy") == a["id"] and n.get("ascendancystart")), None),
                         **({"replace": a["replace"]} if a.get("replace") else {}),
                         **({"replace_by": a["replaceBy"]} if a.get("replaceBy") else {})})
        out.append({"name": name, "start": start, "art": art_name((c.get("background") or {}).get("image")),
                    "attr": {"str": c.get("base_str"), "dex": c.get("base_dex"), "int": c.get("base_int")},
                    "ascendancies": ascs})
    return out


def main():
    src = Path(sys.argv[1])
    text = src.read_text(encoding="utf-8")
    text = text[text.index("return") + len("return"):]
    tree = Parser(text).value()
    const = tree["constants"]
    radii, angles = const["orbitRadii"], const["orbitAnglesByOrbit"]
    groups = tree["groups"]
    nodes = {}
    # mastery pictures: PoB never draws or links these, they're art behind a group
    images = {nid for nid, n in tree["nodes"].items() if isinstance(n, dict) and n.get("isOnlyImage")}
    for nid, n in tree["nodes"].items():
        if not isinstance(nid, int) or not isinstance(n, dict) or nid in images:
            continue
        entry = {"name": n.get("name", "")}
        # Position, the way PoB2 does it (PassiveTree.lua): group centre plus a point on the orbit
        g = groups.get(n.get("group"))
        if g is not None and n.get("orbit") is not None:
            o, idx = n["orbit"], n.get("orbitIndex", 0)
            ang = as_list(angles[o + 1])[idx] if isinstance(angles[o + 1], list) else angles[o + 1][idx + 1]
            r = radii[o + 1]
            entry["x"] = round(g["x"] + math.sin(ang) * r, 1)
            entry["y"] = round(g["y"] - math.cos(ang) * r, 1)
            entry["group"] = n["group"]
            entry["orbit"] = o
        if n.get("icon"):
            entry["icon"] = n["icon"]
        for flag in ("isNotable", "isKeystone", "isAttribute", "isJewelSocket", "isAscendancyStart", "isFreeAllocate",
                     "isMultipleChoice", "isMultipleChoiceOption"):
            if n.get(flag):
                entry[flag[2:].lower()] = True
        # main tree nodes only one ascendancy can reach (Oracle's)
        if isinstance(n.get("unlockConstraint"), dict) and n["unlockConstraint"].get("ascendancy"):
            entry["unlock"] = n["unlockConstraint"]["ascendancy"]
        if n.get("ascendancyName"):
            entry["ascendancy"] = n["ascendancyName"]
        if n.get("classesStart"):
            entry["class_start"] = as_list(n["classesStart"])
        stats = as_list(n.get("stats"))
        if stats:
            entry["stats"] = stats
        if isinstance(n.get("options"), dict):
            entry["options"] = {cls: o.get("name") for cls, o in n["options"].items() if isinstance(o, dict)}
            entry["option_stats"] = {cls: as_list(o.get("stats")) for cls, o in n["options"].items()
                                     if isinstance(o, dict) and o.get("stats")}
        # Abyssal Lich reuses Lich's nodes, some with another name, icon and stats
        alt = {k: {"name": o.get("name"), "stats": as_list(o.get("stats")), "icon": o.get("icon")}
               for k, o in (n.get("options") or {}).items() if isinstance(o, dict) and o.get("ascendancyName")}
        if alt:
            entry["alt"] = {k: {f: v for f, v in a.items() if v} for k, a in alt.items()}
        links = [c["id"] if isinstance(c, dict) else c for c in as_list(n.get("connections"))]
        links += [x for x in as_list(n.get("out")) + as_list(n.get("in")) if isinstance(x, (int, str))]
        entry["links"] = sorted({int(x) for x in links} - images - {nid})
        # each link's curve: 0 is a straight line; otherwise the orbit radius index, and its sign says which way it bends
        arcs = {str(int(c["id"])): int(c["orbit"]) for c in as_list(n.get("connections"))
                if isinstance(c, dict) and c.get("orbit") not in (None, 0) and int(c["id"]) not in images}
        if arcs:
            entry["arcs"] = arcs
        nodes[nid] = entry
    # make links two-way
    for nid, n in nodes.items():
        for other in n["links"]:
            if other in nodes and nid not in nodes[other]["links"]:
                nodes[other]["links"].append(nid)
    out = Path(__file__).parent.parent / "poe2helper" / "tree_data.json"
    out.write_text(json.dumps({"source": f"Path of Building PoE2 {src.parent.name}/tree.lua",
                               "classes": classes(tree, nodes),
                               "orbit_radii": [radii[k] for k in sorted(radii)],
                               "groups": {gid: [round(g["x"], 1), round(g["y"], 1)] for gid, g in groups.items()
                                          if isinstance(g, dict) and "x" in g},
                               "nodes": nodes}, separators=(",", ":")), encoding="utf-8")
    print(f"{len(nodes)} nodes written to {out}")


if __name__ == "__main__":
    main()
