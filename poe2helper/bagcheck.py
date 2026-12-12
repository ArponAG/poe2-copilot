"""Gear in your bag: equip it, identify it, wait for a level, or sell it.

Scores each bag item with the same rules as the Gear page (web/gear.js checkSlot): the guide's
gear priorities for the slot, weighted by their order, matched against the item's mod lines.
Then it compares the item with what you wear in that slot.

Mod text comes from web/data/mods.json and base stats from web/data/bases.json
(both made by tools/make_item_data.py).
"""

import json
import re
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "web" / "data"
_mods = _bases = _family = None

# base class -> the slots it goes in, and the guide priority group for it (web/gear.js SLOTS)
SLOTS = {
    "Dagger": (["Weapon 1", "Weapon 2"], "Daggers (x2)"),
    "Helmet": (["Helmet"], "Helmet and body armour"),
    "Body Armour": (["Body Armour"], "Helmet and body armour"),
    "Gloves": (["Gloves"], "Rings and gloves"),
    "Boots": (["Boots"], "Boots"),
    "Ring": (["Ring 1", "Ring 2"], "Rings and gloves"),
    "Amulet": (["Amulet"], "Amulet"),
    "Belt": (["Belt"], "Belt"),
}

# stat families: what a guide priority line asks for, and how a mod line shows it (web/gear.js CATS)
CATS = {
    "phys": ("physical damage", re.compile(r"physical", re.I), re.compile(r"Physical Damage", re.I)),
    "lightning": ("lightning damage", re.compile(r"lightning", re.I), re.compile(r"Lightning Damage", re.I)),
    "coldfire": ("cold or fire damage", re.compile(r"cold|fire", re.I), re.compile(r"(Cold|Fire) Damage", re.I)),
    "melee": ("melee skill levels", re.compile(r"melee skills", re.I), re.compile(r"Level of all Melee Skills", re.I)),
    "aspd": ("attack speed", re.compile(r"attack speed", re.I), re.compile(r"Attack Speed", re.I)),
    "move": ("movement speed", re.compile(r"movement speed", re.I), re.compile(r"Movement Speed", re.I)),
    "res": ("resistances", re.compile(r"resist", re.I), re.compile(r"Resistance", re.I)),
    "life": ("life", re.compile(r"max(imum)? life", re.I), re.compile(r"maximum Life", re.I)),
    "evasion": ("evasion", re.compile(r"evasion", re.I), re.compile(r"Evasion", re.I)),
    "spirit": ("spirit", re.compile(r"spirit", re.I), re.compile(r"to Spirit", re.I)),
}
ONLY = re.compile(r"\((gloves|boots|rings?|amulet)\)", re.I)


def _load():
    global _mods, _bases, _family
    if _mods is None:
        read = lambda n: json.loads((DATA / n).read_text(encoding="utf-8")) if (DATA / n).exists() else {}
        _mods, _bases, _family = read("mods.json"), read("bases.json"), {}
        for mid, v in _mods.items():
            f = re.sub(r"\d+_*$", "", mid)
            if v and v[0] and f not in _family:
                _family[f] = v[0]
    return _mods, _bases, _family


def _lines(item: dict) -> list[str]:
    """The item's mod lines as text templates, enough to match stat families."""
    mods, _, family = _load()
    out = []
    for kind in ("enchant", "implicit", "explicit"):
        for m in item.get(kind) or []:
            mid = m["id"]
            tpl = (mods.get(mid) or mods.get(mid.rstrip("_")) or [None])[0] or family.get(re.sub(r"\d+_*$", "", mid))
            out.append(tpl or re.sub(r"([a-z])([A-Z])", r"\1 \2", mid))
    return out


def base_of(item: dict) -> dict:
    return _load()[1].get(item.get("path") or "", {})


def _wants(prio: str, slot: str, priorities: list) -> list[tuple[list[str], int]]:
    """[(stat families, weight)] the guide asks for in this slot, first line weighs most."""
    pr = next((p for p in priorities if p.get("slot") == prio), None)
    if not pr:
        return []
    rows = []
    for text in pr.get("stats", []):
        only = ONLY.search(text)
        if only and only.group(1).lower().rstrip("s") not in slot.lower():
            continue
        cats = [k for k, (_, want, _) in CATS.items() if want.search(text)]
        if cats:
            rows.append(cats)
    return [(c, len(rows) - i) for i, c in enumerate(rows)]


