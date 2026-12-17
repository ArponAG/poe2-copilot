"""Ahead of the guide: things a later act asks for that you can already do now, labelled with
their act and sorted by how soon the guide wants them. A support you have the uncut gem for,
a socket, a gem level, gear you have the level for, passive points once your act's path is done.

Once your act is met (its steps done, its skill gems owned, your level in its range) the list
also previews the next act, things you can't do yet included ("Phantom Kris at level 49").
"""

import json
from pathlib import Path

from . import gamedata
from .advisor import gem_req, tier_of
from .buildcheck import next_nodes
from .granted import granted_by, node_taken, other_ascendancy
from .guide import optional_skills, setup_act

JEWELLER = {3: "Lesser Jeweller's Orb", 4: "Greater Jeweller's Orb", 5: "Perfect Jeweller's Orb"}
NUM = {3: "3rd", 4: "4th", 5: "5th", 6: "6th"}
KIND_ORDER = ["gem", "support", "socket", "level", "gear", "tree", "currency", "ascendancy"]


def _ongoing(step: dict) -> bool:
    """A step that never gets ticked: a tip, an optional one, or "use this orb when you find it"."""
    text = step.get("text", "").lower()
    if step.get("kind") == "tip" or text.startswith("optional"):
        return True
    return step.get("kind") == "gear" and not step.get("trigger") and ("orb" in text or "prism" in text)


def _uncut_max(live: dict, kind: str) -> int:
    """Your best uncut gem of a kind (skill, spirit, support), bag or stash."""
    return max([u.get("level") or 0 for u in (live.get("uncut") or []) + (live.get("stash_uncut") or [])
                if u.get("kind") == kind] or [0])


def _same(a: str, b: str) -> bool:
    """The game calls some supports without the I the guide uses ("Chain" for "Chain I")."""
    return a == b or a == b + " I" or b == a + " I"


def _sec(a: dict) -> dict:
    s = a.get("sections") or {}
    return {} if s.get("draft") else s


def act_met(guide, act, owned, live, level, act_steps, has_gem, has_sup) -> bool:
    here, nxt = (next((a for a in guide["acts"] if a["act"] == n), None) for n in (act, act + 1))
    if not here or not nxt or not level:
        return False
    lo = (here.get("level_range") or [None])[0]
    if lo is not None and level < lo:
        return False
    if any(st not in ("done", "other") and not _ongoing(s) for s, st in act_steps):
        return False
    cur, new = setup_act(guide, act), setup_act(guide, act + 1)
    opt = optional_skills(guide, act)
    if any(not has_gem(g["skill"]) and g["skill"] not in opt and not other_ascendancy(g["skill"]) for g in cur.get("gems") or []):
        return False
    # a support still missing is fine if the next act uses it too, up to two
    nxt_sups = {f"{g['skill']}/{s}" for g in new.get("gems") or [] for s in g.get("supports") or []}
    left = [f"{g['skill']}/{s}" for g in cur.get("gems") or [] if has_gem(g["skill"])
            for s in g.get("supports") or [] if not has_sup(g["skill"], s)]
    # or one the next act upgrades on the same skill (Rapid Attacks I out, II going in)
    up = lambda k: any(n.split("/")[0] == k.split("/")[0] and n.rsplit(" ", 1)[0] == k.rsplit(" ", 1)[0] for n in nxt_sups)
    return len(left) <= 2 and all(k in nxt_sups or up(k) for k in left)


