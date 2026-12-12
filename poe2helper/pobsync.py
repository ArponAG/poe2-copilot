"""Watches Path of Building 2's Builds folder and hands the newest saved build to the helper.

PoB2 signs in to your PoE account with GGG's official login and imports your character.
When you save in PoB2, the build lands here as an .xml file, the same XML a PoB code holds
(root <PathOfBuilding2>). The helper never talks to GGG itself.

Where PoB2 keeps builds (from PoB2's Main.lua): <Documents>/Path of Building (PoE2)/Builds/,
unless Settings.xml in that folder has a buildPath that points somewhere else.
"""

import ctypes
import os
import threading
import time
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path

from .pob import PobError, parse_build


def documents_dir() -> Path:
    """The real Documents folder, also when Windows moved it to OneDrive."""
    if os.name == "nt":
        try:
            guid = uuid.UUID("FDD39AD0-238F-46AF-ADB4-6C85480369C7")  # FOLDERID_Documents
            buf = ctypes.c_wchar_p()
            fid = (ctypes.c_byte * 16).from_buffer_copy(guid.bytes_le)
            if ctypes.windll.shell32.SHGetKnownFolderPath(fid, 0, None, ctypes.byref(buf)) == 0:
                path = Path(buf.value)
                ctypes.windll.ole32.CoTaskMemFree(buf)
                return path
        except (OSError, AttributeError):
            pass
    return Path.home() / "Documents"


def builds_dir() -> Path:
    if os.getenv("POB_BUILDS_DIR"):
        return Path(os.getenv("POB_BUILDS_DIR"))
    user = documents_dir() / "Path of Building (PoE2)"
    try:
        for node in ET.parse(user / "Settings.xml").getroot().iter():
            if node.get("buildPath"):
                return Path(node.get("buildPath"))
    except (OSError, ET.ParseError):
        pass
    return user / "Builds"


class PobSync:
    """Polls the folder every few seconds. on_build(build, file) runs when a build file is saved."""

    def __init__(self, on_build, want_class=lambda: "", last_mtime: float = 0, every: float = 3):
        self.on_build, self.want_class, self.every = on_build, want_class, every
        self.folder = builds_dir()
        self.last_mtime = last_mtime
        self.status = {"folder": str(self.folder), "found": self.folder.is_dir(), "file": None, "error": None}

    def newest(self):
        """Newest build file whose class matches the character (any class if unknown)."""
        if not self.folder.is_dir():
            return None
        pin = os.getenv("POB_BUILD_FILE", "").strip()
        files = [self.folder / pin] if pin else sorted(self.folder.rglob("*.xml"), key=lambda f: f.stat().st_mtime, reverse=True)
        want = (self.want_class() or "").lower()
        for f in files[:15]:
            try:
                build = parse_build(f.read_text(encoding="utf-8", errors="replace"))
            except (OSError, PobError):
                continue
            if pin or not want or build.class_name.lower() == want:
                return f, build
        return None

    def check(self, force: bool = False) -> bool:
        self.status["found"] = self.folder.is_dir()
        got = self.newest()
        if not got:
            return False
        f, build = got
        mtime = f.stat().st_mtime
        if not force and mtime <= self.last_mtime:
            return False
        try:
            self.on_build(build, f, mtime)
            self.last_mtime = mtime
            self.status.update(file=f.stem, error=None)
            return True
        except Exception as e:  # keep watching even if one file is odd
            self.status["error"] = str(e)
            return False

    def loop(self):
        while True:
            try:
                self.check()
            except OSError as e:
                self.status["error"] = str(e)
            time.sleep(self.every)

    def start(self):
        threading.Thread(target=self.loop, daemon=True).start()
