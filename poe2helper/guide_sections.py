"""Turn a guide author's written text into per-act sections the app can show.

Mobalytics guides keep most of their advice in free text, not in fields:
  - the act's own text (variant description): "Entering ACT 2", "ACT 2 PLAYSTYLE", "ABILITY UPGRADES PRIO"
  - the Skill Gems widget text: level-up and upgrade order, a line per skill, the rotation
  - the Equipment widget text: the vendor regex, what to look for on each slot, the dagger bases
  - the Passive Tree widget text: why each notable, the ascendancy order
  - the "How it Plays" text: rotations by act range ("ACT 1 & 2", "ACT 3+")

build() reads those lines (already split by mobalytics.clean_lines) and returns one dict per act:

  {"entering": [line], "tips": [line],
   "upgrades": {"level_order": [skill], "currency": [{"item", "count", "order": [skill], "text"}], "tips": [line]},
   "rotation": {"pack": [step], "boss": [step], "pack_tips": [line], "boss_tips": [line], "if_stuck": [line], "tips": [line]},
       step = {"skill": name or None, "text": label, "times": n, "hint": text, "optional": bool, "spam": bool}
   "skill_notes": {skill: text}, "gem_options": [{"title", "lines"}],
   "gear": {"headline", "regex", "regex_notes", "slots": [{"slot", "note", "stats", "tips"}], "dagger_bases": [{"base", "level"}]},
   "tree": {"nodes": [{"name", "why"}], "ascendancy": [{"name", "why", "alt"}], "tips": [line]}}

Slot names match the ones web/gear.js and bagcheck.py already use ("Daggers (x2)", "Rings and gloves", ...),
so the gear page and the bag check read an act's slots the same way as the old hand-written list.
The parsing is by shape (headings, arrows, "Name: why" lines), so a guide that words things differently
gives fewer sections, never wrong ones.
"""

import json
import re
from pathlib import Path

LEAD = re.compile(r"^[^\w(\"'+\-]+")          # emojis and symbols at the start of a line
TRAIL = re.compile(r"[^\w)\].!?\"'%+]+$")       # and at the end
ARROW = re.compile(r"\s*(?:→|->|›)\s*|\s+>\s+")
SLOT_NAMES = [  # (words in the author's heading, the app's slot group)
    (("dagger", "weapon", "sword", "bow", "staff", "mace", "spear", "quarterstaff", "trap"), "Daggers (x2)"),
    (("ring", "glove"), "Rings and gloves"),
    (("amulet",), "Amulet"),
    (("boot",), "Boots"),
    (("helm", "body", "armour", "armor", "chest"), "Helmet and body armour"),
    (("belt",), "Belt"),
]


def tidy(line: str) -> str:
    t = TRAIL.sub("", LEAD.sub("", line)).strip()
    if t.startswith("(") and t.endswith(")") and t.count("(") == 1 and len(t) > 40:
        t = t[1:-1].strip()  # a whole aside in brackets reads fine without them
    return t


def heading(line: str) -> str | None:
    """The heading text if this line is a heading: short and ending in a colon, or short and in capitals."""
    t = re.sub(r"[^\w):]+$", "", LEAD.sub("", line)).strip()
    if not t or len(t) > 60 or ARROW.search(t) or '"' in t:
        return None
    letters = [c for c in t if c.isalpha()]
    if len(letters) < 3:
        return None
    if t.endswith(":") and len(t) <= 55 and ". " not in t:
        return t.rstrip(":").strip()
    if sum(c.isupper() for c in letters) / len(letters) > 0.65 and not t.endswith("."):
        return t.rstrip(":").strip()
    return None


def sections(lines: list[str]) -> list[tuple[str, list[str]]]:
    out = [("", [])]
    for ln in lines or []:
        h = heading(ln)
        if h is not None:
            out.append((h, []))
        else:
            out[-1][1].append(ln)
    return [s for s in out if s[0] or s[1]]


