"""Read Path of Building PoE2 export codes and look up passive tree nodes.

The format comes from PoB2's own source (src/Classes/ImportTab.lua): the code
is the build XML, zlib-compressed, then base64 with "-" and "_" in place of
"+" and "/". Checked against real codes from pobb.in. The XML looks like:

  <PathOfBuilding2>
    <Build level="96" className="Druid" ascendClassName="Shaman" .../>
    <Tree activeSpec="1">
      <Spec treeVersion="0_5" ascendancyInternalId="Druid2" nodes="29240,32054,...">
        <WeaponSet1 nodes="..."/>  <WeaponSet2 nodes="..."/>   (optional)
    <Skills activeSkillSet="1">
      <SkillSet id="1">
        <Skill enabled="true" slot="..." label="...">
          <Gem nameSpec="Barrage" gemId="Metadata/Items/Gems/SkillGemBarrage" level="20" enabled="true"/>
          <Gem nameSpec="Fork" gemId="Metadata/Items/Gems/SupportGemFork" .../>

Weapon set nodes are listed in "nodes" too. Supports have a SupportGem gem id.
"""

import base64
import binascii
import json
import re
import zlib
import xml.etree.ElementTree as ET
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

TREE_PATH = Path(__file__).parent / "tree_data.json"


class PobError(ValueError):
    pass


def decode_code(code: str) -> str:
    """PoB export code -> build XML text."""
    code = "".join(code.split())
    if code.startswith("<"):
        return code  # already XML
    try:
        raw = base64.urlsafe_b64decode(code + "=" * (-len(code) % 4))
        return zlib.decompress(raw).decode("utf-8")
    except (binascii.Error, zlib.error, UnicodeDecodeError) as e:
        raise PobError(f"Not a PoB code ({e}). Paste the code from Export > Generate, not a link.") from e


@dataclass
class SkillGroup:
    actives: list[str]
    supports: list[str]


@dataclass
class Build:
    class_name: str = ""
    ascendancy: str = ""
    level: int | None = None
    tree_version: str = ""
    nodes: list[int] = field(default_factory=list)          # every allocated node
    weapon_set_nodes: dict[int, list[int]] = field(default_factory=dict)
    skills: list[SkillGroup] = field(default_factory=list)
    items: dict[str, dict] = field(default_factory=dict)    # slot name -> {rarity, name, base, mods}


def parse_build(xml_text: str) -> Build:
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as e:
        raise PobError(f"The code decoded, but the XML is broken: {e}") from e
    if root.tag != "PathOfBuilding2":
        raise PobError(f"Not a PoE 2 build (root is <{root.tag}>). Use Path of Building PoE2.")
    b = Build()
    if (el := root.find("Build")) is not None:
        b.class_name = el.get("className", "")
        b.ascendancy = el.get("ascendClassName", "")
        if el.get("level", "").isdigit():
            b.level = int(el.get("level"))
    if b.ascendancy == "None":
        b.ascendancy = ""
    tree = root.find("Tree")
    if tree is not None and (specs := tree.findall("Spec")):
        idx = int(tree.get("activeSpec", "1")) - 1
        spec = specs[idx if 0 <= idx < len(specs) else 0]
        b.tree_version = spec.get("treeVersion", "")
        b.nodes = [int(x) for x in spec.get("nodes", "").split(",") if x.strip().isdigit()]
        for child in spec:
            if child.tag.startswith("WeaponSet") and child.tag[9:].isdigit():
                b.weapon_set_nodes[int(child.tag[9:])] = [int(x) for x in child.get("nodes", "").split(",") if x.isdigit()]
    skills = root.find("Skills")
    if skills is not None:
        sets = skills.findall("SkillSet")
        active = [s for s in sets if s.get("id") == skills.get("activeSkillSet")]
        groups = (active or sets)[0].findall("Skill") if sets else skills.findall("Skill")
        for g in groups:
            if g.get("enabled") == "false":
                continue
            actives, supports = [], []
            for gem in g.findall("Gem"):
                if gem.get("enabled") == "false" or not gem.get("nameSpec"):
                    continue
                is_support = "/SupportGem" in gem.get("gemId", "") or gem.get("skillId", "").startswith("Support")
                (supports if is_support else actives).append(gem.get("nameSpec"))
            if actives or supports:
                b.skills.append(SkillGroup(actives, supports))
    b.items = parse_items(root)
    return b


