# Build the Windows installer: dist\PoE2-Copilot-Setup-<version>.exe
# Needs Python 3.12+ and Inno Setup 6 (winget install JRSoftware.InnoSetup).
# Run from anywhere:  powershell -ExecutionPolicy Bypass -File installer\build.ps1
$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$root = Split-Path -Parent $here
$version = (Get-Content "$root\VERSION" -Raw).Trim()

# a build environment of its own, so the app's packages and PyInstaller stay apart from yours
$venv = "$root\build\venv"
if (-not (Test-Path "$venv\Scripts\python.exe")) { python -m venv $venv }
& "$venv\Scripts\python.exe" -m pip install -q --upgrade pip
& "$venv\Scripts\python.exe" -m pip install -q -r "$root\requirements.txt" pyinstaller pystray pillow

Push-Location $here
try {
    & "$venv\Scripts\python.exe" make_icon.py
    & "$venv\Scripts\python.exe" make_installer_art.py
    & "$venv\Scripts\python.exe" -m PyInstaller copilot.spec --noconfirm --distpath "$root\build\dist" --workpath "$root\build\work"
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }
    # start with no saved data: each person's Copilot makes its own
    Remove-Item -Recurse -Force "$root\build\dist\PoE2 Copilot\_internal\data" -ErrorAction SilentlyContinue

    $iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe") |
        Where-Object { Test-Path $_ } | Select-Object -First 1
    if (-not $iscc) { throw "Inno Setup 6 isn't installed. Run: winget install JRSoftware.InnoSetup" }
    & $iscc "/DAppVersion=$version" copilot.iss
    if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed" }
} finally { Pop-Location }
Write-Host "Done: $root\dist\PoE2-Copilot-Setup-$version.exe"
