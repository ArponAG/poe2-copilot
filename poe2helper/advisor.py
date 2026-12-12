"""What to do next, in order, from the guide and what the game shows right now.

Each action is a card in the web UI and an answer for Claude over MCP:
  {id, kind, title, detail, icon, choices, step, unsure, ask}
kind is one of: cut_gem, level_gem, cut_support, passive, step, swap_support, gear, level.
unsure means the guide doesn't settle it; ask is a question to hand to Claude.
"""

import json
from pathlib import Path

TIERS_FILE = Path(__file__).parent / "gem_tiers.json"
_tiers = None


def tiers() -> dict:
    global _tiers
    if _tiers is None:
        _tiers = json.loads(TIERS_FILE.read_text(encoding="utf-8")) if TIERS_FILE.exists() else {}
    return _tiers


def tier_of(name: str, kind: str) -> int | None:
    t = tiers()
    if kind == "support":
        return t.get("support", {}).get(name)
    return t.get("skill", {}).get(name) or t.get("spirit", {}).get(name)


def _guide_gem_order(guide: dict, act: int) -> list[tuple[str, int]]:
    """Skill gems in the order the guide has you get them: this act first, then later acts."""
    out = []
    for a in sorted(guide["acts"], key=lambda a: (a["act"] < act, a["act"])):
        for s in a["steps"]:
            if s.get("kind") == "gem" and s.get("gem") and s["gem"] not in [x[0] for x in out]:
                out.append((s["gem"], a["act"]))
        for g in a["gems"]:
            if g["skill"] not in [x[0] for x in out]:
                out.append((g["skill"], a["act"]))
    # acts before yours that you skipped still count, but after this act's gems
    return out


def _role(guide: dict, skill: str) -> str:
    """The skill's role from the guide's skill_info, lowercased for use mid-sentence ("poison")."""
    r = (guide.get("skill_info", {}).get(skill) or {}).get("role") or ""
    return r[:1].lower() + r[1:] if r else ""


def _what(guide: dict, skill: str) -> str:
    """The first sentence of the guide's description of the skill."""
    w = (guide.get("skill_info", {}).get(skill) or {}).get("what") or ""
    return (w.split(". ")[0].rstrip(".") + ".") if w else ""


def _why_level(guide: dict, skill: str, from_level) -> str:
    role = _role(guide, skill)
    head = f"{skill} is your {role} skill" if role else skill
    prio = guide.get("gem_upgrade_priority", [])
    if skill in prio:
        return f"{head}, number {prio.index(skill) + 1} in the guide's level-up order."
    return f"{head}. At level {from_level} it's the lowest skill this gem can raise."


def _why_cut(guide: dict, skill: str) -> str:
    role = _role(guide, skill)
    return " ".join(x for x in [f"It's your {role} skill." if role else "", _what(guide, skill)] if x)


def _why_support(guide: dict, sup: dict) -> str:
    role = _role(guide, sup["for"])
    rank = f"Number {sup['rank']} in the guide's support order." if sup.get("rank") else ""
    return " ".join(x for x in [rank, f"{sup['for']} is your {role} skill." if role else ""] if x)


