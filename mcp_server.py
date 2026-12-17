"""MCP server so Claude can see your PoE 2 progress and guide, and answer "what should I do next?".

It talks to the running web UI (webui.py / start.bat), so start that first.
Add it to Claude Code once:

    claude mcp add poe2-helper -s user -- "D:\\path\\to\\.venv\\Scripts\\python.exe" "D:\\path\\to\\mcp_server.py"

Read-only towards the game: it only reads what the helper already knows.
"""

import os
import time
from pathlib import Path

import requests
from dotenv import load_dotenv
from mcp.server.mcpserver import MCPServer

load_dotenv(Path(__file__).parent / ".env")
BASE = f"http://127.0.0.1:{os.getenv('WEBUI_PORT', '8765')}"

mcp = MCPServer(
    name="poe2-helper",
    instructions=(
        "These tools read the user's live Path of Exile 2 progress (level, zone, act from the game log), "
        "what gems, supports and passive points they own, and the build guide they follow. "
        "Use them when the user asks what to do next (poe2_next_actions first), what their plan is for the rest of the build or the endgame (poe2_next_steps), what to do with an uncut gem, which gem or support to get next (poe2_gem_plan), which passive to take, which quest "
        "reward to pick, or how to play their build. For gear questions call poe2_my_gear. To find an upgrade to buy, "
        "call poe2_trade_search for one slot with a budget in exalted orbs, or poe2_gear_scan for the best buy across all "
        "slots; poe2_compare_item scores an item the user pastes. Judge the picks against their build and answer with a "
        "short ranked list: price, why it's better, what's lost, link. Never buy or message sellers. "
        "Base answers on the guide's data and say clearly when "
        "the guide doesn't cover something. Call poe2_status first. Only change their progress "
        "(poe2_mark_step, poe2_set_owned) when they ask you to."
    ),
)


class HelperDown(RuntimeError):
    pass


def get(path: str):
    try:
        r = requests.get(BASE + path, timeout=10)
    except requests.ConnectionError as e:
        raise HelperDown("PoE2 Copilot isn't running. Start it with start.bat (or python webui.py).") from e
    r.raise_for_status()
    return r.json()


def _trade_wait() -> dict | None:
    """A plain answer when the trade site has blocked this PC, so the tool says how long instead of erroring."""
    try:
        left = int(get("/api/trade/limits").get("blocked_for") or 0)
    except Exception:
        return None
    if left <= 0:
        return None
    at = time.strftime("%H:%M", time.localtime(time.time() + left))
    return {"error": f"The trade site has blocked this PC for {left // 60} min {left % 60} s more (until about {at}).",
            "blocked_for_seconds": left, "try_again_at": at,
            "tell_the_user": "Searches in their own browser may fail until then too. Whispers and trades in game still work. Don't retry before then."}


def post(path: str, body: dict, timeout: int = 30):
    trade_call = path.startswith("/api/trade/")
    if trade_call and (w := _trade_wait()):
        return w
    try:
        r = requests.post(BASE + path, json=body, timeout=timeout)
    except requests.ConnectionError as e:
        raise HelperDown("PoE2 Copilot isn't running. Start it with start.bat (or python webui.py).") from e
    data = r.json()
    if r.status_code >= 400:
        msg = data.get("error", f"HTTP {r.status_code}")
        if trade_call:  # the MCP client only shows "Error executing tool" for an exception, so answer in words
            return _trade_wait() or {"error": msg}
        raise RuntimeError(msg)
    return data


def get_ready(s: dict) -> dict | None:
    """Things later acts of the guide ask for that the player can already do, each labelled with its act.
    Once the current act is done it also previews the next act ("[not yet]" items)."""
    prep = s.get("act_prep")
    return {"title": prep["title"], "act_done": prep["met"], "items": prep["lines"]} if prep else None


def step_line(s: dict) -> str:
    when = f" ({s['when']})" if s.get("when") and s["status"] != "now" else ""
    return f"[{s['status']}] {s['text']}{when} (id: {s['id']}, act {s['act']})"


@mcp.tool()
def poe2_status() -> dict:
    """The character's level, class, zone, act and area level, the step to do now, the next steps, and recent alerts.
    get_ready lists what later acts of the guide ask for that the player can already do to get stronger, labelled
    "Act 4: ...", soonest first. Once the current act is done (act_done) it also previews the next act; items marked
    [not yet] need a higher level. Suggest them after the current act's own steps."""
    s = get("/api/state")
    return {
        "character": s["character"], "class": s["class"], "level": s["level"],
        "zone": s["zone"], "area_level": s["area_level"],
        "levels_over_area": s["level_gap"], "act": s["act"],
        "guide": s["guide_folder"],
        "do_now": step_line(s["next"][0]) if s["next"] else None,
        "next_steps": [step_line(x) for x in s["next"]],
        "act_steps": [step_line(x) for x in s["act_steps"]],
        "get_ready": get_ready(s),
        "recent_alerts": [f"{a['time']} {a['text']}" for a in s["alerts"][-5:]],
        "tracking": "live from the game" if (s.get("sync") or {}).get("game", {}).get("running") else
                    "PoB code" if s["owned"]["source"] == "pob" else "manual ticks" if s["gap"]["tracked"] else "nothing tracked yet",
    }


