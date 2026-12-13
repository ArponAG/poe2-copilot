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
    (("dagger", "weapon", "sword", "bow", "staff", "mace", "spear", "quarterstaff"), "Daggers (x2)"),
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
    last = None
    for title, lines in gem_secs:
        k = None if re.search(r"struggl|alternative", title, re.I) else kind_of(title) if re.search(r"rotation|boss|pack|clear", title, re.I) else None
        if re.search(r"struggl", title, re.I):
            rot["if_stuck"] += [tidy(x) for x in lines]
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
    # 2. the act's own playstyle text
    for title, lines in note_secs:
        k_title = kind_of(title)
        if not (re.search(r"playstyle", title, re.I) or k_title):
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
    # 3. the guide's "How it Plays" text, which covers ranges of acts
    for kind, steps in play_secs:
        take(kind, steps)
    return rot


def _how_it_plays(lines, known):
    """{act: [(kind, steps)]} and the stuck and tip lines, from "ACT 1 & 2:" / "ACT 3+:" blocks."""
    by_act, acts, pending, stuck, tips = {}, None, None, {}, []
    for title, body in sections(lines):
        m = re.match(r"ACTS?\s*(\d+)(?:\s*(?:&|-|to)\s*(\d+))?(\+)?", title, re.I)
        if m:
            lo = int(m[1])
            hi = 99 if m[3] else int(m[2] or m[1])
            acts, pending = range(lo, hi + 1), None
        elif title:
            pending = kind_of(title) if not re.search(r"struggl", title, re.I) else "stuck"
        for ln in body:
            t = tidy(ln)
            if re.match(r"\(?tip\)", t, re.I):
                tips.append(re.sub(r"^\(?tip\)\s*(?:→|->)?\s*", "", t, flags=re.I))
                continue
            if pending == "stuck":
                for a in acts or [0]:
                    stuck.setdefault(a, []).append(t)
                continue
            c = chain(ln, known)
            if c and acts:
                k = c[0] or pending
                if k:
                    for a in acts:
                        by_act.setdefault(a, []).append((k, c[1]))
                    continue
    return by_act, stuck, tips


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


def _gear(eq_secs, known):
    out = {"headline": "", "regex": "", "regex_notes": [], "slots": [], "dagger_bases": []}
    cur = None
    for title, lines in eq_secs:
        low = title.lower()
        if not title:
            head = []
            for i, ln in enumerate(lines):
                if "regex" in ln.lower():  # "REGEX (Vendor search): ..." too long to read as a heading
                    lines, title, low = lines[i:], "regex", "regex"
                    break
                head.append(tidy(ln))
            out["headline"] = " ".join(head)
        if "regex" in low:
            for ln in lines:
                m = re.search(r'"([^"]+)"', ln)
                if m and not out["regex"]:
                    out["regex"] = m[1]
                elif not m:
                    t = re.sub(r"^regex \(vendor search\):\s*", "", tidy(ln), flags=re.I)
                    if t:
                        out["regex_notes"].append(t)
            continue
        if "progression" in low or ("base" in low and cur):
            for ln in lines:
                c = re.findall(r"([A-Z][\w' ]+?)\s*\((\d+)", ln)
                if len(c) >= 2 and not out["dagger_bases"]:
                    out["dagger_bases"] = [{"base": game_base(b.strip(), int(lv)), "level": int(lv)} for b, lv in c]
                elif cur:
                    cur["tips"].append(tidy(ln))
            continue
        slot = next((name for words, name in SLOT_NAMES if any(w in low for w in words)), None)
        if not slot:
            cur = None
            continue
        note = " ".join(re.findall(r"\(([^()]*)\)", title))
        cur = {"slot": slot, "label": re.sub(r"\s*\([^()]*\)", "", title).strip().capitalize(), "note": note.capitalize(), "stats": [], "tips": []}
        for ln in lines:
            t = tidy(ln)
            sentence = ". " in t or t.endswith(".")
            (cur["tips"] if sentence else cur["stats"]).append(t)
        out["slots"].append(cur)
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
    by_act, stuck, _ = _how_it_plays(how_it_plays or [], known)
    entering, tips = _notes(note_secs)
    rot = _rotation(note_secs, gem_secs, by_act.get(act, []), known)
    if not rot["if_stuck"]:
        rot["if_stuck"] = stuck.get(act, [])
    notes_by_skill = {}
    for ln in gem_text or []:
        if ln.lstrip().startswith(("•", "-", "*")):
            t = tidy(ln)
            s = find_skill(t, known, at_start=True)
            if s:
                notes_by_skill.setdefault(s, t)
    options = []
    for title, lines in gem_secs:
        if re.search(r"alternative|trap tech|^spirit gems|optional", title, re.I) and lines and not re.search(r"struggl", title, re.I):
            options.append({"title": title.capitalize(), "lines": [tidy(x) for x in lines]})
    out = {"entering": entering, "tips": tips, "upgrades": _upgrades(note_secs, gem_secs, known), "rotation": rot,
           "skill_notes": notes_by_skill, "gem_options": options, "gear": _gear(sections(eq_text), known),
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
    _, _, tips = _how_it_plays(texts.get("How it Plays") or [], sorted(known, key=len, reverse=True))
    return {"strengths": strengths, "weaknesses": weaknesses, "basics": basics, "uniques": uniques, "tips": tips}