def next_actions(guide: dict, act: int, owned, gap: dict, live: dict, state: dict, tree=None) -> list[dict]:
    acts = {a["act"]: a for a in guide["acts"]}
    cur = acts.get(act) or guide["acts"][0]
    level = state.get("level") or 1
    out = []

    # uncut gems in stash tabs you've opened count too, after the bag's; the label says where they are
    pool = list(live.get("uncut") or []) + list(live.get("stash_uncut") or [])
    where = {}
    def _label(u, base):
        lab = base + (" in your stash" if u.get("where") == "stash" else "")
        where[lab] = u
        return lab

    # ---- uncut skill gems in your bag: a new guide gem if one fits, else level up a gem you have
    order = _guide_gem_order(guide, act)
    levels = dict(live.get("gem_levels") or {})
    priority = [g for g in guide.get("gem_upgrade_priority", []) if g in owned.gems]
    priority += [g for g, _ in order if g in owned.gems and g not in priority]
    taken_new = set()
    for u in sorted([x for x in pool if x["kind"] in ("skill", "spirit")], key=lambda x: (-(x["level"] or 0), x.get("where") == "stash")):
        lv = u["level"] or 1
        wanted = [(g, a) for g, a in order if g not in owned.gems and g not in taken_new]
        fits = [(g, a) for g, a in wanted if (tier_of(g, "skill") or 99) <= lv]
        blocked = [(g, a) for g, a in wanted if (tier_of(g, "skill") or 0) > lv]
        count = f"{u['count']} x " if u["count"] > 1 else ""
        label = _label(u, f"{count}Uncut {'Spirit' if u['kind'] == 'spirit' else 'Skill'} Gem (Level {lv})")
        level_up = next((g for g in priority if levels.get(g) and levels[g] < lv), None)
        if fits:
            g, a = fits[0]
            taken_new.add(g)
            detail = f"You have {label}. The guide wants {g}" + (f" for act {a}" if a != act else "") + "."
            if blocked and blocked[0][0] != g and order.index(blocked[0]) < order.index(fits[0]):
                b = blocked[0][0]
                detail += f" {b} comes first in the guide, but it needs a Level {tier_of(b, 'skill')} uncut gem."
            out.append({"id": f"cut-gem-{lv}", "kind": "cut_gem", "title": f"Cut {g}", "detail": detail,
                        "icon": {"type": "skill", "name": g}, "uncut": label,
                        "choices": [{"name": x, "tier": tier_of(x, "skill"), "act": ac} for x, ac in fits[:4]],
                        "why": _why_cut(guide, g), "unsure": False})
        elif level_up:
            need = ", ".join(f"{g} (Level {tier_of(g, 'skill')})" for g, _ in blocked[:2])
            out.append({"id": f"cut-gem-{lv}", "kind": "level_gem", "title": f"Level up {level_up} to {lv}",
                        "detail": f"Use your {label} on {level_up} (level {levels[level_up]} now)."
                                  + (f" No new guide gem fits it. Next: {need}." if need else ""),
                        "icon": {"type": "skill", "name": level_up}, "uncut": label, "gem": level_up,
                        "from_level": levels[level_up], "to_level": lv,
                        "next_new": [{"name": g, "tier": tier_of(g, "skill")} for g, _ in blocked[:3]],
                        "choices": [{"name": g, "level": levels[g]} for g in priority if levels.get(g) and levels[g] < lv][:4],
                        "why": _why_level(guide, level_up, levels[level_up]), "unsure": False})
            levels[level_up] = lv
        else:
            need = ", ".join(f"{g} (Level {tier_of(g, 'skill')})" for g, _ in blocked[:3])
            out.append({"id": f"cut-gem-{lv}", "kind": "cut_gem", "title": f"Keep your Level {lv} uncut gem",
                        "detail": f"You have {label}, but no gem the guide still wants fits it."
                                  + (f" Next in the guide: {need}." if need else ""),
                        "icon": {"type": "uncut", "name": "skill"}, "uncut": label, "choices": [], "unsure": True,
                        "ask": f"I have an {label} in Path of Exile 2. My guide's next gems are {need or 'all owned'}. "
                               f"What should I do with it?"})

    # ---- supports sitting in a skill the guide doesn't use them in, but another skill of yours wants:
    # moving them is free, so they don't count as supports still to cut
    act_gems = {g["skill"]: g for g in cur["gems"]}
    moves = {}
    for key in sorted(owned.supports):
        skill, sup = key.split("/", 1)
        g = act_gems.get(skill)
        if not g or sup in g["supports"]:
            continue
        homes = [s for s, gg in act_gems.items() if s != skill and sup in gg["supports"] and f"{s}/{sup}" not in owned.supports]
        homes.sort(key=lambda s: s not in owned.gems)  # a skill you already have first
        if homes:
            moves[key] = homes[0]

    # ---- uncut support gems
    sup_next = [x for x in gap["gem_plan"]["get_next"] if x["kind"] == "support"
                and not any(k.split("/", 1)[1] == x["name"] and h == x["for"] for k, h in moves.items())]
    # lowest level first, so higher uncut gems stay free for supports that need them;
    # each uncut gem takes its own support, so two gems never point at the same one
    taken = set()
    for u in sorted([x for x in pool if x["kind"] == "support"], key=lambda x: (x["level"] or 1, x.get("where") == "stash")):
        lv = u["level"] or 1
        label = _label(u, f"{u['count']} x Uncut Support Gem (Level {lv})" if u["count"] > 1 else f"Uncut Support Gem (Level {lv})")
        free = [x for x in sup_next if (x["name"], x["for"]) not in taken and (tier_of(x["name"], "support") or 99) <= lv]
        ready = [x for x in free if x["for"] in owned.gems]
        later = [x for x in free if x["for"] not in owned.gems]
        pick = ready + later
        if pick:
            use = pick[:max(1, u["count"])]
            taken.update((x["name"], x["for"]) for x in use)
            x = use[0]
            more = use[1:]
            detail = f"Put it in {x['for']}." + ("" if x["for"] in owned.gems else f" You don't have {x['for']} yet, so it waits.")
            if more:
                detail += " Then cut " + ", ".join(f"{y['name']} for {y['for']}" for y in more) + "."
            if u["count"] > len(use):
                detail += f" Keep the other {u['count'] - len(use)} for later supports."
            rest = [y for y in pick if y not in use]
            out.append({"id": f"cut-support-{lv}", "kind": "cut_support",
                        "title": f"Cut {x['name']}" + (f" and {len(more)} more" if more else ""),
                        "detail": detail, "icon": {"type": "support", "name": x["name"]}, "for": x["for"], "uncut": label,
                        "cuts": [{"name": y["name"], "for": y["for"]} for y in use],
                        "choices": [{"name": y["name"], "for": y["for"], "tier": tier_of(y["name"], "support")} for y in ([x] + rest)[:4]],
                        "why": _why_support(guide, x), "unsure": not ready})
        else:
            out.append({"id": f"cut-support-{lv}", "kind": "cut_support", "title": f"Keep your Level {lv} support gem",
                        "detail": (f"Your other uncut gems already cover every support the guide wants now. Keep this one for later."
                                   if taken else f"No support the guide still wants fits an {label}."), "icon": {"type": "uncut", "name": "support"},
                        "uncut": label, "choices": [], "unsure": not taken,
                        "ask": None if taken else f"I have an {label} in Path of Exile 2 and my guide's supports for this act are done or need a higher level. "
                                                  f"Which support should I cut for my skills?"})

    # ---- passive points you haven't spent (the class start isn't a point)
    if owned.nodes:
        spent = len([n for n in owned.nodes if not (tree and tree.is_ascendancy(n))]) - 1
        free = (level - 1) - spent
        t = gap["tree"]
        if free > 0 and t["next"]:
            names = [n["name"] for n in t["next"][:free]]
            out.append({"id": "passive", "kind": "passive", "title": f"Spend {free} passive point{'s' if free > 1 else ''}",
                        "detail": "Take " + ", then ".join(names) + ".", "icon": {"type": "node", "id": t["next"][0]["id"]},
                        "nodes": t["next"][:max(free, 1)], "unsure": False})

    # ---- supports in a skill the guide doesn't use there
    for key in sorted(owned.supports):
        skill, sup = key.split("/", 1)
        g = act_gems.get(skill)
        if g and sup not in g["supports"]:
            missing = [s for s in g["supports"] if f"{skill}/{s}" not in owned.supports]
            home = moves.get(key)
            if home:
                then = f" Then put {missing[0]} in {skill}." if missing else ""
                out.append({"id": f"swap-{key}", "kind": "swap_support", "title": f"Move {sup} to {home}",
                            "detail": f"The guide uses it in {home}, not {skill}." + then
                                      + ("" if home in owned.gems else f" You don't have {home} yet, so take it out when you do."),
                            "icon": {"type": "support", "name": sup}, "for": skill, "move_to": home,
                            "to": missing[0] if missing else None, "unsure": False})
                continue
            out.append({"id": f"swap-{key}", "kind": "swap_support", "title": f"{sup} isn't in the guide's {skill}",
                        "detail": f"Swap it for {missing[0]}." if missing else "The guide runs this skill without it.",
                        "icon": {"type": "support", "name": sup}, "for": skill, "to": missing[0] if missing else None,
                        "unsure": not missing,
                        "ask": None if missing else f"Should I keep {sup} on {skill}? My guide doesn't use it there."})

    # ---- the guide's current step
    steps = state.get("next") or []
    top = next((s for s in steps if s["status"] == "now"), steps[0] if steps else None)
    if top:
        out.append({"id": f"step-{top['id']}", "kind": "step", "title": top.get("short") or top["text"], "detail": top["text"],
                    "icon": {"type": "skill", "name": top["gem"]} if top.get("gem") else {"type": "step", "name": top["kind"]},
                    "step": top["id"], "auto": top.get("auto"), "unsure": False})

    # ---- area level
    gap_lv = state.get("level_gap")
    if gap_lv is not None and gap_lv <= -3:
        out.append({"id": "level", "kind": "level", "title": f"You're {-gap_lv} levels under this area",
                    "detail": "Clear a few more packs before the boss, or come back with better gear.",
                    "icon": {"type": "step", "name": "level"}, "unsure": False})

    # ---- weapons: a better dagger base for your level
    bases = guide.get("dagger_bases") or []
    gear = live.get("gear") or {}
    mine = [gear.get(s, {}).get("base") for s in ("Weapon 1", "Weapon 2")]
    names = [b["base"] for b in bases]
    if bases and any(mine):
        best = max([b for b in bases if b["level"] <= level], key=lambda b: b["level"], default=None)
        worst = min(mine, key=lambda m: names.index(m) if m in names else -1)
        rank = names.index(worst) if worst in names else -1
        if best and names.index(best["base"]) > rank:
            out.append({"id": "dagger", "kind": "gear", "title": f"Look for a {best['base']}",
                        "detail": f"Your weaker dagger is a {worst or 'non-guide weapon'}. Check vendors with the regex on the Gear page.",
                        "icon": {"type": "item", "slot": "Weapon 1"}, "slot": "Weapon 1", "unsure": False})

    # ---- gear: slots still on white (normal) items
    plain = [s for s, it in gear.items() if it.get("rarity") == "Normal" and not s.startswith("Weapon")]
    if plain:
        out.append({"id": "gear-normal", "kind": "gear", "title": f"Upgrade your {plain[0].lower()}",
                    "detail": f"{', '.join(plain)} {'are' if len(plain) > 1 else 'is'} still a white item. Any magic item with life or resistances beats it.",
                    "icon": {"type": "item", "slot": plain[0]}, "slot": plain[0], "unsure": False})

    rank = {"cut_gem": 0, "level_gem": 0, "cut_support": 1, "passive": 2, "level": 3, "step": 4, "swap_support": 5, "gear": 6}
    # where each action's uncut gem is: bag or stash, and its spot; ids stay unique when both hold the same level
    for a in out:
        u = where.get(a.get("uncut"))
        if u:
            a.update(gem_where=u.get("where"), pos=u.get("pos"), grid=u.get("grid"), seen_at=u.get("seen_at"),
                     gem_tab=u.get("gem_tab"), gem_level=u.get("level"))
            if u.get("where") == "stash":
                a["id"] += "-stash"
    # a spare uncut gem in the stash needs no "keep it" row: it's already put away
    out = [a for a in out if not (a.get("gem_where") == "stash" and a["title"].startswith("Keep "))]
    # "Keep your uncut gem" isn't a task, so it goes after everything you can act on
    out.sort(key=lambda a: (a["title"].startswith("Keep "), rank.get(a["kind"], 9)))
    return out


