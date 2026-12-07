; Inno Setup script: builds dist\desktop-pad-setup.exe from the PyInstaller
; folder dist\desktop-pad. Run from the repository root:
;   iscc /DAppVersion=1.0.2 packaging\windows\desktop-pad.iss
; Installs for the current user only, so no administrator rights are needed.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{6C1E3F0A-4D2B-4E8A-9B7C-DE5A0D1A7F21}
AppName=desktop-pad
AppVersion={#AppVersion}
AppVerName=desktop-pad {#AppVersion}
AppPublisher=Jerome Cooper
AppPublisherURL=https://github.com/Jerome-Cooper/desktop-pad
AppSupportURL=https://github.com/Jerome-Cooper/desktop-pad/issues
DefaultDirName={localappdata}\Programs\desktop-pad
DefaultGroupName=desktop-pad
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
OutputDir=..\..\dist
OutputBaseFilename=desktop-pad-setup
SetupIconFile=desktop-pad.ico
UninstallDisplayIcon={app}\desktop-pad.exe
UninstallDisplayName=desktop-pad
LicenseFile=..\..\LICENSE
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=force

[Tasks]
Name: "startup"; Description: "Start desktop-pad when I sign in"; GroupDescription: "Options:"
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Options:"; Flags: unchecked

[Files]
Source: "..\..\dist\desktop-pad\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{userprograms}\desktop-pad"; Filename: "{app}\desktop-pad.exe"; Comment: "Use a game controller as mouse and keyboard"
Name: "{userprograms}\desktop-pad settings"; Filename: "notepad.exe"; Parameters: """{userappdata}\desktop-pad\config.toml"""
Name: "{userstartup}\desktop-pad"; Filename: "{app}\desktop-pad.exe"; Tasks: startup
Name: "{userdesktop}\desktop-pad"; Filename: "{app}\desktop-pad.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\desktop-pad.exe"; Parameters: "--write-config"; Flags: runhidden
Filename: "{app}\desktop-pad.exe"; Description: "Start desktop-pad now"; Flags: postinstall nowait skipifsilent

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM desktop-pad.exe"; Flags: runhidden; RunOnceId: "StopApp"

[Code]
procedure StopRunningApp();
var Code: Integer;
begin
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM desktop-pad.exe', '', SW_HIDE,
       ewWaitUntilTerminated, Code);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  StopRunningApp();
  Result := '';
end;
