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
    "spirit": [("explicit.stat_3981240776", lambda lv: 10), ("explicit.stat_2704225257", lambda lv: 10)],
}
LABEL = {"life": "Life", "res": "Resistances", "move": "Movement speed", "aspd": "Attack speed", "evasion": "Evasion",
         "phys": "Physical damage", "lightning": "Lightning damage", "coldfire": "Cold or fire damage",
         "melee": "Melee skill levels", "spirit": "Spirit"}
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
    "TowerShield": "armour.shield", "CrestShield": "armour.shield", "Targe": "armour.shield", "Buckler": "armour.buckler",
    "Focus": "armour.focus", "Quiver": "armour.quiver",
}
# the armour each class wears when the slot is empty: armour (Strength), evasion (Dexterity), energy shield (Intelligence)
CLASS_DEFENCE = {"Warrior": "ar", "Marauder": "ar", "Druid": "ar", "Templar": "ar", "Mercenary": "ev", "Ranger": "ev",
                 "Huntress": "ev", "Monk": "ev", "Shadow": "ev", "Duelist": "ev", "Witch": "es", "Sorceress": "es"}
DEFENCE_LABEL = {"ar": "Armour", "ev": "Evasion armour", "es": "Energy shield armour"}


def build_query(slot: str, cats: list[str], level: int, min_dps: float | None = None,
                cls: str = "", weapon_class: str = "", defence: str = "") -> tuple[dict, list[dict]]:
    """The trade search for one slot: the right item type, usable at your level, with at least two of
    the guide's stats for the slot (or all of them when it asks for fewer). Cheapest first.
    weapon_class is the item class you hold or the guide uses (bases.json "c"); defence is ar, ev or es."""
    cat = CATEGORY.get(slot)
    if slot.startswith("Weapon"):
        cat = WEAPON_CATEGORY.get(weapon_class) or ("weapon" if not weapon_class else None)
        if not cat:
            raise TradeError(f"Copilot can't search for a {weapon_class} yet.")
    if not cat:
        raise TradeError("Copilot doesn't search this slot on the trade site.")
    filters, shown = [], []
    for c in cats:
        for sid, mn in STATS.get(c, []):
            f = {"id": sid}
            if mn:
                f["value"] = {"min": mn(level)}
            filters.append(f)
        if c in STATS:
            mn = STATS[c][0][1]
            shown.append({"cat": c, "label": LABEL[c], "min": mn(level) if mn else None})
    q = {"query": {"status": {"option": "available"},
                   "filters": {"type_filters": {"filters": {"category": {"option": cat}, "rarity": {"option": "nonunique"}}},
                               "req_filters": {"filters": {"lvl": {"max": level}}}},
                   "stats": []},
         "sort": {"price": "asc"}}
    want = len({x["cat"] for x in shown})
    if min_dps and cat.startswith("weapon"):
        # a weapon's damage per second already counts its damage and speed mods, so it's the only filter
        q["query"]["filters"]["equipment_filters"] = {"filters": {"dps": {"min": round(min_dps * 1.1)}}}
        shown = [{"cat": "dps", "label": "Damage per second", "min": round(min_dps * 1.1)}]
    elif filters:
        q["query"]["stats"].append({"type": "count", "value": {"min": min(2, want)}, "filters": filters})
    # the guide asking for evasion wins, then the class's armour type, then the type you wear now
    d = "ev" if "evasion" in cats else CLASS_DEFENCE.get(cls) or defence
    if cat in ("armour.helmet", "armour.chest", "armour.gloves", "armour.boots") and d:  # the armour type you wear
        q["query"]["filters"].setdefault("equipment_filters", {"filters": {}})["filters"][d] = {"min": 1}
        shown.insert(0, {"cat": "evbase", "label": DEFENCE_LABEL[d], "min": None})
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
