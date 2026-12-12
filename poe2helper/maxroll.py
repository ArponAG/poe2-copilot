"""Read a Maxroll PoE 2 build planner and turn it into a guide.

Maxroll's planner data is public JSON at planners.maxroll.gg/profiles/poe2/<id>, so no AI and no
bookmark are needed. A planner link (maxroll.gg/poe2/planner/<id>) or a build guide page that
embeds one both work. The result has the same shape as mobalytics.parse(), so the same
diff() and apply() write the guide folder.

What the planner gives, checked against a real planner (Boneshatter Titan, Dec 2026):

  data (a JSON string) -> profiles[] {name, class, ascendancy ("Warrior1"),
      skills.steps[] {name "Act 1", skills[] {gems[] {id "Metadata/Items/Gems/..."}, weaponSet}, gemOrder[]},
      passives.variants[] {name, history[] node ids in the order taken, or {"remove": [...]}},
      equipment.variants[] {name, items {slot: index into data.items}}}
  data.items {index: {base "Metadata/Items/...", rarity}}
  data.author.contentCreator

The written steps of a guide (which chest, which boss) are prose and aren't in the planner, so the
guide gets simple steps: get each skill in the act it first shows up.
"""

import json
import re
import urllib.request
from pathlib import Path

HERE = Path(__file__).parent
API = "https://planners.maxroll.gg/profiles/poe2/{}"
SLOTS = {"Weapon": "mainHand", "Weapon1": "mainHand", "Offhand": "offHand", "Weapon2": "offHand", "Offhand1": "offHand",
         "Helm": "helmet", "BodyArmour": "body", "Gloves": "gloves", "Boots": "boots", "Belt": "belt",
         "Amulet": "amulet", "Ring": "leftRing", "Ring1": "leftRing", "Ring2": "rightRing", "Weapon1Swap": "weaponSet2"}


class ImportError_(ValueError):
    pass


