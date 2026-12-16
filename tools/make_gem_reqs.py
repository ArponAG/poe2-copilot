"""Saves what each skill gem needs to poe2helper/gem_reqs.json: the character level for each gem level,
and the attribute weights the strength, dexterity and intelligence needs come from.

From Path of Building's PoE 2 data (Data/Gems.lua for weights, Data/Skills/*.lua for level requirements).
Support gems need nothing in PoE 2, so they're left out. Run it after a patch:

    python tools/make_gem_reqs.py
"""

import json
import re
import urllib.request
from collections import Counter
from pathlib import Path

POB = "https://raw.githubusercontent.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/dev/src/Data"
SKILL_FILES = ["act_dex.lua", "act_int.lua", "act_str.lua", "other.lua"]
OUT = Path(__file__).resolve().parent.parent / "poe2helper" / "gem_reqs.json"


def get(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "poe2-copilot"})
    return urllib.request.urlopen(req, timeout=60).read().decode("utf-8")


def main():
    # level requirements per granted skill
    levels = {}
    for f in SKILL_FILES:
        text = get(f"{POB}/Skills/{f}")
        for m in re.finditer(r'skills\["(\w+)"\] = \{(.*?)\n\}', text, re.S):
            body = m.group(2)
            j = body.find("levels = {")
            req = [int(x) for x in re.findall(r"\[\d+\] = \{ levelRequirement = (\d+)", body[j:])] if j >= 0 else []
            if req:
                levels[m.group(1)] = req
    common = Counter(tuple(v[:20]) for v in levels.values() if len(v) >= 20).most_common(1)[0][0]

    gems = {}
    text = get(f"{POB}/Gems.lua")
    for m in re.finditer(r'\["Metadata/Items/Gems?/(\w+)"\] = \{(.*?)\n\t\}', text, re.S):
        body = m.group(2)
        if m.group(1).startswith("SupportGem"):
            continue
        name = re.search(r'name = "([^"]+)"', body)
        eff = re.search(r'grantedEffectId = "(\w+)"', body)
        if not name:
            continue
        w = {k: int(re.search(rf"req{k.capitalize()} = (\d+)", body).group(1)) if re.search(rf"req{k.capitalize()} = (\d+)", body) else 0
             for k in ("str", "dex", "int")}
        row = {k: v for k, v in w.items() if v}
        req = levels.get(eff.group(1)) if eff else None
        if req and tuple(req[:20]) != common:
            row["levels"] = req[:20]
        gems.setdefault(name.group(1), row)

    OUT.write_text(json.dumps({"level_req": list(common), "gems": dict(sorted(gems.items()))}, indent=0), encoding="utf-8")
    print(f"{len(gems)} gems, level table {list(common)}")


if __name__ == "__main__":
    main()
