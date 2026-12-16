"""Make the passive tree art in web/data/tree/ (node icons, class and ascendancy art, the centre ring) from Path of Building PoE2.

    python tools/make_tree_art.py path/to/TreeData/1_0

The folder needs tree.lua. The sprite sheets are read from the same folder, and
any that are missing get downloaded from the PoB PoE2 repo into it. Needs Pillow
and requests.

The art comes from Path of Building Community's PoE2 repo (the code is MIT, the
art itself belongs to Grinding Gear Games).
"""

import sys
from pathlib import Path

import requests
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
from make_tree_data import Parser

RAW = "https://raw.githubusercontent.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/dev/src/TreeData"
OUT = Path(__file__).parent.parent / "web" / "data" / "tree"
ICONS = OUT / "icons"
CLASS_SIZE = 640
FRAME_SIZE = 800


def get_sheet(folder, name):
    path = folder / name
    if not path.exists():
        print(f"downloading {name}")
        r = requests.get(f"{RAW}/{folder.name}/{name}", timeout=60)
        r.raise_for_status()
        path.write_bytes(r.content)
    return Image.open(path).convert("RGBA")


def save(sheet, key, box, size):
    x, y, w, h = (int(box[k]) for k in ("x", "y", "w", "h"))
    img = sheet.crop((x, y, x + w, y + h)).resize((size, size), Image.LANCZOS)
    path = OUT / (key.replace(":", "_") + ".webp")
    img.save(path, "WEBP", quality=72, method=6)
    return path


def save_icons(sheet, sprites):
    total, biggest = 0, 0
    for key, box in sprites.items():
        rel = key[len("Art/2DArt/SkillIcons/"):] if key.startswith("Art/2DArt/SkillIcons/") else key.removeprefix("Art/")
        path = ICONS / Path(rel.replace(" ", "_")).with_suffix(".webp")  # no spaces, the web server serves paths as they are
        path.parent.mkdir(parents=True, exist_ok=True)
        x, y, w, h = (int(box[k]) for k in ("x", "y", "w", "h"))
        sheet.crop((x, y, x + w, y + h)).save(path, "WEBP", quality=85, method=6)
        size = path.stat().st_size
        total += size
        biggest = max(biggest, size)
    print(f"{len(sprites)} icons  {total / 1024:.1f} KB total, largest {biggest / 1024:.1f} KB")


def main():
    folder = Path(sys.argv[1])
    text = (folder / "tree.lua").read_text(encoding="utf-8")
    text = text[text.index("return") + len("return"):]
    tree = Parser(text).value()
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = []
    for sheet_name, sprites in tree["spriteCoords"].items():
        if sheet_name.startswith("background-") and sheet_name.endswith(".webp"):
            jobs += [(sheet_name, key, box, CLASS_SIZE) for key, box in sprites.items()]
        elif sheet_name == "group-background.webp":
            jobs += [(sheet_name, key, box, FRAME_SIZE) for key, box in sprites.items()
                     if key in ("BGTree", "BGTreeActive")]
    total = 0
    sheets = {}
    for sheet_name, key, box, size in jobs:
        if sheet_name not in sheets:
            sheets[sheet_name] = get_sheet(folder, sheet_name)
        path = save(sheets[sheet_name], key, box, size)
        kb = path.stat().st_size / 1024
        total += kb
        print(f"{path.name}  {kb:.1f} KB")
    if "skills.webp" in tree["spriteCoords"]:
        save_icons(get_sheet(folder, "skills.webp"), tree["spriteCoords"]["skills.webp"])
    print(f"{len(jobs)} files, {total:.1f} KB total in {OUT}")


if __name__ == "__main__":
    main()
