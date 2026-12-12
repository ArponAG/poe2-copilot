"""Saves gem and ascendancy lookups to poe2helper/gem_ids.json, for importing builds from planners.

- gems: game id ("Metadata/Items/Gems/SkillGemBoneshatter") -> name and kind, from Path of
  Building's Gems.lua. Planners like Maxroll list gems by game id.
- icons: gem name -> game art path, from poe2db's gem lists. The app loads these the same way
  it loads Mobalytics icons.
- ascendancies: id ("Warrior1") -> name ("Titan"), from Path of Building's tree data.

Run it after a patch:

    python tools/make_gem_ids.py
"""

import json
import re
import urllib.request
from pathlib import Path

POB = "https://raw.githubusercontent.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/dev/src"
GEMS_LUA = POB + "/Data/Gems.lua"
TREE_LUA = POB + "/TreeData/1_0/tree.lua"
POE2DB = ["https://poe2db.tw/us/Skill_Gems", "https://poe2db.tw/us/Support_Gems", "https://poe2db.tw/us/Spirit_Gems"]
OUT = Path(__file__).resolve().parent.parent / "poe2helper" / "gem_ids.json"


def get(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (poe2-copilot)"})
    return urllib.request.urlopen(req, timeout=60).read().decode("utf-8")


def main():
    gems = {}
    # each entry: ["key"] = { name = "...", ... gameId = "...", ... }
    for block in re.split(r'\n\t\["', get(GEMS_LUA))[1:]:
        name = re.search(r'\bname = "([^"]+)"', block)
        game = re.search(r'\bgameId = "([^"]+)"', block)
        if name and game:
            kind = "support" if re.search(r"\bsupport = true", block) else "skill"
            gems.setdefault(game[1], {"name": name[1], "kind": kind})

    icons = {}
    for url in POE2DB:
        rows = re.findall(r'href="/us/([^"]+)"><img[^>]*src="https://cdn\.poe2db\.tw/image/([^"]+)"[^>]*/></a><td><a[^>]*href="/us/\1">([^<]+)</a>', get(url))
        for _, art, name in rows:
            icons.setdefault(name.strip(), art)

    ascendancies = dict(re.findall(r'internalId="(\w+)",\s*name="([^"]+)"', get(TREE_LUA)))

    OUT.write_text(json.dumps({"gems": gems, "icons": icons, "ascendancies": ascendancies}, indent=0, sort_keys=True), encoding="utf-8")
    print(f"{len(gems)} gems, {len(icons)} icons, {len(ascendancies)} ascendancies saved to {OUT}")


if __name__ == "__main__":
    main()