def find_skill(text: str, known: list[str], at_start=False) -> str | None:
    low = text.lower()
    for s in known:  # longest first
        i = low.find(s.lower())
        if i >= 0 and (not at_start or i == 0):
            return s
    return None


def chain(line: str, known: list[str]):
    """("pack" / "boss" / None, [step]) for a line like "Shroud → Blade of Night x2 → Repeat", else None."""
    t = tidy(line)
    parts = [p.strip() for p in ARROW.split(t)]
    if len(parts) < 2:
        return None
    kind, steps, opt = None, [], False
    first = parts[0]
    if ":" in first and not find_skill(first.split(":")[0], known):  # "Clear: Shroud"
        label, parts[0] = first.split(":", 1)
        kind = kind_of(label)
    for i, p in enumerate(parts):
        if "(optional" in p.lower():
            opt = True
        hint = " ".join(re.findall(r"\(([^()]*)\)", p)).strip()
        if hint.lower().startswith("optional"):
            hint = ""
        bare = re.sub(r"\([^()]*\)", "", p).replace("(", "").replace(")", "")
        bare = re.sub(r"\boptional\b", "", bare, flags=re.I).strip(" .!,")
        bare = re.split(r"[.!?]\s", bare)[0].strip(" .!,")  # "Blade of Night. Example. You can also ..." ends at the dot
        skill = find_skill(bare, known)
        if i == 0 and not skill and kind is None and kind_of(bare) and len(bare) <= 30:
            kind = kind_of(bare)  # "Rares & Bosses → ..."
            continue
        if re.fullmatch(r"(repeat|rinse and repeat)", bare, re.I):
            if steps:
                steps[-1]["repeat"] = True
            continue
        m = re.search(r"\b(?:x\s*(\d)|(\d)\s*x)\b", bare, re.I)
        times = int(m[1] or m[2]) if m else 1
        step = {"skill": skill, "text": skill or bare, "times": times, "hint": hint,
                "optional": opt, "spam": bool(re.search(r"\bspam\b", bare, re.I))}
        if skill or (bare and len(bare) <= 24):
            steps.append({k: v for k, v in step.items() if v not in ("", False, None) or k == "skill"})
        if opt and ")" in p:  # "(optional A → B)" ends here
            opt = False
    if sum(1 for s in steps if s.get("skill")) < 2:
        return (kind, steps) if kind and steps else None
    return kind, steps


def kind_of(text: str) -> str | None:
    t = text.lower()
    if re.search(r"\b(boss|bosses|rares?|single target)\b", t):
        return "boss"
    if re.search(r"\b(pack|packs|clear|clearing|mapping)\b", t):
        return "pack"
    return None


def skill_names_in_bullets(lines: list[str]) -> list[str]:
    """Names from lines like "• Bloodstalker is the ability ..." so rotations can show them too."""
    out = []
    for ln in lines or []:
        if not ln.lstrip().startswith(("•", "-", "*")):
            continue
        m = re.match(r"([A-Z][\w']*(?: (?:of the|of|[A-Z][\w']*))*?)(?:'s|\s+is\b|\s+gives\b|\s+needs\b|\s+links\b|\s+consumes\b)", tidy(ln))
        if m and len(m[1].split()) <= 4:
            out.append(m[1])
    return out


