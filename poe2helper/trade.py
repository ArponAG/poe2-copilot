"""Cheap gear on the official PoE2 trade site that has the stats your guide asks for.

Copilot sends a search to the trade API (the same request the trade page sends), reads the
cheapest listings, and gives back a short link that opens the same search on the trade site.
Endpoints: GET /api/trade2/data/leagues, POST /api/trade2/search/poe2/<league>,
GET /api/trade2/fetch/<ids>?query=<id>. The site rate-limits by IP (search: 5 per 10 s), so
results are cached for 10 minutes and searches are spaced out.
Prices are turned into exalted orbs with poe.ninja's PoE2 exchange rates (no login, cached an hour).
"""
import copy
import json
import re
import threading
import time
from pathlib import Path
from urllib.parse import quote

import requests

API = "https://www.pathofexile.com/api/trade2"
SITE = "https://www.pathofexile.com/trade2/search/poe2"
HEADERS = {"User-Agent": "poe2-copilot/1.0", "Content-Type": "application/json"}
NINJA = "https://poe.ninja/poe2/api/economy/exchange/current/overview"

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
_blocked_until = 0.0
_calm_until = 0.0  # after a block the site is quicker to block again, so go at half speed for a while
# a block outlives a Copilot restart, so keep it on disk
_BLOCK_FILE = Path(__file__).resolve().parent.parent / "data" / "trade_block.json"
_LEAGUE_FILE = Path(__file__).resolve().parent.parent / "data" / "trade_leagues.json"  # for when the site won't answer
try:
    _b = json.loads(_BLOCK_FILE.read_text(encoding="utf-8"))
    _blocked_until, _calm_until = float(_b.get("blocked_until", 0)), float(_b.get("calm_until", 0))
except (OSError, ValueError):
    pass


def _save_block() -> None:
    try:
        _BLOCK_FILE.write_text(json.dumps({"blocked_until": _blocked_until, "calm_until": _calm_until}), encoding="utf-8")
    except OSError:
        pass


