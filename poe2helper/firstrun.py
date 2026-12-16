"""Find the game's log and your character on the first start, so a new install works with no setup.

Order for each: the .env file, then data/config.json (what we found last time), then a search.
The log: Steam libraries (from the registry and libraryfolders.vdf), the standalone install, and
a SteamLibrary folder on any drive. The character: the one logged in to the running game, else the
last one that levelled up in the log. If something can't be found, a small Windows dialog asks.
"""

import json
import os
import re
import string
from pathlib import Path

REL = Path("steamapps") / "common" / "Path of Exile 2" / "logs" / "Client.txt"
STANDALONE = [Path(os.environ.get(v, "")) / "Grinding Gear Games" / "Path of Exile 2" / "logs" / "Client.txt"
              for v in ("ProgramFiles(x86)", "ProgramFiles")]


def _steam_roots() -> list[Path]:
    roots = []
    try:
        import winreg
        for hive, key in ((winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam"),
                          (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam")):
            try:
                with winreg.OpenKey(hive, key) as k:
                    for name in ("SteamPath", "InstallPath"):
                        try:
                            roots.append(Path(winreg.QueryValueEx(k, name)[0]))
                        except OSError:
                            pass
            except OSError:
                pass
    except ImportError:
        pass
    libs = []
    for r in roots:  # every library folder Steam knows about
        vdf = r / "steamapps" / "libraryfolders.vdf"
        if vdf.is_file():
            libs += [Path(p.replace("\\\\", "\\")) for p in re.findall(r'"path"\s+"([^"]+)"', vdf.read_text(encoding="utf-8", errors="replace"))]
    drives = [Path(f"{d}:/") for d in string.ascii_uppercase if Path(f"{d}:/").exists()]
    libs += [d / "SteamLibrary" for d in drives] + [d / "Steam" for d in drives] + [d / "Program Files (x86)" / "Steam" for d in drives]
    out = []
    for p in roots + libs:
        if p not in out:
            out.append(p)
    return out


def find_log() -> Path | None:
    """The newest Client.txt among the places the game can be installed."""
    found = [p for p in [r / REL for r in _steam_roots()] + STANDALONE if p.is_file()]
    return max(found, key=lambda p: p.stat().st_mtime) if found else None


def character_from_game() -> str | None:
    """The name of the character logged in right now, read from the game (read-only)."""
    try:
        from .memread import Game
        g = Game()
        try:
            return g.player().get("name") or None
        finally:
            g.close()
    except Exception:
        return None


def _others(lines: list[str]) -> set[str]:
    """Names that joined or left your area: other players. Your own name is never in those lines."""
    import re
    rx = re.compile(r"\] : (\S+) has (?:joined|left) the area")
    return {m.group(1) for line in lines if (m := rx.search(line))}


def character_from_log(log: Path) -> str | None:
    """Your character: the last one that levelled up and never joined or left your area. Party
    members' level-ups are in the log too, but they show up in "X has joined the area" lines."""
    from .logparse import LevelUp, parse_line
    from .watcher import _read_tail
    lines = list(_read_tail(log))
    others, last = _others(lines), None
    for line in lines:
        ev = parse_line(line)
        if isinstance(ev, LevelUp) and ev.name not in others:
            last = ev.name
    return last


def is_other_player(log: Path, name: str) -> bool:
    """True when the log shows this name joining or leaving your area, so it isn't your character."""
    from .watcher import _read_tail
    return name in _others(list(_read_tail(log)))


def _ask_log() -> Path | None:
    try:
        import tkinter as tk
        from tkinter import filedialog, messagebox
        root = tk.Tk()
        root.withdraw()
        messagebox.showinfo("PoE2 Copilot", "Copilot couldn't find Path of Exile 2. Pick the game's log file: "
                                            "Path of Exile 2 > logs > Client.txt.")
        p = filedialog.askopenfilename(title="Pick Client.txt", filetypes=[("Client.txt", "Client.txt"), ("Text", "*.txt")])
        root.destroy()
        return Path(p) if p else None
    except Exception:
        return None


def _ask_character() -> str | None:
    try:
        import tkinter as tk
        from tkinter import simpledialog
        root = tk.Tk()
        root.withdraw()
        name = simpledialog.askstring("PoE2 Copilot", "Type your character's name, exactly as in the game:")
        root.destroy()
        return (name or "").strip() or None
    except Exception:
        return None


def resolve(data_dir: Path, ask: bool = True) -> tuple[Path | None, str | None]:
    """(log path, character name). Saves what it finds to data/config.json for next time."""
    cfg_path = data_dir / "config.json"
    try:
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cfg = {}
    log = Path(os.getenv("POE2_LOG_PATH") or cfg.get("log_path") or "")
    if not log.is_file():
        log = find_log() or (_ask_log() if ask else None)
    if not log or not log.is_file():
        return None, None
    # a character in .env wins; else the one in the game now, else the saved one, else the log's last level-up that isn't another player
    saved = cfg.get("character")
    if saved and is_other_player(log, saved):  # an older Copilot saved a party member's name
        saved = None
    name = os.getenv("POE2_CHARACTER", "").strip() or character_from_game() or saved \
        or character_from_log(log) or (_ask_character() if ask else None)
    if name:
        cfg.update(log_path=str(log), character=name)
        save_config(data_dir, cfg)
    return log, name


def save_config(data_dir: Path, cfg: dict):
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "config.json").write_text(json.dumps(cfg, indent=2), encoding="utf-8")


def save_character(data_dir: Path, name: str):
    """Remember the character for the next start."""
    try:
        cfg = json.loads((data_dir / "config.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cfg = {}
    cfg["character"] = name
    save_config(data_dir, cfg)
