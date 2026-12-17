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
      equipment {slot: {commonItem {...}}}; mainHand and offHand have {set1, set2, set3}, one per weapon set
"""

import json
import re
import time
from . import gamedata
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
    f" {s} {{ set1 {{ {_ITEM} }} set2 {{ {_ITEM} }} set3 {{ {_ITEM} }} }}" for s in ("mainHand", "offHand"))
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


PROFILE_RE = re.compile(r"mobalytics\.gg/poe-2/profile/(?P<user>[\w-]+)/(?P<type>[\w-]+)/(?P<slug>[\w-]+)")


def _doc_fields() -> str:
    """The guide fields QUERY asks for, to ask the list search for the same ones."""
    i = QUERY.index("{", QUERY.index("userGeneratedDocumentBySlug"))
    j = QUERY.index("data {", i) + len("data {")
    depth, k = 1, j
    while depth:
        depth += {"{": 1, "}": -1}.get(QUERY[k], 0)
        k += 1
    f = QUERY[j:k - 1]
    # in the list search the guide's own data sits behind its type: data { ... on Poe2UserGeneratedDocumentData { ... } }
    def close(at):  # index just past the block that opens at f[at] == "{"
        depth, k = 1, at + 1
        while depth:
            depth += {"{": 1, "}": -1}.get(f[k], 0)
            k += 1
        return k
    i = f.index(" data {", close(f.index("{", f.index("tags {")))) + len(" data {")
    depth, k = 1, i
    while depth:
        depth += {"{": 1, "}": -1}.get(f[k], 0)
        k += 1
    f = f[:i] + " ... on Poe2UserGeneratedDocumentData {" + f[i:k - 1] + "} " + f[k - 1:]
    return f.replace(" content {", " content: contentV2 {", 1)  # the list calls the guide body contentV2


def _from_profile(user: str, typ: str, slug: str) -> tuple[str, dict | None]:
    """A profile link (/poe-2/profile/<user>/builds/<slug>) uses the guide's own slug, which the guide
    lookup doesn't take. Find the guide with the list search (by the profile name, then the slug's words)
    and return (public slug, None) for a featured guide, or (slug, guide data) for a personal one."""
    words = re.sub(r"^\d+-\d+-", "", slug).replace("-", " ")
    q = ("query Q($input: Poe2UserGeneratedDocumentsListInput!, $page: Poe2UserGeneratedDocumentsListPage!) { game: poe2 { documents { "
         "userGeneratedDocuments(input: $input, page: $page) { documents { featured { slug } " + _doc_fields() + " } } } } }")
    for name in (user, words, " ".join(words.split()[:3])):
        for d in _post(q, {"input": {"type": typ, "name": name}, "page": {"limit": 40}})["userGeneratedDocuments"].get("documents") or []:
            if d and d.get("slugifiedName") == slug:
                pub = (d.get("featured") or {}).get("slug")
                d.pop("featured", None)
                return (pub, None) if pub else (slug, d)
    raise ImportError_("Mobalytics couldn't find that guide. Open it on Mobalytics and copy the link again.")


def fetch(url: str) -> dict:
    """Download a Mobalytics PoE 2 guide as the same payload the bookmark makes."""
    import requests
    pm = PROFILE_RE.search(url or "")
    if pm:
        slug, doc = _from_profile(pm["user"], pm["type"], pm["slug"])
        if doc:  # a personal build: the list search already brought the whole guide
            return {"source": "mobalytics-poe2", "url": f"https://mobalytics.gg/poe-2/profile/{pm['user']}/{pm['type']}/{pm['slug']}",
                    "copied_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "doc": doc}
        url = f"https://mobalytics.gg/poe-2/{pm['type']}/{slug}"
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


CLASSES = {"druid", "duelist", "huntress", "mercenary", "monk", "ranger", "shadow", "sorceress", "warrior", "witch", "templar", "marauder"}


# ---------- finding guides ----------
# Only featured guides (verified and creator builds) have a public link like /poe-2/builds/<slug>;
# the link's slug is featured.slug, not slugifiedName.
_LIST = ("query Q($input: Poe2UserGeneratedDocumentsListInput!, $page: Poe2UserGeneratedDocumentsListPage!) { game: poe2 { documents { "
         "userGeneratedDocuments(input: $input, page: $page) { error pageInfo { total } documents { "
         "updatedAt author { name } featured { slug } favorites { favoritesCount } "
         "tags { data { groupSlug name slug } } data { ... on Poe2UserGeneratedDocumentData { name } } } } } } }")
_FAVS = ("query Q($input: Poe2UserGeneratedDocumentInputBySlug!) { game: poe2 { documents { "
         "userGeneratedDocumentBySlug(input: $input) { error data { favorites { favoritesCount } } } } } }")
SORTS = {"popular": "TOP", "trending": "TRENDING", "new": "NEW"}


def _post(query: str, variables: dict) -> dict:
    import requests
    try:
        body = requests.post(API, timeout=20, json={"query": query, "variables": variables}).json()
    except (requests.RequestException, ValueError) as e:
        raise ImportError_(f"Couldn't reach Mobalytics: {e}")
    if body.get("errors"):
        raise ImportError_("Mobalytics changed its search: " + body["errors"][0].get("message", "unknown error"))
    return body["data"]["game"]["documents"]


# Mobalytics' build filters: the tag group and the tag slugs it uses (as on mobalytics.gg/poe-2/builds)
BUILD_TYPES = {"starter": "starter-type", "endgame": "end-game-type", "speed": "speed-leveling-type"}
MODES = {"hc": "hc", "ssf": "SSF"}


def search(text: str = "", cls: str = "", sort: str = "popular", limit: int = 24, asc: str = "", btype: str = "",
           patch: str = "", mode: str = "") -> dict:
    """Featured Mobalytics guides matching a text and filters (class, ascendancy, build type, patch, mode),
    with their favourite counts. Filters in different groups all have to match."""
    inp = {"type": "builds", "sortBy": SORTS.get(sort, "TOP"), "featuredStatuses": ["FEATURED"], "documentStatus": ["PUBLISHED"]}
    if text.strip():
        inp["name"] = text.strip()[:80]
    slugify = lambda v: re.sub(r"[^a-z0-9]+", "-", v.strip().lower()).strip("-")
    tags = []
    if cls.strip():
        slug = slugify(cls)
        tags.append({"groupSlug": "ascendancy" if slug not in CLASSES else "class", "slug": slug})
    if asc.strip():
        tags.append({"groupSlug": "ascendancy", "slug": slugify(asc)})
    if btype in BUILD_TYPES:
        tags.append({"groupSlug": "build-type", "slug": BUILD_TYPES[btype]})
    if patch.strip():
        tags.append({"groupSlug": "patch", "slug": slugify(patch)})
    if mode in MODES:
        tags.append({"groupSlug": "hcssf", "slug": MODES[mode]})
    if tags:
        inp["tags"] = tags
    res = _post(_LIST, {"input": inp, "page": {"limit": max(1, min(limit, 48))}})["userGeneratedDocuments"]
    out = []
    for d in res.get("documents") or []:
        slug = (d.get("featured") or {}).get("slug")
        if not slug:
            continue
        tags = (d.get("tags") or {}).get("data") or []
        by = lambda grp: [t["name"] for t in tags if t.get("groupSlug") == grp]
        out.append({"name": (d.get("data") or {}).get("name") or slug_name(slug), "url": f"https://mobalytics.gg/poe-2/builds/{slug}",
                    "author": (d.get("author") or {}).get("name"), "favorites": (d.get("favorites") or {}).get("favoritesCount"),
                    "class": (by("class") or [None])[0], "ascendancy": (by("ascendancy") or [None])[0],
                    "types": by("build-type"), "patch": (by("patch") or [None])[0],
                    "verified": bool(by("vefified")), "updated_at": d.get("updatedAt")})
    return {"total": (res.get("pageInfo") or {}).get("total"), "guides": out}


def favorites(url: str) -> int | None:
    """How many people favourited a Mobalytics guide."""
    m = URL_RE.search(url or "")
    if not m:
        return None
    doc = _post(_FAVS, {"input": {"slug": m["slug"], "type": m["type"]}})["userGeneratedDocumentBySlug"]
    return ((doc.get("data") or {}).get("favorites") or {}).get("favoritesCount")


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


def _act_levels() -> dict:
    """Area levels per campaign act, used when a selector names levels but no act, and to split a selector
    for several acts. Acts 1 to 4 come from the area levels in zones.json (read from the game log); acts 5
    and 6 from poe2db's act pages (Act 5 areas 54 to 60, Act 6 areas 61 to 65, checked 2026-12-13; its
    act 4 table, 46 to 53, matches the game log). Each act runs up to the level where the next one starts."""
    lo_hi = {5: (54, 60), 6: (61, 65)}
    try:
        for a, zs in json.loads(ZONES.read_text(encoding="utf-8"))["acts"].items():
            lv = [z["area_level"] for z in zs if z.get("area_level")]
            if lv:
                lo_hi[int(a)] = (min(lv), max(lv))
    except (OSError, ValueError, KeyError):
        lo_hi.update({1: (1, 15), 2: (16, 31), 3: (33, 45), 4: (46, 53)})
    acts = sorted(lo_hi)
    return {a: (1 if i == 0 else lo_hi[a][0], lo_hi[acts[i + 1]][0] - 1 if i + 1 < len(acts) else lo_hi[a][1])
            for i, a in enumerate(acts)}


ACT_LEVELS = _act_levels()
_ACTS_RE = re.compile(r"\bacts?\s*(\d+)((?:\s*(?:,|&|and|-|–|to)\s*\d+)*)", re.I)
_RANGE_RE = re.compile(r"~?(\d+)\s*\+?\s*(?:-|–|~|to)\s*~?(\d+)\s*\+?")  # "22~40", "~40-50"
_ASHORT_RE = re.compile(r"\bA(\d{1,2})(?:\s*(?:-|–)\s*A?(\d{1,2}))?\b")  # "A1", "A4-6": short act names
_ENDGAME_RE = re.compile(r"\b(maps?|mapping|endgame|end game|atlas|pinnacle|t\d+|uber|day\s*\d|post[- ]campaign|"
                         r"campaign end|end of (?:the )?campaign|after (?:the )?campaign|early ?game|mid ?game|late ?game)\b", re.I)
_BEYOND_RE = re.compile(r"(?:\band|&)\s*beyond\b|\bonwards?\b|(?:-|–|to)\s*end ?game\b", re.I)
_LATER_RE = re.compile(r"\b(?:later|remaining|rest of the|final) acts?\b|\binterludes?\b", re.I)
_LEVELING_RE = re.compile(r"\b(level(?:l)?ing|campaign|league start)\b", re.I)
# selectors the app never follows on its own: shopping lists, old versions, twink and bonus setups
_SKIP_RE = re.compile(r"\b(buy ?list|legacy|ignore|outdated|old version|twink|bonus|deprecated|archived?)\b", re.I)


def variant_acts(title: str) -> list[int]:
    """The acts a selector title names: "Act 2, 3, 4", "Act 4 - 6", "ACT 5 & 6", "Guy's End of Act 3"."""
    m = _ACTS_RE.search(title or "")
    if not m:
        s = _ASHORT_RE.search(title or "")
        if not s:
            return []
        lo, hi = int(s[1]), int(s[2] or s[1])
        return [a for a in range(lo, hi + 1) if 1 <= a <= 10]
    out, prev, joint = [int(m[1])], int(m[1]), None
    for tok in re.findall(r"(,|&|and|-|–|to)|(\d+)", m[2]):
        if tok[0]:
            joint = tok[0]
        else:
            n = int(tok[1])
            out += list(range(prev + 1, n + 1)) if joint in ("-", "–", "to") else [n]
            prev = n
    return sorted({a for a in out if 1 <= a <= 10})


def variant_levels(title: str, notes: list[str]) -> list | None:
    """[low, high] character levels from a selector title ("ACT 1 (1-15)", "Level 1-13 (Act 1)", "lvl 6-14",
    "lvl 52+", "Level 75"), else from a "Level 15 - 30" line at the top of the selector's own text.
    high is None for an open end."""
    def read(text, need_word):
        text = _ASHORT_RE.sub(" ", _ACTS_RE.sub(" ", text or ""))  # "Act 4 - 6" and "A4-6" are acts, not levels
        text = re.sub(r"\b(?:t|tier)\s*\d+(?:\s*[-–]\s*\d+)?\+?", " ", text, flags=re.I)  # map tiers: "T15+", "T 1-10"
        if need_word and not re.search(r"\b(level|lvl|lv)\b", text, re.I):
            return None
        m = _RANGE_RE.search(text)
        if m:
            return [int(m[1]), int(m[2])]
        if not need_word:  # titles only: "41-Maps", "23+ Unarmed"
            m = re.search(r"(?<![\w.])(\d{1,2})\s*(?:\+|(?:-|–|to)\s*maps?\b)", text, re.I)
            if m and not re.search(r"\bday\s*" + m[1], text, re.I):
                return [int(m[1]), None]
        m = re.search(r"\b(?:levels?|lvl|lv)\.?\s*~?(\d+)\s*(\+)?", text, re.I)
        return [int(m[1]), None] if m else None
    return read(title, False) or next((r for ln in (notes or [])[:3] if (r := read(ln, True))), None)


def _acts_for_levels(lv) -> list[int]:
    """The acts a level range is mostly in: "lvl 15-30" is act 2, though level 15 is act 1's last."""
    lo, hi = lv[0], lv[1] if lv[1] is not None else ACT_LEVELS[max(ACT_LEVELS)][1]
    need = min(3, hi - lo + 1)
    out = [a for a, (alo, ahi) in ACT_LEVELS.items() if min(hi, ahi) - max(lo, alo) + 1 >= need]
    return out or [a for a, (alo, ahi) in ACT_LEVELS.items() if lo <= ahi and hi >= alo][:1]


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

    acts, seen_endgame = [], False
    values = (doc.get("data") or {}).get("buildVariants", {}).get("values", [])
    # which selectors name the campaign (an act, campaign levels, "Leveling"), so a selector that names
    # nothing ("Early", "BV Swap") can be placed by where it sits: after the campaign ones it's the endgame
    def _camp_info(v):
        t = titles.get(v.get("id"), {}).get("title") or ""
        tl = variant_levels(t, [])
        return bool(variant_acts(t)) or bool(tl and tl[0] < ACT_LEVELS[6][1] and not _ENDGAME_RE.search(t)) \
            or bool(_LEVELING_RE.search(t) and not _ENDGAME_RE.search(t))
    camp_at = [i for i, v in enumerate(values) if _camp_info(v)]
    # where each campaign selector starts, so "Level 22 Nova" ends where the next one ("Level 27 Nova") begins
    starts = set()
    for v in values:
        t = titles.get(v.get("id"), {}).get("title") or ""
        if variant_acts(t):
            starts.add(ACT_LEVELS.get(variant_acts(t)[0], (None,))[0])
        elif (tl := variant_levels(t, [])) and tl[0] <= ACT_LEVELS[6][1]:
            starts.add(tl[0])
    starts.discard(None)
    last_act = 0
    for i, v in enumerate(values):
        cv = titles.get(v.get("id"), {})
        title = cv.get("title") or f"Variant {i + 1}"
        notes = clean_lines(rich_text(((cv.get("description") or {}).get("value") or {}).get("root")))
        # which acts the selector is for: named in its title, else read from its levels. A selector for
        # maps or for levels past the campaign is the endgame, kept apart from the acts.
        lv, guess = variant_levels(title, notes), False
        covers = variant_acts(title)
        if covers and _BEYOND_RE.search(title):
            covers = list(range(covers[0], max(ACT_LEVELS) + 1))  # "ACT 4 & Beyond", "ACT 4 - Endgame"
        elif not covers and _LATER_RE.search(title) and last_act < max(ACT_LEVELS):
            covers = list(range(last_act + 1, max(ACT_LEVELS) + 1))  # "Later Acts", "Interludes"
        tl0 = variant_levels(title, [])
        if not covers and tl0 and tl0[1] is None and tl0[0] <= ACT_LEVELS[6][1]:
            nxt = [x for x in starts if x > tl0[0]]
            if nxt:
                lv = [tl0[0], min(nxt) - 1]
        # a selector after the maps one is a later endgame stage too ("Earlygame Maps", then "Autobomber Swap")
        # a title that names campaign levels ("Lvl 23-46") is a campaign stage, even after an "Endgame" selector
        title_lv = variant_levels(title, [])
        # "Level 23 - Maps" is a campaign stage; "Cyclone Early Endgame (Level 65 - 85)" isn't
        in_campaign = bool(title_lv and (title_lv[0] < ACT_LEVELS[6][1] or not _ENDGAME_RE.search(title)) and title_lv[0] <= ACT_LEVELS[6][1])
        skip = bool(_SKIP_RE.search(title))
        endgame = not covers and not in_campaign and (bool(_ENDGAME_RE.search(title)) or bool(lv and lv[0] > ACT_LEVELS[6][1]) or seen_endgame)
        if not covers and not in_campaign and not endgame and not lv:
            if _LEVELING_RE.search(title):
                covers = list(ACT_LEVELS)  # "Leveling", "Campaign Variant": the whole campaign
            elif not camp_at or i > camp_at[-1]:
                endgame = True  # "Early", "Day1", "BV Swap": after the campaign, or a guide with no campaign tabs
            else:
                skip = True  # a selector among the campaign ones that names nothing ("Live Version")
        seen_endgame = seen_endgame or (endgame and not skip)
        if covers and not variant_levels(title, []):
            # levels from the author's text only count when they fit the acts the title names:
            # "swap to traps at level 7" in an "Act 2" selector isn't act 2's levels
            alo, ahi = ACT_LEVELS.get(covers[0], (0, 99))
            if not (lv and alo - 3 <= lv[0] <= ahi):
                lv, guess = [alo, ACT_LEVELS.get(covers[-1], (0, ahi))[1]], True
        if not covers and not endgame and not skip:
            covers = _acts_for_levels(lv) if lv else [1]
            if not lv and covers[0] in ACT_LEVELS:
                lv, guess = list(ACT_LEVELS[covers[0]]), True
        act = covers[0] if covers else 0
        if covers and not endgame and not skip:
            last_act = max(last_act, covers[-1])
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
            # "Companion: {0}" is the site's template for a named companion
            a = {**a, "name": re.sub(r"\s*:?\s*\{\d+\}\s*$", "", a["name"]).strip() or a["name"]}
            slug_to_skill[a.get("gemSlug")] = a["name"]
            skills_art[a["name"]] = {"icon": icon_path(a.get("iconURL")), "gem_icon": icon_path(a.get("gemIconURL"))}
            sups = []
            for s in g.get("subSkills") or []:
                nm = gamedata.resolve(slug_name(s.get("gemSlug", "")), s.get("iconURL"), support=True)
                sups.append(nm)
                supports_art.setdefault(nm, icon_path(s.get("iconURL")))
            ws = g.get("weaponSet")
            gems.append({"skill": a["name"], "set": ws if ws in ("set1", "set2") else None,
                         "level": a.get("level"), "supports": sups})
        order = []
        for p in sg.get("priorityGems") or []:
            if p.get("gemType") == "SUPPORT":
                skill = slug_to_skill.get(p.get("parentActiveSkillGemSlug")) or slug_name(p.get("parentActiveSkillGemSlug") or "")
                pname = gamedata.resolve(p.get("name") or slug_name(p.get("gemSlug", "")), p.get("iconURL"), support=True)
                order.append(f"{pname} > {skill}")
                supports_art.setdefault(pname, icon_path(p.get("iconURL")))

        # weapon set 1 goes in equipment like any slot; sets 2 and 3 go in weapon_sets {"2": {"mainHand": ...}}
        eq, wsets = {}, {}
        for k, val in (v.get("equipment") or {}).items():
            if not val or k in ("priorityList", "chakras"):
                continue
            if any(f"set{n}" in val for n in (1, 2, 3)):
                if _item(val.get("set1")):
                    eq[k] = _item(val.get("set1"))
                for n in ("2", "3"):
                    if _item(val.get("set" + n)):
                        wsets.setdefault(n, {})[k] = _item(val.get("set" + n))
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
        if skip:
            covers, endgame = [], False
        acts.append({"act": act, "covers": covers, "endgame": endgame, "skip": skip, "order": i, "title": title,
                     "requirements": req, "ascendancy_order": asc_order, "level_range": lv, "level_guess": guess,
                     "has_text": bool(notes or any(wt.values())), "notes": notes, "gems": gems, "gem_order": order, "equipment": eq,
                     "weapon_sets": wsets, "tree": {"nodes": nodes, "named": named, "attribute_nodes": attrs} if nodes else None,
                     "skills_art": skills_art, "supports_art": supports_art, "sections": sections})

    if not acts:
        raise ImportError_("The guide data has no build variants.")
    acts, endgame, extra = pick_acts(acts)
    stats_from_items(acts, (endgame or {}).get("equipment") or {})
    return {
        "name": (doc.get("data") or {}).get("name") or doc.get("slugifiedName"),
        # the folder name: the link's own slug (what you pasted), else the guide's internal name
        "slug": (URL_RE.search(payload.get("url") or "") or {"slug": None})["slug"] or doc.get("slugifiedName") or "guide",
        "author": (doc.get("author") or {}).get("name"),
        "url": payload.get("url"),
        "updated_at": doc.get("updatedAt"),
        "class": tags.get("class"), "ascendancy": tags.get("ascendancy"),
        "acts": acts, "texts": texts, "endgame": endgame, "extra_variants": extra,
        "about": guide_sections.about(texts, strengths, weaknesses, list(known)),
        "loot_filter": (doc.get("data") or {}).get("lootFilter"),
        # every campaign quest reward on the page: the author's choice where there is one, and the fixed ones
        "quest_rewards": [{"act": _quest_act((q.get("quest") or {}).get("act")),
                           "interlude": "interlude" in ((q.get("quest") or {}).get("act") or "").lower(),
                           "quest": (q.get("quest") or {}).get("name"), "zone": (q.get("quest") or {}).get("area"),
                           "reward": (q.get("reward") or {}).get("name"), "effect": (q.get("reward") or {}).get("bakedDescription")}
                          for q in ((doc.get("data") or {}).get("questRewards") or {}).get("quests") or []],
    }


