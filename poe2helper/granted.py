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


# ---------- your ascendancy against the guide's ----------
# The web UI sets this from the game ("Assassin"). When it differs from the guide's ascendancy
# (an Assassin following an Infiltrator guide), that ascendancy's nodes and skills aren't yours to take.
MINE = {"ascendancy": ""}


@lru_cache(maxsize=1)
def _asc_nodes() -> dict:
    try:
        data = json.loads(TREE_DATA.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    nodes = data.get("nodes", data)
    return {n["name"]: n["ascendancy"] for n in nodes.values() if isinstance(n, dict) and n.get("ascendancy") and n.get("name")}


def node_ascendancy(node: str) -> str | None:
    """The ascendancy an ascendancy node belongs to ("Expert Planning" is the Infiltrator's)."""
    return _asc_nodes().get((node or "").strip())


def other_ascendancy(skill: str = "", node: str = "") -> str | None:
    """The ascendancy this granted skill or node belongs to, when you're in a different one, else None."""
    mine = MINE.get("ascendancy") or ""
    asc = (granted_by(skill) or {}).get("ascendancy") if skill else node_ascendancy(node)
    return asc if asc and mine and asc.lower() != mine.lower() else None
