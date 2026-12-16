"""Gear as numbers, for the MCP server (mcp_server.py) and the trade picks.

Reads an item's mod text into stat totals, finds what the guide wants in each slot, and scores a trade
listing against the item you wear: how much each stat the guide wants goes up or down, measured
against what's good at your level (webui.py gear_targets), weighted by the guide's order.
"""

import re

from .bagcheck import CATS, ONLY, _load, base_of, weapon_dps

# slot -> the words a guide's priority entry uses for it (web/gear.js wantLines)
SLOT_WORDS = {
    "Weapon 1": r"weapon|dagger|sword|mace|axe|bow|staff|spear|claw|flail|wand|sceptre",
    "Weapon 2": r"off.?hand|shield|focus|quiver|weapon|dagger",
    "Helmet": r"helm", "Body Armour": r"body|chest", "Gloves": r"glove", "Boots": r"boot",
    "Ring 1": r"ring", "Ring 2": r"ring", "Amulet": r"amulet", "Belt": r"belt",
}
SLOTS = list(SLOT_WORDS)
ARMOUR_SLOTS = ("Helmet", "Body Armour", "Gloves", "Boots")

# stat -> (label, unit, [(regex, multiplier)]); the first matching regex in a line counts
MEASURE = {
    "life": ("Life", "", [(r"\+(\d+) to maximum Life", 1)]),
    "fire": ("Fire resistance", "%", [(r"([+-]\d+)% to Fire Resistance", 1), (r"([+-]\d+)% to all Elemental Resistances", 1),
                                      (r"([+-]\d+)% to Fire and \w+ Resistances", 1), (r"([+-]\d+)% to \w+ and Fire Resistances", 1)]),
    "cold": ("Cold resistance", "%", [(r"([+-]\d+)% to Cold Resistance", 1), (r"([+-]\d+)% to all Elemental Resistances", 1),
                                      (r"([+-]\d+)% to Cold and \w+ Resistances", 1), (r"([+-]\d+)% to \w+ and Cold Resistances", 1)]),
    "lightning": ("Lightning resistance", "%", [(r"([+-]\d+)% to Lightning Resistance", 1), (r"([+-]\d+)% to all Elemental Resistances", 1),
                                                (r"([+-]\d+)% to Lightning and \w+ Resistances", 1), (r"([+-]\d+)% to \w+ and Lightning Resistances", 1)]),
    "chaos": ("Chaos resistance", "%", [(r"([+-]\d+)% to Chaos Resistance", 1), (r"([+-]\d+)% to \w+ and Chaos Resistances", 1)]),
    "move": ("Movement speed", "%", [(r"(\d+)% increased Movement Speed", 1)]),
    "aspd": ("Attack speed", "%", [(r"(\d+)% increased Attack Speed", 1)]),
    "evasion_pct": ("Increased evasion", "%", [(r"(\d+)% increased Evasion Rating", 1)]),
    "evasion_flat": ("Added evasion", "", [(r"\+(\d+) to Evasion Rating", 1)]),
    "melee": ("Melee skill levels", "", [(r"\+(\d+) to Level of all Melee Skills", 1)]),
    "trap": ("Trap skill levels", "", [(r"\+(\d+) to Level of all Trap Skills", 1)]),
    "spirit": ("Spirit", "", [(r"\+(\d+) to Spirit", 1)]),
    "phys_pct": ("Increased physical damage", "%", [(r"(\d+)% increased Physical Damage", 1)]),
    "phys_flat": ("Added physical damage (average)", "", [(r"Adds (\d+) to (\d+) Physical Damage", 0.5)]),
    "lightning_flat": ("Added lightning damage (average)", "", [(r"Adds (\d+) to (\d+) Lightning Damage", 0.5)]),
    "coldfire_flat": ("Added cold or fire damage (average)", "", [(r"Adds (\d+) to (\d+) (?:Cold|Fire) Damage", 0.5)]),
    "crit": ("Critical hit chance", "%", [(r"(\d+)% increased Critical Hit Chance", 1)]),
    "crit_local": ("Added critical hit chance", "%", [(r"\+([\d.]+)% to Critical Hit Chance", 1)]),
    "critdmg": ("Critical damage", "%", [(r"(\d+)% increased Critical Damage Bonus", 1)]),
    "mana": ("Mana", "", [(r"\+(\d+) to maximum Mana", 1)]),
    "es": ("Energy shield", "", [(r"\+(\d+) to maximum Energy Shield", 1)]),
    "armour_flat": ("Added armour", "", [(r"\+(\d+) to Armour", 1)]),
    "dex": ("Dexterity", "", [(r"\+(\d+) to Dexterity", 1), (r"\+(\d+) to all Attributes", 1), (r"\+(\d+) to Strength and Dexterity", 1), (r"\+(\d+) to Dexterity and Intelligence", 1)]),
    "str": ("Strength", "", [(r"\+(\d+) to Strength", 1), (r"\+(\d+) to all Attributes", 1), (r"\+(\d+) to Strength and \w+", 1)]),
    "int": ("Intelligence", "", [(r"\+(\d+) to Intelligence", 1), (r"\+(\d+) to all Attributes", 1), (r"\+(\d+) to \w+ and Intelligence", 1)]),
    "accuracy": ("Accuracy", "", [(r"\+(\d+) to Accuracy Rating", 1)]),
    "lifereg": ("Life regeneration", "", [(r"([\d.]+) Life Regeneration per second", 1)]),
    "stun": ("Stun threshold", "", [(r"\+(\d+) to Stun Threshold", 1)]),
    "rarity": ("Rarity of items found", "%", [(r"(\d+)% increased Rarity of Items found", 1)]),
}
_RX = {k: [(re.compile(rx, re.I), m) for rx, m in v[2]] for k, v in MEASURE.items()}