def _quest_act(text) -> int:
    """"Act 2" is 2. The interludes come after act 4, so their quests sort there."""
    if "interlude" in (text or "").lower():
        return 4
    return int(re.sub(r"\D", "", text or "0") or 0)


# Quests where you pick one of several rewards (the rest give a fixed reward), from the game. A quest
# whose reward has its own name ("Tabana's Pillar" gives "Halani's Pillar") is a choice too.
CHOICE_QUESTS = {"Medallion", "Venom Draught", "Great White One", "Tawhoa's Test", "Goddess of Justice",
                 "Tasalio's Test", "Ngamahu's Test", "Tribal Medicine", "Tabana's Pillar"}


# ---------- stat lists from the guide's example items ----------
# The equipment keys of each slot group the gear page uses, and the stat types in the order they matter,
# matched on the item's mod lines. Numbers are left out: the list says what to look for, not how much.
ITEM_GROUPS = [("Daggers (x2)", ("mainHand", "offHand"), "Weapon"), ("Rings and gloves", ("gloves", "leftRing", "rightRing"), "Rings and gloves"),
               ("Amulet", ("amulet",), "Amulet"), ("Boots", ("boots",), "Boots"),
               ("Helmet and body armour", ("helmet", "body"), "Helmet and body armour"), ("Belt", ("belt",), "Belt")]