def wishlist(guide: dict, act: int, owned, gap: dict, live: dict) -> list[dict]:
    """What each kind of uncut gem should become when you find one, even with none in hand.
    One row per kind: {kind, need_level, make, for, why, then}. need_level is the lowest uncut
    gem level that does it."""
    out = []
    order = _guide_gem_order(guide, act)
    levels = dict(live.get("gem_levels") or {})
    wanted = [g for g, _ in order if g not in owned.gems]
    # skill: the next new guide gem, or else level up the gem the guide raises first
    if wanted:
        g = wanted[0]
        t = tier_of(g, "skill") or 1
        later = [{"name": x, "need_level": tier_of(x, "skill") or 1} for x in wanted[1:3]]
        out.append({"kind": "skill", "need_level": t, "make": g, "why": _why_cut(guide, g), "then": later})
    prio = [g for g in guide.get("gem_upgrade_priority", []) if g in owned.gems and levels.get(g)]
    if prio:
        g = min(prio, key=lambda x: (levels[x], prio.index(x)))
        out.append({"kind": "level", "need_level": levels[g] + 1, "make": g, "from_level": levels[g],
                    "why": _why_level(guide, g, levels[g])})
    # support: the guide's next support for a skill you have
    sups = [x for x in gap["gem_plan"]["get_next"] if x["kind"] == "support"]
    sups.sort(key=lambda x: (x["for"] not in owned.gems, x.get("rank") or 99))
    if sups:
        x = sups[0]
        out.append({"kind": "support", "need_level": tier_of(x["name"], "support") or 1, "make": x["name"], "for": x["for"],
                    "why": _why_support(guide, x),
                    "then": [{"name": y["name"], "for": y["for"], "need_level": tier_of(y["name"], "support") or 1} for y in sups[1:3]]})
    return out
