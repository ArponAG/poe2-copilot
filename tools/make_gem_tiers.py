"""Saves each gem's tier to poe2helper/gem_tiers.json, from poe2db's gem lists.

An Uncut Skill Gem (Level N) cuts a skill gem of tier N or lower, and the same for supports.
The helper uses this to say which guide gem your uncut gems can become. Run it after a patch:

    python tools/make_gem_tiers.py
"""

import json
import re
from pathlib import Path

import requests

PAGES = {"skill": "https://poe2db.tw/us/Skill_Gems", "support": "https://poe2db.tw/us/Support_Gems",
         "spirit": "https://poe2db.tw/us/Spirit_Gems"}
OUT = Path(__file__).resolve().parent.parent / "poe2helper" / "gem_tiers.json"


def parse(html: str) -> dict[str, int]:
    out = {}
    for name, tier in re.findall(r'class="(?:gemitem|gem_red|gem_green|gem_blue|gem_white)"[^>]*>([^<]+)</a>\s*\((\d{1,2})\)', html):
        name = name.strip().replace("&#39;", "'").replace("&amp;", "&")
        out.setdefault(name, int(tier))
    return out


def main():
    data = {}
    for kind, url in PAGES.items():
        r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
        r.raise_for_status()
        data[kind] = parse(r.text)
        print(f"{kind}: {len(data[kind])} gems")
    OUT.write_text(json.dumps(data, indent=1, sort_keys=True), encoding="utf-8")
    print("saved", OUT)


if __name__ == "__main__":
    main()