def act_prep(guide: dict, act: int, owned, live: dict, level: int | None, act_steps: list, step_status, tree=None,
             orders: dict | None = None, guide_dir: Path | None = None) -> dict | None:
    """act_steps: [(step, status)] of your act. step_status(step) -> status for later acts' steps.
    orders: {act: ["Support > Skill", ...]} from assets.json, to sort supports the guide's way."""
    live, level = live or {}, level or 0
    if not level or act not in {a["act"] for a in guide.get("acts", [])}:
        return None
    bag = {g.get("name") for g in live.get("bag_gems") or []}  # cut gems in your bag, not socketed
    socketed = live.get("gem_supports") or {}  # what the game shows in each skill's sockets
    has_gem = lambda s: s in owned.gems or s in bag or node_taken(s, owned.nodes, tree)
    has_sup = lambda sk, s: f"{sk}/{s}" in owned.supports or any(_same(s, x) for x in socketed.get(sk) or [])
    in_bag = lambda s: any(_same(s, x) for x in bag)
    met = act_met(guide, act, owned, live, level, act_steps, has_gem, has_sup)
    cur = setup_act(guide, act)
    cur_sups = {f"{g['skill']}/{s}" for g in cur.get("gems") or [] for s in g.get("supports") or []}
    cur_lv = {g["skill"]: g.get("level") or 0 for g in cur.get("gems") or []}
    socks, levels = live.get("gem_sockets") or {}, live.get("gem_levels") or {}
    sup_lv = _uncut_max(live, "support")
    later_acts = sorted((a for a in guide["acts"] if a["act"] > act), key=lambda a: a["act"])
    items, seen = [], set()

    def add(kind, a, now, title, **kw):
        items.append({"kind": kind, "act": a, "now": now, "title": title, **kw})

    for a in later_acts:
        n, setup = a["act"], setup_act(guide, a["act"])
        if setup["act"] != n:
            continue  # a placeholder act reusing an earlier setup adds nothing new
        rank = {}
        for i, e in enumerate((orders or {}).get(n) or []):
            sup, _, sk = e.partition(" > ")
            rank.setdefault(f"{sk}/{sup}", i)
        gems = setup.get("gems") or []
        prev = setup_act(guide, n - 1)
        prev_by = {g["skill"]: g for g in prev.get("gems") or []}

        # new skill gems you have an uncut gem and the level for
        for g in gems:
            sk = g["skill"]
            if ("gem", sk) in seen or sk in cur_lv or other_ascendancy(sk) or gamedata.item_source(sk):
                continue
            if sk in bag and sk not in owned.gems and sk not in socketed:
                seen.add(("gem", sk))
                add("gem", n, True, f"Socket {sk}", name=sk, held=True, fits=True, detail="It's in your bag")
                continue
            if has_gem(sk):
                continue
            seen.add(("gem", sk))
            node = (granted_by(sk) or {}).get("node")
            spirit = g.get("spirit") or gamedata.is_spirit(sk)
            tier = tier_of(sk, "spirit" if spirit else "skill") or 1
            req = (gem_req(sk, tier) or {}).get("level") or 0
            if node:
                if met and n == act + 1:
                    add("ascendancy", n, False, f"Take {node} for {sk}", detail=f"Your ascendancy gives {sk}. No gem needed.")
                continue
            now = _uncut_max(live, "spirit" if spirit else "skill") >= tier and level >= req
            if now or (met and n == act + 1):
                add("gem", n, now, f"Cut {sk}", name=sk,
                    detail=f"Needs a level {tier}+ uncut {'spirit' if spirit else 'skill'} gem" + ("" if level >= req else f" and character level {req}"))

        # supports for skills you have
        sups = []
        for g in gems:
            sk = g["skill"]
            if not has_gem(sk):
                continue
            want = g.get("supports") or []
            old = (prev_by.get(sk) or {}).get("supports") or []
            # which of the last act's supports each new one takes the place of: same name first (Rapid Attacks I -> II)
            removed, pair = [o for o in old if o not in want], {}
            base = lambda x: x.rsplit(" ", 1)[0]
            for s in (s for s in want if s not in old):
                hit = next((o for o in removed if base(o) == base(s)), None)
                if hit:
                    pair[s] = hit
                    removed.remove(hit)
            for s in (s for s in want if s not in old and s not in pair):
                if removed:
                    pair[s] = removed.pop(0)
            # free sockets: the game's count when it's read, else what you ticked
            used = len(socketed[sk]) if sk in socketed else len([k for k in owned.supports if k.startswith(sk + "/")])
            room = socks.get(sk, 2) - used
            for s in want:
                key, gone = f"{sk}/{s}", pair.get(s)
                if has_sup(sk, s) or key in cur_sups or ("sup", key) in seen:
                    continue
                seen.add(("sup", key))
                tier = tier_of(s, "support") or 1
                held = in_bag(s)
                now = held or sup_lv >= tier
                if now or (met and n == act + 1):
                    was = gone if gone and has_sup(sk, gone) else None
                    sups.append({"kind": "support", "act": n, "now": now, "name": s, "for": sk, "tier": tier,
                                 "rank": rank.get(key, 999), "gone": gone, "replaces": was,
                                 "held": held, "room": room})
        items += sorted(sups, key=lambda x: x["rank"])

        # sockets the setup needs
        for g in gems:
            sk, want = g["skill"], len(g.get("supports") or [])
            if not has_gem(sk) or sk not in socks or ("sock", sk) in seen:
                continue
            have = socks[sk]
            if want > have:
                seen.add(("sock", sk))
                orb = JEWELLER.get(have + 1, "Jeweller's Orb")
                add("socket", n, True, f"Add a {NUM.get(have + 1, str(have + 1))} socket to {sk}", name=sk,
                    detail=f"{orb}. The guide uses {want} supports on it here")

        # gem levels: the next target past what you have, once you can take the next level
        ups = []
        for g in gems:
            sk, want = g["skill"], g.get("level") or 0
            lv = levels.get(sk)
            if lv is None or want <= max(lv, cur_lv.get(sk, 0)) or ("lv", sk) in seen:
                continue
            spirit = g.get("spirit") or gamedata.is_spirit(sk)
            req = (gem_req(sk, lv + 1) or {}).get("level") or 0
            now = _uncut_max(live, "spirit" if spirit else "skill") >= lv + 1 and level >= req
            if now or (met and n == act + 1):
                seen.add(("lv", sk))
                ups.append({"name": sk, "from": lv, "to": want, "now": now})
        if ups:
            now = any(u["now"] for u in ups)
            add("level", n, now, "Level up " + ", ".join(f"{u['name']} to {u['to']}" for u in ups), parts=ups,
                detail="Uncut skill gems you don't need for a new skill")

        # gear the act names that your level allows
        for s in a.get("steps") or []:
            if s.get("kind") != "gear" or _ongoing(s) or step_status(s) == "done":
                continue
            at = (s.get("trigger") or {}).get("level")
            now = bool(at and level >= at)
            if now or (met and n == act + 1):
                add("gear", n, now, s.get("short") or s["text"], detail=s["text"] if now else f"At level {at}" if at else s["text"],
                    level=at, step=s.get("id"))

        # currency the next act uses differently
        if n == act + 1:
            old = {(c.get("item"), tuple(c.get("order") or [])) for c in (_sec(cur).get("upgrades") or {}).get("currency") or []}
            for c in (_sec(a).get("upgrades") or {}).get("currency") or []:
                if (c.get("item"), tuple(c.get("order") or [])) not in old:
                    cnt = f"{c['count']}x " if (c.get("count") or 1) > 1 else ""
                    add("currency", n, True, f"{cnt}{c.get('item')} on {', then '.join(c.get('order') or [])}",
                        detail="When you find one")

        if met and n == act + 1:
            tsec = _sec(a).get("tree") or {}
            asc = guide.get("guide", {}).get("ascendancy") or ""
            want = [x["name"] for x in tsec.get("ascendancy") or [] if not x.get("alt")]
            if tree is not None:
                want = [x for x in want if not any(i in owned.nodes for i in tree.ids_by_name(x, asc))]
            if want:
                add("ascendancy", n, False, f"Ascendancy: {want[0]} next")

    # passive points left once your act's path is done: toward the next act's nodes
    tree_item = _tree_ahead(guide, guide_dir, act, owned, level, tree)
    if tree_item:
        items.append(tree_item)
    elif met and later_acts:
        a = later_acts[0]
        names = [x["name"] for x in (_sec(a).get("tree") or {}).get("nodes") or []]
        if tree is not None:
            names = [x for x in names if not any(i in owned.nodes for i in tree.ids_by_name(x))]
        if names:
            add("tree", a["act"], False, "New passives: " + ", ".join(names), detail="With your next points")

    _tidy_supports(items)
    # only the newest dagger (or other gear) upgrade your level allows
    gear_now = [x for x in items if x["kind"] == "gear" and x["now"] and x.get("level")]
    items = [x for x in items if x not in gear_now[:-1]]
    items = [x for x in items if x["now"] or met]
    # gems already in your bag that fit right now come first
    items.sort(key=lambda x: (not x["now"], not (x.get("held") and x.get("fits")), x["act"], KIND_ORDER.index(x["kind"])))
    for x in items:
        x.pop("rank", None)
    if not items:
        return None
    nxt = later_acts[0]["act"] if later_acts else None
    title = f"Act {act} is done. Get ready for act {nxt}" if met else "Ahead of the guide"
    return {"act": nxt, "from_act": act, "met": met, "title": title,
            "level_range": later_acts[0].get("level_range") if met else None,
            "items": items, "lines": [prep_line(x) for x in items]}