class Limiter:
    """Keeps Copilot under every one of the trade site's rate rules, read from its X-Rate-Limit-Ip headers
    ("5:10:60,15:60:300,30:300:1800" = 5 per 10 s, 15 per 60 s, 30 per 300 s). It keeps one spare under a
    small rule and a 20% margin under the others. It waits a few seconds when that's enough, and refuses when the wait would be long, so a
    busy minute never turns into the site's long timeout."""

    def __init__(self, rules: list[tuple[int, int]], spacing: float, caps: dict | None = None):
        self.rules, self.spacing, self.hits = rules, spacing, []
        self.caps = caps or {}  # {period: most calls}, tighter than the published rules
        self.lock = threading.Lock()

    def wait_for(self, n: int = 1) -> float:
        """Seconds until n more calls fit under every rule."""
        now = time.time()
        self.hits = [h for h in self.hits if now - h < max(p for _, p in self.rules)]
        calm = now < _calm_until
        spacing = self.spacing * (2 if calm else 1)
        wait = max(0.0, spacing - (now - self.hits[-1])) if self.hits else 0.0
        for mx, period in self.rules:
            recent = sorted(h for h in self.hits if now - h < period)
            room = mx - 1 if mx <= 5 else int(mx * 0.8)  # a margin: the site doubles its timeout for repeat offenders
            room = min(room, self.caps.get(period, room))
            if calm:
                room = max(1, room // 2)
            over = len(recent) + n - room
            if over > 0:
                wait = max(wait, recent[min(over, len(recent)) - 1] + period - now if recent else period)
        return wait

    def left(self) -> int:
        """How many calls fit right now without waiting more than a few seconds."""
        n = 0
        while n < 10 and self.wait_for(n + 1) <= 5:
            n += 1
        return n

    def take(self, max_wait: float = 12) -> None:
        with self.lock:
            w = self.wait_for()
            if w > max_wait:
                raise TradeError(f"Copilot is pacing its trade searches to stay under the site's limit. Try again in {int(w) + 1} seconds.")
            if w > 0:
                time.sleep(w)
            self.hits.append(time.time())

    def learn(self, r: requests.Response) -> None:
        """Take the site's own rules and its count of our recent hits from the reply."""
        rules = r.headers.get("X-Rate-Limit-Ip")
        state = r.headers.get("X-Rate-Limit-Ip-State")
        try:
            if rules:
                self.rules = [(int(a), int(b)) for a, b, _ in (x.split(":") for x in rules.split(","))]
            if state:  # the site counted more hits than we did (another app, or a restart): pad our list
                now, shorter = time.time(), 0
                for (mx, period), x in sorted(zip(self.rules, state.split(",")), key=lambda r: r[0][1]):
                    seen = int(x.split(":")[0])
                    mine = sum(1 for h in self.hits if now - h < period)
                    # a hit the shorter windows didn't see is older than them: put it just outside
                    at = now - shorter - 0.5 if shorter else now - 1
                    self.hits.extend([at] * max(0, seen - mine))
                    shorter = period
                self.hits.sort()
        except ValueError:
            pass


# the spacing is wider than the published rules need: the site also blocks quick bursts of search and fetch
# (a 600 s block with its counters far under every rule, seen on 2026-12-17)
# the site blocked the 8th search in a minute (21:43, 2026-12-17) with its counters at 7/15 and 17/30, so stay
# well under what it publishes
SEARCHES = Limiter([(5, 10), (15, 60), (30, 300)], 5.0, caps={60: 6, 300: 14})
LOG: list[dict] = []  # the last 30 searches: time, status and the site's rate headers, for /api/trade/limits
FETCHES = Limiter([(12, 4), (16, 12)], 2.5)  # slow on purpose: quick fetch bursts got a 600 s block twice


def search_wait(n: int) -> float:
    """Seconds until n more searches fit under every rule (the long ones too)."""
    return max(0.0, _blocked_until - time.time()) + SEARCHES.wait_for(n)


def limits() -> dict:
    """What Copilot knows about the trade site's search limits right now: searches free this minute and
    in the next five, and the last calls' rate headers."""
    now = time.time()
    room = {}
    for mx, period in SEARCHES.rules:
        if period in (60, 300):
            used = sum(1 for h in SEARCHES.hits if now - h < period)
            cap = min(mx - 1 if mx <= 5 else int(mx * 0.8), SEARCHES.caps.get(period, mx))
            room["minute" if period == 60 else "five_minutes"] = max(0, cap - used)
    return {"searches_left": searches_left(), **room, "search_rules": SEARCHES.rules, "fetch_rules": FETCHES.rules,
            "blocked_for": max(0, int(_blocked_until - now)), "half_speed_for": max(0, int(_calm_until - now)),
            "recent": LOG[-12:]}


def searches_left() -> int:
    """How many trade searches Copilot can send right now (each band and each item link is one)."""
    if time.time() < _blocked_until:
        return 0
    return SEARCHES.left()


def rates(league: str) -> dict[str, float]:
    """Exalted orbs you get for one of each currency, from poe.ninja: {"divine": 214, "regal": 0.72, ...}.
    Cached an hour. When poe.ninja can't be reached only exalted orbs have a value, and it tries again in 5 minutes."""
    key = ("rates", league)
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < 3600:
        return hit[1]
    out = {}
    try:
        r = requests.get(NINJA, params={"league": league, "type": "Currency"}, headers={"User-Agent": HEADERS["User-Agent"]}, timeout=15)
        r.raise_for_status()
        div = {x["id"]: x["primaryValue"] for x in r.json().get("lines", []) if x.get("primaryValue")}
        if div.get("exalted"):
            out = {k: v / div["exalted"] for k, v in div.items()}
    except (requests.RequestException, ValueError, KeyError, TypeError):
        pass
    out["exalted"] = 1.0
    _cache[key] = (time.time() if len(out) > 1 else time.time() - 3300, out)
    return out


def to_ex(amount, currency: str | None, league: str) -> float | None:
    """A price in exalted orbs, or None when the currency has no known rate."""
    if amount is None or not currency:
        return None
    rate = rates(league).get(currency)
    return round(float(amount) * rate, 2) if rate else None


def bands_for(budget: float | None) -> list[tuple[float | None, float | None]]:
    """Price ranges in exalted orbs to search one by one, so 1-transmute junk can't fill every slot:
    10 ex -> under 1, 1 to 4, 4 to 10. At most 4 ranges."""
    if not budget or budget <= 1:
        return [(None, budget)]
    out, lo, hi = [(None, 1.0)], 1.0, 4.0
    while lo < budget and len(out) < 4:
        top = budget if hi >= budget or len(out) == 3 else hi
        out.append((lo, top))
        lo, hi = top, top * 4
    return out


def with_price(q: dict, lo: float | None, hi: float | None) -> dict:
    """The same search with a price range in exalted orbs (the site counts other currencies at exalted value)."""
    q = copy.deepcopy(q)
    tf = q["query"]["filters"].setdefault("trade_filters", {"filters": {}})["filters"]
    price = {k: float(v) for k, v in (("min", lo), ("max", hi)) if v}
    if price:
        tf["price"] = price
    else:
        tf.pop("price", None)
    return q


def leagues() -> list[str]:
    """Trade leagues for PoE2, the current challenge league first."""
    global _blocked_until, _calm_until
    hit = _cache.get("leagues")
    if hit and time.time() - hit[0] < 3600:
        return hit[1]
    saved = _LEAGUE_FILE.exists() and json.loads(_LEAGUE_FILE.read_text(encoding="utf-8") or "[]")
    if time.time() < _blocked_until and (hit or saved):  # asking now would only make a block longer
        return hit[1] if hit else saved
    try:
        r = requests.get(f"{API}/data/leagues", headers=HEADERS, timeout=15)
        if r.status_code == 429:  # the site is blocking this PC: remember it like a search block
            _blocked_until = time.time() + int(r.headers.get("Retry-After") or 60)
            _calm_until = _blocked_until + 1800
            _save_block()
        r.raise_for_status()
        names = [x["id"] for x in r.json().get("result", []) if x.get("realm") == "poe2"]
    except (requests.RequestException, ValueError) as e:
        # the site is busy, down or blocking: the last list is still right, so the Gear page keeps working
        if hit or saved:
            return hit[1] if hit else saved
        raise TradeError(f"Couldn't reach the trade site: {e}")
    names.sort(key=lambda n: (n in ("Standard", "Hardcore"), n.startswith("HC ") or n.startswith("Hardcore")))
    _cache["leagues"] = (time.time(), names)
    try:
        _LEAGUE_FILE.write_text(json.dumps(names), encoding="utf-8")
    except OSError:
        pass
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
              "note": "Low minimums."},
    "solid": {"label": "Solid", "stat": 1.6, "dps": 1.4, "count": 3,
              "note": "Higher rolls."},
    "top": {"label": "Top tier", "stat": 2.4, "dps": 1.8, "count": 99,
            "note": "High rolls on every stat."},
    "beat": {"label": "Better than mine", "stat": 1.0, "dps": 1.15, "count": 2,
             "note": "15% more of each stat than yours."},
    "guide": {"label": "Like the guide's item", "stat": 1.0, "dps": 1.1, "count": 3,
              "note": "The guide item's stats."},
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
    if cat == "accessory.amulet":  # no amulet rolls +melee skill levels in 1.0, so the filter finds nothing
        cats = [c for c in cats if c != "melee"]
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
            if c == "move" and mn:  # movement speed rolls in steps of 5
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
    d = "ev" if "evasion" in cats else CLASS_DEFENCE.get(cls) or defence
    armour = cat in ("armour.helmet", "armour.chest", "armour.gloves", "armour.boots")
    if armour and d == "ev":  # the evasion base filter covers it; % and flat evasion would count twice
        rows = [r for r in rows if r["cat"] != "evasion"]
    for r in rows:  # the guide calls movement speed on boots non-negotiable
        r["req"] = r["cat"] == "move" and cat == "armour.boots"
    n_on = sum(1 for r in rows if r["on"] and r["cat"] in STATS and not r["req"])
    extra = [{"cat": c, "label": LABEL[c], "have": (values.get(c) or {}).get("have"), "guide": (values.get(c) or {}).get("guide")}
             for c in EXTRA if c in STATS and c not in {r["cat"] for r in rows}]
    return {"category": cat, "tier": tier if tier in TIERS else "cheap", "tiers": TIERS, "rows": rows, "extra": extra,
            "count": max(1, min(t["count"] - sum(1 for r in rows if r["req"] and r["on"]), n_on)) if n_on else 0, "level_max": level,
            "defence": d if armour else None, "defence_label": DEFENCE_LABEL.get(d) if armour else None}


