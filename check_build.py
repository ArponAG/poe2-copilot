"""Compare your PoB2 build with the guide.

    python check_build.py mine.txt               compare with the guide in .env, for your act
    python check_build.py mine.txt guide.txt     compare with another PoB2 code
    python check_build.py mine.txt --act 2       compare with a given act of the guide

mine.txt holds your export code from Path of Building PoE2 (Import/Export > Generate).
"""

import argparse
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from rich.console import Console
from rich.table import Table

from poe2helper.buildcheck import compare, guide_build
from poe2helper.guide import GuideError
from poe2helper.pob import PobError, Tree, load_code_file

ROOT = Path(__file__).parent
console = Console()


def show_nodes(title: str, nodes: dict):
    if not nodes["count"]:
        return
    console.print(f"[bold]{title}[/] ({nodes['count']})")
    if nodes["notables"]:
        console.print("  Notables: " + ", ".join(nodes["notables"]))
    if nodes["small"]:
        console.print("  Small: " + ", ".join(f"{s['name']} x{s['count']}" if s["count"] > 1 else s["name"]
                                             for s in nodes["small"]))


def print_report(r: dict):
    m = r["mine"]
    console.rule("Build check")
    console.print(f"[bold]You:[/]   {m['class']} / {m['ascendancy'] or 'no ascendancy'}, level {m['level'] or '?'}, "
                  f"{m['points']} points, tree {m['tree_version'] or '?'}")
    console.print(f"[bold]Guide:[/] {r['label']}")
    if r["class_mismatch"]:
        console.print(f"[bold red]Different class: you're {m['class']}, the guide is {r['guide']['class']}.[/]")

    console.rule("Ascendancy", style="dim")
    if r["ascendancy_mismatch"]:
        console.print(f"[yellow]Guide ascendancy is {r['guide']['ascendancy']}, "
                      f"yours is {m['ascendancy'] or 'not picked yet'}.[/]")
    else:
        console.print(f"Ascendancy class matches ({m['ascendancy'] or 'none yet'}).")
    if r["ascendancy_missing"]:
        console.print("[bold]Ascendancy nodes to take:[/] " + ", ".join(r["ascendancy_missing"]))
    if r["ascendancy_extra"]:
        console.print("[bold]Ascendancy nodes the guide doesn't take:[/] " + ", ".join(r["ascendancy_extra"]))

    console.rule("Skill gems", style="dim")
    table = Table(box=None, show_header=True, header_style="bold", pad_edge=False)
    table.add_column("Guide skill")
    table.add_column("You")
    table.add_column("Missing supports", style="yellow")
    table.add_column("Supports the guide doesn't use", style="dim")
    for s in r["skills"]:
        table.add_row(s["skill"], "[green]have[/]" if s["have"] else "[red]missing[/]",
                      ", ".join(s["missing_supports"]), ", ".join(s["extra_supports"]))
    console.print(table)
    if r["skills_extra"]:
        console.print("Skills you use that the guide doesn't: " + ", ".join(r["skills_extra"]))

    console.rule("Passive tree", style="dim")
    t = r["tree"]
    if not t["guide_points"]:
        console.print("The guide has no passive tree for this act.")
        return
    console.print(f"You have {t['have']} of the guide's {t['guide_points']} tree points.")
    if t["weapon_set_points"]:
        console.print(f"[dim]{t['weapon_set_points']} weapon set points not compared (the guide lists none).[/]")
    show_nodes("Missing", t["missing"])
    show_nodes("Different from the guide", t["different"])
    if t["next"]:
        console.print("\n[bold green]Next 3 points:[/]")
        for i, n in enumerate(t["next"], 1):
            name = f"[bold]{n['name']}[/]" if n["notable"] else n["name"]
            toward = f"  [dim](on the way to {n['toward']})[/]" if n["toward"] else ""
            console.print(f"  {i}. {name}  [dim]node {n['id']}[/]{toward}")
    elif not t["missing"]["count"]:
        console.print("[green]Your tree has everything the guide lists for this act.[/]")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mine", type=Path, help="file with your PoB2 export code")
    ap.add_argument("guide", type=Path, nargs="?", help="file with the guide's PoB2 code (optional)")
    ap.add_argument("--act", type=int, help="act of the guide to compare with (default: from your level)")
    args = ap.parse_args()
    load_dotenv(ROOT / ".env")
    tree = Tree()
    try:
        mine = load_code_file(args.mine)
        if args.guide:
            target, label = load_code_file(args.guide), f"PoB code in {args.guide.name}"
        else:
            name = os.getenv("GUIDE", "").strip()
            if not name:
                sys.exit("Set GUIDE in .env, or give a second PoB code file.")
            target, label, _ = guide_build(name, args.act, mine.level, tree)
    except (PobError, GuideError, OSError) as e:
        sys.exit(str(e))
    print_report(compare(mine, target, label, tree))


if __name__ == "__main__":
    main()