# ---------- each part ----------
def _upgrades(note_secs, gem_secs, known):
    level, currency, tips = [], [], []
    for title, lines in gem_secs:
        if re.search(r"level.?up|upgrade prio", title, re.I):
            for ln in lines:
                c = chain(ln, known)
                if c and not level:
                    level = [s["skill"] for s in c[1] if s.get("skill")]
                elif not ln.lstrip().startswith("•"):
                    tips.append(tidy(ln))
    for title, lines in gem_secs:  # "Upgrading Priority: A > B > C" or "Level-up order: A > B" on one line
        for ln in lines:
            t = tidy(ln)
            m = re.match(r"(?:level.?up|upgrad\w*)\s*(?:prio\w*|order)?\s*:\s*(.+)$", t, re.I)
            if m and not level:
                c = chain(m[1], known)
                if c:
                    level = [s["skill"] for s in c[1] if s.get("skill")]
    for title, lines in note_secs:
        for ln in lines:
            t = tidy(ln)
            if re.search(r"level up|in this order", t, re.I) and not level:
                c = chain(t, known)
                if c:
                    level = [s["skill"] for s in c[1] if s.get("skill")]
            m = re.match(r"Use (?:(\d+)\s*x\s*)?(.+?) on (.+)$", t, re.I)
            if m:
                order = []
                for piece in re.split(r",|\bthen\b|\band\b", m[3]):
                    s = find_skill(piece, known)
                    if s and s not in order:
                        order.append(s)
                currency.append({"item": m[2].strip(), "count": int(m[1]) if m[1] else 1, "order": order, "text": t})
            elif re.search(r"upgrad", title, re.I):
                tips.append(t)
    if not level:
        level = next((c["order"] for c in currency if len(c["order"]) >= 2), [])
    return {"level_order": level, "currency": currency, "tips": [t for t in tips if t]}


def _rotation(note_secs, gem_secs, play_secs, known):
    rot = {"pack": [], "boss": [], "pack_tips": [], "boss_tips": [], "if_stuck": [], "tips": []}

    def take(kind, steps):
        if kind in ("pack", "boss") and not rot[kind] and sum(1 for s in steps if s.get("skill")) >= 2:
            rot[kind] = steps
            return True
        return False

    # 1. the Skill Gems text: PACK ROTATION / BOSS with EXPLANATION lines under each
    last, own = None, set()
    for title, lines in gem_secs:
        k = None if re.search(r"struggl|alternative", title, re.I) else kind_of(title) if re.search(r"rotation|boss|pack|clear", title, re.I) else None
        if re.search(r"struggl", title, re.I):
            rot["if_stuck"] += [tidy(x) for x in lines]
            continue
        if k:
            own.add(k)
        if not k and last and re.match(r"if\b", title, re.I):
            # "BOSS:" then "IF YOU DONT HAVE Eclipse READY THEN:" with a chain under it: one variant each
            alt = rot.setdefault(last + "_alt", [])
            for ln in lines:
                c = chain(ln, known)
                if c and sum(1 for s in c[1] if s.get("skill")) >= 2:
                    alt.append({"when": _when(title), "steps": c[1]})
                elif tidy(ln):
                    rot[last + "_tips"].append(tidy(ln))
            if alt and not rot[last]:
                rot[last] = alt[0]["steps"]
            continue
        if k:
            last = k
            for ln in lines:
                c = chain(ln, known)
                if c and take(c[0] or k, c[1]):
                    continue
                if not c:
                    rot[k + "_tips"].append(tidy(ln))
        elif re.search(r"explanation", title, re.I) and last:
            rot[last + "_tips"] += [tidy(x) for x in lines if tidy(x) not in known]
    # 1b. a short line naming a rotation ("Ideal boss setup/rotation") with the chain on the next line
    pending = None
    for title, lines in gem_secs:
        for ln in lines:
            t = tidy(ln)
            c = chain(ln, known)
            if not c and len(t) <= 60 and re.search(r"rotation|setup", t, re.I) and kind_of(t):
                pending = kind_of(t)
            elif c and pending:
                take(c[0] or pending, c[1])
                pending = None
    # 2. the act's own playstyle text
    for title, lines in note_secs:
        k_title = kind_of(title)
        if not (re.search(r"playstyle|gameplay|rotation|how to play", title, re.I) or k_title):
            continue
        for ln in lines:
            c = chain(ln, known)
            k = (c[0] if c else None) or k_title
            if c and k and take(k, c[1]):
                continue
            t = tidy(ln)
            if c and c[0] and not take(c[0], c[1]):
                # "Packs → Shroud next to the pack ..." is advice, not a chain
                rest = ARROW.split(t, maxsplit=1)
                rot[c[0] + "_tips"].append(rest[-1].strip())
            elif not c or not k:
                rot["tips"].append(t)
    # 2b. a rotation written one skill per line under "Single target rotation" or "AoE"
    flat = [x for title, lines in note_secs for x in ([title] if title else []) + lines]
    for kind, steps in _vertical(flat, known):
        take(kind, steps)
    # 3. the guide's "How it Plays" text, which covers ranges of acts, only for what the act doesn't say itself
    for kind, steps in play_secs:
        if kind not in own:
            take(kind, steps)
    rot["own"] = sorted(own)
    return rot


