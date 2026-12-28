; Shine Up's Windows installer. Built by installer/build.ps1:
;   ISCC /DAppRelease=<version> /DAppNumeric=<a.b.c.d> /DSetupUI installer.iss
; The output is one plain Inno Setup exe. Started without /SILENT it opens Shine Up's own
; violet setup window (dist\ShineUpSetup, unpacked to a temporary folder), which runs this same
; exe again silently to do the work. If that window cannot start, the classic wizard shows.
[Setup]
#ifndef AppRelease
#define AppRelease "0.2.5-beta.1"
#endif
; The version as people read it (3.0); the real number (3000.0.0) stays in the file name and the exe.
#ifndef AppShown
#define AppShown AppRelease
#endif
#ifndef AppNumeric
#define AppNumeric "0.2.5.1"
#endif
AppId={{2E49A52A-CBCB-4E8D-B0DF-B3E546EE1A61}
AppName=Shine Up
AppVersion={#AppShown}
AppVerName=Shine Up {#AppShown}
AppPublisher=Berkay Erdem
AppPublisherURL=https://github.com/Erdem-AI11/ShineUp
AppSupportURL=https://github.com/Erdem-AI11/ShineUp/issues
AppUpdatesURL=https://github.com/Erdem-AI11/ShineUp/releases
AppCopyright=Copyright (c) Berkay Erdem
VersionInfoVersion={#AppNumeric}
VersionInfoProductVersion={#AppNumeric}
VersionInfoTextVersion={#AppRelease}
VersionInfoProductTextVersion={#AppRelease}
VersionInfoCompany=Berkay Erdem
VersionInfoDescription=Shine Up Setup
VersionInfoProductName=Shine Up
VersionInfoCopyright=Copyright (c) Berkay Erdem
DefaultDirName={autopf}\Shine Up
DefaultGroupName=Shine Up
UninstallDisplayIcon={app}\ShineUp.exe
UninstallDisplayName=Shine Up
OutputDir=dist
OutputBaseFilename=ShineUp-Setup-{#AppRelease}-x64
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=admin
SetupIconFile=assets\ShineUp.ico
WizardStyle=modern
WizardImageFile=installer\wizard.bmp,installer\wizard-150.bmp,installer\wizard-200.bmp
WizardSmallImageFile=installer\wizard-small.bmp,installer\wizard-small-150.bmp,installer\wizard-small-200.bmp
Compression=lzma2
SolidCompression=yes
CloseApplications=force
RestartApplications=no
SetupLogging=yes
; The language follows Windows; no "Select Setup Language" box before the setup window.
ShowLanguageDialog=no
LanguageDetectionMethod=uilanguage

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "turkish"; MessagesFile: "compiler:Languages\Turkish.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: unchecked

[Files]
#ifdef SetupUI
; Listed first: with solid compression the window unpacks without reading the app's files.
Source: "dist\ShineUpSetup\*"; DestDir: "{tmp}\setupui"; Flags: dontcopy noencryption recursesubdirs createallsubdirs
#endif
Source: "dist\ShineUp\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Shine Up"; Filename: "{app}\ShineUp.exe"
Name: "{autodesktop}\Shine Up"; Filename: "{app}\ShineUp.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\ShineUp.exe"; Description: "Launch Shine Up"; Flags: postinstall nowait skipifsilent

[Code]
#ifdef SetupUI
function HasParam(const Name: String): Boolean;
var
  I: Integer;
begin
  Result := False;
  for I := 1 to ParamCount do
    if CompareText(ParamStr(I), Name) = 0 then
      Result := True;
end;

function WindowParams(): String;
var
  I: Integer;
begin
  { The window gets this exe's path, to run it again silently, and everything it was started with. }
  Result := AddQuotes('/INNER=' + ExpandConstant('{srcexe}'));
  for I := 1 to ParamCount do
    { /SL5="..." is Inno's own hand-over from its loader to this process: keep it here. }
    if CompareText(Copy(ParamStr(I), 1, 3), '/SL') <> 0 then
      Result := Result + ' ' + AddQuotes(ParamStr(I));
end;

function InitializeSetup(): Boolean;
var
  Window: String;
  Code: Integer;
begin
  Result := True;
  { Silent runs (the window's own, the updater's older ones, IT deployments) and /CLASSIC use the wizard. }
  if WizardSilent or HasParam('/CLASSIC') then
    Exit;
  try
    Log(Format('Unpacked %d setup window files', [ExtractTemporaryFiles('{tmp}\setupui\*')]));
  except
    Log('Setup window could not be unpacked: ' + GetExceptionMessage);
    Exit;
  end;
  Window := ExpandConstant('{tmp}\setupui\ShineUpSetup.exe');
  if not FileExists(Window) then begin
    Log('Setup window missing: ' + Window);
    Exit;
  end;
  if Exec(Window, WindowParams(), ExpandConstant('{tmp}\setupui'), SW_SHOWNORMAL, ewWaitUntilTerminated, Code) and (Code = 0) then
    { The window did the installing (or the person closed it): nothing left for this run. }
    Result := False
  else
    Log(Format('Setup window did not run (exit code %d); showing the classic wizard', [Code]));
end;
#endif