# a guide stat family (bagcheck.CATS) -> the numbers that show it
FAMILY = {"life": ["life"], "res": ["fire", "cold", "lightning"], "move": ["move"], "aspd": ["aspd"],
          "evasion": ["evasion_pct", "evasion_flat"], "melee": ["melee"], "trap": ["trap"], "spirit": ["spirit"],
          "phys": ["phys_flat", "phys_pct"], "lightning": ["lightning_flat"], "coldfire": ["coldfire_flat"]}


# a trade stat (trade.STATS) -> the numbers above that make it up
TRADE_KEYS = {"life": ["life"], "res": ["fire", "cold", "lightning"], "fire": ["fire"], "cold": ["cold"], "light": ["lightning"],
              "chaos": ["chaos"], "move": ["move"], "aspd": ["aspd"], "evasion": ["evasion_pct"], "evasion_flat": ["evasion_flat"],
              "es": ["es"], "armour": ["armour_flat"], "spirit": ["spirit"], "mana": ["mana"], "crit": ["crit"], "critdmg": ["critdmg"],
              "phys": ["phys_flat"], "lightning": ["lightning_flat"], "coldfire": ["coldfire_flat"], "melee": ["melee"], "trap": ["trap"],
              "dex": ["dex"], "str": ["str"], "int": ["int"], "rarity": ["rarity"], "accuracy": ["accuracy"], "lifereg": ["lifereg"],
              "stun": ["stun"]}


def trade_values(lines: list[str]) -> dict[str, float]:
    """An item's number for each trade stat it has, from its mod lines: {"life": 49, "res": 15, ...}."""
    nums = measure(lines)
    out = {}
    for cat, keys in TRADE_KEYS.items():
        v = round(sum(nums.get(k, 0) for k in keys), 1)
        if v:
            out[cat] = int(v) if v == int(v) else v
    return out


def lines_of(item: dict) -> list[str]:
    """An item from game memory as readable mod lines: "+16 to maximum Life"."""
    mods, _, family = _load()
    out = []
    for kind in ("enchant", "implicit", "explicit"):
        for m in item.get(kind) or []:
            mid, vals = m.get("id") or "", m.get("values") or []
            tpl = (mods.get(mid) or mods.get(mid.rstrip("_")) or [None])[0] or family.get(re.sub(r"\d+_*$", "", mid))
            if not tpl:
                out.append(re.sub(r"([a-z])([A-Z])", r"\1 \2", mid) + (" " + " to ".join(map(str, vals)) if vals else ""))
                continue

            def fill(mt):
                i, d = int(mt.group(1)), mt.group(2)
                if i >= len(vals):
                    return "#"
                v = vals[i] / float(d) if d else vals[i]
                return f"{v:g}"
            out.extend(re.sub(r"\{(\d+)(?:/(-?[\d.e+]+))?\}", fill, tpl).split("\n"))
    return out