def _when(title: str) -> str:
    """"IF YOU DONT HAVE Eclipse READY THEN" reads as "If you don't have Eclipse ready"."""
    t = re.sub(r"\s*(then|:)\s*$", "", title.strip(), flags=re.I)
    words = [w if not w.isupper() or len(w) < 2 else w.lower() for w in t.split()]
    t = " ".join(words).replace("dont ", "don't ").replace("doesnt ", "doesn't ")
    return t[:1].upper() + t[1:]


def _vertical(lines, known):
    """[(kind, steps)] for rotations written one skill per line:
        Single target rotation (rotate on every Shroud Cooldown)
        Shroud
        Ethereal Knives x2 (should give x20 impale stacks)
        ...
        On Repeat"""
    def kind(t):
        return kind_of(t) or ("pack" if re.search(r"\baoe\b", t, re.I) else None)
    out, i = [], 0
    while i < len(lines):
        t = tidy(lines[i])
        k = kind(t)
        if not (k and len(t) <= 80 and not find_skill(t, known, at_start=True) and not chain(t, known)):
            i += 1
            continue
        steps, j = [], i + 1
        while j < len(lines):
            u = tidy(lines[j])
            sk = find_skill(u, known, at_start=True)
            if sk:
                rest = u[len(sk):]
                m = re.search(r"\bx\s*(\d)\b", rest, re.I)
                step = {"skill": sk, "text": sk, "times": int(m[1]) if m else 1,
                        "hint": " ".join(re.findall(r"\(([^()]*)\)", rest)).strip(), "spam": bool(re.search(r"\bspam\b", rest, re.I))}
                steps.append({a: b for a, b in step.items() if b not in ("", False, None) or a == "skill"})
                j += 1
            elif re.fullmatch(r"(on )?repeat|rinse and repeat", u, re.I):
                if steps:
                    steps[-1]["repeat"] = True
                j += 1
                break
            elif steps and j + 1 < len(lines) and find_skill(tidy(lines[j + 1]), known, at_start=True) and not kind(u):
                j += 1  # a comment line between two steps
            else:
                break
        if len(steps) >= 2:
            out.append((k, steps))
            i = j
        else:
            i += 1
    return out


# character levels in each act, for "Level 13" headings (the same table as mobalytics.ACT_LEVELS)
_ACT_LV = {1: (1, 15), 2: (16, 32), 3: (33, 45), 4: (46, 53), 5: (54, 60), 6: (61, 65)}
_ENDGAME_HEAD = re.compile(r"\b(maps?|mapping|endgame|end game|atlas|pinnacle|midgame|late ?game)\b", re.I)


def _skills_in_order(text: str, known: list[str]) -> list[str]:
    """Skill names in the order a sentence mentions them: "throw down one Poison Trap and one Fire Trap"."""
    found = []
    for k in known:  # longest names first, so "Fire Trap" doesn't hide inside a longer one
        for m in re.finditer(r"\b" + re.escape(k) + r"\b", text):
            if not any(a <= m.start() < b for a, b, _ in found):
                found.append((m.start(), m.end(), k))
    out = []
    for _, _, k in sorted(found):
        if k not in out:  # "...a Poison Trap and a Fire Trap. The Poison Trap's cloud..." names each once
            out.append(k)
    return out


