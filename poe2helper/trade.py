"""Cheap gear on the official PoE2 trade site that has the stats your guide asks for.

Copilot sends a search to the trade API (the same request the trade page sends), reads the
cheapest listings, and gives back a short link that opens the same search on the trade site.
Endpoints: GET /api/trade2/data/leagues, POST /api/trade2/search/poe2/<league>,
GET /api/trade2/fetch/<ids>?query=<id>. The site rate-limits by IP (search: 5 per 10 s), so
results are cached for 10 minutes and searches are spaced out.
"""
import json
import re
import threading
import time
from urllib.parse import quote

import requests

API = "https://www.pathofexile.com/api/trade2"
SITE = "https://www.pathofexile.com/trade2/search/poe2"
HEADERS = {"User-Agent": "poe2-copilot/1.0", "Content-Type": "application/json"}

# your gear slot (PoB name) -> trade category
CATEGORY = {
    "Weapon 1": "weapon.dagger", "Weapon 2": "weapon.dagger", "Helmet": "armour.helmet", "Body Armour": "armour.chest",
    "Gloves": "armour.gloves", "Boots": "armour.boots", "Ring 1": "accessory.ring", "Ring 2": "accessory.ring",
    "Amulet": "accessory.amulet", "Belt": "accessory.belt",
}

