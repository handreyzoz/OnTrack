; Instalador do OnTrack (Inno Setup 6)
#define AppName "OnTrack"
; A versão vem de ontrack/__init__.py: build.bat e o CI passam /DAppVersion=...
; Sem ela o instalador sairia com a versão errada, e o app compara versões para se atualizar.
#ifndef AppVersion
  #error Gere pelo build.bat ou passe /DAppVersion=x.y.z (a versao fica em ontrack/__init__.py)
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
; Avisa o Windows no fim da instalação para redesenhar os ícones: sem isso, depois de uma
; atualização que troca o ícone, a barra de tarefas continua com o antigo (o caminho do exe é o mesmo).
ChangesAssociations=yes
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
; Atualização pelo próprio app (instalação silenciosa com /RELAUNCH=1): abre o OnTrack de novo no fim
Filename: "{app}\OnTrack.exe"; Flags: nowait runasoriginaluser; Check: Relaunch

[Code]
function Relaunch: Boolean;
begin
  Result := ExpandConstant('{param:RELAUNCH|0}') = '1';
end;