@mcp.tool()
def poe2_next_actions() -> dict:
    """The helper's ranked "do this next" list, built from the guide and the live game: which gem to cut
    or level with each uncut gem in the bag (with the other choices and gem tiers), which support to cut
    and where to socket it, passive points to spend, supports the guide doesn't use, the guide's current
    step, area level warnings and gear upgrades. Items with unsure=true are ones the guide doesn't settle:
    reason about them with poe2_guide_act and poe2_live_build, and say what you'd pick and why.
    Also returns what the game shows right now: uncut gems in the bag, gem levels, and a verdict
    (equip, identify, wait or sell) for each piece of gear in the bag. get_ready lists things later acts of the
    guide ask for that the player can already do (labelled with their act), after this act's own actions."""
    s = get("/api/state")
    live = s.get("live") or {}
    return {"level": s["level"], "act": s["act"], "zone": s["zone"],
            "actions": s.get("actions", []), "get_ready": get_ready(s),
            "uncut_gems_in_bag": live.get("uncut", []), "gem_levels": live.get("gem_levels", {}),
            "bag_gear": [{k: r.get(k) for k in ("base", "rarity", "verdict", "slot", "title", "detail")} for r in s.get("bag_check", [])],
            "live_from_game": bool(live)}


@mcp.tool()
def poe2_next_steps() -> dict:
    """The build's road from where the user is to the endgame, act by act (the Next steps page).
    Each act lists, in the order you meet them: guide steps (with zone and done/now/later), skills
    added to or leaving the setup, supports to socket or upgrade (I to II), notables on the passive
    tree (with the guide point number), dagger upgrades and quest rewards, each with the level it
    happens around. 'next' is the first few open entries. 'endgame' has the guide's last skill setup,
    the last dagger, the ascendancy order and the undecided options, and whether the guide covers the
    endgame at all. Use it for "what's my plan", "what changes in act 2", or endgame questions."""
    return get("/api/roadmap")


@mcp.tool()
def poe2_live_build() -> dict:
    """Everything the helper reads from the running game: socketed skill gems with their supports and
    levels, allocated passive node ids, equipped gear per slot (base, rarity, mod ids with values),
    uncut gems in the bag. Empty when the game isn't running."""
    s = get("/api/state")
    live = s.get("live") or {}
    return {"owned": s["owned"], "live": live, "sync": s.get("sync", {}).get("game")}


@mcp.tool()
def poe2_whats_missing(act: int | None = None) -> dict:
    """What the guide wants for an act that the user doesn't have: skill gems (with how to get them),
    supports, passive tree points (with the next 3 to take and their stats) and ascendancy nodes.
    Leave act empty for the user's current act."""
    return get("/api/gap" + (f"?act={act}" if act else ""))


@mcp.tool()
def poe2_gem_plan(act: int | None = None) -> dict:
    """The gem plan for an act: get_next is what to get next in the guide's order (skill gems in the
    order you cut them, then supports in the guide's support order, supports for skills the user owns
    first), have is what the user owns (flagged when the guide doesn't use it this act), and
    next_act_changes lists new skills, upgrades, swaps and drops coming in the next act.
    Use it for "which gem or support should I get next?". Leave act empty for the current act."""
    return get("/api/gap" + (f"?act={act}" if act else ""))["gem_plan"]