def _tidy_supports(items):
    """A later act that replaces a support an earlier act adds wins: cut Ancestral Crescendo now,
    not Crescendo II first. Then give each support its title."""
    sups = [x for x in items if x["kind"] == "support"]
    for y in sorted(sups, key=lambda x: x["act"]):
        x = next((x for x in sups if x is not y and x in items and x["for"] == y["for"] and x["name"] == y["gone"]
                  and x["act"] < y["act"]), None)
        if x and y["now"]:
            items.remove(x)
            y["replaces"] = x["replaces"]
    # free sockets go to the soonest act first
    left = {}
    for y in sorted((x for x in items if x["kind"] == "support"), key=lambda x: x["act"]):
        r = left.setdefault(y["for"], y["room"])
        y["fits"] = bool(y["replaces"]) or r > 0
        if not y["replaces"] and y["now"]:
            left[y["for"]] = r - 1
    for y in (x for x in items if x["kind"] == "support"):
        y.pop("room", None)
        sk, s, was = y["for"], y["name"], y.pop("replaces")
        y.pop("gone", None)
        if was:
            y["replaces"] = was
            same = was.rsplit(" ", 1)[0] == s.rsplit(" ", 1)[0]
            y["title"] = f"Upgrade {was} to {s} on {sk}" if same else f"Swap {was} for {s} on {sk}"
        else:
            y["title"] = f"{'Put' if y['held'] else 'Add'} {s} on {sk}"
        notes = []
        if y["held"]:
            notes.append("It's in your bag")
        elif not y["now"]:
            notes.append(f"Needs a level {y['tier']}+ uncut support gem")
        if y["now"] and not y["fits"]:
            notes.append(f"Needs a free socket on {sk} first")
        if notes:
            y["detail"] = ". ".join(notes)


