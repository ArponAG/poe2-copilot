# PyInstaller recipe for "PoE2 Copilot.exe" (run installer/build.ps1, not this file directly).
# One folder, no console window. Everything the app reads sits next to the code under _internal,
# and the app writes its data there too (the installer puts it in your user folder, so that works).
from PyInstaller.utils.hooks import collect_submodules

ROOT = ".."

a = Analysis(
    [f"{ROOT}/copilot_app.py"],
    pathex=[ROOT],
    datas=[
        (f"{ROOT}/web", "web"),
        (f"{ROOT}/guide", "guide"),
        (f"{ROOT}/updater", "updater"),
        (f"{ROOT}/poe2helper/*.json", "poe2helper"),
        (f"{ROOT}/VERSION", "."),
        ("tray.png", "installer"),
    ],
    hiddenimports=collect_submodules("poe2helper") + ["webui", "pystray._win32"],
    excludes=["mcp", "mcp_types", "pytest", "IPython", "matplotlib", "numpy"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="PoE2 Copilot", console=False, icon="copilot.ico",
          version=None, upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name="PoE2 Copilot", upx=False)