def query_from(category: str, rows: list[dict], count: int = 0, level_max: int | None = None, defence: str | None = None,
               price_max: float | None = None, currency: str | None = None, instant: bool = False,
               rarity: str = "nonunique", sort_by: str | None = None, attr_max: dict | None = None) -> dict:
    """A trade search from the Gear page's filters (each row: {cat, min, on, req}).
    A row with req must match; count is how many of the other ticked stats an item needs.
    sort_by: a stat key (life, move, dps...) to list the highest first instead of the cheapest.
    The site refuses weighted sums without a login, so one stat is the best it can sort by."""
    flt = {"type_filters": {"filters": {"category": {"option": category}}}}
    if rarity in ("nonunique", "rare", "magic", "unique"):
        flt["type_filters"]["filters"]["rarity"] = {"option": rarity}
    req = {"lvl": {"max": int(level_max)}} if level_max else {}
    # attribute requirements the character can meet (with some room for the item's own). Not on jewellery: it has no
    # requirements, and the site drops every item without one when a requirement filter is set
    for k, v in ({} if category.startswith("accessory") else attr_max or {}).items():
        if k in ("str", "dex", "int") and v:
            req[k] = {"max": int(v)}
    if req:
        flt["req_filters"] = {"filters": req}
    eq = {}
    stats, groups = [], []
    for r in rows:
        if not r.get("on"):
            continue
        c, mn = r.get("cat"), r.get("min")
        if c in ("dps", "pdps", "edps"):
            if mn:
                eq[c] = {"min": float(mn)}
        elif c in STATS:
            fs = [{"id": sid, **({"value": {"min": float(mn)}} if mn else {})} for sid, _ in STATS[c]]
            if r.get("req"):  # must have: any one of the stat's ids
                groups.append({"type": "count", "value": {"min": 1}, "filters": fs} if len(fs) > 1 else {"type": "and", "filters": fs})
            else:
                stats.extend((c, f) for f in fs)
    if defence in ("ar", "ev", "es"):
        eq[defence] = {"min": 1}
    if eq:
        flt["equipment_filters"] = {"filters": eq}
    if price_max:
        flt["trade_filters"] = {"filters": {"price": {"max": float(price_max), **({"option": currency} if currency else {})}}}
    sort = {"price": "asc"}
    if sort_by in ("dps", "pdps", "edps"):
        sort = {sort_by: "desc"}
    elif sort_by in STATS:
        sort = {f"stat.{STATS[sort_by][0][0]}": "desc"}
    q = {"query": {"status": {"option": "securable" if instant else "available"}, "filters": flt, "stats": []},
         "sort": sort}
    q["query"]["stats"].extend(groups)
    if stats:
        n_cats = len({c for c, _ in stats})
        q["query"]["stats"].append({"type": "count", "value": {"min": max(1, min(int(count or n_cats), n_cats))},
                                    "filters": [f for _, f in stats]})
    return q