@mcp.tool()
def poe2_guide_act(act: int | None = None) -> dict:
    """The guide's plan for an act: steps, gem setups with supports, support order, zones in order,
    pack and boss rotations, tree priority, gear (items and stat priorities), dagger bases, vendor regex,
    ascendancy and quest rewards. Leave act empty for the user's current act."""
    g = get("/api/guide-data")
    if act is None:
        act = get("/api/state")["act"]
    steps = g["steps"]
    a = next((x for x in steps["acts"] if x["act"] == act), steps["acts"][0])
    assets = g.get("assets") or {}
    aa = next((x for x in assets.get("acts", []) if x["act"] == a["act"]), {})
    return {
        "guide": steps["guide"],
        "act": a["act"], "title": a["title"], "level_range": a["level_range"],
        "steps": a["steps"], "gems": a["gems"], "support_order": aa.get("gem_order", []),
        "zones": [z["name"] + (" (town)" if z.get("town") else f" (area {z.get('area_level')})") for z in a["zones"]],
        # the old hand-written rotation, only when the author's text has none (guide_sections.rotation)
        "playstyle": None if ((a.get("sections") or {}).get("rotation") or {}).get("pack") else a.get("playstyle"),
        "tree_priority": a.get("tree_priority", []),
        # the author's text for this act: what to do on arrival, level-up and currency order,
        # rotation for packs and bosses, a line per skill, gear focus per slot, tree and ascendancy reasons
        "guide_sections": a.get("sections"),
        "gear": aa.get("equipment", {}), "gear_priorities": assets.get("gear_priorities", []),
        "gear_tip": assets.get("gear_tip"), "dagger_bases": steps.get("dagger_bases", []),
        "vendor_regex": steps.get("vendor_regex"), "gem_upgrade_priority": steps.get("gem_upgrade_priority", []),
        "ascendancy": steps.get("ascendancy"), "golden_rule": steps.get("golden_rule"),
        "quest_rewards": [q for q in steps.get("quest_rewards", []) if q["act"] == a["act"]],
    }


@mcp.tool()
def poe2_my_gear() -> dict:
    """Everything the character wears, live from the game: each slot's base, mods as text, the numbers they add up to,
    weapon damage per second, defence type, what the guide wants in that slot and how each wanted stat compares with
    what's fine and good at the character's level. resistances_now is the character panel's fire, cold,
    lightning and chaos (total/cap). Also gear totals (life, resistances per element, movement speed,
    spirit) and the targets for their level. Use it for "how is my gear", "what should I upgrade" and before judging
    trade listings. It's long (about 17 KB), so call it once per question."""
    return get("/api/gear/report")


TRADE_RULES = """

    Limits: never buy, never message or whisper sellers, never open the trade site in a browser for the user.
    Give the links; the user buys in game. Copilot keeps to about 12 trade searches a minute and 24 per five
    minutes (the site blocks the whole PC for up to 30 minutes past that). A scan uses up to 8, a search one per
    price range plus one per item link. When a result says to wait, tell the user instead of retrying. Don't
    loop or poll."""


def trade_tool(fn):
    fn.__doc__ = (fn.__doc__ or "") + TRADE_RULES
    return mcp.tool()(fn)


@trade_tool
def poe2_trade_search(slot: str, budget: float | None = None, budget_currency: str = "exalted", tier: str = "cheap",
                      sort: str = "score", sort_by: str | None = None, bands: bool = True, count: int = 20, top: int = 6,
                      item_links: int = 0, stats: dict | None = None, required: list[str] | None = None,
                      min_stats: int | None = None, level_max: int | None = None, instant: bool = False,
                      rarity: str = "nonunique", res_other: float = 0, price_max: float | None = None,
                      currency: str | None = None, compact: bool = True) -> dict:
    """Find upgrades for one gear slot on the PoE 2 trade site and rank them against what the character wears,
    for what their guide wants in that slot. Use it for "find me boots under 3 exalts".

    slot: Weapon 1, Weapon 2, Helmet, Body Armour, Gloves, Boots, Ring 1, Ring 2, Amulet or Belt (also "boots",
    "ring", "dagger", "main hand"). Ring 1 and Weapon 1 compare with the weaker ring or dagger you wear.
    budget: most you'd pay, in budget_currency (exalted by default; divine and chaos work too). With bands=true
    it searches up to 4 price ranges (10 ex: under 1, 1 to 4, 4 to 10) so cheap junk doesn't crowd out real
    upgrades. Each range is one search and lists the strongest items in the guide's first stat for that slot
    (damage per second for weapons); sort_by picks another stat key (life, move, res = total elemental res,
    spirit, dps). sort: score (best upgrade first), value (score per exalt) or price.
    count: listings per range (up to 40; 20 is plenty, each 10 is one more call to the site). top: picks to return. item_links: a link that opens
    just that listing for the best N picks. Each costs one search, so use 0 to 3.
    tier: cheap, solid, top (stat minimums), beat (15% more than the worn item) or guide (the guide item's
    stats). stats: change a minimum or switch one off, like {"life": 50, "spirit": 0}. required: stat keys an
    item must have (movement speed on boots is required by default). level_max: highest level requirement
    (default the character's level). res_other: leave it out. Copilot scores resistances against the character
    panel's numbers from the game (your_resistances, like "11/75"), and each resistance change says what it
    does ("brings fire from 11% to 41%").
    price_max with currency: a price cap in one currency instead of a budget (no ranges).

    Each pick (compact): score, price as listed, ex (price in exalted orbs from poe.ninja), per_ex (score per
    exalt), item, mods, gains, losses (resistances show the useful part below the 75% cap), band, seller and
    item_url when asked. 'searches' has a trade_url per price range: the user finds a pick there by seller and
    price. Read the mods yourself too, the score is a guide: weapon crit counts only a little. With live sync,
    cant_wear says when the character couldn't meet the listing's attribute needs after the swap (it can't see
    whether losing an attribute breaks another worn item), life counts more when it's low for the level, and
    losing spirit a running spirit gem needs counts as a big loss. Say what the user gives up (resistances they need, life), and flag picks above
    the character's level and corrupted ones. compared_with.from is "pob" when the game is closed: the worn
    item then comes from the last PoB sync, and a weapon's damage there can read low."""
    body = {"slot": slot, "budget": budget, "budget_currency": budget_currency, "tier": tier, "sort": sort,
            "sort_by": sort_by, "bands": bands, "count": min(count, 40), "top": top, "item_links": item_links,
            "stats": stats or {}, "required": required or [], "level_max": level_max, "min_stats": min_stats,
            "instant": instant, "rarity": rarity, "res_other": res_other, "price_max": price_max,
            "currency": currency, "compact": compact}
    return post("/api/trade/pick", body, timeout=120)