def _get(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (poe2-copilot)"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read().decode("utf-8")


def planner_id(text: str) -> str:
    """The planner id from a planner link, a build guide page link, or the id itself."""
    text = text.strip()
    if m := re.search(r"maxroll\.gg/poe2/planner/([A-Za-z0-9]+)", text):
        return m[1]
    if re.fullmatch(r"[A-Za-z0-9]{6,12}", text):
        return text
    if re.search(r"maxroll\.gg/poe2/", text):
        page = _get(text if text.startswith("http") else "https://" + text)
        ids = [x for x in re.findall(r"poe2/planner/([A-Za-z0-9-]+)", page) if x != "community-builds"]
        if ids:
            return ids[0]
        raise ImportError_("That Maxroll page has no build planner in it. Open the guide's planner and paste that link.")
    raise ImportError_("Paste a Maxroll planner link, like maxroll.gg/poe2/planner/abc123, or a Maxroll build guide link.")


def fetch(text: str) -> dict:
    pid = planner_id(text)
    try:
        raw = json.loads(_get(API.format(pid)))
    except Exception as e:
        raise ImportError_(f"Couldn't load the Maxroll planner {pid}: {e}")
    if "data" not in raw:
        raise ImportError_(f"Maxroll has no planner with the id {pid}.")
    raw["planner_id"] = pid
    return raw


def _tables():
    t = json.loads((HERE / "gem_ids.json").read_text(encoding="utf-8"))
    bases = json.loads((HERE.parent / "web" / "data" / "bases.json").read_text(encoding="utf-8"))
    tree = json.loads((HERE / "tree_data.json").read_text(encoding="utf-8"))["nodes"]
    zones = json.loads((HERE / "zones.json").read_text(encoding="utf-8"))["acts"]
    return t, bases, tree, zones


def _act_levels(zones: dict) -> dict:
    out = {}
    for k, v in zones.items():
        lv = [z["area_level"] for z in v if z.get("area_level")]
        if lv:
            out[int(k)] = [min(lv), max(lv)]
    return out


def _taken(history: list) -> list[int]:
    """Node ids in the order taken, after refunds."""
    order = []
    for h in history:
        if isinstance(h, dict):
            gone = set(h.get("remove") or [])
            order = [n for n in order if n not in gone]
        elif isinstance(h, int) and h not in order:
            order.append(h)
    return order


def parse(raw: dict) -> dict:
    t, bases, tree, zones = _tables()
    gems_by_id, icons, ascs = t["gems"], t["icons"], t["ascendancies"]
    data = json.loads(raw["data"]) if isinstance(raw.get("data"), str) else raw.get("data") or {}
    profiles = data.get("profiles") or []
    if not profiles:
        raise ImportError_("The planner has no build in it.")
    # the campaign profile holds the act by act setups
    prof = next((p for p in profiles if re.search(r"campaign|leveling|levelling|act", p.get("name", ""), re.I)), profiles[0])
    asc_id = prof.get("ascendancy") or raw.get("class")
    asc = ascs.get(asc_id)
    cls = re.sub(r"\d+b?$", "", asc_id or "") or None
    levels = _act_levels(zones)

    def gem_name(gid):
        g = gems_by_id.get(gid)
        return (g["name"], g["kind"]) if g else (re.sub(r"(?<!^)(?=[A-Z])", " ", gid.rsplit("/", 1)[-1].replace("SkillGem", "").replace("SupportGem", "")), "support" if "Support" in gid else "skill")

    # passive points in the order taken, split across acts by how many points you have by then
    pv = (prof.get("passives") or {}).get("variants") or []
    order = _taken(pv[0].get("history") or []) if pv else []
    order = [n for n in order if str(n) in tree and not tree[str(n)].get("ascendancy")]

    steps = (prof.get("skills") or {}).get("steps") or []
    acts = []
    for i, st in enumerate(steps):
        title = st.get("name") or f"Step {i + 1}"
        m = re.search(r"act\s*(\d+)", title, re.I)
        act = int(m[1]) if m else i + 1
        gems, order_sup, skills_art, supports_art = [], [], {}, {}
        for sk in st.get("skills") or []:
            ids = [g.get("id") for g in sk.get("gems") or [] if g.get("id")]
            # the free attack every weapon gives (Mace Strike and the like) isn't a gem you cut
            if ids and "PlayerDefault" in ids[0]:
                continue
            if not ids:
                continue
            head, kind = gem_name(ids[0])
            if kind == "support":
                continue
            sups = [gem_name(x)[0] for x in ids[1:]]
            ws = sk.get("weaponSet")
            gems.append({"skill": head, "set": {1: "set1", 2: "set2"}.get(ws), "supports": sups})
            skills_art[head] = {"icon": icons.get(head), "gem_icon": icons.get(head)}
            for s in sups:
                supports_art.setdefault(s, icons.get(s))
                order_sup.append(f"{s} > {head}")
        lr = levels.get(act)
        hi = lr[1] if lr and not re.search(r"\+", title) else None
        cap = (hi or levels.get(max(levels), [1, 60])[1]) - 1
        nodes = order[:max(0, cap)]
        named = {n: tree[str(n)]["name"] for n in nodes if tree[str(n)].get("notable") or tree[str(n)].get("keystone")}
        acts.append({"act": act, "title": title, "level_range": [lr[0], hi] if lr else None, "notes": [],
                     "gems": gems, "gem_order": order_sup, "equipment": {},
                     "tree": {"nodes": nodes, "named": named, "attribute_nodes": {}} if nodes else None,
                     "skills_art": skills_art, "supports_art": supports_art})

    # gear: the first equipment set, on every act (the planner has one campaign example)
    ev = (prof.get("equipment") or {}).get("variants") or []
    items = data.get("items") or {}
    eq = {}
    for slot, idx in ((ev[0].get("items") or {}).items() if ev else []):
        key, it = SLOTS.get(slot), items.get(str(idx))
        if not key or not it:
            continue
        b = bases.get(it.get("base")) or {}
        eq[key] = {"name": b.get("n") or it.get("base", "").rsplit("/", 1)[-1], "unique": it.get("rarity") == "unique",
                   "cls": (b.get("c") or "").lower().replace(" ", "-") or None, "icon": b.get("a"), "mods": [], "stats": []}
    for a in acts:
        a["equipment"] = eq

    if not acts:
        raise ImportError_("The planner has no act by act skill setups.")
    author = (data.get("author") or {}).get("contentCreator")
    name = raw.get("name") or "Maxroll build"
    return {"name": name, "slug": "maxroll-" + re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:50],
            "author": author, "url": f"https://maxroll.gg/poe2/planner/{raw['planner_id']}",
            "updated_at": raw.get("date"), "class": cls, "ascendancy": asc, "acts": acts, "texts": {}}