STAT_TYPES = [
    ("Movement speed", r"movement speed"),
    ("Melee skill levels", r"level of all melee"),
    ("Trap skill levels", r"level of all trap"),
    ("Skill levels", r"to level of all"),
    ("Increased physical damage", r"increased physical damage"),
    ("Flat physical damage", r"adds .* physical damage"),
    ("Flat lightning damage", r"adds .* lightning damage"),
    ("Flat cold or fire damage", r"adds .* (cold|fire) damage"),
    ("Attack speed", r"attack speed"),
    ("Critical hit chance", r"critical"),
    ("Maximum life", r"maximum life"),
    ("Resistances", r"resistance"),
    ("Spirit", r"to spirit"),
    ("Evasion and energy shield", r"evasion|energy shield"),
    ("Attributes", r"strength|dexterity|intelligence|attributes"),
    ("Maximum mana", r"maximum mana"),
    ("Accuracy", r"accuracy"),
    ("Item rarity", r"rarity"),
]


# how an author writes each stat type in their own lists ("Flat Phys", "Life", "Resists")
AUTHOR_WORDS = {
    "Movement speed": r"movement|move speed", "Melee skill levels": r"melee skill", "Trap skill levels": r"trap skill",
    "Skill levels": r"skill levels?|level of all", "Increased physical damage": r"%\s*(increased )?phys|\bipd\b|increased phys",
    "Flat physical damage": r"flat phys|phys\w* damage to attacks|adds .*phys", "Flat lightning damage": r"lightning",
    "Flat cold or fire damage": r"\bcold\b|\bfire\b", "Attack speed": r"attack speed", "Critical hit chance": r"\bcrit",
    "Maximum life": r"\blife\b", "Resistances": r"resist", "Spirit": r"spirit",
    "Evasion and energy shield": r"evasion|energy shield|\bes\b", "Attributes": r"attribute|strength|dexterity|intelligence",
    "Maximum mana": r"\bmana\b", "Accuracy": r"accuracy", "Item rarity": r"rarity",
}