@trade_tool
def poe2_gear_scan(budget: float, budget_currency: str = "exalted", slots: list[str] | None = None, count: int = 10,
                   top: int = 6, res_other: float = 0, instant: bool = False, mode: str = "best") -> dict:
    """Scan every gear slot for upgrades the user can buy within a budget.

    mode "best" (default): the best upgrade per slot, ranked by score per exalt. Use it for "what's the best
    upgrade I can buy for 10 ex". budget is the most to spend on one item. Returns best_per_exalt (the top picks
    across slots, each with slot, score, price, ex, per_ex, gains, losses) and per slot the best two with that
    slot's trade_url.
    mode "spend": spread the budget over the whole build. Use it for "spend my 20 ex on gear". budget is the
    total. Returns buy (the mix of upgrades, at most one per slot, with the highest total score whose prices add
    up to the budget or less), spent_ex, left_ex, total_score, and per slot its top four with the trade_url.

    budget_currency: exalted by default. slots: limit the scan (default all; rings and daggers are searched once).
    One search per slot, sorted by the stat the guide ranks first there (damage per second for weapons), so it
    takes 40 to 60 seconds. Follow up on at most one slot with poe2_trade_search (bands=false, item_links=2).
    Call it once per question."""
    body = {"budget": budget, "budget_currency": budget_currency, "slots": slots or [], "count": count, "top": top,
            "res_other": res_other, "instant": instant}
    return post("/api/trade/spend" if mode == "spend" else "/api/trade/scan", body, timeout=180)


@mcp.tool()
def poe2_compare_item(text: str, price: str | None = None, slot: str | None = None, res_other: float = 0) -> dict:
    """Score an item the user pastes against what they wear in that slot. text: the item as copied in game or on
    the trade site with Ctrl+C (starts with "Item Class:"). price: what it costs, like "3 ex", "1 divine" or
    "5 regal", for the price in exalted orbs and score per exalt. slot: only when the item class doesn't say
    (Ring 2, Weapon 2). Returns the score, gains and losses (resistances show the useful part below 75%),
    corrupted, and too_high_level when the character can't wear it yet. Uses no trade search."""
    return post("/api/trade/compare", {"text": text, "price": price, "slot": slot, "res_other": res_other})


@mcp.tool()
def poe2_mark_step(step_id: str, done: bool = True) -> str:
    """Mark a guide step done (or not done). Get step ids from poe2_status. Only when the user asks."""
    post("/api/step", {"id": step_id, "done": done})
    return f"Step {step_id} marked {'done' if done else 'not done'}."


@mcp.tool()
def poe2_set_owned(kind: str, name: str, owned: bool = True, skill: str | None = None) -> str:
    """Record that the user has (or doesn't have) something. kind is "gem" (a skill gem name),
    "support" (a support gem name, and give the skill it goes in) or "node" (a passive node id from
    poe2_whats_missing). Only when the user asks."""
    if kind == "support":
        if not skill:
            raise ValueError("Give the skill this support goes in.")
        key = f"{skill}/{name}"
    else:
        key = name
    post("/api/owned", {"kind": kind, "key": key, "owned": owned})
    return f"{name} marked {'owned' if owned else 'not owned'}."


@mcp.tool()
def poe2_check_build(pob_code: str, act: int | None = None) -> dict:
    """Compare a Path of Building PoE2 export code with the guide. This also replaces the tracked
    gems and passive points with the code's. Only when the user gives you their code."""
    body = {"code": pob_code}
    if act:
        body["act"] = act
    return post("/api/check", body)


if __name__ == "__main__":
    mcp.run("stdio")