BONDED = re.compile(r"^\s*Bonded:", re.I)
# Bonded rune lines only work for the Druid (the trade site tags them ShamanOnlyMods)
BONDED_CLASSES = {"Druid", "Shaman"}


def active_lines(lines: list[str], cls: str = "") -> list[str]:
    """Mod lines that do something for this class: Bonded lines are dropped for everyone but the Druid."""
    if cls in BONDED_CLASSES:
        return [BONDED.sub("", t) for t in lines]
    return [t for t in lines if not BONDED.match(t)]


def measure(lines: list[str]) -> dict[str, float]:
    """Stat totals from mod lines. Each line counts once per stat."""
    out = {}
    for t in lines:
        for k, rxs in _RX.items():
            for rx, mult in rxs:
                m = rx.search(t)
                if m:
                    n = sum(float(g) for g in m.groups()) * mult
                    out[k] = round(out.get(k, 0) + n, 1)
                    break
    return out


def wants(slot: str, priorities: list) -> list[dict]:
    """What the guide asks for in a slot, most important first: [{text, families}]."""
    word = re.compile(SLOT_WORDS.get(slot, "^$"), re.I)
    pr = next((p for p in priorities if word.search(p.get("slot") or "")), None)
    if not pr:
        return []
    out = []
    for text in pr.get("stats", []):
        only = ONLY.search(text)
        if only and only.group(1).lower().rstrip("s") not in slot.lower():
            continue
        fams = [k for k, (_, want, _) in CATS.items() if want.search(text)]
        if fams:
            out.append({"text": text, "families": fams})
    return out


def defence_of(item: dict | None) -> list[str]:
    b = base_of(item or {})
    return [n for n, f in (("evasion", "evasion"), ("armour", "armour"), ("energy shield", "energy_shield")) if b.get(f)]


def worn_report(item: dict | None, slot: str, priorities: list, targets: dict) -> dict:
    """One worn item: its lines, numbers, damage, defence type and how it does against your level."""
    if not item:
        return {"slot": slot, "empty": True, "guide_wants": [w["text"] for w in wants(slot, priorities)]}
    lines = lines_of(item)
    nums = measure(lines)
    st = targets.get("stats") or {}
    checks = []
    for w in wants(slot, priorities):
        for fam in w["families"]:
            weapon = slot.startswith("Weapon")
            # the numbers that show this family on this slot, and the level target they're held to
            keys = {"phys": ["phys_pct"] if weapon else ["phys_flat"]}.get(fam, FAMILY.get(fam, [fam]))
            key = {"phys": "phys_pct" if weapon else None, "evasion": None, "lightning": None, "coldfire": None}.get(fam, fam)
            have = round(sum(nums.get(k, 0) for k in keys), 1)
            t = st.get(key or "")
            checks.append({"wants": w["text"], "stat": fam, "have": have,
                           "fine": t.get("min") if t else None, "good": t.get("good") if t else None,
                           "verdict": None if not t else "good" if have >= t["good"] else "fine" if have >= t["min"] else "too low"})
    out = {"slot": slot, "base": item.get("base"), "rarity": item.get("rarity", "Normal"), "mods": lines,
           "numbers": nums, "defence": defence_of(item), "guide_wants": [w["text"] for w in wants(slot, priorities)],
           "checks": checks}
    if slot.startswith("Weapon") and weapon_dps(item):
        out["dps"] = weapon_dps(item)
    return out


def totals(gear: dict) -> dict:
    """Stat totals from everything you wear. Quest rewards and passives aren't in here."""
    tot = {}
    for slot, it in gear.items():
        if slot.endswith("Swap"):
            continue
        for k, v in measure(lines_of(it)).items():
            if k in ("phys_pct", "phys_flat", "lightning_flat", "coldfire_flat") and slot.startswith("Weapon"):
                continue  # local to that weapon: its damage per second counts it
            tot[k] = round(tot.get(k, 0) + v, 1)
    return tot


