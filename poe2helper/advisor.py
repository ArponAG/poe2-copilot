"""What to do next, in order, from the guide and what the game shows right now.

Each action is a card in the web UI and an answer over MCP:
  {id, kind, title, detail, icon, choices, step, unsure, ask}
kind is one of: cut_gem, level_gem, cut_support, passive, step, swap_support, drop_skill, gear, level.
unsure means the guide doesn't settle it; ask is a question the user can copy and ask an AI.
"""

import json
import re
from pathlib import Path

from . import gamedata
from .granted import granted_by, other_ascendancy
from .guide import optional_skills, setup_act

TIERS_FILE = Path(__file__).parent / "gem_tiers.json"
_tiers = None


_REQS = None


def gem_req(name: str, gem_level: int | None) -> dict | None:
    """What a skill or spirit gem at a gem level needs: {"level": character level, "str", "dex", "int"}.
    From poe2helper/gem_reqs.json (tools/make_gem_reqs.py); the attribute formula is Path of Building's.
    Support gems need nothing, so they give None."""
    global _REQS
    if _REQS is None:
        try:
            _REQS = json.loads((Path(__file__).parent / "gem_reqs.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _REQS = {"level_req": [], "gems": {}}
    g = _REQS["gems"].get(name)
    if g is None or not gem_level:
        return None
    table = g.get("levels") or _REQS["level_req"]
    lv = table[min(gem_level, len(table)) - 1] if table else 0
    out = {"level": lv}
    for k in ("str", "dex", "int"):
        w = g.get(k, 0)
        if w:
            r = round((5 + (lv - 3) * 1.7) * (w / 100) ** 0.9) + 4
            if r >= 8:
                out[k] = r
    return out


def _req_note(req: dict | None, level: int) -> str:
    """" It needs character level 36 (you're 31)." when you're too low, else ""."""
    if not req or not req.get("level") or level >= req["level"]:
        return ""
    return f" At this gem level it needs character level {req['level']}, and you're {level}. It won't work until then."


ATTR_NAME = {"str": "Strength", "dex": "Dexterity", "int": "Intelligence"}


def attr_short(req: dict | None, attrs: dict | None) -> list[list]:
    """[[stat, need, have]] for each attribute a gem level needs and you lack. Empty when attrs is unknown."""
    if not req or not attrs:
        return []
    return [[k, req[k], attrs.get(k) or 0] for k in ("str", "dex", "int") if req.get(k) and req[k] > (attrs.get(k) or 0)]


def _attr_note(short: list) -> str:
    """" At this gem level it needs 46 Intelligence and you have 40." or ""."""
    if not short:
        return ""
    parts = [f"{need} {ATTR_NAME[k]} and you have {have}" for k, need, have in short]
    return " At this gem level it needs " + "; ".join(parts) + ". Take attribute points on the tree or find them on gear first."


def attr_warnings(guide: dict, act: int, live: dict) -> dict:
    """What your attributes lack, per act with gems and per gem: {"3": {skill: {"now": [[stat, need, have]],
    "aim": [...], "aim_level": n}}}. now is at the gem's current level (the skill won't work), aim at the guide's
    level for that act. Empty when the game hasn't given your attributes."""
    attrs = (live or {}).get("attributes")
    if not attrs:
        return {}
    levels = (live or {}).get("gem_levels") or {}
    out = {}
    for a in guide.get("acts", []):
        for g in a.get("gems") or []:
            sk = g["skill"]
            now = attr_short(gem_req(sk, levels.get(sk)), attrs) if levels.get(sk) else []
            aim = attr_short(gem_req(sk, g.get("level")), attrs) if (g.get("level") or 0) > (levels.get(sk) or 0) else []
            if now or aim:
                out.setdefault(str(a["act"]), {})[sk] = {"now": now, "aim": aim, "aim_level": g.get("level")}
    return out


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
    act = setup_act(guide, act)["act"]
    out = []
    for a in sorted(guide["acts"], key=lambda a: (a["act"] < act, a["act"])):
        # the act's own "cut X" steps set the order within it; a step for a gem of another act
        # (an old hand-written one) waits for that act, and auto steps were only appended
        mine = {g["skill"] for g in a["gems"]}
        for s in a["steps"]:
            if (s.get("kind") == "gem" and s.get("gem") in mine and "-auto-" not in str(s.get("id"))
                    and not granted_by(s["gem"]) and not gamedata.item_source(s["gem"]) and s["gem"] not in [x[0] for x in out]):
                out.append((s["gem"], a["act"]))
        for g in a["gems"]:
            if not granted_by(g["skill"]) and not gamedata.item_source(g["skill"]) and g["skill"] not in [x[0] for x in out]:
                out.append((g["skill"], a["act"]))
    # acts before yours that you skipped still count, but after this act's gems.
    # A skill the guide no longer uses from your act on (traps after act 1, or one the author dropped) isn't wanted.
    still = {g["skill"] for a in guide["acts"] if a["act"] >= act for g in a["gems"]}
    if still:
        out = [x for x in out if x[0] in still]
    # a skill the author calls optional (Duplicity) comes after the ones you need
    opt = optional_skills(guide, act)
    return [x for x in out if x[0] not in opt] + [x for x in out if x[0] in opt]


def _item_skills(live: dict) -> set[str]:
    """Skills a worn item grants, like Shrapnel Trap from a Clay Trap on weapon set 2.

    The implicit's id names the skill ("TrapImplicitDisplayShrapnelTrap1"). You don't cut or remove these:
    they come and go with the item."""
    out = set()
    for it in ((live or {}).get("gear") or {}).values():
        for m in (it.get("implicit") or []) + (it.get("explicit") or []):
            hit = re.search(r"ImplicitDisplay([A-Z][A-Za-z]+?)\d*$", m.get("id") or "")
            if hit:
                out.add(re.sub(r"(?<=[a-z])(?=[A-Z])", " ", hit.group(1)))
        # the bundled data knows every base and unique that grants a skill, linked ones included
        for nm in (it.get("base"), it.get("name")):
            out |= {x["skill"] for x in (gamedata.item(nm or "") or {}).get("grants", [])}
    out.discard("Raise Shield")
    # and any skill the game said comes from an item (Release Toxins from the Urn Trap has no display implicit)
    out |= {k for k, v in ((live or {}).get("gem_from") or {}).items() if v == "item"}
    return out


def _role(guide: dict, skill: str) -> str:
    """The skill's role from the guide's skill_info, lowercased for use mid-sentence ("poison")."""
    r = (guide.get("skill_info", {}).get(skill) or {}).get("role") or ""
    if not r and any(g.get("spirit") for a in guide.get("acts", []) for g in a.get("gems", []) if g["skill"] == skill):
        r = "spirit buff"  # a guide with no hand-written roles still knows its spirit gems
    return r[:1].lower() + r[1:] if r else ""


def _what(guide: dict, skill: str) -> str:
    """The first sentence of the guide's description of the skill."""
    w = (guide.get("skill_info", {}).get(skill) or {}).get("what") or ""
    if not w:  # the author's own line about the skill, from the newest act that has one
        for a in sorted(guide.get("acts", []), key=lambda a: -a["act"]):
            w = ((a.get("sections") or {}).get("skill_notes") or {}).get(skill) or ""
            if w:
                break
    return (w.split(". ")[0].rstrip(".") + ".") if w else ""


def level_order(guide: dict, act: int) -> list[str]:
    """The guide's level-up order for this act ("Blade of Night > Viper Strike > ..."), from the act's own
    text when the author wrote one, else the newest earlier act that has one, else the guide-wide list."""
    acts = sorted((a for a in guide.get("acts", []) if a["act"] <= act), key=lambda a: a["act"], reverse=True)
    for a in acts:
        sec = a.get("sections") or {}
        order = None if sec.get("draft") else (sec.get("upgrades") or {}).get("level_order")
        if order:
            return order
    return guide.get("gem_upgrade_priority", [])


def level_priority(guide: dict, act: int, owned, live: dict) -> list[str]:
    """Your skills in the order uncut gems should level them: the guide's level-up order first, then the
    other guide skills you have. An uncut gem goes to the first one below its level. The wishlist and the
    cut advice both use this, so they never disagree."""
    cur = setup_act(guide, act)
    lv_order = level_order(guide, act)
    # level 1 in the act's setup means "keep it at level 1" (Shroud in act 1), unless the act's order levels it
    keep1 = {g["skill"] for g in cur["gems"] if g.get("level") == 1 and g["skill"] not in lv_order}
    out = [g for g in lv_order if g in owned.gems and not granted_by(g)]
    # past the guide's own order, only a skill the guide keeps after this act is worth an uncut gem
    kept = {g["skill"] for a in guide["acts"] if a["act"] > cur["act"] for g in a["gems"]}
    out += [g for g, _ in _guide_gem_order(guide, act) if g in owned.gems and g not in out and g not in keep1 and (not kept or g in kept)]
    # a skill a worn item grants (Shrapnel Trap from the Clay Trap) takes its level from the item
    items = _item_skills(live)
    return [g for g in out if g not in items]


def _why_level(guide: dict, skill: str, from_level, act: int = 1) -> str:
    role = _role(guide, skill)
    head = f"{skill} is your {role} skill" if role else skill
    prio = level_order(guide, act)
    if skill in prio:
        return f"{head}, number {prio.index(skill) + 1} in the guide's level-up order for act {act}."
    if not role:
        return f"At level {from_level}, {skill} is the lowest skill this gem can raise."
    return f"{head}. At level {from_level} it's the lowest skill this gem can raise."


def _why_cut(guide: dict, skill: str) -> str:
    role = _role(guide, skill)
    return " ".join(x for x in [f"It's your {role} skill." if role else "", _what(guide, skill)] if x)


def _why_support(guide: dict, sup: dict) -> str:
    role = _role(guide, sup["for"])
    rank = f"Number {sup['rank']} in the guide's support order." if sup.get("rank") else ""
    return " ".join(x for x in [rank, f"{sup['for']} is your {role} skill." if role else ""] if x)


def next_actions(guide: dict, act: int, owned, gap: dict, live: dict, state: dict, tree=None) -> list[dict]:
    cur = setup_act(guide, act)  # act 5's placeholder uses act 4's gems
    level = state.get("level") or 1
    out = []

    # uncut gems in stash tabs you've opened count too, after the bag's; the label says where they are
    pool = list(live.get("uncut") or []) + list(live.get("stash_uncut") or [])
    where = {}
    def _label(u, base):
        lab = base + (" in your stash" if u.get("where") == "stash" else "")
        where[lab] = u
        return lab

    # ---- skills an ascendancy node grants (Bloodstalker from First Blood): no gem gives them
    seen_asc = set()
    for a in sorted((x for x in guide["acts"] if x["act"] <= act), key=lambda x: -x["act"]):
        for g in a["gems"]:
            info = granted_by(g["skill"])
            if not info or g["skill"] in owned.gems or g["skill"] in seen_asc or other_ascendancy(g["skill"]):
                continue  # another ascendancy's skill isn't yours to take
            seen_asc.add(g["skill"])
            node_taken = info["node"] in {(tree.nodes.get(n) or {}).get("name") for n in owned.nodes} if tree else False
            out.append({"id": f"asc-skill-{g['skill'].lower().replace(' ', '-')}", "kind": "ascendancy",
                        "title": f"Take {info['node']} to get {g['skill']}" if not node_taken else f"Socket {g['skill']}",
                        "detail": (f"{g['skill']} isn't a gem you can find or cut. It comes from the {info['node']} node "
                                   f"in your {info['ascendancy']} ascendancy. Take it at your next ascendancy trial.")
                                  if not node_taken else
                                  f"You took {info['node']}, so {g['skill']} is in your skills list. Put it in a free skill slot.",
                        "icon": {"type": "skill", "name": g["skill"]}, "node": info["node"],
                        "why": _why_cut(guide, g["skill"]), "unsure": False})

    # ---- skills only an item gives (Release Toxins from an Urn Trap): no gem to cut, so say which item
    from_items = _item_skills(live)
    seen_item = set()
    for a in sorted((x for x in guide["acts"] if x["act"] <= act), key=lambda x: -x["act"]):
        for g in a["gems"]:
            sk = g["skill"]
            src = gamedata.item_source(sk)
            if not src or sk in owned.gems or sk in from_items or sk in seen_item or granted_by(sk):
                continue
            seen_item.add(sk)
            what = gamedata.item_label(src)
            cls = (gamedata.item(src["items"][0]) or {}).get("class", "")
            swap = " (weapon set 2 works)" if cls not in ("Amulet", "Ring", "Belt", "Body Armour", "Helmet", "Gloves", "Boots", "Jewel") else ""
            more = f" Any of these works: {', '.join(src['items'][:6])}." if len(src["items"]) > 1 else ""
            out.append({"id": f"item-skill-{sk.lower().replace(' ', '-')}", "kind": "item_skill",
                        "title": f"Equip {what} to get {sk}",
                        "detail": f"{sk} isn't a gem you can find or cut. It comes from {what}.{more} "
                                  f"Wear it{swap} and the skill shows up in your skills list.",
                        "icon": {"type": "skill", "name": sk}, "item": src["what"], "items": src["items"],
                        "why": _why_cut(guide, sk), "unsure": False})

    # ---- cut gems in your bag: socket them instead of cutting another
    bag_skills = {g["name"] for g in live.get("bag_gems") or [] if g["kind"] == "skill"}
    bag_level = {g["name"]: g.get("level") for g in live.get("bag_gems") or []}
    bag_sups = [g["name"] for g in live.get("bag_gems") or [] if g["kind"] == "support"]
    spirit_all = set(tiers().get("spirit", {}))
    for g in cur["gems"]:
        sk = g["skill"]
        if sk in bag_skills and sk not in owned.gems:
            detail = f"{sk} is in your bag, already cut. Put it on a free skill button."
            if sk in spirit_all:  # a spirit gem: the one the guide stopped using makes room
                old = [x for x in sorted(owned.gems) if x in spirit_all and x not in {y["skill"] for y in cur["gems"]}]
                if old:
                    detail += f" If you're short on spirit, take out {old[0]}. The guide swaps it for {sk} here."
            req = gem_req(sk, bag_level.get(sk))
            short = attr_short(req, live.get("attributes"))
            detail += _attr_note(short)
            locked = bool(req and req.get("level") and level < req["level"])
            if locked:  # you can't use it yet: say when
                detail = (f"{sk} is in your bag, already cut. At gem level {bag_level.get(sk)} it needs character level "
                          f"{req['level']}, and you're {level}. Socket it then.")
            out.append({"id": f"socket-{sk.lower().replace(' ', '-')}", "kind": "socket_gem",
                        "title": f"Keep {sk} until level {req['level']}" if locked else f"Socket {sk}",
                        "detail": detail, "icon": {"type": "skill", "name": sk}, "gem": sk, "spirit": sk in spirit_all,
                        "req": req, "locked": locked, "attr_short": short, "why": _why_cut(guide, sk), "unsure": False})

    # ---- uncut skill gems in your bag: a new guide gem if one fits, else level up a gem you have
    order = _guide_gem_order(guide, act)
    levels = dict(live.get("gem_levels") or {})
    priority = level_priority(guide, act, owned, live)
    taken_new = set()
    for u in sorted([x for x in pool if x["kind"] in ("skill", "spirit")], key=lambda x: (-(x["level"] or 0), x.get("where") == "stash")):
        lv = u["level"] or 1
        spirit = u["kind"] == "spirit"
        same = lambda g: (g in tiers().get("spirit", {})) == spirit
        wanted = [(g, a) for g, a in order if g not in owned.gems and g not in bag_skills and g not in taken_new and same(g)]
        fits = [(g, a) for g, a in wanted if (tier_of(g, "skill") or 99) <= lv]
        blocked = [(g, a) for g, a in wanted if (tier_of(g, "skill") or 0) > lv]
        count = f"{u['count']} x " if u["count"] > 1 else ""
        label = _label(u, f"{count}Uncut {'Spirit' if u['kind'] == 'spirit' else 'Skill'} Gem (Level {lv})")
        level_up = next((g for g in priority if same(g) and levels.get(g) and levels[g] < lv), None)
        if fits:
            g, a = fits[0]
            taken_new.add(g)
            req = gem_req(g, lv)
            short = attr_short(req, live.get("attributes"))
            detail = f"You have {label}. The guide wants {g}" + (f" for act {a}" if a != act else "") + "." + _req_note(req, level) + _attr_note(short)
            if blocked and blocked[0][0] != g and order.index(blocked[0]) < order.index(fits[0]):
                b = blocked[0][0]
                detail += f" {b} comes first in the guide, but it needs a Level {tier_of(b, 'skill')} uncut gem."
            out.append({"id": f"cut-gem-{lv}", "kind": "cut_gem", "title": f"Cut {g}", "detail": detail,
                        "icon": {"type": "skill", "name": g}, "uncut": label, "req": req, "attr_short": short,
                        "choices": [{"name": x, "tier": tier_of(x, "skill"), "act": ac} for x, ac in fits[:4]],
                        "why": _why_cut(guide, g), "unsure": False})
        elif level_up:
            need = ", ".join(f"{g} (Level {tier_of(g, 'skill')})" for g, _ in blocked[:2])
            short = attr_short(gem_req(level_up, lv), live.get("attributes"))
            out.append({"id": f"cut-gem-{lv}", "kind": "level_gem", "title": f"Level up {level_up} to {lv}",
                        "detail": (f"Use one of your {u['count']} Level {lv} uncut {u['kind']} gems" + (" in your stash" if u.get("where") == "stash" else "")
                                   if u["count"] > 1 else f"Use your {label}") + f" on {level_up} (level {levels[level_up]} now)."
                                  + (f" No new guide gem fits it. Next: {need}." if need else "") + _attr_note(short),
                        "icon": {"type": "skill", "name": level_up}, "uncut": label, "gem": level_up, "req": gem_req(level_up, lv),
                        "attr_short": short,
                        "from_level": levels[level_up], "to_level": lv,
                        "next_new": [{"name": g, "tier": tier_of(g, "skill")} for g, _ in blocked[:3]],
                        "choices": [{"name": g, "level": levels[g]} for g in priority if same(g) and levels.get(g) and levels[g] < lv][:4],
                        "why": _why_level(guide, level_up, levels[level_up], act), "unsure": False})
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
    # skills you still use that the guide has dropped by this act: the last act it had them in.
    # A skill the guide brings back in a later act stays; one it never uses is left alone.
    dropped = {}
    if cur["gems"]:
        from_items = _item_skills(live)
        for skill in sorted(owned.gems):
            if skill in act_gems or skill in from_items or gamedata.item_source(skill):
                continue  # an item's skill goes when you take the item off
            past = [a["act"] for a in guide["acts"] if a["act"] < cur["act"] and any(g["skill"] == skill for g in a["gems"])]
            later = any(a["act"] > cur["act"] and any(g["skill"] == skill for g in a["gems"]) for a in guide["acts"])
            if past and not later:
                dropped[skill] = max(past)
    # open sockets per skill: the gem's socket count from memory (2 on a fresh gem) minus the supports in it.
    # A support only goes where there's a free socket; more sockets need a Jeweller's Orb.
    sockets = dict(live.get("gem_sockets") or {})
    in_use = {}
    for k in owned.supports:
        in_use[k.split("/", 1)[0]] = in_use.get(k.split("/", 1)[0], 0) + 1
    open_slots = lambda skill: (sockets.get(skill) or 2) - in_use.get(skill, 0)
    moves = {}
    for key in sorted(owned.supports):
        skill, sup = key.split("/", 1)
        g = act_gems.get(skill)
        # supports in a dropped skill are free to move too
        if not (g or skill in dropped) or (g and sup in (g.get("ok_supports") or g["supports"])):
            continue
        homes = [s for s, gg in act_gems.items() if s != skill and sup in gg["supports"] and f"{s}/{sup}" not in owned.supports]
        homes.sort(key=lambda s: s not in owned.gems)  # a skill you already have first
        # it needs a free socket there, after the other moves into that skill
        homes = [h for h in homes if h not in owned.gems or open_slots(h) - list(moves.values()).count(h) > 0]
        if homes:
            moves[key] = homes[0]

    # ---- cut supports in your bag: where the guide wants them, if that skill has a free socket
    placed = set()
    for sup in bag_sups:
        homes = [s for s, gg in act_gems.items() if sup in gg["supports"] and f"{s}/{sup}" not in owned.supports and (s, sup) not in placed]
        homes.sort(key=lambda s: (s not in owned.gems, open_slots(s) <= 0))
        if not homes:
            continue
        h = homes[0]
        placed.add((h, sup))
        if h in owned.gems and open_slots(h) > 0:
            title, detail = f"Put {sup} in {h}", f"{sup} is in your bag. {h} has a free socket for it."
        elif h in owned.gems:
            title, detail = f"Keep {sup} for {h}", f"{sup} is in your bag. Every socket on {h} is full, so add one with a Lesser Jeweller's Orb first."
        else:
            title, detail = f"Keep {sup} for {h}", f"{sup} is in your bag. It goes in {h}, which you don't have yet."
        out.append({"id": f"bag-sup-{sup.lower().replace(' ', '-')}", "kind": "socket_support", "title": title, "detail": detail,
                    "icon": {"type": "support", "name": sup}, "for": h, "support": sup,
                    "ready": h in owned.gems and open_slots(h) > 0, "unsure": False})

    # ---- uncut support gems
    sup_next = [x for x in gap["gem_plan"]["get_next"] if x["kind"] == "support"
                and not any(k.split("/", 1)[1] == x["name"] and h == x["for"] for k, h in moves.items())
                and (x["for"], x["name"]) not in placed]
    # lowest level first, so higher uncut gems stay free for supports that need them;
    # each uncut gem takes its own support, so two gems never point at the same one
    taken = set()
    full = sorted({x["for"] for x in sup_next if open_slots(x["for"]) <= 0})
    sup_next = [x for x in sup_next if open_slots(x["for"]) > 0]
    for u in sorted([x for x in pool if x["kind"] == "support"], key=lambda x: (x["level"] or 1, x.get("where") == "stash")):
        lv = u["level"] or 1
        label = _label(u, f"{u['count']} x Uncut Support Gem (Level {lv})" if u["count"] > 1 else f"Uncut Support Gem (Level {lv})")
        free = [x for x in sup_next if (x["name"], x["for"]) not in taken and (tier_of(x["name"], "support") or 99) <= lv]
        ready = [x for x in free if x["for"] in owned.gems]
        later = [x for x in free if x["for"] not in owned.gems]
        # no more supports for a skill than it has free sockets, counting what other uncut gems already took
        room = {}
        def fits_room(y):
            left = room.get(y["for"], open_slots(y["for"]) - sum(1 for t in taken if t[1] == y["for"]))
            return left > 0
        # only supports for skills you have: one for a skill you haven't cut yet would sit in your bag
        pick = [y for y in ready if fits_room(y)]
        if pick:
            use = []
            for y in pick:
                if len(use) >= max(1, u["count"]):
                    break
                if fits_room(y):
                    use.append(y)
                    room[y["for"]] = room.get(y["for"], open_slots(y["for"]) - sum(1 for t in taken if t[1] == y["for"])) - 1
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
        elif later:  # every support the guide wants now is for a skill you don't have yet
            wait = later[0]
            out.append({"id": f"cut-support-{lv}", "kind": "cut_support", "title": f"Keep your Level {lv} support gem",
                        "detail": f"Save it for {wait['name']} in {wait['for']}. Cut it once you have {wait['for']}.",
                        "icon": {"type": "uncut", "name": "support"}, "uncut": label, "choices": [], "unsure": False,
                        "waits_for": wait["for"]})
        else:
            out.append({"id": f"cut-support-{lv}", "kind": "cut_support", "title": f"Keep your Level {lv} support gem",
                        "detail": (f"Your other uncut gems already cover every support the guide wants now. Keep this one for later."
                                   if taken else (f"Every socket on {', '.join(full)} is full. A Lesser Jeweller's Orb adds a 3rd socket, then cut a support for it."
                                                  if full else f"No support the guide still wants fits an {label}.")), "icon": {"type": "uncut", "name": "support"},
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
        if g and sup not in (g.get("ok_supports") or g["supports"]):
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

    # ---- skills the guide stopped using: take them out, and move their supports first
    for skill, last in dropped.items():
        sups = [k.split("/", 1)[1] for k in sorted(owned.supports) if k.split("/", 1)[0] == skill]
        homes = [(x, moves[f"{skill}/{x}"]) for x in sups if f"{skill}/{x}" in moves]
        moving = [(x, h) for x, h in homes if h in owned.gems]
        keeping = [(x, h) for x, h in homes if h not in owned.gems]  # its skill isn't yours yet
        # the act the guide stops using it, not the act you're in
        drop_act = next((a["act"] for a in sorted(guide["acts"], key=lambda a: a["act"])
                         if a["act"] > last and a.get("gems") and skill not in {g["skill"] for g in a["gems"]}), cur["act"])
        detail = f"The guide uses it until act {last} and drops it in act {drop_act}."
        if moving:
            detail += " Move " + ", ".join(f"{x} to {h}" for x, h in moving) + " first."
        if keeping:
            detail += " Take " + ", ".join(f"{x} out and keep it for {h}" for x, h in keeping) + "."
        out.append({"id": f"drop-{skill}", "kind": "drop_skill", "title": f"Remove {skill}",
                    "detail": detail, "icon": {"type": "skill", "name": skill}, "gem": skill,
                    "last_act": last, "drop_act": drop_act, "moves": [{"name": x, "to": h} for x, h in moving],
                    "keeps": [{"name": x, "for": h} for x, h in keeping],
                    "why": "It frees a button on your skill bar. The guide's skills for this act do its job now.",
                    "unsure": False})

    # ---- the guide's current step
    steps = state.get("next") or []
    # only a step you can do now; a later act's step waits for that act
    top = next((s for s in steps if s["status"] == "now"), None)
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
    worn = [gear.get(s) for s in ("Weapon 1", "Weapon 2") if gear.get(s)]
    if bases and worn:
        from .bagcheck import _base_ok
        best = max([b for b in bases if b["level"] <= level], key=lambda b: b["level"], default=None)
        # a dagger counts by its base's level, so a Moon Dagger (20) isn't behind a Skinning Knife (16)
        behind = [w for w in worn if not _base_ok(w, bases, level)]
        if best and behind:
            slot = next(s for s in ("Weapon 1", "Weapon 2") if gear.get(s) is behind[0])
            out.append({"id": "dagger", "kind": "gear", "title": f"Look for {'an' if best['base'][:1] in 'AEIOU' else 'a'} {best['base']}",
                        "detail": f"Your {behind[0].get('base') or 'weapon'} is an older base than the guide's {best['base']} for level {level}. "
                                  "Check vendors with the regex on the Gear page.",
                        "icon": {"type": "item", "slot": slot}, "slot": slot, "unsure": False})

    # ---- gear: slots still on white (normal) items
    plain = [s for s, it in gear.items() if it.get("rarity") == "Normal" and not s.startswith("Weapon")]
    if plain:
        out.append({"id": "gear-normal", "kind": "gear", "title": f"Upgrade your {plain[0].lower()}",
                    "detail": f"{', '.join(plain)} {'are' if len(plain) > 1 else 'is'} still a white item. Any magic item with life or resistances beats it.",
                    "icon": {"type": "item", "slot": plain[0]}, "slot": plain[0], "unsure": False})

    rank = {"cut_gem": 0, "level_gem": 0, "cut_support": 1, "passive": 2, "level": 3, "step": 4, "swap_support": 5, "drop_skill": 5, "gear": 6}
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
    spirit_names = tiers().get("spirit", {})
    in_bag = {g["name"] for g in live.get("bag_gems") or []}  # cut already, just not socketed
    wanted = [g for g, _ in order if g not in owned.gems and g not in in_bag and g not in spirit_names]
    wanted_sp = [g for g, _ in order if g not in owned.gems and g not in in_bag and g in spirit_names]
    # skill: the next new guide gem; spirit gems come from uncut spirit gems, so they get their own row
    if wanted:
        g = wanted[0]
        t = tier_of(g, "skill") or 1
        later = [{"name": x, "need_level": tier_of(x, "skill") or 1} for x in wanted[1:3]]
        out.append({"kind": "skill", "need_level": t, "make": g, "why": _why_cut(guide, g), "then": later,
                    "optional": g in optional_skills(guide, act)})
    if wanted_sp:
        g = wanted_sp[0]
        out.append({"kind": "spirit", "need_level": tier_of(g, "spirit") or 1, "make": g, "why": _why_cut(guide, g),
                    "then": [{"name": x, "need_level": tier_of(x, "spirit") or 1} for x in wanted_sp[1:3]]})
    # the same order the cut advice and the Level-up order card use: number 1 first
    prio = [g for g in level_priority(guide, act, owned, live) if levels.get(g) and g not in spirit_names]
    if prio:
        g = prio[0]
        out.append({"kind": "level", "need_level": levels[g] + 1, "make": g, "from_level": levels[g],
                    "why": _why_level(guide, g, levels[g], act),
                    # a lower uncut gem still helps: it goes to the next skill in the order below its level
                    "then": [{"name": x, "need_level": levels[x] + 1} for x in prio[1:] if levels[x] < levels[g]][:1]})
    # support: the guide's next support for a skill you have
    sockets = dict(live.get("gem_sockets") or {})
    in_use = {}
    for k in owned.supports:
        in_use[k.split("/", 1)[0]] = in_use.get(k.split("/", 1)[0], 0) + 1
    sups = [x for x in gap["gem_plan"]["get_next"] if x["kind"] == "support"
            and (sockets.get(x["for"]) or 2) - in_use.get(x["for"], 0) > 0]
    sups.sort(key=lambda x: (x["for"] not in owned.gems, x.get("rank") or 99))
    # no more supports for a skill than it has free sockets
    claimed, fit = {}, []
    for x in sups:
        if x["for"] in owned.gems and (sockets.get(x["for"]) or 2) - in_use.get(x["for"], 0) - claimed.get(x["for"], 0) <= 0:
            continue
        claimed[x["for"]] = claimed.get(x["for"], 0) + 1
        fit.append(x)
    sups = fit
    if sups:
        x = sups[0]
        out.append({"kind": "support", "need_level": tier_of(x["name"], "support") or 1, "make": x["name"], "for": x["for"],
                    "why": _why_support(guide, x),
                    "then": [{"name": y["name"], "for": y["for"], "need_level": tier_of(y["name"], "support") or 1} for y in sups[1:3]]})
    return out