def url_for(league: str, q: dict) -> str:
    """The trade site link that runs this search when opened, with no request from Copilot (so a block can't stop it).
    The site reads the query from ?q=."""
    return f"{SITE}/{quote(league)}?q={quote(json.dumps(q, separators=(',', ':')))}"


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
    """Run a search and fetch the first listings in full (up to 40, so a search stays a few calls), for scoring:
    {url, total, items:[{id, name, base, rarity, ilvl, level, price, price_ex, mods, dps, pdps, edps, defences, instant, account}]}.
    One search, then one fetch per 10 listings. price_ex is the price in exalted orbs (None for an unknown currency)."""
    key = json.dumps(["listings", league, q, count], sort_keys=True)
    with _lock:
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < 900:  # 15 minutes: the same search again costs nothing
            return hit[1]
        # a bigger read of the same search is cached too: reuse it for a smaller one
        for k, (t, v) in list(_cache.items()):
            if isinstance(k, str) and k.startswith('["listings"') and time.time() - t < 900:
                kk = json.loads(k)
                if kk[1] == league and kk[2] == q and kk[3] >= count:
                    return {**v, "items": v["items"][:count]}
        try:
            s = _post_search(league, q)
            ids = s.get("result", [])[:max(1, min(count, 40))]
            items = []
            for i in range(0, len(ids), 10):  # the fetch call takes 10 at a time
                r = _fetch(ids[i:i + 10], s["id"])
                for x in r.json().get("result", []):
                    if not x:
                        continue
                    it, li = x.get("item", {}), x.get("listing", {})
                    p = li.get("price") or {}
                    req = {_clean(rq.get("name") or ""): rq["values"][0][0] for rq in it.get("requirements", []) if rq.get("values")}
                    ext = it.get("extended") or {}
                    props = {pr.get("name"): pr["values"][0][0] for pr in it.get("properties", []) if pr.get("values")}
                    mods = [_clean(m) for k in ("enchantMods", "runeMods", "implicitMods", "explicitMods", "craftedMods", "fracturedMods", "desecratedMods")
                            for m in it.get(k, [])]
                    items.append({"id": x.get("id"), "name": it.get("name") or "", "base": it.get("typeLine") or it.get("baseType") or "",
                                  "base_type": it.get("baseType") or "",
                                  "rarity": it.get("rarity") or "", "ilvl": it.get("ilvl"),
                                  "level": int(req["Level"]) if str(req.get("Level", "")).isdigit() else None,
                                  "reqs": {k: int(v) for k, v in ((a, req.get(n)) for a, n in (("str", "Str"), ("dex", "Dex"), ("int", "Int")))
                                           if str(v or "").isdigit()},
                                  "price": {"amount": p.get("amount"), "currency": CURRENCY.get(p.get("currency"), p.get("currency")),
                                            "id": p.get("currency")} if p else None,
                                  "price_ex": to_ex(p.get("amount"), p.get("currency"), league) if p else None,
                                  "mods": mods, "dps": ext.get("dps"), "pdps": ext.get("pdps"), "edps": ext.get("edps"),
                                  "defences": {k: v for k, v in props.items() if re.search(r"Armour|Evasion|Energy Shield", k or "")},
                                  # the site's evasion is at 20% quality like its damage; empty rune sockets can take a rune
                                  "ev": ext.get("ev"), "quality": _quality(props),
                                  "sockets": max(0, sum(1 for s in it.get("sockets") or [] if s.get("type") == "rune")
                                                 - len(it.get("socketedItems") or [])),
                                  "corrupted": bool(it.get("corrupted")),
                                  "instant": not li.get("whisper"),
                                  "account": (li.get("account") or {}).get("name")})
        except requests.RequestException as e:
            raise TradeError(f"Couldn't reach the trade site: {e}")
        out = {"url": f"{SITE}/{quote(league)}/{s['id']}", "total": s.get("total", 0), "items": items}
        _cache[key] = (time.time(), out)
        return out


