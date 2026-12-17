"""Saves a local Path of Exile 2 skill data set to poe2helper/game_data.json: every skill gem, spirit gem and
support gem, the skills only items or ascendancies grant, and which bases and uniques grant which skill.

Data from Path of Building Community's PoE 2 repo (MIT license), https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2
(Data/Gems.lua, Data/Skills/*.lua, Data/Bases/*.lua, Data/Uniques/*.lua). Run it after a patch:

    python tools/make_game_data.py
"""

import json
import re
import urllib.request
from collections import Counter
from pathlib import Path

REPO = "PathOfBuildingCommunity/PathOfBuilding-PoE2"
POB = f"https://raw.githubusercontent.com/{REPO}/dev/src/Data"
API = f"https://api.github.com/repos/{REPO}/contents/src/Data"
SKILL_FILES = ["act_str", "act_dex", "act_int", "other", "minion", "sup_str", "sup_dex", "sup_int", "spectre"]
OUT = Path(__file__).resolve().parent.parent / "poe2helper" / "game_data.json"

JUNK = ("[DNT]", "Unused", "{0}")
ROMAN = re.compile(r"\s+(I|II|III|IV|V)$")

# what a support needs, in plain words (anything missing falls back to the split type name)
TYPE_WORDS = {
    "Attack": "attacks", "Spell": "spells", "Hit": "skills that hit", "Melee": "melee skills",
    "Projectile": "projectile skills", "Minion": "minion skills", "CreatesMinion": "skills that create minions",
    "Warcry": "warcries", "SummonsTotem": "skills that create totems", "AppliesCurse": "curses",
    "Mark": "marks", "Channel": "channelled skills", "Strike": "strikes", "Slam": "slams",
    "Buff": "buffs", "Persistent": "persistent skills", "DamageOverTime": "damage over time skills",
    "Area": "area skills", "Duration": "skills with a duration", "Cooldown": "skills with a cooldown",
    "CrossbowSkill": "crossbow skills", "CrossbowAmmoSkill": "crossbow ammo skills",
    "GeneratesRemnants": "skills that create remnants", "GeneratesCharges": "skills that generate charges",
    "ThrowsTrap": "trap skills", "Totem": "totem skills", "Trigger": "triggered skills",
}


def get(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "poe2-copilot"})
    return urllib.request.urlopen(req, timeout=60).read().decode("utf-8")


def listing(folder: str) -> list:
    data = json.loads(get(f"{API}/{folder}?ref=dev"))
    return [d["name"] for d in data if d["type"] == "file" and d["name"].endswith(".lua")]


def lua_str(s: str) -> str:
    return s.replace("\\n", " ").replace('\\"', '"').replace("\\\\", "\\")


def clean(s: str) -> str:
    return re.sub(r"\s+", " ", lua_str(s)).strip()


def short_desc(text: str) -> str:
    parts = re.split(r"(?<=[.!?])\s+", clean(text))
    out = " ".join(parts[:2])
    return out if len(out) <= 260 else parts[0]


def first(body: str, key: str):
    m = re.search(rf'^\t+{key} = "((?:[^"\\]|\\.)*)"', body, re.M)
    return m.group(1) if m else None


def num(body: str, key: str) -> int:
    m = re.search(rf"^\t+{key} = (\d+)", body, re.M)
    return int(m.group(1)) if m else 0