def _how_it_plays(lines, known):
    """({act: [(kind, steps)]}, stuck lines, tip lines, {act: [prose tip]}) from the guide's "How it Plays".

    Headings it reads: "ACT 1 & 2:", "ACT 3+:", "Act 2 Trap Swap", "Level 13". A heading for maps or the
    endgame ends the campaign part. A block counts for the act its heading names, and an act with no block
    of its own uses the act before's. Arrow chains are rotations; a prose line about packs or bosses that
    names two or more skills is one too, in the order it names them. Other lines are that act's tips."""
    def split(secs):
        # short lines with no sentence end ("Level 13", "Act 2 Trap Swap", "Earlygame Maps") are headings too
        for title, body in secs:
            cur, buf = title, []
            for ln in body:
                t = tidy(ln)
                if len(t) <= 40 and not re.search(r"[.!?,:;]$|,", t) and len(t.split()) <= 5 and (
                        re.match(r"(acts?|level|lvl|lv)\.?\s*\d", t, re.I) or _ENDGAME_HEAD.search(t) or t.istitle()):
                    if buf or cur:
                        yield cur, buf
                    cur, buf = t, []
                else:
                    buf.append(ln)
            yield cur, buf

    blocks, stuck, tips, start, done = [], {}, [], None, False
    for title, body in split(sections(lines)):
        m = re.match(r"ACTS?\s*(\d+)(?:\s*(?:&|-|to)\s*(\d+))?(\+)?", title, re.I)
        lv = re.match(r"(?:level|lvl|lv)\.?\s*(\d+)", title, re.I)
        if title and _ENDGAME_HEAD.search(title) and not m:
            done = True
        if done:
            continue
        if m:
            lo = int(m[1])
            start = list(range(lo, (99 if m[3] else int(m[2] or m[1])) + 1))
            kind = None
        elif lv:
            n = int(lv[1])
            start = [next((a for a, (lo, hi) in _ACT_LV.items() if lo <= n <= hi), 6)]
            kind = None
        else:
            kind = kind_of(title) if title and not re.search(r"struggl", title, re.I) else ("stuck" if title else None)
        blocks.append((list(start or [0]), kind, body))
    by_act, prose = {}, {}
    for acts, pending, body in blocks:
        for ln in body:
            t = tidy(ln)
            if re.match(r"\(?tip\)", t, re.I):
                tips.append(re.sub(r"^\(?tip\)\s*(?:→|->)?\s*", "", t, flags=re.I))
                continue
            if pending == "stuck":
                for a in acts:
                    stuck.setdefault(a, []).append(t)
                continue
            c = chain(ln, known)
            if c and (c[0] or pending):
                for a in acts:
                    by_act.setdefault(a, []).append((c[0] or pending, c[1]))
                continue
            k = kind_of(t[:40]) or pending
            head = t[:40].lower()
            kinds = ["pack", "boss"] if re.search(r"\b(clear|clearing|packs?)\b", head) and re.search(r"\b(boss|bosses|rares?)\b", head) else [k]
            sk = _skills_in_order(t, known)
            if k and len(sk) >= 2 and not c:
                for a in acts:
                    for kk in kinds:
                        by_act.setdefault(a, []).append((kk, [{"skill": x, "text": x, "times": 1} for x in sk]))
                    prose.setdefault(a, []).append((kinds[0], t))
            elif sk and not c:
                for a in acts:
                    prose.setdefault(a, []).append((k, t))
    # an act with no block of its own plays like the act before
    for a in range(1, 11):
        if a not in by_act and a - 1 in by_act and a - 1 > 0:
            by_act[a] = list(by_act[a - 1])
        if a not in prose and a - 1 in prose and a - 1 > 0:
            prose[a] = list(prose[a - 1])
    return by_act, stuck, tips, prose


BASES = Path(__file__).resolve().parent.parent / "web" / "data" / "bases.json"


