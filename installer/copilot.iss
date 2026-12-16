; Inno Setup script for the PoE2 Copilot installer (run installer/build.ps1).
; Installs for the current user only, so it needs no admin rights and the app can write its data
; next to itself. Upgrades keep your data: the installer only replaces the files it ships.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{6E0B7C2A-5B57-4C7E-9E59-2A7C0F1D9C11}
AppName=PoE2 Copilot
AppVersion={#AppVersion}
AppPublisher=ArponAG
AppPublisherURL=https://github.com/ArponAG/poe2-copilot
AppSupportURL=https://github.com/ArponAG/poe2-copilot/issues
DefaultDirName={localappdata}\Programs\PoE2 Copilot
DefaultGroupName=PoE2 Copilot
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=PoE2-Copilot-Setup-{#AppVersion}
SetupIconFile=copilot.ico
UninstallDisplayIcon={app}\PoE2 Copilot.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no

[Tasks]
Name: "desktopicon"; Description: "Make a desktop shortcut"; GroupDescription: "Shortcuts:"
Name: "livesync"; Description: "Live sync: read your character from the running game (read-only). GGG has banned accounts for tools that read game memory. Untick to use PoB saves instead"; GroupDescription: "Live sync:"
Name: "autostart"; Description: "Start Copilot when Windows starts"; GroupDescription: "Start:"; Flags: unchecked

[Files]
Source: "..\build\dist\PoE2 Copilot\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[INI]
Filename: "{app}\_internal\data\settings.ini"; Section: "copilot"; Key: "memory_sync"; String: "1"; Tasks: livesync
Filename: "{app}\_internal\data\settings.ini"; Section: "copilot"; Key: "memory_sync"; String: "0"; Tasks: not livesync

[Icons]
Name: "{group}\PoE2 Copilot"; Filename: "{app}\PoE2 Copilot.exe"
Name: "{group}\Uninstall PoE2 Copilot"; Filename: "{uninstallexe}"
Name: "{userdesktop}\PoE2 Copilot"; Filename: "{app}\PoE2 Copilot.exe"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "PoE2 Copilot"; \
  ValueData: """{app}\PoE2 Copilot.exe"""; Tasks: autostart; Flags: uninsdeletevalue

[Run]
Filename: "{app}\PoE2 Copilot.exe"; Description: "Start PoE2 Copilot now"; Flags: nowait postinstall skipifsilent
; an update from inside the app runs silently: open Copilot again when it's done
Filename: "{app}\PoE2 Copilot.exe"; Flags: nowait; Check: WizardSilent

[UninstallRun]
Filename: "{cmd}"; Parameters: "/C taskkill /IM ""PoE2 Copilot.exe"" /F"; Flags: runhidden; RunOnceId: "StopCopilot"
