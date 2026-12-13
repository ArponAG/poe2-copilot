"""Read a Mobalytics PoE 2 build guide (copied with the helper's bookmark) and update a guide folder.

The bookmark copies the build data the guide page already loaded in your
browser: {"source": "mobalytics-poe2", "url": ..., "doc": {...}}. The fields
used here were checked against a real copy of the Scorpius Shadow guide:

  doc.updatedAt, doc.data.name, doc.author.name, doc.slugifiedName
  doc.tags.data[] with groupSlug "class" / "ascendancy" and a name
  doc.content[] widgets; NgfDocumentCmWidgetContentVariantsV1 has childrenVariants
      [{id, title, description.value.root}] with rich text nodes
      childrenIds: ids of that act's Equipment / Skill Gems / Passive Tree widgets in doc.content,
      whose data.description (data.descriptionPoeEquipment and so on in the page's own data) is the
      author's text for the act: gear focus per slot, gem priority and rotation, tree reasons
  doc.data.buildVariants.values[] (same ids):
      skillGems.gems[] {activeSkill {name, gemSlug, level, iconURL, gemIconURL}, subSkills[] {gemSlug, iconURL}, weaponSet}
      skillGems.priorityGems[] {name, gemType, parentActiveSkillGemSlug, iconURL}
      passiveTree.mainTree {selectedSlugs ["node-123"], priorityList [{slug, name, iconURL}]}, attributeNodes
      equipment {slot: {commonItem {...}} or {set1, set2}}
"""

import json
import re
import time
from .granted import granted_by
from pathlib import Path

from . import guide_sections

ICON_BASE = "https://cdn.mobalytics.gg/assets/poe-2/images/game/"
ZONES = Path(__file__).parent / "zones.json"


class ImportError_(ValueError):
    pass


# ---------- reading ----------
def rich_text(node) -> str:
    if not isinstance(node, dict):
        return ""
    if node.get("type") == "static-data-widget":
        return node.get("label", "")
    if node.get("type") == "linebreak":
        return "\n"
    out = node.get("text", "") + "".join(rich_text(c) for c in node.get("children", []) or [])
    if node.get("type") in ("paragraph", "listitem", "heading", "quote"):
        out += "\n"
    return out


def clean_lines(text: str) -> list[str]:
    return [ln.strip() for ln in text.splitlines() if ln.strip() and not set(ln.strip()) <= set("─-—")]


def icon_path(url):
    if not url or "BlankGem" in url:
        return None
    return url.replace(ICON_BASE, "") if url.startswith(ICON_BASE) else None


# ---------- fetching ----------
# The guide page sits behind Cloudflare, but the site's public GraphQL API answers a plain POST.
# The query asks for the same fields the bookmark copies; "content" is aliased to the
# "simplifiedContent" name the page's own data uses, so parse() reads both the same way.
API = "https://mobalytics.gg/api/poe-2/v1/graphql/query"
URL_RE = re.compile(r"mobalytics\.gg/poe-2/(?P<type>[\w-]+)/(?P<slug>[\w-]+)")
_ITEM = "commonItem { name isUnique iconURL itemClassSlug explicitDescriptions { description } stats { name value } }"
_SLOTS = ["amulet", "belt", "body", "boots", "flask1", "flask2", "charm1", "charm2", "charm3",
          "gloves", "helmet", "leftRing", "rightRing", "extraRing"]
_EQUIP = " ".join(f"{s} {{ {_ITEM} }}" for s in _SLOTS) + "".join(
    f" {s} {{ set1 {{ {_ITEM} }} set2 {{ {_ITEM} }} }}" for s in ("mainHand", "offHand"))
_VARIANT = (f"id equipment {{ {_EQUIP} }} "
            "skillGems { gemRequirements { str dex int } gems { weaponSet grantedByWeaponSet activeSkill { name gemSlug iconURL gemIconURL level } subSkills { gemSlug iconURL } } "
            "priorityGems { gemType name gemSlug parentActiveSkillGemSlug iconURL } } "
            "passiveTree { mainTree { selectedSlugs priorityList { slug name } } set1Tree { selectedSlugs } set2Tree { selectedSlugs } "
            "ascendancyTree { selectedSlugs priorityList { slug name } } attributeNodes { nodeSlug attribute } }")