def item_query(category: str, item: dict) -> dict:
    """A search that finds one listing: its base, rarity, seller and exact price. One search per item, so only for the top few."""
    pr = item.get("price") or {}
    tf = {"price": {"min": pr.get("amount"), "max": pr.get("amount"), **({"option": pr["id"]} if pr.get("id") else {})}}
    if item.get("account"):
        tf["account"] = {"input": item["account"]}
    flt = {"type_filters": {"filters": {"category": {"option": category}}}, "trade_filters": {"filters": tf}}
    if (item.get("rarity") or "").lower() in ("rare", "magic", "unique", "normal"):
        flt["type_filters"]["filters"]["rarity"] = {"option": item["rarity"].lower()}
    q = {"query": {"status": {"option": "any"}, "filters": flt, "stats": []}, "sort": {"price": "asc"}}
    if item.get("base_type"):
        q["query"]["type"] = item["base_type"]
    return q


def _quality(props: dict) -> int:
    """"+20%" from the listing's Quality line, 0 when it has none."""
    v = next((v for k, v in props.items() if "Quality" in (k or "")), None)
    m = re.search(r"\d+", str(v or ""))
    return int(m.group()) if m else 0


def _clean(text: str) -> str:
    """'+22% to [Resistances|Fire Resistance]' -> '+22% to Fire Resistance'."""
    if isinstance(text, dict):  # newer listings: {"description": ..., "mods": [...]}
        text = text.get("description") or ""
    return re.sub(r"\[(?:[^\]|]*\|)?([^\]]*)\]", r"\1", text or "")


