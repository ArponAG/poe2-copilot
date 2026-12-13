"""Skills an ascendancy node grants, like Bloodstalker from the Assassin's First Blood.

You can't cut these from an uncut gem: you get them by taking the node."""
import json
import re
from functools import lru_cache
from pathlib import Path

TREE_DATA = Path(__file__).parent / "tree_data.json"


@lru_cache(maxsize=1)
def _granted() -> dict:
    try:
        data = json.loads(TREE_DATA.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    nodes = data.get("nodes", data)
    out = {}
    for n in nodes.values():
        if not isinstance(n, dict) or not n.get("ascendancy"):
            continue
        for s in n.get("stats", []):
            m = re.match(r"Grants Skill: (.+)", s.strip())
            if m:
                out[m.group(1).strip().lower()] = {"node": n["name"], "ascendancy": n["ascendancy"]}
    return out


def granted_by(skill: str) -> dict | None:
    """{node, ascendancy} when an ascendancy node grants this skill, else None."""
    return _granted().get((skill or "").strip().lower())


def node_taken(skill: str, nodes, tree) -> bool:
    """You hold the ascendancy node that grants this skill, so the skill is yours even before you socket it."""
    info = granted_by(skill)
    if not info or tree is None:
        return False
    return info["node"] in {(tree.nodes.get(n) or {}).get("name") for n in nodes if tree.is_ascendancy(n)}