QUERY = ("query Q($input: Poe2UserGeneratedDocumentInputBySlug!) { game: poe2 { documents { "
         "userGeneratedDocumentBySlug(input: $input) { error data { slugifiedName updatedAt author { name } "
         "tags { data { groupSlug name } } data { name lootFilter "
         "questRewards { quests { quest { name act area } reward { name bakedDescription } } } buildVariants { values { " + _VARIANT + " } } } "
         "content { __typename "
         "... on NgfDocumentCmWidgetContentVariantsV1 { data { title childrenVariants { id title childrenIds description { value } } } } "
         "... on NgfDocumentCmWidgetRichTextSimplifiedV2 { data { title simplifiedContent: content { value } } } "
         # each act's Equipment, Skill Gems and Passive Tree widgets hold the author's text for that act
         "... on Poe2DocumentUgWidgetEquipmentV1 { id data { description { value } } } "
         "... on Poe2DocumentUgWidgetSkillGemsV1 { id data { description { value } } } "
         "... on Poe2DocumentUgWidgetPassiveTreeV1 { id data { description { value } } } "
         "... on NgfDocumentCmWidgetStrengthsAndWeaknessesV1 { data { strengths { value } weaknesses { value } } } } } } } } }")


def fetch(url: str) -> dict:
    """Download a Mobalytics PoE 2 guide as the same payload the bookmark makes."""
    import requests
    m = URL_RE.search(url or "")
    if not m:
        raise ImportError_("That isn't a Mobalytics PoE 2 guide link. It should look like mobalytics.gg/poe-2/builds/...")
    try:
        r = requests.post(API, timeout=30, json={"query": QUERY, "variables": {"input": {"slug": m["slug"], "type": m["type"]}}})
        body = r.json()
    except (requests.RequestException, ValueError) as e:
        raise ImportError_(f"Couldn't reach Mobalytics: {e}")
    if body.get("errors"):
        raise ImportError_("Mobalytics changed how it sends guides: " + body["errors"][0].get("message", "unknown error"))
    doc = body["data"]["game"]["documents"]["userGeneratedDocumentBySlug"]
    if doc.get("error") or not doc.get("data"):
        raise ImportError_("Mobalytics couldn't find that guide. Check the link." if doc.get("error") == "NOT_FOUND"
                           else f"Mobalytics says {doc.get('error') or 'no data'}")
    return {"source": "mobalytics-poe2", "url": f"https://mobalytics.gg/poe-2/{m['type']}/{m['slug']}",
            "copied_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "doc": doc["data"]}


def slug_name(slug: str) -> str:
    return " ".join(w.upper() if re.fullmatch(r"i{1,3}|iv", w) else w.capitalize() for w in slug.split("-"))


def _item(x):
    if not x:
        return None
    c = x.get("commonItem") or x.get("uniqueItem") or x.get("item")
    if not c:
        return None
    return {"name": c.get("name"), "unique": bool(c.get("isUnique")), "cls": c.get("itemClassSlug"),
            "icon": icon_path(c.get("iconURL")),
            "mods": [d["description"] for d in c.get("explicitDescriptions") or [] if d.get("description")],
            "stats": [f"{s['name']}: {s['value']}" for s in c.get("stats") or []]}


def _desc(d: dict) -> list[str]:
    """A widget's description lines. The API calls it description; the page's own data, which the
    bookmark copies, calls it descriptionPoeEquipment, descriptionPoeSkillGems and so on."""
    for k, v in d.items():
        if k.startswith("description") and isinstance(v, dict) and isinstance(v.get("value"), dict):
            return clean_lines(rich_text(v["value"].get("root")))
    return []


def parse(payload: dict, known_extra=None) -> dict:
    if not isinstance(payload, dict) or payload.get("source") != "mobalytics-poe2" or "doc" not in payload:
        raise ImportError_("That isn't guide data from the helper's bookmark. Click the bookmark on the guide page, then paste again.")
    doc = payload["doc"]
    tags = {t.get("groupSlug"): t.get("name") for t in (doc.get("tags") or {}).get("data", [])}
    variants_widget = next((c for c in doc.get("content", []) if (c.get("__typename") or "").startswith("NgfDocumentCmWidgetContentVariants")), None)
    titles = {v["id"]: v for v in (variants_widget or {}).get("data", {}).get("childrenVariants", [])}
    texts, widgets, strengths, weaknesses = {}, {}, [], []
    for c in doc.get("content", []):
        d = c.get("data") or {}
        if d.get("title") and d.get("simplifiedContent"):
            texts[d["title"]] = clean_lines(rich_text((d["simplifiedContent"].get("value") or {}).get("root")))
        if c.get("id"):
            widgets[c["id"]] = (c.get("__typename") or "", _desc(d))
        if d.get("strengths") or d.get("weaknesses"):
            strengths = clean_lines(rich_text(((d.get("strengths") or {}).get("value") or {}).get("root")))
            weaknesses = clean_lines(rich_text(((d.get("weaknesses") or {}).get("value") or {}).get("root")))
    # every skill name the guide uses, so rotations and level orders can be read from its text
    known = set()
    for v in (doc.get("data") or {}).get("buildVariants", {}).get("values", []):
        for g in (v.get("skillGems") or {}).get("gems") or []:
            if (g.get("activeSkill") or {}).get("name"):
                known.add(g["activeSkill"]["name"])
    known |= set(known_extra or [])

    acts = []
    for i, v in enumerate((doc.get("data") or {}).get("buildVariants", {}).get("values", [])):
        cv = titles.get(v.get("id"), {})
        title = cv.get("title") or f"Variant {i + 1}"
        m = re.search(r"ACT\s*(\d+)", title, re.I)
        act = int(m[1]) if m else i + 1
        lv = re.search(r"\((\d+)\+?\s*-\s*(\d+)?", title)
        notes = clean_lines(rich_text(((cv.get("description") or {}).get("value") or {}).get("root")))
        # the act's own widget texts, found by the ids the act lists
        wt = {"Equipment": [], "SkillGems": [], "PassiveTree": []}
        for wid in cv.get("childrenIds") or []:
            typ, lines = widgets.get(wid, ("", []))
            for k in wt:
                if f"Widget{k}" in typ:
                    wt[k] += lines
        sections = guide_sections.build(act, notes, wt["SkillGems"], wt["Equipment"], wt["PassiveTree"],
                                        list(known), texts.get("How it Plays"))
        if not (v.get("skillGems") or {}).get("gems"):
            # an act with no gems is the author's placeholder (pre-launch text copied from act 1), so the
            # app keeps using the act before it
            sections["draft"] = True

        sg = v.get("skillGems") or {}
        slug_to_skill, gems, skills_art, supports_art = {}, [], {}, {}
        for g in sg.get("gems") or []:
            a = g.get("activeSkill") or {}
            if not a.get("name"):
                continue
            slug_to_skill[a.get("gemSlug")] = a["name"]
            skills_art[a["name"]] = {"icon": icon_path(a.get("iconURL")), "gem_icon": icon_path(a.get("gemIconURL"))}
            sups = []
            for s in g.get("subSkills") or []:
                nm = slug_name(s.get("gemSlug", ""))
                sups.append(nm)
                supports_art.setdefault(nm, icon_path(s.get("iconURL")))
            ws = g.get("weaponSet")
            gems.append({"skill": a["name"], "set": ws if ws in ("set1", "set2") else None,
                         "level": a.get("level"), "supports": sups})
        order = []
        for p in sg.get("priorityGems") or []:
            if p.get("gemType") == "SUPPORT":
                skill = slug_to_skill.get(p.get("parentActiveSkillGemSlug")) or slug_name(p.get("parentActiveSkillGemSlug") or "")
                order.append(f"{p.get('name') or slug_name(p.get('gemSlug', ''))} > {skill}")
                supports_art.setdefault(p.get("name"), icon_path(p.get("iconURL")))

        eq = {}
        for k, val in (v.get("equipment") or {}).items():
            if not val or k in ("priorityList", "chakras"):
                continue
            if "set1" in val or "set2" in val:
                if _item(val.get("set1")):
                    eq[k] = _item(val.get("set1"))
            elif _item(val):
                eq[k] = _item(val)

        pt = (v.get("passiveTree") or {}).get("mainTree") or {}
        nodes = [int(s.split("-")[1]) for s in pt.get("selectedSlugs") or [] if s.startswith("node-")]
        named = {int(p["slug"].split("-")[1]): p.get("name") for p in pt.get("priorityList") or [] if p.get("slug", "").startswith("node-")}
        attrs = {int(a["nodeSlug"].split("-")[1]): a.get("attribute") for a in (v.get("passiveTree") or {}).get("attributeNodes") or []
                 if a.get("nodeSlug", "").startswith("node-")}

        # the gem attributes this act's setup needs, and the ascendancy nodes in the author's order
        req = {k: v_ for k, v_ in (sg.get("gemRequirements") or {}).items() if v_}
        asc_order = [x.get("name") for x in ((v.get("passiveTree") or {}).get("ascendancyTree") or {}).get("priorityList") or [] if x.get("name")]
        acts.append({"act": act, "title": title, "requirements": req, "ascendancy_order": asc_order,
                     "level_range": [int(lv[1]), int(lv[2]) if lv and lv[2] else None] if lv else None,
                     "notes": notes, "gems": gems, "gem_order": order, "equipment": eq,
                     "tree": {"nodes": nodes, "named": named, "attribute_nodes": attrs} if nodes else None,
                     "skills_art": skills_art, "supports_art": supports_art, "sections": sections})

    if not acts:
        raise ImportError_("The guide data has no build variants.")
    return {
        "name": (doc.get("data") or {}).get("name") or doc.get("slugifiedName"),
        "slug": doc.get("slugifiedName") or "guide",
        "author": (doc.get("author") or {}).get("name"),
        "url": payload.get("url"),
        "updated_at": doc.get("updatedAt"),
        "class": tags.get("class"), "ascendancy": tags.get("ascendancy"),
        "acts": acts, "texts": texts,
        "about": guide_sections.about(texts, strengths, weaknesses, list(known)),
        "loot_filter": (doc.get("data") or {}).get("lootFilter"),
        # every campaign quest reward on the page: the author's choice where there is one, and the fixed ones
        "quest_rewards": [{"act": int(re.sub(r"\D", "", (q.get("quest") or {}).get("act") or "0") or 0),
                           "quest": (q.get("quest") or {}).get("name"), "zone": (q.get("quest") or {}).get("area"),
                           "reward": (q.get("reward") or {}).get("name"), "effect": (q.get("reward") or {}).get("bakedDescription")}
                          for q in ((doc.get("data") or {}).get("questRewards") or {}).get("quests") or []],
    }


# ---------- comparing ----------
def _load(p: Path, default):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def diff(folder: Path, new: dict) -> dict:
    steps = _load(folder / "steps.json", None)
    tree = _load(folder / "tree.json", {"acts": []})
    assets = _load(folder / "assets.json", {"acts": []})
    if steps is None:
        return {"new_guide": True, "name": new["name"], "acts": [{"act": a["act"], "title": a["title"], "gems": [g["skill"] for g in a["gems"]],
                "tree_points": len(a["tree"]["nodes"]) if a["tree"] else 0} for a in new["acts"]]}
    old_acts = {a["act"]: a for a in steps["acts"]}
    old_tree = {a["act"]: a for a in tree["acts"]}
    old_eq = {a["act"]: a.get("equipment", {}) for a in assets.get("acts", [])}
    out = {"new_guide": False, "name": new["name"], "updated": {"old": steps["guide"].get("guide_updated_at"), "new": new["updated_at"]}, "acts": []}
    for a in new["acts"]:
        o = old_acts.get(a["act"], {"gems": [], "notes": None})
        ch = {"act": a["act"], "title": a["title"], "new_act": a["act"] not in old_acts}
        old_g = {g["skill"]: g for g in o.get("gems", [])}
        new_g = {g["skill"]: g for g in a["gems"]}
        ch["skills_added"] = [s for s in new_g if s not in old_g]
        ch["skills_removed"] = [s for s in old_g if s not in new_g]
        ch["supports"] = []
        for s in new_g:
            if s in old_g:
                add = [x for x in new_g[s]["supports"] if x not in old_g[s]["supports"]]
                rem = [x for x in old_g[s]["supports"] if x not in new_g[s]["supports"]]
                if add or rem:
                    ch["supports"].append({"skill": s, "added": add, "removed": rem})
        ot = old_tree.get(a["act"], {}).get("nodes", [])
        nt = a["tree"]["nodes"] if a["tree"] else []
        ch["tree"] = {"old": len(ot), "new": len(nt), "added": len([n for n in nt if n not in ot]), "removed": len([n for n in ot if n not in nt])}
        oe, ne = old_eq.get(a["act"], {}), a["equipment"]
        ch["gear"] = [{"slot": k, "old": (oe.get(k) or {}).get("name"), "new": (ne.get(k) or {}).get("name")}
                      for k in sorted(set(oe) | set(ne)) if (oe.get(k) or {}).get("name") != (ne.get(k) or {}).get("name") and k != "weaponSet2"]
        if o.get("notes") is None:
            ch["notes"] = {"baseline": True, "added": [], "removed": []}
        else:
            ch["notes"] = {"baseline": False, "added": [x for x in a["notes"] if x not in o["notes"]],
                           "removed": [x for x in o["notes"] if x not in a["notes"]]}
        # the author's rotation, priorities and gear focus for the act
        ch["sections"] = bool(a.get("sections")) and o.get("sections") != a.get("sections")
        ch["changed"] = bool(ch["skills_added"] or ch["skills_removed"] or ch["supports"] or ch["tree"]["added"]
                             or ch["tree"]["removed"] or ch["gear"] or ch["notes"]["added"] or ch["notes"]["removed"] or ch["new_act"]
                             or ch["sections"])
        out["acts"].append(ch)
    out["changed"] = (any(a["changed"] for a in out["acts"]) or out["updated"]["old"] != out["updated"]["new"]
                      or bool(new.get("about")) and steps.get("about") != new.get("about"))
    return out


# ---------- applying ----------
def _auto_step(act: int, skill: str) -> dict:
    sid = f"a{act}-auto-" + re.sub(r"[^a-z0-9]+", "-", skill.lower()).strip("-")
    info = granted_by(skill)
    if info:  # an ascendancy skill: you take the node, there's no gem to cut
        return {"id": sid, "kind": "ascendancy", "gem": skill, "node": info["node"],
                "text": f"Take {info['node']} in your ascendancy to get {skill}", "short": f"Take {info['node']}"}
    return {"id": sid, "kind": "gem", "gem": skill, "text": f"Get {skill} (added from the guide)", "short": f"Get {skill}"}


def apply(folder: Path, new: dict, payload: dict) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    zones = _load(ZONES, {"acts": {}})["acts"]
    steps = _load(folder / "steps.json", None)
    if steps is None:
        steps = {"guide": {}, "acts": [], "dagger_bases": [], "vendor_regex": None, "gem_upgrade_priority": [],
                 "ascendancy": {"class": new["ascendancy"], "order": [], "candidates": []}, "quest_rewards": []}
    tree = _load(folder / "tree.json", {"source": "Mobalytics build data", "acts": []})
    assets = _load(folder / "assets.json", {"icon_base": ICON_BASE, "skills": {}, "supports": {}, "acts": []})

    g = steps["guide"]
    g.update({"name": new["name"], "author": new["author"] or g.get("author"), "url": new["url"] or g.get("url"),
              "class": new["class"] or g.get("class"), "ascendancy": new["ascendancy"] or g.get("ascendancy"),
              "guide_updated_at": new["updated_at"], "copied_on": time.strftime("%Y-%m-%d")})

    acts = {a["act"]: a for a in steps["acts"]}
    tacts = {a["act"]: a for a in tree["acts"]}
    aacts = {a["act"]: a for a in assets.get("acts", [])}
    for a in new["acts"]:
        cur = acts.get(a["act"])
        if cur is None:
            cur = {"act": a["act"], "title": a["title"], "level_range": a["level_range"] or [1, None],
                   "zones": zones.get(str(a["act"]), []), "steps": [], "gems": [], "tree_priority": []}
            acts[a["act"]] = cur
        old_spirit = {x["skill"]: x.get("spirit") for x in cur.get("gems", [])}
        cur["title"] = a["title"]
        if a["level_range"]:
            cur["level_range"] = a["level_range"]
        cur["gems"] = [{k: v for k, v in {**x, "spirit": old_spirit.get(x["skill"])}.items() if v not in (None, [])} | {"supports": x["supports"]}
                       for x in a["gems"]]
        cur["notes"] = a["notes"]
        if a.get("sections"):
            cur["sections"] = a["sections"]
        if a.get("requirements"):
            cur["requirements"] = a["requirements"]
        if a["tree"]:
            cur["tree_priority"] = list(a["tree"]["named"].values())
        # a skill with no "cut" step anywhere in the guide gets one
        cur["steps"] = [_auto_step(cur["act"], st["gem"]) if "-auto-" in str(st.get("id")) and st.get("gem") else st
                        for st in cur.get("steps", [])]
        known = {s.get("gem") for ac in acts.values() for s in ac.get("steps", [])}
        for x in a["gems"]:
            if x["skill"] not in known:
                cur["steps"].append(_auto_step(a["act"], x["skill"]))
                known.add(x["skill"])
        if a["tree"]:
            t = tacts.get(a["act"], {"act": a["act"], "ascendancy": []})
            # the act's ascendancy picks come from its ascendancy tree, not the old hand-written list
            if a.get("ascendancy_order"):
                t["ascendancy"] = list(a["ascendancy_order"])
            t.update({"nodes": a["tree"]["nodes"], "named": {str(k): v for k, v in a["tree"]["named"].items()},
                      "attribute_nodes": {str(k): v for k, v in a["tree"]["attribute_nodes"].items()}})
            tacts[a["act"]] = t
        aa = aacts.get(a["act"], {"act": a["act"]})
        aa["gem_order"] = [o.replace("Of The", "of the").replace(" Of ", " of ") for o in a["gem_order"]]
        keep_set2 = aa.get("equipment", {}).get("weaponSet2")
        aa["equipment"] = {**a["equipment"], **({"weaponSet2": keep_set2} if keep_set2 else {})}
        aacts[a["act"]] = aa
        for name, art in a["skills_art"].items():
            cur_art = assets["skills"].setdefault(name, {})
            for k, v in art.items():
                if v and not cur_art.get(k):
                    cur_art[k] = v
        for name, icon in a["supports_art"].items():
            if name and icon and not assets["supports"].get(name):
                assets["supports"][name] = icon

    if new.get("about"):
        steps["about"] = new["about"]
    if new.get("loot_filter"):
        g["loot_filter"] = new["loot_filter"]
    # quest rewards: the hand-written list's quests are the choices; the page names the author's pick for each.
    # The other quests give a fixed reward (passive points, spirit, resistances), kept as "free" rows.
    if new.get("quest_rewards"):
        old = {q["quest"]: q for q in steps.get("quest_rewards", [])}
        rows = []
        for q in new["quest_rewards"]:
            row = old.get(q["quest"], {"act": q["act"], "zone": q["zone"], "quest": q["quest"], "free": True})
            pick = q["effect"] if q["reward"] in (None, q["quest"]) else f'{q["reward"]}: {q["effect"]}'
            rows.append({**row, "pick": row.get("pick") if row.get("pick") and not row.get("free") else pick})
        rows += [q for name, q in old.items() if name not in {r["quest"] for r in rows}]
        steps["quest_rewards"] = sorted(rows, key=lambda q: q["act"])
    # the newest act that has them sets the guide-wide regex and dagger path the gear page shows
    for a in sorted(new["acts"], key=lambda x: x["act"]):
        if (a.get("sections") or {}).get("draft"):  # the author's placeholder act isn't a decision
            continue
        gear = (a.get("sections") or {}).get("gear") or {}
        if gear.get("regex"):
            steps["vendor_regex"] = gear["regex"]
        if gear.get("dagger_bases"):
            steps["dagger_bases"] = gear["dagger_bases"]
    # the ascendancy order: the newest act's ascendancy tree, else what its tree text says ("ASCENDANCY PRIO: ...")
    for a in sorted(new["acts"], key=lambda x: -x["act"]):
        rows = ((a.get("sections") or {}).get("tree") or {}).get("ascendancy") or []
        picks = a.get("ascendancy_order") or [r["name"] for r in rows if not r.get("alt")]
        if picks and a.get("gems"):  # an act with no gems yet is the author's placeholder, not a decision
            asc = steps.setdefault("ascendancy", {"class": new["ascendancy"], "order": [], "candidates": []})
            alts = [r["name"] for r in rows if r.get("alt")]
            asc["order"] = picks
            asc["candidates"] = alts  # the author's own alternatives; older hand-written guesses go
            asc["note"] = f"The order from the guide's act {a['act']} notes." + (f" {', '.join(alts)} is the author's other option." if alts else "")
            break
    steps["acts"] = [acts[k] for k in sorted(acts)]
    tree["acts"] = [tacts[k] for k in sorted(tacts)]
    assets["acts"] = [aacts[k] for k in sorted(aacts)]
    for p, data in (("steps.json", steps), ("tree.json", tree), ("assets.json", assets)):
        (folder / p).write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    (folder / "source.json").write_text(json.dumps(payload), encoding="utf-8")