def _author_order(slots: list[dict], own: list[dict] = ()) -> list[str]:
    """The stat types in the order the author names them: first in this slot's own tips ("Movement speed
    on boots is ... mandatory"), then in the author's lists for the act's other slots."""
    out = []
    lines = [ln for sl in own for ln in (sl.get("stats") or []) + (sl.get("tips") or [])]
    lines += [ln for sl in slots if not sl.get("from_item") and sl not in own for ln in sl.get("stats") or []]
    for line in lines:
        for label, _ in STAT_TYPES:
            if label not in out and re.search(AUTHOR_WORDS[label], line, re.I):
                out.append(label)
    return out


def _stat_types(items: list[dict], weapon: bool) -> list[str]:
    lines = [m for it in items for m in it.get("mods") or []]
    if not weapon:  # an armour base's own defence ("Evasion Rating: 47") says which base type to pick
        lines += [st for it in items for st in it.get("stats") or [] if re.match(r"(evasion|energy shield|armour)", st, re.I)]
    out = []
    for label, pat in STAT_TYPES:
        if label not in out and any(re.search(pat, ln, re.I) for ln in lines):
            if label == "Skill levels" and any(x in out for x in ("Melee skill levels", "Trap skill levels")):
                continue
            out.append(label)
    return out


def stats_from_items(acts: list[dict], endgame_eq: dict) -> None:
    """A slot the author wrote no stat list for gets one from the act's example item: its stat types,
    most useful first, without numbers. With no item in the act, the guide's endgame item is a rough target.
    Such a list says where it comes from ("From the guide's Laced Boots"). The author's own list always wins."""
    for a in acts:
        gear = (a.get("sections") or {}).setdefault("gear", {"headline": "", "regex": "", "regex_notes": [], "slots": [], "dagger_bases": []})
        slots = gear.setdefault("slots", [])
        for group, keys, label in ITEM_GROUPS:
            mine = [x for x in slots if x.get("slot") == group]
            if any(x.get("stats") for x in mine):
                continue
            items, rough = [a["equipment"][k] for k in keys if (a.get("equipment") or {}).get(k)], False
            if not items:
                items, rough = [endgame_eq[k] for k in keys if endgame_eq.get(k)], True
            stats = _stat_types(items, group == "Daggers (x2)")
            if not stats:
                continue
            # what the author values elsewhere comes first; the fixed order breaks ties
            prefer = _author_order(slots, mine)
            stats.sort(key=lambda x: prefer.index(x) if x in prefer else len(prefer) + [l for l, _ in STAT_TYPES].index(x))
            names = ", ".join(dict.fromkeys(it["name"] for it in items if it.get("name")))
            note = (f"Rough target from the guide's endgame {names}" if rough else f"From the guide's {names}")
            if mine:
                mine[0].update(stats=stats, from_item=names, rough=rough, note=mine[0].get("note") or note)
            else:
                slots.append({"slot": group, "label": label, "note": note, "stats": stats, "tips": [], "from_item": names, "rough": rough})


