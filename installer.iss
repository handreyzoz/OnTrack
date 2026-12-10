; Instalador do OnTrack (Inno Setup 6)
#define AppName "OnTrack"
; A versão vem de ontrack/__init__.py (build.bat e o CI passam /DAppVersion=...)
#ifndef AppVersion
  #define AppVersion "0.0.0-dev"
#endif

[Setup]
AppId={{3B7E2C41-9A5D-4F18-B6C2-7D0E1A94F5C3}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=OnTrack
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableDirPage=no
DisableProgramGroupPage=yes
OutputDir=dist
OutputBaseFilename=OnTrack-Setup
SetupIconFile=ontrack.ico
UninstallDisplayIcon={app}\OnTrack.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "ptbr"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "dist\OnTrack\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\OnTrack.exe"
Name: "{group}\{#AppName} (demonstração)"; Filename: "{app}\OnTrack.exe"; Parameters: "--demo"
Name: "{group}\Desinstalar {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\OnTrack.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\OnTrack.exe"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