# a stat family the Gear page uses (web/gear.js CATS) -> trade stat ids and a sensible minimum for your level.
# The minimum keeps out items that only touch the stat (a ring with 3 life); None means any amount.
STATS = {
    "life": [("pseudo.pseudo_total_life", lambda lv: max(15, round(lv * 1.2)))],
    "res": [("pseudo.pseudo_total_elemental_resistance", lambda lv: 20 if lv < 30 else 30)],
    "move": [("pseudo.pseudo_increased_movement_speed", lambda lv: 10)],
    "aspd": [("explicit.stat_681332047", lambda lv: 5)],
    "evasion": [("explicit.stat_2106365538", lambda lv: 15), ("explicit.stat_2144192055", lambda lv: max(10, lv))],
    "phys": [("explicit.stat_3032590688", None), ("explicit.stat_1509134228", lambda lv: 30)],
    "lightning": [("explicit.stat_1754445556", None), ("explicit.stat_3336890334", None)],
    "coldfire": [("explicit.stat_4067062424", None), ("explicit.stat_1573130764", None),
                 ("explicit.stat_1037193709", None), ("explicit.stat_709508406", None)],
    "melee": [("explicit.stat_9187492", lambda lv: 1)],
    "trap": [("explicit.stat_239953100", lambda lv: 1)],
    "spirit": [("explicit.stat_3981240776", lambda lv: 10), ("explicit.stat_2704225257", lambda lv: 10)],
    # more stats you can add on the Gear page ("Add a stat"); None means any amount until you set one
    "fire": [("pseudo.pseudo_total_fire_resistance", lambda lv: 10 + lv // 10)],
    "cold": [("pseudo.pseudo_total_cold_resistance", lambda lv: 10 + lv // 10)],
    "light": [("pseudo.pseudo_total_lightning_resistance", lambda lv: 10 + lv // 10)],
    "chaos": [("pseudo.pseudo_total_chaos_resistance", lambda lv: 7)],
    "evasion_flat": [("explicit.stat_2144192055", lambda lv: max(10, lv))],
    "es": [("pseudo.pseudo_total_energy_shield", None)],
    "armour": [("explicit.stat_809229260", None)],
    "mana": [("pseudo.pseudo_total_mana", lambda lv: max(15, lv))],
    "crit": [("explicit.stat_587431675", lambda lv: 10)],
    "critdmg": [("explicit.stat_3556824919", lambda lv: 10)],
    "dex": [("pseudo.pseudo_total_dexterity", lambda lv: 5 + lv // 5)],
    "str": [("pseudo.pseudo_total_strength", lambda lv: 5 + lv // 5)],
    "int": [("pseudo.pseudo_total_intelligence", lambda lv: 5 + lv // 5)],
    "rarity": [("explicit.stat_3917489142", None)],
    "accuracy": [("explicit.stat_803737631", None)],
    "lifereg": [("explicit.stat_3325883026", None)],
    "stun": [("explicit.stat_915769802", None)],
}
# the stats "Add a stat" offers, in this order
EXTRA = ["fire", "cold", "light", "chaos", "life", "res", "move", "aspd", "evasion", "evasion_flat", "es", "armour", "spirit",
         "mana", "crit", "critdmg", "phys", "lightning", "coldfire", "melee", "trap", "dex", "str", "int", "rarity", "accuracy",
         "lifereg", "stun"]
LABEL = {"life": "Life", "res": "Resistances", "move": "Movement speed", "aspd": "Attack speed", "evasion": "Evasion",
         "phys": "Physical damage", "lightning": "Lightning damage", "coldfire": "Cold or fire damage",
         "melee": "Melee skill levels", "trap": "Trap skill levels", "spirit": "Spirit",
         "fire": "Fire resistance", "cold": "Cold resistance", "light": "Lightning resistance", "chaos": "Chaos resistance",
         "evasion_flat": "Added evasion", "es": "Energy shield", "armour": "Added armour", "mana": "Mana", "crit": "Critical hit chance",
         "critdmg": "Critical damage", "dex": "Dexterity", "str": "Strength", "int": "Intelligence", "rarity": "Item rarity",
         "accuracy": "Accuracy", "lifereg": "Life regeneration", "stun": "Stun threshold"}
CURRENCY = {"alch": "Alchemy", "exalted": "Exalted", "chaos": "Chaos", "divine": "Divine", "aug": "Augmentation",
            "transmute": "Transmutation", "regal": "Regal", "vaal": "Vaal", "annul": "Annulment", "mirror": "Mirror"}


class TradeError(Exception):
    pass


_cache: dict = {}
_lock = threading.Lock()
_last_search = 0.0
_blocked_until = 0.0


def leagues() -> list[str]:
    """Trade leagues for PoE2, the current challenge league first."""
    hit = _cache.get("leagues")
    if hit and time.time() - hit[0] < 3600:
        return hit[1]
    try:
        r = requests.get(f"{API}/data/leagues", headers=HEADERS, timeout=15)
        r.raise_for_status()
        names = [x["id"] for x in r.json().get("result", []) if x.get("realm") == "poe2"]
    except (requests.RequestException, ValueError) as e:
        raise TradeError(f"Couldn't reach the trade site: {e}")
    names.sort(key=lambda n: (n in ("Standard", "Hardcore"), n.startswith("HC ") or n.startswith("Hardcore")))
    _cache["leagues"] = (time.time(), names)
    return names


# an item class from web/data/bases.json -> its trade category, so any weapon a guide uses works
WEAPON_CATEGORY = {
    "Dagger": "weapon.dagger", "Claw": "weapon.claw", "One Hand Sword": "weapon.onesword", "One Hand Axe": "weapon.oneaxe",
    "One Hand Mace": "weapon.onemace", "Spear": "weapon.spear", "Flail": "weapon.flail", "Two Hand Sword": "weapon.twosword",
    "Two Hand Axe": "weapon.twoaxe", "Two Hand Mace": "weapon.twomace", "Warstaff": "weapon.warstaff", "Talisman": "weapon.talisman",
    "Bow": "weapon.bow", "Crossbow": "weapon.crossbow", "Wand": "weapon.wand", "Sceptre": "weapon.sceptre", "Staff": "weapon.staff",
    "TrapTool": "weapon.trap",
    "TowerShield": "armour.shield", "CrestShield": "armour.shield", "Targe": "armour.shield", "Buckler": "armour.buckler",
    "Focus": "armour.focus", "Quiver": "armour.quiver",
}
# the armour each class wears when the slot is empty: armour (Strength), evasion (Dexterity), energy shield (Intelligence)
CLASS_DEFENCE = {"Warrior": "ar", "Marauder": "ar", "Druid": "ar", "Templar": "ar", "Mercenary": "ev", "Ranger": "ev",
                 "Huntress": "ev", "Monk": "ev", "Shadow": "ev", "Duelist": "ev", "Witch": "es", "Sorceress": "es"}
DEFENCE_LABEL = {"ar": "Armour", "ev": "Evasion armour", "es": "Energy shield armour"}


# how demanding each preset is: stat minimums and weapon damage scale up, and the item must have more of the stats
TIERS = {
    "cheap": {"label": "Cheap", "stat": 1.0, "dps": 1.1, "count": 2,
              "note": "The cheapest items with the basics. Good while levelling."},
    "solid": {"label": "Solid", "stat": 1.6, "dps": 1.4, "count": 3,
              "note": "Higher rolls and more of the stats. A real upgrade for a bit more currency."},
    "top": {"label": "Top tier", "stat": 2.4, "dps": 1.8, "count": 99,
            "note": "High rolls on every stat the guide wants. For when you have currency to spend."},
    "beat": {"label": "Better than mine", "stat": 1.0, "dps": 1.15, "count": 2,
             "note": "A bit more of each stat than the item you wear."},
    "guide": {"label": "Like the guide's item", "stat": 1.0, "dps": 1.1, "count": 3,
              "note": "The stats on the guide's own item, with a little room for lower rolls."},
}
WEAPON_DPS = [("dps", "Damage per second", True), ("pdps", "Physical damage per second", False),
              ("edps", "Elemental damage per second", False)]


def _category(slot: str, weapon_class: str) -> str:
    cat = CATEGORY.get(slot)
    if slot.startswith("Weapon"):
        cat = WEAPON_CATEGORY.get(weapon_class) or ("weapon" if not weapon_class else None)
        if not cat:
            raise TradeError(f"Copilot can't search for a {weapon_class} yet.")
    if not cat:
        raise TradeError("Copilot doesn't search this slot on the trade site.")
    return cat


def plan(slot: str, cats: list[str], level: int, min_dps: float | None = None, cls: str = "",
         weapon_class: str = "", defence: str = "", tier: str = "cheap", values: dict | None = None) -> dict:
    """The starting filters for a slot and preset, for the Gear page to show and let you change:
    {category, tier, rows:[{cat, label, min, on}], count, level_max, defence, defence_label}.
    Weapons filter on damage per second (which already counts their damage and speed mods)."""
    t = TIERS.get(tier) or TIERS["cheap"]
    cat = _category(slot, weapon_class)
    rows = []
    if cat.startswith("weapon"):
        base = min_dps or 0
        for key, label, on in WEAPON_DPS:
            mn = round(base * t["dps"]) if key == "dps" and base else None
            rows.append({"cat": key, "label": label, "min": mn, "on": on and bool(mn)})
        for c in ("trap", "melee"):  # skill levels the guide wants on its weapon ("+3 to Level of all Trap Skills")
            if c in cats:
                rows.append({"cat": c, "label": LABEL[c], "min": 1 if tier != "top" else 2, "on": True})
    else:
        for c in cats:
            if c not in STATS:
                continue
            fn = STATS[c][0][1]
            mn = max(1, round(fn(level) * t["stat"])) if fn else None
            if c == "move" and mn:  # boots roll movement speed in steps of 5, up to 30
                mn = min(30, 5 * round(mn / 5))
            rows.append({"cat": c, "label": LABEL[c], "min": mn, "on": True})
    # your item's and the guide item's number for each stat: {cat: {"have": n, "guide": n}}
    values = values or {}
    if not cat.startswith("weapon") and tier == "guide":
        # the guide item's stats, at 80% for lower rolls; a stat its item doesn't have is switched off
        for c in sorted({c for c, v in values.items() if v.get("guide")} - {r["cat"] for r in rows}, key=lambda c: EXTRA.index(c) if c in EXTRA else 99):
            rows.append({"cat": c, "label": LABEL.get(c, c), "min": None, "on": True})
        for r in rows:
            g = (values.get(r["cat"]) or {}).get("guide")
            r["on"], r["min"] = bool(g), max(1, int(g * 0.8)) if g else r["min"]
    elif not cat.startswith("weapon") and tier == "beat":
        for r in rows:  # a bit more than yours: +15%, at least the cheap minimum for a stat you lack
            h = (values.get(r["cat"]) or {}).get("have") or 0
            if h:
                r["min"] = max(r["min"] or 0, int(h * 1.15) + 1)
    for r in rows:
        v = values.get(r["cat"]) or {}
        r["have"], r["guide"] = v.get("have"), v.get("guide")
    n_on = sum(1 for r in rows if r["on"] and r["cat"] in STATS)
    d = "ev" if "evasion" in cats else CLASS_DEFENCE.get(cls) or defence
    armour = cat in ("armour.helmet", "armour.chest", "armour.gloves", "armour.boots")
    extra = [{"cat": c, "label": LABEL[c], "have": (values.get(c) or {}).get("have"), "guide": (values.get(c) or {}).get("guide")}
             for c in EXTRA if c in STATS and c not in {r["cat"] for r in rows}]
    return {"category": cat, "tier": tier if tier in TIERS else "cheap", "tiers": TIERS, "rows": rows, "extra": extra,
            "count": min(t["count"], n_on) if n_on else 0, "level_max": level,
            "defence": d if armour else None, "defence_label": DEFENCE_LABEL.get(d) if armour else None}


def query_from(category: str, rows: list[dict], count: int = 0, level_max: int | None = None, defence: str | None = None,
               price_max: float | None = None, currency: str | None = None, instant: bool = False,
               rarity: str = "nonunique") -> dict:
    """A trade search from the Gear page's filters (each row: {cat, min, on})."""
    flt = {"type_filters": {"filters": {"category": {"option": category}}}}
    if rarity in ("nonunique", "rare", "magic", "unique"):
        flt["type_filters"]["filters"]["rarity"] = {"option": rarity}
    if level_max:
        flt["req_filters"] = {"filters": {"lvl": {"max": int(level_max)}}}
    eq = {}
    stats = []
    for r in rows:
        if not r.get("on"):
            continue
        c, mn = r.get("cat"), r.get("min")
        if c in ("dps", "pdps", "edps"):
            if mn:
                eq[c] = {"min": float(mn)}
        elif c in STATS:
            for sid, _ in STATS[c]:
                f = {"id": sid}
                if mn:
                    f["value"] = {"min": float(mn)}
                stats.append((c, f))
    if defence in ("ar", "ev", "es"):
        eq[defence] = {"min": 1}
    if eq:
        flt["equipment_filters"] = {"filters": eq}
    if price_max:
        flt["trade_filters"] = {"filters": {"price": {"max": float(price_max), **({"option": currency} if currency else {})}}}
    q = {"query": {"status": {"option": "securable" if instant else "available"}, "filters": flt, "stats": []},
         "sort": {"price": "asc"}}
    if stats:
        n_cats = len({c for c, _ in stats})
        q["query"]["stats"].append({"type": "count", "value": {"min": max(1, min(int(count or n_cats), n_cats))},
                                    "filters": [f for _, f in stats]})
    return q


def link(league: str, q: dict) -> dict:
    """Send the search and get back the trade site link that opens it: {url, total}."""
    key = json.dumps(["link", league, q], sort_keys=True)
    with _lock:
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < 600:
            return hit[1]
        try:
            s = _post_search(league, q)
        except requests.RequestException as e:
            raise TradeError(f"Couldn't reach the trade site: {e}")
        out = {"url": f"{SITE}/{quote(league)}/{s['id']}", "total": s.get("total", 0)}
        _cache[key] = (time.time(), out)
        return out


def listings(league: str, q: dict, count: int = 20) -> dict:
    """Run a search and fetch the cheapest listings in full, for scoring:
    {url, total, items:[{name, base, rarity, ilvl, level, price, mods, dps, pdps, edps, defences, whisper, instant, account}]}."""
    key = json.dumps(["listings", league, q, count], sort_keys=True)
    with _lock:
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < 300:
            return hit[1]
        try:
            s = _post_search(league, q)
            ids = s.get("result", [])[:max(1, min(count, 40))]
            items = []
            for i in range(0, len(ids), 10):  # the fetch call takes 10 at a time
                if i:
                    time.sleep(0.6)
                r = requests.get(f"{API}/fetch/{','.join(ids[i:i + 10])}", params={"query": s["id"]}, headers=HEADERS, timeout=20)
                r.raise_for_status()
                for x in r.json().get("result", []):
                    if not x:
                        continue
                    it, li = x.get("item", {}), x.get("listing", {})
                    p = li.get("price") or {}
                    req = {rq.get("name"): rq["values"][0][0] for rq in it.get("requirements", []) if rq.get("values")}
                    ext = it.get("extended") or {}
                    props = {pr.get("name"): pr["values"][0][0] for pr in it.get("properties", []) if pr.get("values")}
                    mods = [_clean(m) for k in ("enchantMods", "runeMods", "implicitMods", "explicitMods", "craftedMods", "fracturedMods", "desecratedMods")
                            for m in it.get(k, [])]
                    items.append({"name": it.get("name") or "", "base": it.get("typeLine") or it.get("baseType") or "",
                                  "rarity": it.get("rarity") or "", "ilvl": it.get("ilvl"),
                                  "level": int(req["Level"]) if str(req.get("Level", "")).isdigit() else None,
                                  "price": {"amount": p.get("amount"), "currency": CURRENCY.get(p.get("currency"), p.get("currency"))} if p else None,
                                  "mods": mods, "dps": ext.get("dps"), "pdps": ext.get("pdps"), "edps": ext.get("edps"),
                                  "defences": {k: v for k, v in props.items() if re.search(r"Armour|Evasion|Energy Shield", k or "")},
                                  "corrupted": bool(it.get("corrupted")),
                                  "whisper": li.get("whisper"), "instant": not li.get("whisper"),
                                  "account": (li.get("account") or {}).get("name")})
        except requests.RequestException as e:
            raise TradeError(f"Couldn't reach the trade site: {e}")
        out = {"url": f"{SITE}/{quote(league)}/{s['id']}", "total": s.get("total", 0), "items": items}
        _cache[key] = (time.time(), out)
        return out


def build_query(slot: str, cats: list[str], level: int, min_dps: float | None = None,
                cls: str = "", weapon_class: str = "", defence: str = "") -> tuple[dict, list[dict]]:
    """The cheap preset as one query, for search()."""
    p = plan(slot, cats, level, min_dps, cls, weapon_class, defence, "cheap")
    q = query_from(p["category"], p["rows"], p["count"], p["level_max"], p["defence"])
    shown = [r for r in p["rows"] if r["on"]]
    if p["defence_label"]:
        shown.insert(0, {"cat": "evbase", "label": p["defence_label"], "min": None})
    return q, shown


def _clean(text: str) -> str:
    """'+22% to [Resistances|Fire Resistance]' -> '+22% to Fire Resistance'."""
    if isinstance(text, dict):  # newer listings: {"description": ..., "mods": [...]}
        text = text.get("description") or ""
    return re.sub(r"\[(?:[^\]|]*\|)?([^\]]*)\]", r"\1", text or "")


def _post_search(league: str, q: dict) -> dict:
    global _last_search, _blocked_until
    now = time.time()
    if now < _blocked_until:
        raise TradeError(f"The trade site asked Copilot to wait. Try again in {int(_blocked_until - now) + 1} seconds.")
    wait = 2.2 - (now - _last_search)  # 5 searches per 10 seconds at most
    if wait > 0:
        time.sleep(wait)
    _last_search = time.time()
    r = requests.post(f"{API}/search/poe2/{quote(league)}", headers=HEADERS, data=json.dumps(q), timeout=20)
    if r.status_code == 429:
        _blocked_until = time.time() + int(r.headers.get("Retry-After") or 60)
        raise TradeError("The trade site is busy. Try again in a minute.")
    if r.status_code >= 400:
        try:
            msg = r.json().get("error", {}).get("message")
        except ValueError:
            msg = None
        raise TradeError(f"The trade site said no: {msg or r.status_code}")
    return r.json()


def search(league: str, slot: str, cats: list[str], level: int, min_dps: float | None = None,
           cls: str = "", weapon_class: str = "", defence: str = "", count: int = 6) -> dict:
    """{url, total, filters, items:[{name, base, ilvl, level, price, mods, icon, whisper, indexed}]}."""
    q, shown = build_query(slot, cats, level, min_dps, cls, weapon_class, defence)
    key = json.dumps([league, q], sort_keys=True)
    with _lock:
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < 600:
            return hit[1]
        try:
            s = _post_search(league, q)
            ids = s.get("result", [])[:count]
            items = []
            if ids:
                r = requests.get(f"{API}/fetch/{','.join(ids)}", params={"query": s["id"]}, headers=HEADERS, timeout=20)
                r.raise_for_status()
                for x in r.json().get("result", []):
                    if not x:
                        continue
                    it, li = x.get("item", {}), x.get("listing", {})
                    p = li.get("price") or {}
                    req = next((rq["values"][0][0] for rq in it.get("requirements", []) if rq.get("name") == "Level"), None)
                    mods = [_clean(m) for m in it.get("implicitMods", [])] + [_clean(m) for m in it.get("explicitMods", [])]
                    items.append({"name": it.get("name") or "", "base": it.get("typeLine") or it.get("baseType") or "",
                                  "rarity": it.get("rarity") or ("Rare" if it.get("frameType") == 2 else "Magic"),
                                  "ilvl": it.get("ilvl"), "level": int(req) if req else None,
                                  "price": {"amount": p.get("amount"), "currency": p.get("currency"),
                                            "name": CURRENCY.get(p.get("currency"), p.get("currency"))} if p else None,
                                  "mods": mods, "icon": it.get("icon"), "whisper": li.get("whisper"),
                                  "indexed": li.get("indexed"), "instant": li.get("method") == "psapi" or not li.get("whisper")})
        except requests.RequestException as e:
            raise TradeError(f"Couldn't reach the trade site: {e}")
        out = {"url": f"{SITE}/{quote(league)}/{s['id']}", "total": s.get("total", 0), "filters": shown, "items": items,
               "league": league, "at": time.strftime("%H:%M")}
        _cache[key] = (time.time(), out)
        return out