def _split_levels(lv, covers, act):
    """This act's share of a selector's levels: "Level 14-51 (Act 2, 3, 4)" gives 14-32, 33-45, 46-51.
    The first act keeps the low end, the last the high end, and each split is where the next act starts.
    A split outside the range ("ACT 5 & 6 (50-60)") falls back to even shares."""
    lo, hi = lv[0], lv[1] if lv[1] is not None else ACT_LEVELS.get(covers[-1], (0, lv[0]))[1]
    cuts = []
    for i, a in enumerate(covers[:-1]):
        c = ACT_LEVELS.get(a, (0, None))[1]
        even = lo + round((hi - lo + 1) * (i + 1) / len(covers)) - 1
        cuts.append(c if c is not None and lo <= c < hi else even)
    bounds = [lo - 1] + cuts + [hi]
    i = covers.index(act)
    out = [bounds[i] + 1, bounds[i + 1]]
    if act == covers[-1] and lv[1] is None:
        out[1] = None
    return out


# Early stages first, then mid, then plain "Endgame", then late and uber ones.
def _stage_key(r):
    t = r["title"]
    rank = 0 if re.search(r"\bearly", t, re.I) and not re.search(r"\bearly[- /]*(?:to[- ]*)?mid", t, re.I) else \
        3 if re.search(r"\b(late|uber|min[- /]?max)", t, re.I) else 1 if re.search(r"\bmid", t, re.I) else 2
    return (rank, r["order"])


