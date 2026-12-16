"""PoE2 Copilot as a Windows app: starts the helper with no console window, puts an icon in the tray
(Open Copilot, Quit) and opens the page in your browser. installer/build.ps1 turns this into
"PoE2 Copilot.exe". If Copilot is already running, it just opens the page.
"""

import socket
import sys
import threading
import time
import traceback
import webbrowser
from pathlib import Path

PORT = 8765
URL = f"http://localhost:{PORT}"
HERE = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))


def running() -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", PORT)) == 0


def message(text: str, title: str = "PoE2 Copilot", error: bool = False):
    import ctypes
    ctypes.windll.user32.MessageBoxW(None, text, title, 0x10 if error else 0x40)


def main():
    if "--after-restart" in sys.argv:  # restarted as administrator: wait for the old copy to close
        for _ in range(40):
            if not running():
                break
            time.sleep(0.5)
    if running():
        webbrowser.open(URL)
        return
    import webui
    # an update downloaded last time installs now, before Copilot starts; the installer reopens it
    from poe2helper.selfupdate import Updater
    up = Updater(webui.ROOT, webui.DATA)
    if up.enabled and up.ready_file() and up.apply():
        return
    # a windowed app has no console: send prints and errors to data/copilot.log
    webui.DATA.mkdir(parents=True, exist_ok=True)
    log = open(webui.DATA / "copilot.log", "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stderr = log
    try:
        server, url = webui.start(PORT)
    except webui.StartError as e:
        message(str(e), error=True)
        return
    except Exception:
        traceback.print_exc()
        message(f"Copilot couldn't start. The details are in {webui.DATA / 'copilot.log'}.", error=True)
        return
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"PoE2 Copilot running at {url}")
    webbrowser.open(url)

    import pystray
    from PIL import Image

    def quit_app(icon, _item):
        icon.stop()
        server.shutdown()

    def check_updates(icon, _item):
        def run():
            import ctypes
            import requests
            try:
                st = requests.post(url + "/api/app-update/check", json={}, timeout=180).json()
            except Exception as e:
                return message(f"Copilot couldn't check for updates: {e}", error=True)
            if not st.get("enabled"):
                return message("Updates only work in the installed Copilot.")
            if st.get("status") == "ready":
                ask = f"Copilot {st.get('latest')} is ready. Install it now? Copilot closes and opens again, and your progress stays."
                if ctypes.windll.user32.MessageBoxW(None, ask, "PoE2 Copilot", 0x04 | 0x40) == 6:  # Yes
                    requests.post(url + "/api/app-update/apply", json={}, timeout=10)
                    icon.stop()
            elif st.get("error"):
                message(f"Copilot couldn't check for updates: {st['error']}", error=True)
            else:
                message(f"You have the newest Copilot ({st.get('current')}).")
        threading.Thread(target=run, daemon=True).start()

    icon = pystray.Icon("PoE2 Copilot", Image.open(HERE / "installer" / "tray.png"), "PoE2 Copilot", menu=pystray.Menu(
        pystray.MenuItem("Open Copilot", lambda *_: webbrowser.open(url), default=True),
        pystray.MenuItem("Check for updates", check_updates),
        pystray.MenuItem("Quit", quit_app)))
    icon.run()


if __name__ == "__main__":
    main()
