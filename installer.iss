[Setup]
#ifndef AppRelease
#define AppRelease "0.1.0-alpha.4"
#endif
AppId={{2E49A52A-CBCB-4E8D-B0DF-B3E546EE1A61}
AppName=Shine Up
AppVersion={#AppRelease}
AppPublisher=Berkay Erdem
DefaultDirName={autopf}\Shine Up
DefaultGroupName=Shine Up
UninstallDisplayIcon={app}\ShineUp.exe
OutputDir=dist
OutputBaseFilename=ShineUp-Setup-{#AppRelease}-x64
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=admin
SetupIconFile=assets\ShineUp.ico
WizardStyle=modern
Compression=lzma2
SolidCompression=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "turkish"; MessagesFile: "compiler:Languages\Turkish.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: unchecked

[Files]
Source: "dist\ShineUp\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Shine Up"; Filename: "{app}\ShineUp.exe"
Name: "{autodesktop}\Shine Up"; Filename: "{app}\ShineUp.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\ShineUp.exe"; Description: "Launch Shine Up"; Flags: postinstall nowait skipifsilent