def carry_weapon_sets(recs: list[dict]) -> None:
    """A tab with no weapon set 2 or 3 keeps the one from the tab before it: campaign tabs by level, then
    the endgame stages. The carried set gets "same_as" with the tab it came from. Set 1 isn't touched."""
    camp = sorted((r for r in recs if not r["endgame"] and not r.get("skip")),
                  key=lambda r: ((r["level_range"] or [ACT_LEVELS.get((r["covers"] or [1])[0], (99,))[0]])[0], r["order"]))
    ends = sorted((r for r in recs if r["endgame"] and not r.get("skip")), key=_stage_key)
    last = {}  # set number -> (its items, the tab it's from)
    for r in camp + ends:
        ws = r.setdefault("weapon_sets", {})
        for n in ("2", "3"):
            if ws.get(n):
                last[n] = (ws[n], r["title"].strip())
            elif n in last:
                ws[n] = {**last[n][0], "same_as": last[n][1]}


def pick_acts(recs: list[dict]) -> tuple[list[dict], dict | None, list[dict]]:
    """One selector per campaign act, the endgame selector, and the selectors the app doesn't follow.

    A guide can have several selectors for one act: "Level 1-13 (Act 1)" next to "Guy's End of Act 1"
    (one player's character with no text), or "lvl 1-5" and "lvl 6-14". The act follows the one with the
    author's text, then the one with gems and a tree, then the later one on the page (the setup you end
    the act with). A part the chosen selector lacks (no tree, no gear) comes from another selector for the
    same act. A selector for several acts ("Level 14-51 (Act 2, 3, 4)") is used for each of them, with each
    act's own share of its levels; a placeholder with no gems keeps only its first act."""
    import copy
    stage_key = _stage_key
    carry_weapon_sets(recs)
    camp = [r for r in recs if not r["endgame"] and r["covers"]]
    if not camp:
        # a guide with no campaign tabs ("Early", "Midgame", "Endgame"): its earliest setup stands in for the campaign
        first = min((r for r in recs if r["gems"] and not r.get("skip")), key=stage_key, default=None)
        if first:
            first = dict(first, covers=list(ACT_LEVELS), endgame=False, level_range=[1, None], level_guess=True)
            camp = [first]
    for r in camp:
        if not r["gems"]:
            r["covers"] = r["covers"][:1]
    out, used = [], set()
    for act in sorted({a for r in camp for a in r["covers"]}):
        cands = [r for r in camp if act in r["covers"]]
        best = max(cands, key=lambda r: (r["has_text"], bool(r["gems"]), bool(r["tree"]), r["order"]))
        used.add(best["order"])
        a = copy.deepcopy(best)
        a["act"] = act
        for k in ("tree", "equipment"):
            if not a[k]:
                donor = next((r for r in sorted(cands, key=lambda r: -r["order"]) if r[k]), None)
                if donor:
                    a[k] = copy.deepcopy(donor[k])
                    a.setdefault("filled_from", {})[k] = donor["title"]
                    if k == "equipment":
                        a["weapon_sets"] = copy.deepcopy(donor.get("weapon_sets") or {})
                    if k == "tree" and not a["ascendancy_order"]:
                        a["ascendancy_order"] = list(donor["ascendancy_order"])
        if not a["ascendancy_order"]:  # the ascendancy picks from another selector for the act
            donor = next((r for r in sorted(cands, key=lambda r: -r["order"]) if r["ascendancy_order"]), None)
            if donor:
                a["ascendancy_order"] = list(donor["ascendancy_order"])
                a.setdefault("filled_from", {})["ascendancy"] = donor["title"]
        for r in cands:  # art from every selector of the act
            for nm, art in r["skills_art"].items():
                a["skills_art"].setdefault(nm, art)
            for nm, ic in r["supports_art"].items():
                a["supports_art"].setdefault(nm, ic)
        lv = best["level_range"]
        if len(best["covers"]) > 1 and lv:
            lv = _split_levels(lv, best["covers"], act)
        elif lv:
            own = [r["level_range"] for r in cands if len(r["covers"]) == 1 and r["level_range"] and not r.get("level_guess")] \
                or [r["level_range"] for r in cands if len(r["covers"]) == 1 and r["level_range"]]
            lv = [min(x[0] for x in own), None if any(x[1] is None for x in own) else max(x[1] for x in own)]
        a["level_range"] = lv
        if len(cands) > 1:
            # every selector for the act with its full setup, so the app can follow the one that fits
            # your level ("lvl 15-27" before "lvl 28-40") or the one you pick ("Level 1 - 22 (Maces)")
            a["stages"] = [{"title": r["title"].strip(), "level_range": r["level_range"], "used": r is best,
                            "skills": [g["skill"] for g in r["gems"]],
                            **({"gems": r["gems"], "equipment": r["equipment"], "weapon_sets": r.get("weapon_sets") or {}, "gem_order": r["gem_order"],
                                "requirements": r["requirements"], "notes": r["notes"],
                                "sections": r["sections"]} if r is not best else {})}
                           for r in sorted(cands, key=lambda r: ((r["level_range"] or [99])[0], r["order"]))]
        out.append(a)
    ends = [r for r in recs if r["endgame"] and not r.get("skip")]
    # the main endgame setup: the last endgame stage that has gems (not an empty "My Character" tab).
    with_gems = sorted([r for r in ends if r["gems"]], key=stage_key)
    endgame = copy.deepcopy((with_gems or ends)[-1]) if ends else None
    if endgame:
        used.add(endgame["order"])
    # every endgame stage in order ("Endgame", "Late Endgame"), each with its own setup
    stages = [copy.deepcopy(r) for r in ends if r["gems"]]
    # early stages first, late ones last, whatever order the author put the selectors in
    stages.sort(key=stage_key)
    used.update(r["order"] for r in stages)
    extra = [{"title": r["title"], "acts": r["covers"], "level_range": r["level_range"],
              "skills": [g["skill"] for g in r["gems"]]} for r in recs
             if r["order"] not in used and not any(r["order"] == c["order"] for c in camp)]
    for r in out + ([endgame] if endgame else []) + stages:
        for k in ("covers", "endgame", "order", "has_text", "level_guess", "skip"):
            r.pop(k, None)
    if endgame:
        endgame["stages"] = stages
    return out, endgame, extra


