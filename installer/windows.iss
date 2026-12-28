; Per-user installer: does not ask for administrator rights.
[Setup]
AppId={{7B0C3C52-6B0E-4B0C-9D7B-5D3B6F0E2A20}
AppName=SoulDown
AppVersion={#Version}
AppPublisher=S3RGI09
AppPublisherURL=https://github.com/CyberForecast/SoulDown
DefaultDirName={autopf}\SoulDown
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
SetupIconFile=..\build\icon.ico
UninstallDisplayIcon={app}\SoulDown.exe
OutputDir=..\dist
OutputBaseFilename=SoulDown-{#Version}-Windows-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\build\app\SoulDown\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\SoulDown"; Filename: "{app}\SoulDown.exe"
Name: "{autodesktop}\SoulDown"; Filename: "{app}\SoulDown.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\SoulDown.exe"; Description: "{cm:LaunchProgram,SoulDown}"; Flags: nowait postinstall skipifsilent
