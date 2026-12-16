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
; the folder page shows where it goes; a folder you pick gets "PoE2 Copilot" added to it
DisableDirPage=no
AppendDefaultDirName=yes
UsePreviousAppDir=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=PoE2-Copilot-Setup-{#AppVersion}
SetupIconFile=copilot.ico
UninstallDisplayIcon={app}\PoE2 Copilot.exe
Compression=lzma2/max
SolidCompression=yes
; a dark look with Copilot's own pictures, and only the pages that matter: options, installing, done
WizardStyle=modern dark
WizardImageFile=wizard.bmp,wizard@2x.bmp
WizardSmallImageFile=wizard-small.png,wizard-small@2x.png
DisableWelcomePage=yes
DisableReadyPage=yes
CloseApplications=yes
RestartApplications=no

[Tasks]
Name: "desktopicon"; Description: "Desktop shortcut"
Name: "autostart"; Description: "Start with Windows"; Flags: unchecked

[Files]
Source: "..\build\dist\PoE2 Copilot\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\PoE2 Copilot"; Filename: "{app}\PoE2 Copilot.exe"
Name: "{group}\Uninstall PoE2 Copilot"; Filename: "{uninstallexe}"
Name: "{userdesktop}\PoE2 Copilot"; Filename: "{app}\PoE2 Copilot.exe"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "PoE2 Copilot"; \
  ValueData: """{app}\PoE2 Copilot.exe"""; Tasks: autostart; Flags: uninsdeletevalue

[Run]
Filename: "{app}\PoE2 Copilot.exe"; Description: "Open PoE2 Copilot"; Flags: nowait postinstall skipifsilent
; an update from inside the app runs silently: open Copilot again when it's done
Filename: "{app}\PoE2 Copilot.exe"; Flags: nowait; Check: WizardSilent

[UninstallRun]
Filename: "{cmd}"; Parameters: "/C taskkill /IM ""PoE2 Copilot.exe"" /F"; Flags: runhidden; RunOnceId: "StopCopilot"

[Messages]
; short words on every page
WizardSelectDir=Install folder
SelectDirDesc=
SelectDirLabel3=
SelectDirBrowseLabel=Copilot goes here. Pick another folder with Browse.
WizardSelectTasks=Options
SelectTasksDesc=
SelectTasksLabel2=
WizardInstalling=Installing
InstallingLabel=
FinishedHeadingLabel=PoE2 Copilot is ready
FinishedLabelNoIcons=Copilot is installed.
FinishedLabel=Copilot is installed.
ClickFinish=

[Code]
// Run again on a PC that has Copilot: a page with Update (or Repair) and Uninstall.
const
  UninstKey = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{6E0B7C2A-5B57-4C7E-9E59-2A7C0F1D9C11}_is1';
var
  HereButton: TNewButton;
  ChoicePage: TInputOptionWizardPage;
  OldVersion, OldUninstaller: String;

procedure HereClick(Sender: TObject);
begin
  WizardForm.DirEdit.Text := ExpandConstant('{src}\PoE2 Copilot');
end;

function Installed: Boolean;
begin
  Result := RegQueryStringValue(HKCU, UninstKey, 'UninstallString', OldUninstaller);
  if Result then
    RegQueryStringValue(HKCU, UninstKey, 'DisplayVersion', OldVersion);
end;

procedure InitializeWizard;
begin
  // a button that puts Copilot in a folder next to this setup file
  HereButton := TNewButton.Create(WizardForm);
  HereButton.Parent := WizardForm.SelectDirPage;
  HereButton.Caption := 'Install next to this setup file';
  HereButton.Left := WizardForm.DirEdit.Left;
  HereButton.Top := WizardForm.DirEdit.Top + WizardForm.DirEdit.Height + ScaleY(12);
  HereButton.Width := ScaleX(200);
  HereButton.Height := WizardForm.DirBrowseButton.Height;
  HereButton.OnClick := @HereClick;

  if Installed then begin
    ChoicePage := CreateInputOptionPage(wpWelcome, 'PoE2 Copilot ' + OldVersion + ' is installed', '',
      'What do you want to do?', True, False);
    if OldVersion = '{#AppVersion}' then
      ChoicePage.Add('Repair: install ' + OldVersion + ' again, your data stays')
    else
      ChoicePage.Add('Update to {#AppVersion}, your data stays');
    ChoicePage.Add('Uninstall');
    ChoicePage.SelectedValueIndex := 0;
  end;
end;

function Maintaining: Boolean;
begin
  Result := ChoicePage <> nil;
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  // updating keeps the folder and options from last time
  Result := Maintaining and ((PageID = wpSelectDir) or (PageID = wpSelectTasks));
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  Code: Integer;
begin
  Result := True;
  if Maintaining and (CurPageID = ChoicePage.ID) and (ChoicePage.SelectedValueIndex = 1) then begin
    Exec(RemoveQuotes(OldUninstaller), '', '', SW_SHOW, ewNoWait, Code);
    Result := False;
    WizardForm.Close;
  end;
end;

procedure CancelButtonClick(CurPageID: Integer; var Cancel, Confirm: Boolean);
begin
  // closing after Uninstall shouldn't ask "exit setup?"
  if Maintaining and (CurPageID = ChoicePage.ID) and (ChoicePage.SelectedValueIndex = 1) then
    Confirm := False;
end;
