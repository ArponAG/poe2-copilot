"""MCP server so Claude can see your PoE 2 progress and guide, and answer "what should I do next?".

It talks to the running web UI (webui.py / start.bat), so start that first.
Add it to Claude Code once:

    claude mcp add poe2-helper -s user -- "D:\\path\\to\\.venv\\Scripts\\python.exe" "D:\\path\\to\\mcp_server.py"

Read-only towards the game: it only reads what the helper already knows.
"""

import os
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
        "reward to pick, or how to play their build. For gear questions call poe2_my_gear, and to find an upgrade "
        "to buy call poe2_trade_search for the slot, then judge the listings against their build. Base answers on the guide's data and say clearly when "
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


def post(path: str, body: dict):
    try:
        r = requests.post(BASE + path, json=body, timeout=30)
    except requests.ConnectionError as e:
        raise HelperDown("PoE2 Copilot isn't running. Start it with start.bat (or python webui.py).") from e
    data = r.json()
    if r.status_code >= 400:
        raise RuntimeError(data.get("error", f"HTTP {r.status_code}"))
    return data


def step_line(s: dict) -> str:
    when = f" ({s['when']})" if s.get("when") and s["status"] != "now" else ""
    return f"[{s['status']}] {s['text']}{when} (id: {s['id']}, act {s['act']})"


@mcp.tool()
def poe2_status() -> dict:
    """The character's level, class, zone, act and area level, the step to do now, the next steps, and recent alerts."""
    s = get("/api/state")
    return {
        "character": s["character"], "class": s["class"], "level": s["level"],
        "zone": s["zone"], "area_level": s["area_level"],
        "levels_over_area": s["level_gap"], "act": s["act"],
        "guide": s["guide_folder"],
        "do_now": step_line(s["next"][0]) if s["next"] else None,
        "next_steps": [step_line(x) for x in s["next"]],
        "act_steps": [step_line(x) for x in s["act_steps"]],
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
    (equip, identify, wait or sell) for each piece of gear in the bag."""
    s = get("/api/state")
    live = s.get("live") or {}
    return {"level": s["level"], "act": s["act"], "zone": s["zone"],
            "actions": s.get("actions", []),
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
    what's fine and good at the character's level. Also gear totals (life, resistances per element, movement speed,
    spirit) and the targets for their level. Use it for "how is my gear", "what should I upgrade" and before judging
    trade listings."""
    return get("/api/gear/report")


@mcp.tool()
def poe2_trade_search(slot: str, tier: str = "cheap", price_max: float | None = None, currency: str | None = None,
                      instant: bool = False, stats: dict | None = None, min_stats: int | None = None,
                      count: int = 20, top: int = 8, rarity: str = "nonunique") -> dict:
    """Search the PoE 2 trade site for one gear slot and rank the cheapest listings by how much they improve on what
    the character wears, for what the guide wants in that slot.

    slot: Weapon 1, Weapon 2, Helmet, Body Armour, Gloves, Boots, Ring 1, Ring 2, Amulet or Belt (or "boots", "ring",
    "main hand"). tier: cheap, solid or top (how high the stat minimums are). price_max with currency (exalted, chaos,
    divine, alch; leave currency out for any currency at exalted value). instant: only instant buyout listings.
    stats: change a stat minimum or switch it off, keys life, res, move, aspd, evasion, phys, lightning, coldfire,
    melee, spirit, dps, pdps, edps, like {"life": 50, "spirit": 0}. min_stats: how many of the stats an item needs.
    count: listings to fetch (cheapest first, up to 40). top: how many ranked picks to return.

    Each pick has its price, mods, damage per second for weapons, upgrade_score and the change in each stat. Read
    the mods yourself too: the score is a guide, not the final word. Weigh score against price, mention resistances
    the character would lose, and give the trade_url so the user can open the search. Never buy or message sellers:
    the user does that in the game. The trade site allows about 5 searches per 10 seconds, so don't loop."""
    body = {"slot": slot, "tier": tier, "price_max": price_max, "currency": currency, "instant": instant,
            "stats": stats or {}, "min_stats": min_stats, "count": count, "top": top, "rarity": rarity}
    return post("/api/trade/pick", body)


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