def read_skills() -> dict:
    skills = {}
    for f in SKILL_FILES:
        text = get(f"{POB}/Skills/{f}.lua")
        for m in re.finditer(r'^skills\["(\w+)"\] = \{\n(.*?)\n\}\n', text, re.S | re.M):
            body = m.group(2)
            head, _, rest = body.partition("\tlevels = {")
            lv_text = rest.split("\n\tstatSets = {")[0]
            levels, spirit = [], False
            for line in lv_text.split("\n"):
                if re.match(r"\t\t\[\d+\] = \{", line):
                    r = re.search(r"levelRequirement = (\d+)", line)
                    levels.append(int(r.group(1)) if r else 0)
                    spirit = spirit or "spiritReservationFlat" in line
            types = re.search(r"^\tskillTypes = \{(.*?)\},?$", body, re.M)
            req = re.search(r"^\trequireSkillTypes = \{(.*?)\},?$", body, re.M)
            skills[m.group(1)] = {
                "name": clean(first(body, "name") or ""),
                "desc": first(body, "description") or "",
                "hidden": bool(re.search(r"^\thidden = true", body, re.M)),
                "support": bool(re.search(r"^\tsupport = true", body, re.M)),
                "levels": levels,
                "spirit": spirit,
                "types": re.findall(r"SkillType\.(\w+)", types.group(1)) if types else [],
                "require": re.findall(r"SkillType\.(\w+)", req.group(1)) if req else [],
            }
    return skills


def read_gems() -> list:
    gems = []
    text = get(f"{POB}/Gems.lua")
    for m in re.finditer(r'\["(Metadata/Items/[^"]+)"\] = \{\n(.*?)\n\t\},?', text, re.S):
        body = m.group(2)
        tags = re.search(r"tagString = \"([^\"]*)\"", body)
        gems.append({
            "name": re.sub(r"\s*:?\s*\{0\}\s*$", "", clean(first(body, "name") or "")),  # "Companion: {0}" is the Companion gem
            "id": first(body, "gameId") or m.group(1),
            "effect": first(body, "grantedEffectId") or "",
            "extra": re.findall(r'additionalGrantedEffectId\d* = "(\w+)"', body),
            "type": first(body, "gemType") or "",
            "tags": [t.strip() for t in tags.group(1).split(",") if t.strip()] if tags else [],
            "weapons": [w.strip() for w in (first(body, "weaponRequirements") or "").split(",") if w.strip()],
            "attrs": {k: v for k, v in (("str", num(body, "reqStr")), ("dex", num(body, "reqDex")),
                                       ("int", num(body, "reqInt"))) if v},
            "tier": num(body, "Tier"),
            "max": num(body, "naturalMaxLevel"),
        })
    return gems


def supports_line(s: dict) -> str:
    m = re.match(r"(Supports [^,.]+)", clean(s["desc"]))
    if m:
        return m.group(1)
    words = [TYPE_WORDS.get(t) or re.sub(r"(?<!^)([A-Z])", r" \1", t).lower() + " skills"
             for t in s["require"] if t not in ("AND", "OR", "NOT")]
    if not words:
        return "Supports any skill"
    return "Supports " + (" that are ".join(words) if "AND" in s["require"] else " or ".join(words))


def derived_type(types: list) -> str:
    for t, word in (("Attack", "Attack"), ("Spell", "Spell"), ("CreatesMinion", "Minion"), ("Minion", "Minion"),
                    ("Warcry", "Warcry"), ("Buff", "Buff"), ("Persistent", "Buff")):
        if t in types:
            return word
    return "Skill"


def entry_from_gem(g: dict, s: dict) -> dict:
    if g["type"] == "Support":
        kind = "support"
    elif g["tier"] == 0:
        kind = "granted"  # tier 0 means the gem can't be found or bought, only items and the tree give it
    elif s["spirit"]:
        kind = "spirit"
    else:
        kind = "skill"
    e = {"id": g["id"], "effect": g["effect"], "kind": kind, "type": g["type"], "tags": g["tags"]}
    if g["weapons"]:
        e["weapons"] = g["weapons"]
    if g["attrs"]:
        e["attrs"] = g["attrs"]
    e["tier"] = g["tier"]
    e["max"] = g["max"]
    lv = s["levels"][: g["max"]]
    if any(lv):
        e["levels"] = lv
    e["desc"] = short_desc(s["desc"])
    if kind == "support":
        e["supports"] = supports_line(s)
    e["icon"] = ""
    return e


