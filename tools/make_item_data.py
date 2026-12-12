"""Saves PoE 2 mod text and item base data for the Gear page, from the RePoE fork export.

web/data/mods.json: readable text for every item mod.

The game memory reader gives mods as internal ids with rolled values, like "Dexterity1" [5].
The Gear page turns those into the in-game line ("+5 to Dexterity") with this file. Run it after a patch:

    python tools/make_item_data.py

mods.json: {"Dexterity1": ["+{0} to Dexterity", ["attribute"]], ...}
A placeholder is {i} for the i-th rolled value, or {i/d} when the game stores the value scaled
(life regeneration is stored per minute and shown per second, so it is {0/60}).

web/data/bases.json: per metadata path, the base's name, art, size, class, level and base stats,
so the page can show the art of your live items:
{"Metadata/Items/Belts/FourBelt1": {"n": "Rawhide Belt", "a": "Art/.../Belt01.webp", "c": "Belt", "l": 1, ...}}
"""

import json
import re
from pathlib import Path

import requests

URL = "https://repoe-fork.github.io/poe2/mods.min.json"
BASES_URL = "https://repoe-fork.github.io/poe2/base_items.min.json"
DATA = Path(__file__).resolve().parent.parent / "web" / "data"
OUT = DATA / "mods.json"
BASES_OUT = DATA / "bases.json"
UA = {"User-Agent": "Mozilla/5.0"}
DOMAINS = {"item", "crafted", "desecrated", "misc", "flask", "veiled", "reforged"}
NUM = r"-?\d+(?:\.\d+)?"
RANGE = re.compile(rf"\(({NUM})-({NUM})\)")


def clean(text: str) -> str:
    # "[Evasion|Evasion Rating]" -> "Evasion Rating", "[Attack]" -> "Attack"
    return re.sub(r"\[([^\]|]*)\|?([^\]]*)\]", lambda m: m.group(2) or m.group(1), text)


def fmt_div(d: float) -> str:
    return ("%.6g" % d)


def template(mod: dict) -> str | None:
    text = mod.get("text")
    if not text:
        return None
    stats = mod.get("stats") or []
    variable = [i for i, s in enumerate(stats) if s["min"] != s["max"]]
    used = set()

    def sub(m):
        tmin, tmax = float(m.group(1)), float(m.group(2))
        # find the first unused variable stat whose range fits this text range (maybe scaled)
        for i in variable:
            if i in used:
                continue
            smin, smax = stats[i]["min"], stats[i]["max"]
            if tmax == tmin:
                continue
            d = (smax - smin) / (tmax - tmin)
            if d and abs(smin / d - tmin) < 0.02 * max(1, abs(tmin)):
                used.add(i)
                return "{%d}" % i if abs(d - 1) < 1e-9 else "{%d/%s}" % (i, fmt_div(d))
            if d and abs(-smax / d - tmin) < 0.02 * max(1, abs(tmin)):  # stored negative, shown as "reduced"
                used.add(i)
                return "{%d/%s}" % (i, fmt_div(-d))
        # no match: fall back to the next variable stat in order
        for i in variable:
            if i not in used:
                used.add(i)
                return "{%d}" % i
        return m.group(0)

    return clean(RANGE.sub(sub, text))


def base_props(p: dict) -> dict:
    out = {}
    if "physical_damage_min" in p:
        out["dmg"] = [p["physical_damage_min"], p["physical_damage_max"]]
    if "attack_time" in p:
        out["aps"] = round(1000 / p["attack_time"], 2)
    if "critical_strike_chance" in p:
        out["crit"] = p["critical_strike_chance"] / 100
    for k in ("armour", "evasion", "energy_shield"):
        v = p.get(k)
        if isinstance(v, dict):
            out[k] = v.get("max") or v.get("min")
    return out


def bases():
    r = requests.get(BASES_URL, headers=UA, timeout=120)
    r.raise_for_status()
    out = {}
    for path, b in r.json().items():
        art = (b.get("visual_identity") or {}).get("dds_file") or ""
        if b.get("domain") != "item" or not art.startswith("Art/2DItems/"):
            continue
        tags = b.get("tags") or []
        if not any(t in tags for t in ("weapon", "armour", "ring", "amulet", "belt", "quiver", "shield", "focus")):
            continue
        e = {"n": b.get("name"), "a": art[:-4] + ".webp", "c": b.get("item_class"),
             "l": (b.get("requirements") or {}).get("level") or b.get("drop_level") or 1,
             "w": b.get("inventory_width"), "h": b.get("inventory_height")}
        e.update(base_props(b.get("properties") or {}))
        out[path] = e
    BASES_OUT.write_text(json.dumps(out, separators=(",", ":"), sort_keys=True), encoding="utf-8")
    print(f"{len(out)} bases saved to {BASES_OUT} ({BASES_OUT.stat().st_size // 1024} KB)")


def main():
    bases()
    r = requests.get(URL, headers=UA, timeout=120)
    r.raise_for_status()
    mods = r.json()
    out = {}
    for mid, mod in mods.items():
        if mod.get("domain") not in DOMAINS:
            continue
        t = template(mod)
        tags = mod.get("implicit_tags") or []
        if t is None and not tags:
            continue
        out[mid] = [t or "", tags] if tags else [t]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, separators=(",", ":"), sort_keys=True), encoding="utf-8")
    print(f"{len(out)} mods saved to {OUT} ({OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