def _fetch(ids: list[str], query_id: str) -> requests.Response:
    """One fetch call (10 listings), paced by FETCHES so a long page stays under the site's limit."""
    global _blocked_until, _calm_until
    if SEARCHES.hits and time.time() - SEARCHES.hits[-1] < 2.0:  # not straight after a search
        time.sleep(2.0 - (time.time() - SEARCHES.hits[-1]))
    FETCHES.take(max_wait=15)
    r = requests.get(f"{API}/fetch/{','.join(ids)}", params={"query": query_id}, headers=HEADERS, timeout=20)
    FETCHES.learn(r)
    LOG.append({"at": time.strftime("%H:%M:%S"), "kind": "fetch", "status": r.status_code, "rules": r.headers.get("X-Rate-Limit-Ip"),
                "state": r.headers.get("X-Rate-Limit-Ip-State"), "retry_after": r.headers.get("Retry-After")})
    del LOG[:-30]
    if r.status_code == 429:
        _blocked_until = time.time() + int(r.headers.get("Retry-After") or 60)
        _calm_until = _blocked_until + 1800
        _save_block()
        raise TradeError(f"The trade site asked Copilot to wait. Try again in {int(r.headers.get('Retry-After') or 60)} seconds.")
    r.raise_for_status()
    return r


def _post_search(league: str, q: dict) -> dict:
    global _blocked_until, _calm_until
    now = time.time()
    if now < _blocked_until:
        raise TradeError(f"The trade site asked Copilot to wait. Try again in {int(_blocked_until - now) + 1} seconds.")
    SEARCHES.take()
    r = requests.post(f"{API}/search/poe2/{quote(league)}", headers=HEADERS, data=json.dumps(q), timeout=20)
    SEARCHES.learn(r)
    LOG.append({"at": time.strftime("%H:%M:%S"), "kind": "search", "status": r.status_code, "rules": r.headers.get("X-Rate-Limit-Ip"),
                "state": r.headers.get("X-Rate-Limit-Ip-State"), "retry_after": r.headers.get("Retry-After")})
    del LOG[:-30]
    if r.status_code == 429:
        wait = int(r.headers.get("Retry-After") or 60)
        _blocked_until = time.time() + wait
        _calm_until = _blocked_until + 1800
        _save_block()
        raise TradeError(f"The trade site asked Copilot to wait. Try again in {wait} seconds.")
    if r.status_code >= 400:
        try:
            msg = r.json().get("error", {}).get("message")
        except ValueError:
            msg = None
        raise TradeError(f"The trade site said no: {msg or r.status_code}")
    return r.json()