# the trade site shows weapon damage and armour at 20% quality, so your item is held to the same
TRADE_QUALITY = 20
# what a basic rune in an empty socket adds: about 12% of a weapon's physical damage, or 10% to one resistance
RUNE_PHYS = 0.12
RUNE_RES = 10
_EV_INC = re.compile(r"(\d+)% increased (?:Evasion Rating|Evasion and Energy Shield|Armour and Evasion)", re.I)
_EV_FLAT = re.compile(r"\+(\d+) to Evasion Rating", re.I)


def evasion_of(item: dict | None, quality: float = TRADE_QUALITY) -> float | None:
    """An armour piece's evasion: the base's evasion plus flat evasion, raised by its local % mods and quality.
    None when the base has no evasion."""
    if not item:
        return None
    b = base_of(item)
    if not b.get("evasion"):
        return None
    lines = lines_of(item)
    flat = sum(float(m.group(1)) for ln in lines if (m := _EV_FLAT.search(ln)))
    inc = sum(float(m.group(1)) for ln in lines if (m := _EV_INC.search(ln)))
    return round((b["evasion"] + flat) * (1 + (inc + quality) / 100))


RES_CAP = 75
ELEMENTS = ("fire", "cold", "lightning")


def res_now(res_totals: dict, el: str) -> tuple[float, float]:
    """(total, cap) for one resistance. res_totals holds numbers, or {"total", "cap"} from the character panel."""
    v = res_totals.get(el)
    if isinstance(v, dict):
        return v.get("total") or 0, v.get("cap") or RES_CAP
    return v or 0, RES_CAP


def res_weight(gap: float) -> float:
    """How much a point of resistance is worth, by how far it is below its cap: fire at 11% of 75 counts
    about twice what cold at 43% does, and a capped one barely counts."""
    return min(1.3, max(0.25, gap / 50))


def res_value(mine: dict, cand: dict, res_totals: dict | None) -> tuple[float, list[dict]]:
    """How much resistance the swap really gains. Only the part below each cap counts, weighted by how far
    that resistance is below its cap, so fixing fire at 11% beats topping up cold at 43%. Chaos counts at half
    and only when the totals come from the game. Without totals it's the plain change."""
    total, parts = 0.0, []
    els = ELEMENTS + (("chaos",) if res_totals and "chaos" in res_totals else ())
    for el in els:
        a, b = mine.get(el, 0), cand.get(el, 0)
        if not a and not b:
            continue
        part = {"stat": f"{el} res", "you": a, "listing": b, "change": round(b - a, 1)}
        if res_totals is None:
            useful = weighted = b - a
        else:
            before, cap = res_now(res_totals, el)
            after = before - a + b
            useful = min(after, cap) - min(before, cap)
            gap = cap - min(before, after, cap)
            weighted = useful * res_weight(gap) * (0.5 if el == "chaos" else 1)
            if useful:
                word = "brings" if useful > 0 else "drops"
                part["note"] = f"{word} {el} from {min(before, cap):g}% to {min(after, cap):g}%"
        part["useful"] = round(useful, 1)
        total += weighted
        parts.append(part)
    return total, parts


