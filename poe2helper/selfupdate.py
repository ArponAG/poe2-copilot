"""Keeps the installed app up to date from GitHub releases.

The installed app (copilot_app.py, built with PyInstaller) checks the repo's releases a few times a day.
When a release is newer than the VERSION file, it downloads that release's PoE2-Copilot-Setup-*.exe
into data/updates/ in the background. The update installs silently when you press Update now, or by
itself the next time Copilot starts. Running from the code (python webui.py) never updates itself.
Turn it off with POE2_APP_UPDATES=0.
"""

import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

REPO = "ArponAG/poe2-copilot"
API = f"https://api.github.com/repos/{REPO}/releases?per_page=10"
ASSET = re.compile(r"PoE2-Copilot-Setup-([\d.]+)\.exe$")
EVERY = 6 * 3600  # seconds between checks


def frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def _ver(s: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", s or "")[:3]) or (0,)


class Updater:
    def __init__(self, root: Path, data: Path):
        self.current = (root / "VERSION").read_text(encoding="utf-8").strip() if (root / "VERSION").exists() else "0.0.0"
        self.dir = data / "updates"
        self.state = {"current": self.current, "latest": None, "status": "idle", "notes": "", "error": None, "checked_at": None}
        self.lock = threading.Lock()
        self.enabled = frozen() and os.getenv("POE2_APP_UPDATES", "1").strip() != "0"

    # ---- what's on GitHub
    def check(self) -> dict:
        import requests
        try:
            r = requests.get(API, timeout=20, headers={"User-Agent": "poe2-copilot", "Accept": "application/vnd.github+json"})
            r.raise_for_status()
            # only Copilot's own releases: the repo also has GameHelper plugin releases ("plugin-v1.0.0")
            rel = next((x for x in r.json() if not x.get("draft") and re.match(r"v\d", x.get("tag_name") or "")
                        and any(ASSET.search(a.get("name", "")) for a in x.get("assets", []))), None)
        except Exception as e:
            self.state.update(error=f"Couldn't reach GitHub: {e}", checked_at=time.strftime("%H:%M"))
            return self.state
        self.state.update(error=None, checked_at=time.strftime("%H:%M"))
        if not rel:
            return self.state
        asset = next((a for a in rel.get("assets", []) if ASSET.search(a.get("name", ""))), None)
        latest = (rel.get("tag_name") or "").lstrip("v")
        self.state.update(latest=latest, notes=(rel.get("body") or "")[:2000], url=rel.get("html_url"))
        if asset and _ver(latest) > _ver(self.current):
            self.state["asset"] = {"name": asset["name"], "url": asset["browser_download_url"], "size": asset.get("size")}
            if self.state["status"] not in ("downloading", "ready"):
                self.state["status"] = "available"
        else:
            self.state["status"] = "current"
        return self.state

    def ready_file(self) -> Path | None:
        """A downloaded installer newer than this app, if there is one."""
        if not self.dir.exists():
            return None
        best = None
        for f in self.dir.glob("PoE2-Copilot-Setup-*.exe"):
            m = ASSET.search(f.name)
            if m and _ver(m.group(1)) > _ver(self.current) and f.stat().st_size > 1_000_000:
                if not best or _ver(ASSET.search(best.name).group(1)) < _ver(m.group(1)):
                    best = f
        return best

    def download(self) -> None:
        import requests
        a = self.state.get("asset")
        if not a:
            return
        self.dir.mkdir(parents=True, exist_ok=True)
        dest, part = self.dir / a["name"], self.dir / (a["name"] + ".part")
        if dest.exists() and dest.stat().st_size == a.get("size"):
            self.state["status"] = "ready"
            return
        self.state["status"] = "downloading"
        try:
            with requests.get(a["url"], stream=True, timeout=60, headers={"User-Agent": "poe2-copilot"}) as r:
                r.raise_for_status()
                with open(part, "wb") as f:
                    for chunk in r.iter_content(1 << 16):
                        f.write(chunk)
            if a.get("size") and part.stat().st_size != a["size"]:
                raise OSError("the download was cut short")
            os.replace(part, dest)
            for old in self.dir.glob("PoE2-Copilot-Setup-*.exe"):  # keep only the newest
                if old != dest:
                    old.unlink(missing_ok=True)
            self.state["status"] = "ready"
        except Exception as e:
            part.unlink(missing_ok=True)
            self.state.update(status="available", error=f"Download failed: {e}")

    # ---- installing
    def apply(self) -> bool:
        """Start the silent installer and let it replace this app. It reopens Copilot when it's done."""
        f = self.ready_file()
        if not f:
            return False
        subprocess.Popen([str(f), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS"],
                         creationflags=getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
                         close_fds=True)
        return True

    def check_now(self) -> dict:
        """Check GitHub and download a newer version, now. Used by the loop and by "Check for updates"."""
        with self.lock:
            self.check()
            if self.state["status"] == "available":
                self.download()
            return dict(self.state)

    def loop(self):
        while True:
            self.check_now()
            time.sleep(EVERY)

    def start(self):
        if self.enabled:
            if self.ready_file():
                self.state["status"] = "ready"
            threading.Thread(target=self.loop, daemon=True).start()