def parse_items(root) -> dict[str, dict]:
    """Equipped items of the active item set. Item text is PoE's copy format:
    'Rarity: RARE', then the name and base (one line for normal and magic items)."""
    items_el = root.find("Items")
    if items_el is None:
        return {}
    by_id = {}
    for it in items_el.findall("Item"):
        lines = [ln.strip() for ln in (it.text or "").strip().splitlines() if ln.strip()]
        if not lines or not lines[0].startswith("Rarity:"):
            continue
        rarity = lines[0].split(":", 1)[1].strip().title()
        two = rarity in ("Rare", "Unique") and len(lines) > 2
        name, base = (lines[1], lines[2]) if two else (lines[1], lines[1])
        mods, after = [], False
        for ln in lines:
            if ln.startswith("Implicits:"):
                after = True
                continue
            if after:
                mods.append(re.sub(r"\{[^}]*\}", "", ln).strip())
        by_id[it.get("id")] = {"rarity": rarity, "name": name, "base": base, "mods": [m for m in mods if m][:8]}
    sets = items_el.findall("ItemSet")
    active = [x for x in sets if x.get("id") == items_el.get("activeItemSet")] or sets
    slots = active[0].findall("Slot") if active else items_el.findall("Slot")
    out = {}
    for sl in slots:
        item = by_id.get(sl.get("itemId"))
        if item and sl.get("name"):
            out[sl.get("name")] = item
    return out


def load_code_file(path: Path) -> Build:
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        raise PobError(f"{path} is empty")
    return parse_build(decode_code(text))


class Tree:
    """Passive tree from PoB2's data (see tools/make_tree_data.py)."""

    def __init__(self, path: Path = TREE_PATH):
        data = json.loads(path.read_text(encoding="utf-8"))
        self.source = data.get("source", "")
        self.nodes = {int(k): v for k, v in data["nodes"].items()}

    def name(self, nid: int, class_name: str = "") -> str:
        n = self.nodes.get(nid)
        if not n:
            return f"node {nid}"
        return (n.get("options") or {}).get(class_name) or n["name"] or f"node {nid}"

    def stats(self, nid: int, class_name: str = "") -> list[str]:
        n = self.nodes.get(nid, {})
        return (n.get("option_stats") or {}).get(class_name) or n.get("stats", [])

    def is_ascendancy(self, nid: int) -> bool:
        return bool(self.nodes.get(nid, {}).get("ascendancy"))

    def is_big(self, nid: int) -> bool:
        n = self.nodes.get(nid, {})
        return bool(n.get("notable") or n.get("keystone"))

    def class_start(self, class_name: str) -> int | None:
        for nid, n in self.nodes.items():
            if class_name in n.get("class_start", []):
                return nid
        return None

    def ascendancy_start(self, ascendancy: str) -> int | None:
        for nid, n in self.nodes.items():
            if n.get("ascendancystart") and n.get("ascendancy") == ascendancy:
                return nid
        return None

    def ids_by_name(self, name: str, ascendancy: str = "") -> list[int]:
        return [nid for nid, n in self.nodes.items()
                if n["name"] == name and (not ascendancy or n.get("ascendancy") == ascendancy)]

    def path_to(self, have: set[int], target: int, allowed=None) -> list[int]:
        """Shortest list of nodes to allocate, from what you have, ending at target."""
        if target in have:
            return []
        seen = {n: None for n in have}
        q = deque(have)
        while q:
            cur = q.popleft()
            for nxt in self.nodes.get(cur, {}).get("links", []):
                if nxt in seen or (allowed is not None and not allowed(nxt)):
                    continue
                seen[nxt] = cur
                if nxt == target:
                    path = [nxt]
                    while seen[path[-1]] not in have:
                        path.append(seen[path[-1]])
                    return path[::-1]
                q.append(nxt)
        return []