def score(cand_lines: list[str], cand_dps: float | None, worn: dict | None, slot: str, priorities: list,
          targets: dict, level: int, res_totals: dict | None = None, cls: str = "", extra: dict | None = None,
          char: dict | None = None) -> dict:
    """How much better a listing is than what you wear, for what the guide wants in the slot.
    Each stat's change is measured against what's good at your level and weighted by the guide's order
    (the first stat counts half a step more). Resistances count only the part below the cap when
    res_totals (the character panel's totals, or gear totals) is given, weighted by how far each is below
    its cap (res_value), and they always count a little even when the
    guide doesn't ask for them in this slot. Bonded lines count only for the Druid.
    extra is what the listing shows beyond its mods: {"ev": evasion at 20% quality, "pdps": physical damage per
    second, "sockets": empty rune sockets}. Weapons are compared at 20% quality on both sides, armour counts its
    evasion number when it has some, and an empty rune socket counts as a basic rune you'd put in.
    char is the character panel from live sync ({"life", "spirit_free", ...}): life counts more when it's low for
    the level, and losing spirit a running spirit gem needs costs a lot.
    +100 means every stat the guide wants goes up by a full "good" amount."""
    extra = extra or {}
    char = char or {}
    life_w = life_weight(char.get("life"), level)
    cand = measure(active_lines(cand_lines, cls))
    mine = measure(active_lines(lines_of(worn), cls)) if worn else {}
    st = targets.get("stats") or {}
    good = {"life": (st.get("life") or {}).get("good") or 50, "res": (st.get("res") or {}).get("good") or 40,
            "move": (st.get("move") or {}).get("good") or 15, "aspd": (st.get("aspd") or {}).get("good") or 8,
            "evasion": (st.get("evasion") or {}).get("good") or 20, "melee": 1, "trap": 1, "spirit": (st.get("spirit") or {}).get("good") or 15,
            # flat added damage on jewellery: a guess at a good roll for your level, about "Adds 5 to 10" at level 30
            "phys": max(3, level / 4), "lightning": max(4, level / 3), "coldfire": max(3, level / 4)}
    ws = wants(slot, priorities) or [{"text": "Life", "families": ["life"]}, {"text": "Resistances", "families": ["res"]}]
    n = len(ws)
    parts, tot_w, tot = [], 0, 0.0
    weapon = slot.startswith("Weapon")
    if weapon and cand_dps is not None:
        my_dps = weapon_dps(worn, TRADE_QUALITY) or 0
        if extra.get("sockets") and extra.get("pdps"):  # a rune adds to the physical part
            rune = round(extra["pdps"] * RUNE_PHYS * extra["sockets"], 1)
            parts.append({"stat": "empty rune socket", "you": 0, "listing": extra["sockets"], "change": rune,
                          "note": f"about +{rune:g} damage per second with a basic rune"})
            cand_dps = cand_dps + rune
        g = (targets.get("dps") or {}).get("good") or max(my_dps, 30)
        d = (cand_dps - my_dps) / g
        parts.append({"stat": "damage per second", "you": round(my_dps, 1), "listing": cand_dps, "change": round(cand_dps - my_dps, 1)})
        tot += max(-1.5, min(2.0, d)) * (n + 1)
        tot_w += n + 1
        ca, cb = mine.get("crit_local", 0), cand.get("crit_local", 0)
        if ca or cb:  # "+3% to Critical Hit Chance" on a dagger: about 2% is a good roll while levelling
            parts.append({"stat": "crit chance", "you": ca, "listing": cb, "change": round(cb - ca, 1)})
            tot += max(-1.5, min(2.0, (cb - ca) / 2))
            tot_w += 1
    seen = set()
    for i, w in enumerate(ws):
        for fam in w["families"]:
            if fam in seen or (weapon and fam in ("phys", "aspd", "lightning", "coldfire")):
                continue  # on a weapon those are in its damage per second already
            seen.add(fam)
            keys = FAMILY.get(fam, [])
            if fam == "evasion":
                keys = ["evasion_pct"]
            if fam == "phys":
                keys = ["phys_flat"]
            a, b = sum(mine.get(k, 0) for k in keys), sum(cand.get(k, 0) for k in keys)
            if fam == "evasion" and slot in ARMOUR_SLOTS:
                continue  # on armour it's the item's evasion number, counted below
            wgt = n - i + (0.5 if i == 0 else 0)
            if fam == "res":
                diff, rp = res_value(mine, cand, res_totals)
                parts.extend(rp)
            else:
                diff = b - a
                parts.append({"stat": fam, "you": a, "listing": b, "change": round(diff, 1)})
                if fam == "life":
                    diff *= life_w
            tot += max(-1.5, min(2.0, diff / good.get(fam, 10))) * wgt
            tot_w += wgt
    if slot in ARMOUR_SLOTS and extra.get("ev") is not None:
        # the evasion the piece really has (base, local mods and 20% quality) against yours
        my_ev = evasion_of(worn) or 0
        diff = extra["ev"] - my_ev
        wgt = next((n - i + (0.5 if i == 0 else 0) for i, w in enumerate(ws) if "evasion" in w["families"]), 1)
        parts.append({"stat": "evasion", "you": my_ev, "listing": extra["ev"], "change": round(diff, 1)})
        tot += max(-1.5, min(2.0, diff / max(level * 1.5, 0.4 * my_ev, 20))) * wgt
        tot_w += wgt
    if slot in ARMOUR_SLOTS and extra.get("sockets"):
        # a basic resistance rune, on the element with the most room under the cap
        room = max((res_now(res_totals, el)[1] - min(*res_now(res_totals, el)) for el in ELEMENTS), default=RUNE_RES) if res_totals else RUNE_RES
        useful = min(RUNE_RES * extra["sockets"], room)
        parts.append({"stat": "empty rune socket", "you": 0, "listing": extra["sockets"], "change": RUNE_RES * extra["sockets"],
                      "useful": useful, "note": f"room for a rune, about +{RUNE_RES}% to one resistance"})
        tot += max(0, min(2.0, useful / good["res"]))
        tot_w += 1
    if "res" not in seen and not weapon:
        # the guide doesn't ask for resistances here, but losing ones you need still hurts
        diff, rp = res_value(mine, cand, res_totals)
        if rp:
            parts.extend(rp)
            tot += max(-1.5, min(2.0, diff / good["res"]))
            tot_w += 1
    lost_spirit = mine.get("spirit", 0) - cand.get("spirit", 0)
    if lost_spirit > 0 and char.get("spirit_free") is not None and lost_spirit > char["spirit_free"]:
        short = lost_spirit - char["spirit_free"]
        parts.append({"stat": "spirit", "you": mine.get("spirit", 0), "listing": cand.get("spirit", 0), "change": -lost_spirit,
                      "useful": -lost_spirit, "note": f"leaves you {short:g} spirit short, so a spirit gem turns off"})
        tot -= 1.5 * 2
        tot_w += 2
    return {"score": round(100 * tot / tot_w) if tot_w else 0, "changes": parts, "numbers": cand}