def _tree_ahead(guide, guide_dir, act, owned, level, tree):
    """Free points and nothing left on your act's path: the next nodes toward a later act's tree."""
    if tree is None or not guide_dir or not owned.nodes:
        return None
    f = Path(guide_dir) / "tree.json"
    if not f.exists():
        return None
    tacts = sorted(json.loads(f.read_text(encoding="utf-8")).get("acts") or [], key=lambda x: x["act"])
    mine = {n for n in owned.nodes if not tree.is_ascendancy(n)}
    free = (level - 1) - (len(mine) - 1)
    if free <= 0:
        return None
    upto = [x for x in tacts if x["act"] <= act]
    if upto and any(n not in mine for n in upto[-1]["nodes"] if not tree.is_ascendancy(n)):
        return None  # your act's own path comes first (the passive action covers it)
    cls = guide["guide"].get("class", "")
    start = tree.class_start(cls)
    for t in tacts:
        if t["act"] <= act:
            continue
        want = [n for n in t["nodes"] if not tree.is_ascendancy(n)]
        nxt = next_nodes(mine | ({start} if start else set()), want, tree, count=free,
                         allowed=lambda n: not tree.is_ascendancy(n))
        if nxt:
            names = [tree.name(n, cls) for n, _ in nxt]
            return {"kind": "tree", "act": t["act"], "now": True,
                    "title": f"Spend {free} passive point{'s' if free > 1 else ''}", "detail": "Take " + ", then ".join(names)}
    return None


def prep_line(x: dict) -> str:
    """One plain line per item, for MCP answers: "Act 4: Add Heavy Swing to Blade of Night (...)"."""
    d = x.get("detail")
    return f"Act {x['act']}: {x['title']}" + (f" ({d})" if d else "") + ("" if x["now"] else " [not yet]")