def entry_from_skill(effect: str, s: dict) -> dict:
    e = {"id": "", "effect": effect, "kind": "granted", "type": derived_type(s["types"]),
         "tags": [re.sub(r"(?<!^)([A-Z])", r" \1", t) for t in s["types"] if t in TYPE_WORDS][:6]}
    e["tier"] = 0
    e["max"] = min(len(s["levels"]), 20)
    lv = s["levels"][: e["max"]]
    if any(lv):
        e["levels"] = lv
    e["desc"] = short_desc(s["desc"])
    e["icon"] = ""
    return e


def parse_grants(lines) -> list:
    out = []
    for line in lines:
        line = re.sub(r"^(\{[^}]*\})+", "", line.strip())
        m = re.match(r"Grants Skill: (?:Level (\(\d+-\d+\)|\d+) )?(.+?),?$", line)
        if m:
            lvl = int(m.group(1)) if m.group(1) and m.group(1).isdigit() else None
            out.append({"skill": m.group(2).strip(), "level": lvl})
    return out


def read_bases() -> dict:
    items = {}
    for f in listing("Bases"):
        text = get(f"{POB}/Bases/{f}")
        for m in re.finditer(r'itemBases\["[^"]+"\] = \{\n(.*?)\n\}\n', text, re.S):
            body = m.group(1)
            name, imp = first(body, "name"), first(body, "implicit")
            if not name:
                continue
            req = re.search(r"^\treq = \{(.*?)\}", body, re.M)
            lvl = re.search(r"level = (\d+)", req.group(1)) if req else None
            items[name] = {"class": first(body, "type") or "", "level": int(lvl.group(1)) if lvl else 0,
                           "grants": parse_grants((imp or "").split("\\n"))}
    return items


def read_uniques(bases: dict) -> dict:
    uniques = {}
    files = [(f, f) for f in listing("Uniques")] + [(f"Special/{f}", f) for f in listing("Uniques/Special")]
    for path, _ in files:
        text = get(f"{POB}/Uniques/{path}")
        for m in re.finditer(r"\[\[\n(.*?)\n\]\]", text, re.S):
            lines = m.group(1).split("\n")
            grants = parse_grants(lines)
            if len(lines) < 2 or not grants:
                continue
            name, base = lines[0].strip(), lines[1].strip()
            lvl = re.search(r"Requires Level (\d+)", m.group(1))
            b = bases.get(base, {})
            level = int(lvl.group(1)) if lvl else b.get("level", 0)
            if name in uniques:
                known = {(g["skill"], g["level"]) for g in uniques[name]["grants"]}
                uniques[name]["grants"] += [g for g in grants if (g["skill"], g["level"]) not in known]
            else:
                uniques[name] = {"kind": "unique", "base": base, "class": b.get("class", ""), "level": level,
                                 "grants": grants}
    return uniques