def life_weight(life: float | None, level: int) -> float:
    """How much more life is worth when the character has little for the level: 20 life per level is the yardstick
    (740 at 37), so 500 life counts life gains about 1.5 times, 900 about 0.8 times."""
    if not life:
        return 1.0
    return min(1.5, max(0.8, 20 * max(level, 1) / life))


ATTRS = (("str", "Strength"), ("dex", "Dexterity"), ("int", "Intelligence"))


def wear_check(reqs: dict, cand_lines: list[str], worn: dict | None, attrs: dict | None, cls: str = "") -> str | None:
    """None when the character could wear the listing after the swap, else what's missing: "needs 80 Int (you'd have 52)".
    attrs is the character panel's {"str", "dex", "int"}; the worn item's attribute mods go away and the listing's come in.
    It can't see whether losing an attribute breaks another item you wear."""
    if not attrs or not reqs:
        return None
    cand = measure(active_lines(cand_lines, cls))
    mine = measure(active_lines(lines_of(worn), cls)) if worn else {}
    short = []
    for k, name in ATTRS:
        need = reqs.get(k) or 0
        have = (attrs.get(k) or 0) - mine.get(k, 0) + cand.get(k, 0)
        if need > have:
            short.append(f"needs {need:g} {name[:3]} (you'd have {have:g})")
    return ", ".join(short) or None


# "Item Class:" on an item copied from the game (Ctrl+C) -> the slot it goes in
CLASS_SLOT = {"boots": "Boots", "gloves": "Gloves", "helmets": "Helmet", "body armours": "Body Armour", "rings": "Ring 1",
              "amulets": "Amulet", "belts": "Belt", "quivers": "Weapon 2", "shields": "Weapon 2", "bucklers": "Weapon 2", "foci": "Weapon 2"}
_TAG = re.compile(r"\s*\((?:implicit|rune|crafted|enchant|desecrated|fractured|augmented|unmet)\)\s*$", re.I)


def _reqs(lines: list[str], out: dict) -> None:
    """Attribute requirements into out["reqs"]: "Requires: Level 30, 25 Str, 40 Dex" or "Dex: 40" per line."""
    for ln in lines:
        for part in re.split(r"[,:]\s*(?=\d)|,\s*", ln):
            m = re.match(r"\s*(\d+)\s+(Str|Dex|Int)", part) or re.match(r"\s*(Str|Dex|Int)\w*:?\s*(\d+)", part)
            if m:
                n, name = (m.group(1), m.group(2)) if m.group(1).isdigit() else (m.group(2), m.group(1))
                out.setdefault("reqs", {})[name.lower()] = int(n)
        m = re.match(r"\s*(Str|Dex|Int)\w*:\s*(\d+)\s*$", ln)
        if m:
            out.setdefault("reqs", {})[m.group(1).lower()] = int(m.group(2))