def score(item: dict | None, slot: str, prio: str, priorities: list, dagger_bases: list, level: int) -> tuple[float, set]:
    """(0..1, stat families the item has that the guide wants). None scores 0."""
    if not item:
        return 0.0, set()
    lines, b = _lines(item), base_of(item)
    has = lambda c: any(CATS[c][2].search(t) and "Thorns" not in t for t in lines) or (c == "evasion" and b.get("evasion", 0) > 0)
    wants = _wants(prio, slot, priorities)
    got_cats = {c for cats, _ in wants for c in cats if has(c)}
    tot = sum(w for _, w in wants)
    got = sum(w for cats, w in wants if any(has(c) for c in cats))
    if slot.startswith("Weapon") and dagger_bases:
        names = [d["base"] for d in dagger_bases]
        now = max([i for i, d in enumerate(dagger_bases) if d["level"] <= level], default=-1)
        is_dagger = b.get("c") == "Dagger" or item.get("base") in names
        idx = names.index(item["base"]) if item.get("base") in names else -1
        w = len(wants) + 1
        tot += w
        got += w if is_dagger and idx >= now else 0
    s = got / tot if tot else 1.0
    if item.get("rarity") == "Normal" and not item.get("explicit"):
        s = min(s, 0.25)
    return s, got_cats


def check(bag_gear: list, worn: dict, priorities: list, dagger_bases: list, level: int) -> list[dict]:
    """One verdict per bag item: {base, rarity, verdict, slot, title, detail, gains, req_level}.
    verdict is equip, identify, wait, keep or sell."""
    out = []
    taken = set()
    for it in bag_gear:
        b = base_of(it)
        cls = b.get("c")
        row = {"base": it.get("base"), "rarity": it.get("rarity", "Normal"), "path": it.get("path"), "slot": None,
               "gains": [], "req_level": b.get("l")}
        if cls not in SLOTS:
            row.update(verdict="sell", title=f"Sell the {it.get('base')}",
                       detail="Your build doesn't use this item type. It wants daggers, armour and jewellery.")
            out.append(row)
            continue
        slots, prio = SLOTS[cls]
        # implicits show before you identify an item, explicits don't
        if it.get("rarity") in ("Magic", "Rare") and not it.get("explicit"):
            row.update(verdict="identify", slot=slots[0], title=f"Identify the {it.get('base')}",
                       detail="It's magic or rare with no mods showing, so it's likely unidentified. Use a Scroll of Wisdom, then check again.")
            out.append(row)
            continue
        mine, mine_cats = score(it, slots[0], prio, priorities, dagger_bases, level)
        # compare with the weakest item you wear in a slot it fits
        cands = []
        for s in slots:
            w = worn.get(s)
            ws, wc = score(w, s, prio, priorities, dagger_bases, level)
            cands.append((ws, s, w, wc))
        ws, slot, w, wc = min(cands, key=lambda x: (x[0], x[1] in taken))
        row["slot"] = slot
        gains = sorted(mine_cats - wc, key=list(CATS).index)
        loses = sorted(wc - mine_cats, key=list(CATS).index)
        row["gains"] = [CATS[c][0] for c in gains]
        too_high = (b.get("l") or 0) > level
        better = w is None or mine > ws + 0.1
        if better and too_high:
            row.update(verdict="wait", title=f"Keep the {it.get('base')} for level {b['l']}",
                       detail=f"It's better than {('your ' + w['base']) if w else 'your empty ' + slot.lower() + ' slot'}, but the base needs level {b['l']}.")
        elif better:
            vs = f"the {w.get('base')} you wear" if w else f"your empty {slot.lower()} slot"
            why = []
            if gains:
                why.append("adds " + ", ".join(CATS[c][0] for c in gains))
            if loses:
                why.append("loses " + ", ".join(CATS[c][0] for c in loses))
            if not why and w is not None and slot.startswith("Weapon") and w.get("base") != it.get("base"):
                why.append("is a newer dagger base")
            elif not why and w is not None and w.get("rarity") == "Normal" and it.get("explicit"):
                why.append("has mods, and yours is a white item")
            row.update(verdict="equip", title=f"Equip the {it.get('base')}",
                       detail=f"Better than {vs}." + (f" It {' and '.join(why)}." if why else ""))
            taken.add(slot)
        else:
            row.update(verdict="sell", title=f"Sell the {it.get('base')}",
                       detail=f"It's no better than the {w.get('base')} you wear." if w else "It has nothing the guide wants in this slot.")
        row["score"], row["worn_score"] = round(mine, 2), round(ws, 2)
        out.append(row)
    order = {"equip": 0, "identify": 1, "wait": 2, "keep": 3, "sell": 4}
    out.sort(key=lambda r: order.get(r["verdict"], 9))
    return out
