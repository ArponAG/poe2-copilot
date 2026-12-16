"""Bundles a small icon for every skill, spirit, support and item-granted skill to web/data/icons/, and
saves the name -> icon index to poe2helper/skill_icons.json, so the app never has to download them.

Names come from poe2helper/game_data.json ("skills") if it exists, else from gem_ids.json. Art paths
come from gem_ids.json first. For the rest, the skill's page on poe2db.tw shows its icon, and the
file name is turned into the same "Art/2DArt/SkillIcons/X.webp" form. Images are downloaded from the
Mobalytics CDN (poe2db's CDN as a backup) and shrunk to 64x64 webp. Files already there are skipped.

Icons are game art (c) Grinding Gear Games, found through poe2db.tw and served from the Mobalytics CDN.
Needs Pillow: run with a Python that has it (the system python, not the .venv). Run it after a patch:

    python tools/make_gem_icons.py [--force]
"""

import argparse
import io
import json
import re
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
GAME_DATA = ROOT / "poe2helper" / "game_data.json"
GEM_IDS = ROOT / "poe2helper" / "gem_ids.json"
OUT_INDEX = ROOT / "poe2helper" / "skill_icons.json"
OUT_DIR = ROOT / "web" / "data" / "icons"
PAGES = Path(tempfile.gettempdir()) / "poe2-copilot-poe2db"  # cached poe2db pages
MOBALYTICS = "https://cdn.mobalytics.gg/assets/poe-2/images/game/"
POE2DB = "https://poe2db.tw/us/"
POE2DB_CDN = "https://cdn.poe2db.tw/image/"
UA = "Mozilla/5.0 (poe2-copilot)"
SIZE = 64
# only used when game_data.json doesn't exist yet, to check the poe2db lookup
EXTRA_NAMES = ["Shrapnel Trap", "Release Toxins", "Firebolt", "Ember Fusillade", "Mirror of Refraction",
               "Sigil of Power", "Bloodstalker"]


def fetch(url: str) -> bytes | None:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        return urllib.request.urlopen(req, timeout=30).read()
    except (urllib.error.URLError, TimeoutError, ConnectionError):
        return None


def is_image(body: bytes | None) -> bool:
    if not body:
        return False
    try:
        Image.open(io.BytesIO(body)).verify()
        return True
    except Exception:
        return False


def page_for(name: str) -> str:
    """The poe2db page for a name, from cache or the site. Empty string if there is none."""
    PAGES.mkdir(parents=True, exist_ok=True)
    for slug in dict.fromkeys([name.replace(" ", "_"), name.replace("'", "").replace(" ", "_")]):
        cached = PAGES / (re.sub(r"[^\w.-]", "_", slug) + ".html")
        if not cached.exists():
            time.sleep(0.6)
            body = fetch(POE2DB + urllib.parse.quote(slug, safe="_'"))
            cached.write_bytes(body or b"")  # an empty file means "no such page"
        html = cached.read_text(encoding="utf-8", errors="replace")
        if html:
            return html
    return ""


def art_from_page(html: str) -> tuple[str, str] | None:
    """Returns (art path, poe2db cdn path) from a skill page, or None.

    The page shows the icon as .../art/2dart/skillicons/4k/<lowercase>.webp (support gems have a
    support/ folder in there). The mixed-case file name is the gem item art name without "SkillGem"
    or "SupportGem", when the lowercase forms match.
    """
    plain = re.search(r'class="gemSkill" src="https://cdn\.poe2db\.tw/image/(Art/[^"]+)"', html)
    if plain:  # some pages already give the mixed-case path (buff icons, for one)
        return plain[1], plain[1]
    m = re.search(r'src="https://cdn\.poe2db\.tw/image/(art/2dart/skillicons/(?:support/)?4k/[^"]+)"', html)
    if not m:
        return None
    low = m.group(1)
    folder = "Support/" if "/support/" in low else ""
    stem = low.rsplit("/", 1)[-1].removesuffix(".webp")
    og = re.search(r'og:image" content="https://cdn\.poe2db\.tw/image/Art/2DItems/Gems/[^"]*?/?([^/"]+?)(?:Skill|Support)?Gem\.webp', html)
    name = og[1] if og and og[1].lower() in (stem, stem.removesuffix("support")) else stem
    if folder and stem.endswith("support") and not name.lower().endswith("support"):
        name += "Support"
    return f"Art/2DArt/SkillIcons/{folder}{name}.webp", low


def download(art: str, backup: str | None) -> bytes | None:
    for url in (MOBALYTICS + art, POE2DB_CDN + art, POE2DB_CDN + backup if backup else None):
        if url:
            body = fetch(url)
            if is_image(body):
                return body
    return None


def shrink(body: bytes, dest: Path):
    img = Image.open(io.BytesIO(body)).convert("RGBA")
    img.thumbnail((SIZE, SIZE), Image.LANCZOS)
    dest.parent.mkdir(parents=True, exist_ok=True)
    img.save(dest, "WEBP", quality=80, method=6)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="redo icons that are already saved")
    force = ap.parse_args().force

    ids = json.loads(GEM_IDS.read_text(encoding="utf-8"))
    if GAME_DATA.exists():
        names = sorted(json.loads(GAME_DATA.read_text(encoding="utf-8"))["skills"])
        print(f"{len(names)} names from game_data.json")
    else:
        names = sorted({g["name"] for g in ids["gems"].values()} | set(EXTRA_NAMES))
        print(f"{len(names)} names from gem_ids.json (no game_data.json yet)")

    index, missing, looked_up = {}, [], []
    done = {}  # art path -> True/False, so shared icons download once
    for i, name in enumerate(names, 1):
        art, backup = ids["icons"].get(name), None
        if not art:
            found = art_from_page(page_for(name))
            if found:
                art, backup = found
                looked_up.append(name)
        if not art:
            missing.append(name)
            continue
        dest = OUT_DIR / art
        if art not in done:
            if dest.exists() and not force:
                done[art] = True
            else:
                body = download(art, backup)
                if body:
                    shrink(body, dest)
                done[art] = bool(body)
        if done[art]:
            index[name] = art
        else:
            missing.append(name)
        if i % 200 == 0:
            print(f"  {i}/{len(names)}")

    OUT_INDEX.write_text(json.dumps(dict(sorted(index.items())), indent=0, ensure_ascii=False), encoding="utf-8")
    size = sum(f.stat().st_size for f in OUT_DIR.rglob("*") if f.is_file())
    print(f"covered {len(index)}, missing {len(missing)}, {len(done)} icon files, {size / 1e6:.2f} MB in {OUT_DIR}")
    print(f"found through poe2db pages: {len(looked_up)}")
    if missing:
        print("missing:", ", ".join(missing))


if __name__ == "__main__":
    main()