def parse_item_text(text: str) -> dict:
    """An item copied from the game or the trade site (Ctrl+C) as {slot, item_class, rarity, name, base, level, mods, dps}.
    dps is worked out from the weapon's damage lines and attacks per second."""
    blocks = [[ln.strip() for ln in b.strip().splitlines() if ln.strip()] for b in re.split(r"\n-{4,}\n?", text.replace("\r", ""))]
    blocks = [b for b in blocks if b]
    if not blocks:
        raise ValueError("Paste the item text: copy it in game with Ctrl+C over the item.")
    head = blocks[0]
    info = {k.strip().lower(): v.strip() for k, v in (ln.split(":", 1) for ln in head if ":" in ln)}
    names = [ln for ln in head if ":" not in ln]
    cls = info.get("item class", "")
    out = {"item_class": cls, "rarity": info.get("rarity", ""), "name": names[0] if len(names) > 1 else "",
           "base": names[-1] if names else "", "level": None, "mods": [], "dps": None}
    low = cls.lower()
    out["slot"] = CLASS_SLOT.get(low) or ("Weapon 1" if low and not CLASS_SLOT.get(low) and any(w in low for w in (
        "dagger", "claw", "sword", "axe", "mace", "spear", "flail", "staff", "bow", "wand", "sceptre", "talisman", "trap")) else None)
    phys = ele = aps = ev = quality = 0.0
    for b in blocks[1:]:
        props = [ln for ln in b if re.match(r"^[A-Za-z ]+: ", ln)]
        if len(props) == len(b):  # a properties block: damage, defences, requirements, item level
            for ln in b:
                k, v = ln.split(":", 1)
                k = k.strip().lower()
                rng = [(float(a), float(c)) for a, c in re.findall(r"(\d+)-(\d+)", v)]
                if k == "physical damage" and rng:
                    phys = sum((a + c) / 2 for a, c in rng)
                elif k in ("elemental damage", "fire damage", "cold damage", "lightning damage") and rng:
                    ele += sum((a + c) / 2 for a, c in rng)
                elif k == "quality":
                    quality = float((re.findall(r"\d+", v) or [0])[0])
                elif k == "evasion rating":
                    ev = float((re.findall(r"\d+", v) or [0])[0])
                elif k == "attacks per second":
                    aps = float(re.findall(r"[\d.]+", v)[0])
                elif k == "requires" or k == "level":
                    m = re.search(r"Level (\d+)", ln) or re.search(r"(\d+)", v)
                    out["level"] = int(m.group(1)) if m else None
                    _reqs([ln], out)
            continue
        if b[0].lower().startswith(("requires", "requirements")):
            joined = " ".join(b)
            m = re.search(r"Level:? (\d+)", joined)
            out["level"] = int(m.group(1)) if m else None
            _reqs(b, out)
            continue
        if any(ln.lower() == "corrupted" for ln in b):
            out["corrupted"] = True
        out["mods"].extend(_TAG.sub("", ln) for ln in b if not ln.lower().startswith(("item level", "corrupted", "note:", "unidentified")))
    # held at 20% quality like the trade site and your own item: quality only raises physical damage and defences
    inc = sum(float(m.group(1)) for ln in out["mods"] if (m := re.search(r"(\d+)% increased Physical Damage", ln)))
    to20 = lambda inc_: (1 + (inc_ + TRADE_QUALITY) / 100) / (1 + (inc_ + quality) / 100)
    out["quality"] = quality
    if aps and (phys or ele):
        out["pdps"] = round(phys * to20(inc) * aps, 1)
        out["dps"] = round(out["pdps"] + ele * aps, 1)
    if ev:
        ev_inc = sum(float(m.group(1)) for ln in out["mods"] if (m := _EV_INC.search(ln)))
        out["ev"] = round(ev * to20(ev_inc))
    sk = next((ln for b in blocks for ln in b if ln.lower().startswith("sockets:")), "")
    runes = sum(1 for b in blocks for ln in b if re.search(r"\(rune\)\s*$", ln, re.I))
    out["sockets"] = max(0, sk.split(":", 1)[-1].count("S") - runes) if sk else 0
    return out
