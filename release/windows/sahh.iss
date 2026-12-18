; Inno Setup script of the per-user Sahh installer (docs/adr/0023).
;
; Compile from the repository root after the PyInstaller build:
;   ISCC.exe /DAppVersion=0.1.0 /DAppFileVersion=0.1.0.0 /DSourceDir=<dist\sahh> ^
;     /DOutputDir=<dist\release> release\windows\sahh.iss
; Paths below are relative to this file.

#ifndef AppVersion
  #error AppVersion is not defined; pass /DAppVersion=<version>
#endif
#ifndef AppFileVersion
  #error AppFileVersion is not defined; pass /DAppFileVersion=<a.b.c.d>
#endif
#ifndef SourceDir
  #error SourceDir is not defined; pass /DSourceDir=<folder of the PyInstaller build>
#endif
#ifndef OutputDir
  #define OutputDir "..\..\dist\release"
#endif

#define AppName "Sahh"
#define AppExeName "sahh-tray.exe"
#define RepositoryUrl "https://github.com/Shishtawyy/sahh"
; The sign-in entry the application writes (sahh.adapters.windows.startup).
#define RunKey "Software\Microsoft\Windows\CurrentVersion\Run"
#define RunValueName "Sahh"

[Setup]
; The identifier ties an upgrade and the uninstaller to this product; it never changes.
AppId={{8F838313-48B0-409B-ADA6-CB893F0A2B06}
AppName={#AppName}
AppVerName={#AppName}
UninstallDisplayName={#AppName}
AppVersion={#AppVersion}
AppPublisher=Shishtawyy
AppPublisherURL={#RepositoryUrl}
AppSupportURL={#RepositoryUrl}/issues
AppUpdatesURL={#RepositoryUrl}/releases
VersionInfoVersion={#AppFileVersion}
VersionInfoProductName={#AppName}
DefaultDirName={localappdata}\Programs\Sahh
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#OutputDir}
OutputBaseFilename=Sahh-{#AppVersion}-setup
SetupIconFile=..\..\assets\brand\ico\sahh.ico
UninstallDisplayIcon={app}\{#AppExeName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Sahh"; Filename: "{app}\{#AppExeName}"

[Run]
Filename: "{app}\{#AppExeName}"; Description: "Start Sahh"; Flags: nowait postinstall skipifsilent

[Code]
// The tray application has no window to close, so a running copy is ended before its files are
// replaced or removed. Without administrator rights only the current user's processes match.
procedure StopSahh;
var
  ResultCode: Integer;
begin
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM {#AppExeName}', '', SW_HIDE,
    ewWaitUntilTerminated, ResultCode);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  StopSahh;
  Result := '';
end;

function InitializeUninstall: Boolean;
begin
  StopSahh;
  Result := True;
end;

// The application writes its Start with Windows entry on its own; the uninstaller did not create
// it, so it removes it here. Settings and logs under the user's profile are left in place.
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
    RegDeleteValue(HKCU, '{#RunKey}', '{#RunValueName}');
end;