# ---------- comparing ----------
def _load(p: Path, default):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def diff(folder: Path, new: dict) -> dict:
    steps = _load(folder / "steps.json", None)
    tree = _load(folder / "tree.json", {"acts": []})
    assets = _load(folder / "assets.json", {"acts": []})
    if steps is None:
        e = new.get("endgame") or {}
        return {"new_guide": True, "name": new["name"], "acts": [{"act": a["act"], "title": a["title"], "gems": [g["skill"] for g in a["gems"]],
                "levels": a.get("level_range"), "tree_points": len(a["tree"]["nodes"]) if a["tree"] else 0} for a in new["acts"]],
                "endgame": {"title": e["title"], "gems": len(e.get("gems") or []),
                            "tree_points": len(e["tree"]["nodes"]) if e.get("tree") else 0} if e.get("gems") else None,
                "class": new.get("class"), "ascendancy": new.get("ascendancy")}
    old_acts = {a["act"]: a for a in steps["acts"]}
    old_tree = {a["act"]: a for a in tree["acts"]}
    old_eq = {a["act"]: a.get("equipment", {}) for a in assets.get("acts", [])}
    old_ws = {a["act"]: a.get("weapon_sets", {}) for a in assets.get("acts", [])}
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
        ows, nws = old_ws.get(a["act"], {}), a.get("weapon_sets") or {}
        ch["gear"] += [{"slot": f"{k} (weapon set {n})", "old": ((ows.get(n) or {}).get(k) or {}).get("name"), "new": ((nws.get(n) or {}).get(k) or {}).get("name")}
                       for n in sorted(set(ows) | set(nws)) for k in ("mainHand", "offHand")
                       if ((ows.get(n) or {}).get(k) or {}).get("name") != ((nws.get(n) or {}).get(k) or {}).get("name")]
        if o.get("notes") is None:
            ch["notes"] = {"baseline": True, "added": [], "removed": []}
        else:
            ch["notes"] = {"baseline": False, "added": [x for x in a["notes"] if x not in o["notes"]],
                           "removed": [x for x in o["notes"] if x not in a["notes"]]}
        # the author's rotation, priorities and gear focus for the act
        ch["sections"] = bool(a.get("sections")) and o.get("sections") != a.get("sections")
        # the act's levels and its other setups, when the app reads them differently now
        ch["levels"] = bool(a.get("level_range")) and o.get("level_range") != a.get("level_range")
        ch["stages"] = o.get("stages") != a.get("stages")
        ch["changed"] = bool(ch["skills_added"] or ch["skills_removed"] or ch["supports"] or ch["tree"]["added"]
                             or ch["tree"]["removed"] or ch["gear"] or ch["notes"]["added"] or ch["notes"]["removed"] or ch["new_act"]
                             or ch["sections"] or ch["levels"] or ch["stages"])
        out["acts"].append(ch)
    out["changed"] = (any(a["changed"] for a in out["acts"]) or out["updated"]["old"] != out["updated"]["new"]
                      or bool(new.get("about")) and steps.get("about") != new.get("about"))
    return out


# ---------- applying ----------
def _spirit_gems() -> set:
    try:
        return set(json.loads((Path(__file__).parent / "gem_tiers.json").read_text(encoding="utf-8")).get("spirit", {}))
    except (OSError, ValueError):
        return set()