def main():
    sk = read_skills()
    gems = read_gems()

    # one entry per name; a buyable gem beats a tier 0 copy of the same name
    entries, hidden_gems, dropped = {}, {}, Counter()
    for g in gems:
        s = sk.get(g["effect"])
        if not g["name"] or any(j in g["name"] for j in JUNK):
            dropped["junk name"] += 1
            continue
        if not s:
            dropped["no skill data"] += 1
            continue
        e = entry_from_gem(g, s)
        if s["hidden"] and not s["support"]:
            hidden_gems.setdefault(g["name"], (e, g))
            continue
        old = entries.get(g["name"])
        if old is None or (old["tier"] == 0 and e["tier"] > 0 and e["kind"] != "granted"):
            entries[g["name"]] = e
        else:
            dropped["duplicate name"] += 1
    gem_by_name = {g["name"]: g for g in gems}

    bases = read_bases()
    uniques = read_uniques(bases)
    items = {}
    for name, b in bases.items():
        if b["grants"]:
            items[name] = {"kind": "base", "base": name, **b}
    for name, u in uniques.items():
        items.setdefault(name, u)

    # linked skills: the item text lists them, and a gem can also name extra visible effects
    by_effect_name = {}
    for eff, s in sk.items():
        if s["name"] and not s["hidden"] and not s["support"]:
            by_effect_name.setdefault(s["name"], eff)
    linked = 0
    for it in items.values():
        have = {g["skill"] for g in it["grants"]}
        for g in list(it["grants"]):
            gem = gem_by_name.get(g["skill"])
            for eff in (gem["extra"] if gem else []):
                s = sk.get(eff)
                if s and s["name"] and not s["hidden"] and not s["support"] and s["name"] not in have:
                    it["grants"].append({"skill": s["name"], "level": g["level"]})
                    have.add(s["name"])
                    linked += 1

    # every granted skill has to exist in "skills"
    missing = []
    for it in items.values():
        for g in it["grants"]:
            n = g["skill"]
            if n in entries:
                continue
            if n in hidden_gems:
                entries[n] = hidden_gems[n][0]
            elif n in by_effect_name:
                entries[n] = entry_from_skill(by_effect_name[n], sk[by_effect_name[n]])
            else:
                missing.append(n)
    for name in list(items):
        items[name]["grants"] = [g for g in items[name]["grants"] if g["skill"] in entries]
        if not items[name]["grants"]:
            del items[name]

    index = {}
    for name, it in sorted(items.items(), key=lambda kv: (kv[1]["kind"] != "base", kv[1]["level"], kv[0])):
        for g in it["grants"]:
            if name not in index.setdefault(g["skill"], []):
                index[g["skill"]].append(name)

    # ascendancy skills: which node and class, from the passive tree data (tools/make_tree_data.py)
    asc = {}
    tree = OUT.parent / "tree_data.json"
    if tree.exists():
        td = json.loads(tree.read_text(encoding="utf-8"))
        cls_of = {a["name"]: c["name"] for c in td.get("classes", []) for a in c.get("ascendancies", [])}
        for n in td.get("nodes", {}).values():
            for s in n.get("stats", []) if isinstance(n, dict) and n.get("ascendancy") else []:
                m = re.match(r"Grants Skill: (.+)", s.strip())
                if m:
                    sk = next((k for k in entries if k.lower() == m.group(1).strip().lower()), m.group(1).strip())
                    asc[sk] = {"node": n["name"], "ascendancy": n["ascendancy"], "class": cls_of.get(n["ascendancy"], "")}
    # a few ascendancy skills (the djinn commands) have no PoB skill of their own: keep a bare entry
    for sk, a in asc.items():
        entries.setdefault(sk, {"id": "", "effect": "", "kind": "granted", "type": "", "tags": [], "desc": f"From {a['node']} ({a['ascendancy']}).", "icon": ""})
    # icons from tools/make_gem_icons.py, if it ran before
    icons = OUT.parent / "skill_icons.json"
    icons = json.loads(icons.read_text(encoding="utf-8")) if icons.exists() else {}
    for k, e in entries.items():
        e["icon"] = icons.get(k, e.get("icon", ""))

    data = {
        "source": "Path of Building Community PoE 2 data (MIT)",
        "ascendancy": dict(sorted(asc.items())),
        "skills": dict(sorted(entries.items())),
        "items": dict(sorted(items.items())),
        "granted_by_item": dict(sorted(index.items())),
    }
    OUT.write_text(json.dumps(data, indent=0, ensure_ascii=False), encoding="utf-8")
    kinds = Counter(e["kind"] for e in entries.values())
    ik = Counter(i["kind"] for i in items.values())
    print(f"{len(entries)} skills ({dict(kinds)}), {len(items)} items ({dict(ik)}), "
          f"{len(index)} granted skills indexed, {linked} linked, missing {sorted(set(missing))}, "
          f"dropped {dict(dropped)}")


if __name__ == "__main__":
    main()