def game_base(name: str, level: int, item_class: str = "Dagger") -> str:
    """The game's name for a base the author wrote, matched by level when the name isn't one
    ("Kris Knife (49)" is the Phantom Kris). The author's name stays if nothing matches."""
    try:
        bases = json.loads(BASES.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return name
    real = {v.get("n"): v.get("l") for k, v in bases.items() if v.get("c") == item_class and "Endgame" not in k and v.get("n")}
    if name in real:
        return name
    same = [n for n, lv in real.items() if lv == level]
    return same[0] if len(same) == 1 else name


# a dagger base with its level: "Kris Knife (49)", "Skinning Knife @ level 16", "Obsidian Dagger at level 33"
BASE_RE = re.compile(r"([A-Z][\w' ]+?)\s*(?:\((\d+)|@\s*(?:level|lvl)?\s*(\d+)|\bat (?:level|lvl)\s*(\d+))")
LEVEL_BASE = re.compile(r"level\s*(\d+)\s+([A-Z][\w' ]*?[A-Za-z])(?:\s*x\s*2)?(?:\s*\(.*)?$", re.I)
OPTIONAL_RE = re.compile(r"\boptional\b|only if you (?:feel |are |'re )?comfortable|if you feel comfortable|not (?:required|needed|necessary)", re.I)
KEEP_SLOT = re.compile(r"stat|prio|mods?\b|look for|^with$", re.I)  # "Useful stats:" under a slot stays in it


def _slot_of(label: str) -> str | None:
    low = label.lower()
    return next((name for words, name in SLOT_NAMES if any(re.search(rf"\b{w}", low) for w in words)), None)


def _inline_slot(t: str):
    """(slot, label, rest) for a line like "Boots: Movement Speed > Resists" or "Gloves, Rings: Any gloves ..."."""
    m = re.match(r"([A-Za-z][\w/ ,'&+-]{1,32}?):\s*(.+)$", t)
    if m and len(m[1].split()) <= 4:
        slot = _slot_of(m[1])
        if slot:
            return slot, m[1].strip(), m[2].strip()
        first = m[2].split()[0] if m[2].split() else ""
        if _slot_of(first):  # "Movement Speed: Boots with increased movement speed ..."
            return _slot_of(first), first, t
    return None


def _new_slot(slot, title):
    note = " ".join(re.findall(r"\(([^()]*)\)", title))
    return {"slot": slot, "label": re.sub(r"\s*\([^()]*\)", "", title).strip().capitalize(), "note": note.capitalize(),
            "stats": [], "tips": []}


def _add(cur, t):
    t = re.sub(r"^\d+[).]\s*", "", t)  # "1) Life"
    if not t:
        return
    if ". " in t or t.endswith("."):
        cur["tips"].append(t)
    elif ARROW.search(t):  # "With: %IPD > Flat Lightning > ..." is the stats in order
        rest = t.split(":", 1)[1] if re.match(r"[A-Za-z ]{1,12}:", t) else t
        cur["stats"] += [x.strip() for x in ARROW.split(rest) if x.strip()]
    elif len(re.sub(r"\([^()]*\)", "", t).split()) > 14:  # a long line without a dot is still a sentence
        cur["tips"].append(t)
    elif len(t.split()) > 6 and re.search(r"\b(is|are|should)\b", re.sub(r"\([^()]*\)", "", t), re.I):
        cur["tips"].append(t)  # "Any weapon with Flat Damage is a buy early game" is advice, not a stat
    else:
        cur["stats"].append(t)


def _gear(eq_secs, known):
    """The vendor regex, the slots with what to look for, and the dagger path. Slots come from headings
    ("DAGGERS:", "Amulet") and from "Slot: stats" lines; bases from "Name (49)" or "Name @ level 49"."""
    out = {"headline": "", "regex": "", "regex_notes": [], "slots": [], "dagger_bases": []}
    cur, steps = None, []
    for title, lines in eq_secs:
        low = title.lower()
        mode = None
        if not title:
            head = []
            for i, ln in enumerate(lines):
                if "regex" in ln.lower() or _inline_slot(tidy(ln)):  # "REGEX (Vendor search): ..." is too long for a heading
                    lines, mode = lines[i:], "regex" if "regex" in ln.lower() else None
                    break
                if len(tidy(ln).split()) > 3 or "." in ln:  # not a bare "Equipment Guide" title
                    head.append(tidy(ln))
            else:
                lines = []
            # the first line is the headline; more lines before any slot (runes, flasks) are general tips
            out["headline"] = head[0] if head else ""
            if len(head) > 1:
                out["slots"].append({"slot": "General", "label": "General tips", "note": "", "stats": [], "tips": head[1:]})
        elif "regex" in low:
            mode = "regex"
        elif "progression" in low or ("base" in low and cur):
            mode = "bases"
        elif _slot_of(title):
            cur = _new_slot(_slot_of(title), title)
            out["slots"].append(cur)
        elif not (cur and KEEP_SLOT.search(title)):
            cur = None
        for ln in lines:
            t = tidy(ln)
            inline = _inline_slot(t)
            c = [(x[1].strip(), int(x[2] or x[3] or x[4])) for x in BASE_RE.finditer(ln)]
            if len(c) >= 2 and not out["dagger_bases"] and (mode == "bases" or inline or not cur or cur["slot"] == "Daggers (x2)"):
                out["dagger_bases"] = [{"base": game_base(b, lv), "level": lv} for b, lv in c]
                if inline and mode != "bases":
                    cur, mode = _new_slot(inline[0], inline[1]), None
                    out["slots"].append(cur)
                continue
            if mode == "regex":
                q = re.findall(r'"([^"]+)"', ln)
                if q:
                    if not out["regex"]:
                        out["regex"] = q[0] if len(q) == 1 else " ".join(f'"{x}"' for x in q)
                    continue
                if not inline:
                    t2 = re.sub(r"^regex \(vendor search\):\s*", "", t, flags=re.I)
                    if t2:
                        out["regex_notes"].append(t2)
                    continue
            if mode == "bases" and not inline:
                if cur:
                    cur["tips"].append(t)
                continue
            if inline:
                mode = None
                cur = _new_slot(inline[0], inline[1])
                out["slots"].append(cur)
                _add(cur, inline[2])
            elif len(t) <= 24 and not re.search(r"[:(.]", t) and _slot_of(t.split()[0]):  # "Amulet" on its own line
                cur = _new_slot(_slot_of(t), t)
                out["slots"].append(cur)
            elif cur and cur["slot"] == "Daggers (x2)" and (lb := LEVEL_BASE.match(t)):
                steps.append((lb[2].strip(), int(lb[1])))  # "Level 12 Simple Dagger x2", one base per line
                cur["tips"].append(t)
            elif cur and cur["slot"] == "Daggers (x2)" and re.match(r"level\s*\d+\b", t, re.I):
                cur["tips"].append(t)  # "Level 16 (Craft this with ...)" is a breakpoint, not a stat
            elif cur and not (len(t) <= 24 and KEEP_SLOT.search(t) and not t.endswith(".")):  # not "Useful stats"
                _add(cur, t)
    if not out["dagger_bases"] and len(steps) >= 2:
        out["dagger_bases"] = [{"base": game_base(b, lv), "level": lv} for b, lv in steps]
    return out


def _tree(tree_secs):
    out = {"nodes": [], "ascendancy": [], "tips": []}
    asc, alt = False, False
    for title, lines in tree_secs:
        if re.search(r"ascendancy", title, re.I):
            asc, alt = True, False
        elif re.search(r"passive tree", title, re.I):
            asc, alt = False, False
        elif re.search(r"alternative", title, re.I):
            alt = True
        for ln in lines:
            t = tidy(ln)
            if re.match(r"ascendancy\b", t, re.I):
                asc, alt = True, False
                continue
            m = re.match(r"([A-Z][\w' ]{1,38}?):\s+(.+)$", t)
            if m and not re.match(r"(note|tip)\b", m[1], re.I):
                row = {"name": m[1].strip(), "why": m[2].strip()}
                if asc:
                    out["ascendancy"].append({**row, "alt": alt})
                else:
                    out["nodes"].append(row)
            elif t and not re.match(r"\(.*\)$", t):
                out["tips"].append(t)
    return out


def _notes(note_secs):
    entering, tips = [], []
    for title, lines in note_secs:
        lines = [tidy(x) for x in lines if not re.fullmatch(r"\(.*\)", tidy(x))]
        if re.search(r"entering", title, re.I):
            entering += lines
        elif not title:
            tips += lines
    return entering, tips


def build(act: int, notes: list[str], gem_text: list[str], eq_text: list[str], tree_text: list[str],
          known: list[str], how_it_plays: list[str] | None = None) -> dict:
    known = sorted(set(known) | set(skill_names_in_bullets(gem_text)), key=len, reverse=True)
    note_secs, gem_secs = sections(notes), sections(gem_text)
    by_act, stuck, _, prose = _how_it_plays(how_it_plays or [], known)
    entering, tips = _notes(note_secs)
    rot = _rotation(note_secs, gem_secs, by_act.get(act, []) + by_act.get(0, []), known)
    if not rot["if_stuck"]:
        rot["if_stuck"] = stuck.get(act, []) or stuck.get(0, [])
    for k, t in prose.get(act, []):  # the author's own words for this act, under the rotation
        if k in rot["own"] or (not k and {"pack", "boss"} <= set(rot["own"])):
            continue  # the act has its own rotation text, so the older How it Plays words would contradict it
        key = f"{k}_tips" if k in ("pack", "boss") and rot[k] else "tips"
        if t not in rot[key]:
            rot[key].append(t)
    notes_by_skill = {}
    for ln in gem_text or []:
        if ln.lstrip().startswith(("•", "-", "*")):
            t = tidy(ln)
            s = find_skill(t, known, at_start=True)
            if s:
                notes_by_skill.setdefault(s, t)
    for ln in gem_text or []:  # "Frost Bomb for exposure, make sure ..." without a bullet
        t = tidy(ln)
        s = find_skill(t, known, at_start=True)
        if s and s not in notes_by_skill and len(t) > len(s) + 15 and not chain(ln, known):
            notes_by_skill[s] = t
    # skills the author calls optional: "use it ONLY if you feel comfortable with the rest", "(optional)"
    optional = []
    for s, t in notes_by_skill.items():
        if OPTIONAL_RE.search(t) and s not in optional:
            optional.append(s)
    for ln in (gem_text or []) + (notes or []):
        t = tidy(ln)
        sk = _skills_in_order(t, known)
        if len(sk) == 1 and re.search(r"\(optional\)|^optional\b", t, re.I) and sk[0] not in optional:
            optional.append(sk[0])
    options = []
    for title, lines in gem_secs:
        if re.search(r"alternative|trap tech|^spirit gems|optional", title, re.I) and lines and not re.search(r"struggl", title, re.I):
            options.append({"title": title.capitalize(), "lines": [tidy(x) for x in lines]})
    out = {"entering": entering, "tips": tips, "upgrades": _upgrades(note_secs, gem_secs, known), "rotation": rot,
           "skill_notes": notes_by_skill, "optional": optional, "gem_options": options, "gear": _gear(sections(eq_text), known),
           "tree": _tree(sections(tree_text))}
    return out


def about(texts: dict, strengths: list[str], weaknesses: list[str], known: list[str]) -> dict:
    """Guide-wide parts: strengths and weaknesses, how the class works, starter uniques, general tips."""
    basics, uniques, mode = [], [], None
    for ln in texts.get("Build Overview") or []:
        if re.match(r"\W*how the .* works", ln, re.I):  # "HOW THE SHADOW WORKS (read this once ...):"
            mode = "basics"
            continue
        if heading(ln) is not None:
            mode = None
        if mode == "basics" and ":" in ln[:40]:
            basics.append(tidy(ln))
    for title, lines in sections(texts.get("Build Overview") or []):
        if re.search(r"unique", title, re.I):
            uniques += [tidy(x) for x in lines if not re.search(r"look to buy|more details|when i'm done", x, re.I)]
    _, _, tips, _ = _how_it_plays(texts.get("How it Plays") or [], sorted(known, key=len, reverse=True))
    return {"strengths": strengths, "weaknesses": weaknesses, "basics": basics, "uniques": uniques, "tips": tips}