def _auto_step(act: int, skill: str) -> dict:
    sid = f"a{act}-auto-" + re.sub(r"[^a-z0-9]+", "-", skill.lower()).strip("-")
    info = granted_by(skill)
    if info:  # an ascendancy skill: you take the node, there's no gem to cut
        return {"id": sid, "kind": "ascendancy", "gem": skill, "node": info["node"],
                "text": f"Take {info['node']} in your ascendancy to get {skill}", "short": f"Take {info['node']}"}
    src = gamedata.item_source(skill)
    if src:  # only an item gives it: no gem to cut
        what = gamedata.item_label(src)
        return {"id": sid, "kind": "gem", "gem": skill, "item": src["what"],
                "text": f"Equip {what} to get {skill}. The guide uses it from act {act}", "short": f"Equip {what}"}
    return {"id": sid, "kind": "gem", "gem": skill, "text": f"Get {skill}. The guide uses it from act {act}", "short": f"Get {skill}"}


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
        # a spirit gem keeps its hand-written spirit cost, else is marked from the game's gem list
        old_spirit = {x["skill"]: x.get("spirit") for x in cur.get("gems", [])}
        old_spirit = {x["skill"]: old_spirit.get(x["skill"]) or (True if x["skill"] in _spirit_gems() else None)
                      for x in a["gems"]}
        cur["title"] = a["title"]
        if a["level_range"]:
            cur["level_range"] = a["level_range"]
        cur["gems"] = [{k: v for k, v in {**x, "spirit": old_spirit.get(x["skill"])}.items() if v not in (None, [])} | {"supports": x["supports"]}
                       for x in a["gems"]]
        cur["notes"] = a["notes"]
        for k in ("stages", "filled_from"):  # the act's other selectors, and parts taken from them
            if a.get(k):
                cur[k] = a[k]
            else:
                cur.pop(k, None)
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
        if a.get("weapon_sets"):
            aa["weapon_sets"] = a["weapon_sets"]
        else:
            aa.pop("weapon_sets", None)
        aacts[a["act"]] = aa
        for name, art in a["skills_art"].items():
            cur_art = assets["skills"].setdefault(name, {})
            for k, v in art.items():
                if v and not cur_art.get(k):
                    cur_art[k] = v
        for name, icon in a["supports_art"].items():
            if name and icon and not assets["supports"].get(name):
                assets["supports"][name] = icon

    # the endgame selector ("Early Map", "Level 75") and the selectors no act follows
    e = new.get("endgame")
    if e and (e.get("gems") or e.get("tree")):
        steps["endgame"] = {"title": e["title"], "level_range": e["level_range"], "notes": e["notes"],
                            "gems": e["gems"], "ascendancy_order": e["ascendancy_order"],
                            "sections": e.get("sections") or {},
                            # each endgame stage, for the Skills page's endgame tabs
                            "stages": [{"title": x["title"], "level_range": x["level_range"], "notes": x["notes"],
                                        "gems": x["gems"], "sections": x.get("sections") or {}}
                                       for x in e.get("stages") or [e]]}
        tree["endgame"] = ({"nodes": e["tree"]["nodes"], "named": {str(k): v for k, v in e["tree"]["named"].items()},
                            "attribute_nodes": {str(k): v for k, v in e["tree"]["attribute_nodes"].items()},
                            "ascendancy": list(e["ascendancy_order"])} if e.get("tree") else None)
        assets["endgame"] = {"equipment": e["equipment"], **({"weapon_sets": e["weapon_sets"]} if e.get("weapon_sets") else {}),
                             # each endgame stage's gear, in the same order as steps' endgame stages
                             "stages": [{"title": x["title"], "equipment": x.get("equipment") or {}, "weapon_sets": x.get("weapon_sets") or {}}
                                        for x in e.get("stages") or [e]]}
        for name, art in e["skills_art"].items():
            cur_art = assets["skills"].setdefault(name, {})
            for k, v in art.items():
                if v and not cur_art.get(k):
                    cur_art[k] = v
        for name, icon in e["supports_art"].items():
            if name and icon and not assets["supports"].get(name):
                assets["supports"][name] = icon
    else:
        steps.pop("endgame", None)
        tree.pop("endgame", None)
        assets.pop("endgame", None)
    if new.get("extra_variants"):
        steps["extra_variants"] = new["extra_variants"]
    else:
        steps.pop("extra_variants", None)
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
            choice = q["quest"] in CHOICE_QUESTS or q["reward"] not in (None, q["quest"])
            row = old.get(q["quest"], {"act": q["act"], "zone": q["zone"], "quest": q["quest"], "free": not choice,
                                       **({"interlude": True} if q.get("interlude") else {})})
            pick = q["effect"] if q["reward"] in (None, q["quest"]) else f'{q["reward"]}: {q["effect"]}'
            rows.append({**row, "pick": row.get("pick") if row.get("pick") and not row.get("free") else pick})
        rows += [q for name, q in old.items() if name not in {r["quest"] for r in rows}]
        steps["quest_rewards"] = sorted(rows, key=lambda q: q["act"])
    # the newest act that has them sets the guide-wide regex and dagger path the gear page shows
    path = []
    for a in sorted(new["acts"], key=lambda x: x["act"]):
        if (a.get("sections") or {}).get("draft"):  # the author's placeholder act isn't a decision
            continue
        gear = (a.get("sections") or {}).get("gear") or {}
        if gear.get("regex"):
            steps["vendor_regex"] = gear["regex"]
        if gear.get("dagger_bases"):
            # acts can each give part of the path ("Glass Shank @ level 1, ..." in act 1, "Skinning Knife @
            # level 16, ..." from act 2), and a later act can leave out a base it hasn't decided ("new tbd weapon
            # @ level 46"): every act's bases add up, a later act's base wins at the same level
            by_level = {b["level"]: b for b in path}
            by_level.update({b["level"]: b for b in gear["dagger_bases"]})
            path = [by_level[k] for k in sorted(by_level)]
    if path:
        steps["dagger_bases"] = path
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
    # an "act 7" or later from an older reading of the guide is gone: the campaign has six acts
    now = {a["act"] for a in new["acts"]}
    keep = lambda k: k <= max(ACT_LEVELS) or k in now
    steps["acts"] = [acts[k] for k in sorted(acts) if keep(k)]
    tree["acts"] = [tacts[k] for k in sorted(tacts) if keep(k)]
    assets["acts"] = [aacts[k] for k in sorted(aacts) if keep(k)]
    for p, data in (("steps.json", steps), ("tree.json", tree), ("assets.json", assets)):
        (folder / p).write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    (folder / "source.json").write_text(json.dumps(payload), encoding="utf-8")
    if payload.get("source") == "mobalytics-poe2":
        write_raw(folder, payload["doc"], new)


def write_raw(folder: Path, doc: dict, new: dict | None = None) -> list[str]:
    """A raw copy of the guide per selector, before any reading: raw/full.json, raw/act<N>.json for the
    selector each act follows, raw/endgame.json, and raw/other-<n>.json for selectors no act follows.
    Each file has {title, variant_id, acts, level_range, act_text, widgets [{type, text}], build_data}."""
    raw = folder / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    (raw / "full.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    cv = next((c for c in doc.get("content", []) if (c.get("__typename") or "").startswith("NgfDocumentCmWidgetContentVariants")), None)
    if not cv:
        return ["full.json"]
    by = {c.get("id"): c for c in doc["content"] if c.get("id")}
    vals = {v["id"]: v for v in (doc.get("data") or {}).get("buildVariants", {}).get("values", [])}
    new = new or {}
    follows = {}  # selector title -> acts that follow it
    for a in new.get("acts", []):
        follows.setdefault(a["title"], []).append(a["act"])
    end_title = (new.get("endgame") or {}).get("title")
    for old in raw.glob("*.json"):
        if old.name != "full.json":
            old.unlink()
    written, n_other = ["full.json"], 0
    for v in cv["data"]["childrenVariants"]:
        notes = clean_lines(rich_text(((v.get("description") or {}).get("value") or {}).get("root")))
        acts = follows.get(v["title"], [])
        if acts:
            name = f"act{acts[0]}.json"
        elif v["title"] == end_title:
            name = "endgame.json"
        else:
            n_other += 1
            name = f"other-{n_other}.json"
        out = {"title": v["title"], "variant_id": v["id"], "acts": acts, "level_range": variant_levels(v["title"], notes),
               "act_text": notes,
               "widgets": [{"type": by[w]["__typename"], "text": _desc(by[w].get("data") or {})}
                           for w in v.get("childrenIds") or [] if w in by],
               "build_data": vals.get(v["id"])}
        (raw / name).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
        written.append(f"{name}  {v['title']}")
    return written
