"""The game data that ships with the app: every skill gem, spirit gem, support and item skill.

Built by tools/make_game_data.py (from Path of Building's data) and tools/make_gem_icons.py.
The app looks here first and only uses the game read for what you actually own."""
import json
import re
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).parent
DATA = HERE / "game_data.json"
ICONS = HERE / "skill_icons.json"


def _read(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


@lru_cache(maxsize=1)
def data() -> dict:
    return _read(DATA)


@lru_cache(maxsize=1)
def _by_lower() -> dict:
    return {k.lower(): k for k in data().get("skills", {})}


@lru_cache(maxsize=1)
def _icons() -> dict:
    return {k.lower(): v for k, v in _read(ICONS).items()}


def name_of(name: str) -> str | None:
    """The data's own spelling of a skill name, any case."""
    return _by_lower().get((name or "").strip().lower())


@lru_cache(maxsize=1)
def _support_by_id() -> dict:
    return {v["id"]: k for k, v in data().get("skills", {}).items() if v.get("kind") == "support" and v.get("id")}


def support_by_path(path: str) -> str | None:
    """A support gem's name from its item path, as the data spells it: the game shows SupportGemChain
    as "Chain", the data and guides call it "Chain I"."""
    return _support_by_id().get((path or "").split("?")[0])


def known_name(name: str) -> str:
    """A skill name from the game as the data spells it. A weapon-specific variant the data doesn't list
    ("Parry Sword Two Hand", from the id ParrySwordTwoHand) falls back to its longest known start ("Parry")."""
    if not name:
        return name
    exact = name_of(name)
    if exact:
        return exact
    # a support the game shows without its tier ("Chain") is tier I in the data
    tier1 = name_of(name + " I")
    if tier1:
        return tier1
    if ":" in name and name_of(name.split(":")[0]):  # "Companion: Wolf" is the Companion gem
        return name_of(name.split(":")[0])
    words = name.split()
    for n in range(len(words) - 1, 0, -1):
        hit = name_of(" ".join(words[:n]))
        if hit:
            return hit
    return name


_ROMAN = {"1": "i", "2": "ii", "3": "iii", "4": "iv", "5": "v"}


def _key(name: str) -> str:
    """A spelling-proof key: "Uruks Smelting" and "Uruk's Smelting", "Unleash 2" and "Unleash II" match."""
    words = re.sub(r"[^a-z0-9 ]", "", (name or "").lower()).split()
    if words and words[-1] in _ROMAN:
        words[-1] = _ROMAN[words[-1]]
    return "".join(words)


@lru_cache(maxsize=1)
def _by_key() -> dict:
    return {_key(k): k for k in data().get("skills", {})}


@lru_cache(maxsize=1)
def _by_icon() -> dict:
    out = {}
    for k, v in _read(ICONS).items():
        out.setdefault(v.rsplit("/", 1)[-1].lower(), []).append(k)
    return out


def resolve(name: str, icon_url: str | None = None, support: bool = False) -> str:
    """A gem name from a guide site as the game spells it: apostrophes and case put back ("Uruks Smelting"
    is "Uruk's Smelting"), numbers as numerals, no numeral as tier I ("Mark For Death" is "Mark for Death I").
    Falls back to the gem whose icon matches, then to the name as given. support=True only matches supports."""
    if not name:
        return name
    ok = lambda n: n and (not support or (data()["skills"].get(n) or {}).get("kind") == "support")
    hit = name_of(name) or _by_key().get(_key(name))
    if ok(hit):
        return hit
    k = _key(name)
    tier = re.search(r" (I|II|III|IV|V|[1-5])$", name.strip(), re.I)
    if tier:
        base = _by_key().get(re.sub(r"(iv|v|i{1,3})$", "", k))  # "Remnant Potency I" when the data has no tier I
        if ok(base):
            return base
    else:
        for t in ("i", "ii", "iii", "iv", "v"):
            hit = _by_key().get(k + t)
            if ok(hit):
                return hit
    if icon_url:
        same = [n for n in _by_icon().get(icon_url.rsplit("/", 1)[-1].split("?")[0].lower(), []) if ok(n)]
        if len(same) == 1:
            return same[0]
    loose = _by_key().get(k)  # "Snipers Mark" is a skill the site lists among supports
    if loose:
        return loose
    words = name.split()
    if words and words[-1] in _ROMAN:
        words[-1] = _ROMAN[words[-1]].upper()
    return " ".join(words)


def skill(name: str) -> dict | None:
    """The bundled entry for a skill or support: kind, type, tags, attrs, levels, desc."""
    n = name_of(name)
    return data()["skills"][n] if n else None


def icon(name: str) -> str | None:
    """The skill's art path ("Art/2DArt/SkillIcons/X.webp"). web/data/icons has a copy of each."""
    return _icons().get((name or "").strip().lower()) or (skill(name) or {}).get("icon") or None


def items_for(name: str) -> list[str]:
    """Items that grant this skill, base types first ("Basket Trap", "Clay Trap", ...)."""
    n = name_of(name) or name
    return list(data().get("granted_by_item", {}).get(n, []))


def item(name: str) -> dict | None:
    return data().get("items", {}).get(name)


def _item_class(items: list[str]) -> str:
    """"Trap" when every item granting the skill is a trap base, else ""."""
    cls = {(item(i) or {}).get("class") for i in items}
    kinds = {(item(i) or {}).get("kind") for i in items}
    return next(iter(cls)) if len(cls) == 1 and kinds == {"base"} and None not in cls else ""


def item_source(name: str) -> dict | None:
    """{"what": "Urn Trap", "items": [...]} for a skill no gem gives, only an item.

    A few items give "Urn Trap", the first one. Many bases of one kind give "Trap", so the page can say "a trap"."""
    s = skill(name)
    if s and s.get("kind") != "granted":
        return None  # a gem exists, so the gem is the way to get it
    items = items_for(name)
    if not items:
        return None
    cls = _item_class(items) if len(items) >= 4 else ""  # every trap base: just "a trap"
    return {"what": cls or items[0], "items": items, "class": bool(cls)}


def article(word: str) -> str:
    return ("an " if word[:1].lower() in "aeiou" else "a ") + word


def item_label(src: dict) -> str:
    """"an Urn Trap or Amphora Trap", "an Ashen Staff" or "a trap"."""
    w = src["what"]
    if src.get("class"):
        return article(w.lower())
    return article(w) + (f" or {src['items'][1]}" if len(src["items"]) == 2 else "")


def is_spirit(name: str) -> bool:
    return (skill(name) or {}).get("kind") == "spirit"


def ascendancy(name: str) -> dict | None:
    """{node, ascendancy} from the bundled data, for when the tree data doesn't have it."""
    return data().get("ascendancy", {}).get(name_of(name) or name)


def step_text(skill: str, text: str) -> str:
    """An old guide step's "Get Shrapnel Trap. ..." becomes "Equip a trap to get Shrapnel Trap. ..."."""
    src = item_source(skill) if text.startswith(f"Get {skill}") else None
    return f"Equip {item_label(src)} to get {skill}" + text[len(f"Get {skill}"):] if src else text
