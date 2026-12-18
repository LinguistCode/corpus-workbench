; SPDX-License-Identifier: GPL-3.0-or-later
; Inno Setup 6 script for the Windows app. Compiled by build.py --installer:
;   ISCC /DAppVersion=1.0.0 /DSourceDir=<build>\app /DOutputDir=<build> installer.iss
; Per-user install (no administrator rights), in %LOCALAPPDATA%\Programs\Lexidion Lab.
; The user's data (%LOCALAPPDATA%\Lexidion) is not touched by installing, updating or
; uninstalling. The app updates itself by running this installer with
;   /SILENT /SUPPRESSMSGBOXES /NORESTART /CURRENTUSER /CLOSEAPPLICATIONS /RELAUNCH=1 /LOG=<file>

#define AppName "Lexidion Lab"
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef SourceDir
  #define SourceDir "..\..\build\windows\app"
#endif
#ifndef OutputDir
  #define OutputDir "..\..\build\windows"
#endif

[Setup]
AppId={{6C2D7B5E-8F3A-4E7B-9B0C-3A1F5D2E7C41}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=LinguistCode
AppPublisherURL=https://github.com/LinguistCode/corpus-workbench
AppSupportURL=https://github.com/LinguistCode/corpus-workbench/issues
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
DisableDirPage=auto
PrivilegesRequired=lowest
OutputDir={#OutputDir}
OutputBaseFilename=Lexidion-Setup-{#AppVersion}
SetupIconFile=lexidion.ico
UninstallDisplayIcon={app}\packaging\windows\lexidion.ico
UninstallDisplayName={#AppName}
Compression=lzma2/ultra64
SolidCompression=yes
LZMAUseSeparateProcess=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; Windows 10 1809 or later (Python 3.14 and WebView2 need it)
MinVersion=10.0.17763
WizardStyle=modern
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[InstallDelete]
; an update replaces the program files completely (no stale packages from an older version)
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\app"
Type: filesandordirs; Name: "{app}\annotation"
Type: filesandordirs; Name: "{app}\demo"
Type: filesandordirs; Name: "{app}\docs"
; left by versions <= 1.3.1, before the app was renamed from Corpus Workbench to Lexidion Lab
; (an update keeps the program folder those versions chose, %LOCALAPPDATA%\Programs\Corpus Workbench)
Type: files; Name: "{app}\CorpusWorkbench.pyw"
Type: files; Name: "{app}\packaging\windows\corpus-workbench.ico"
Type: files; Name: "{autoprograms}\Corpus Workbench.lnk"
Type: files; Name: "{autodesktop}\Corpus Workbench.lnk"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\python\pythonw.exe"; Parameters: "-E -s -X utf8 ""{app}\Lexidion.pyw"""; WorkingDir: "{app}"; IconFilename: "{app}\packaging\windows\lexidion.ico"; AppUserModelID: "LinguistCode.Lexidion"; Comment: "Corpus analysis: concordances, frequencies, collocations, keywords"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\python\pythonw.exe"; Parameters: "-E -s -X utf8 ""{app}\Lexidion.pyw"""; WorkingDir: "{app}"; IconFilename: "{app}\packaging\windows\lexidion.ico"; AppUserModelID: "LinguistCode.Lexidion"; Tasks: desktopicon

[Run]
Filename: "{app}\python\pythonw.exe"; Parameters: "-E -s -X utf8 ""{app}\Lexidion.pyw"""; WorkingDir: "{app}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
; an update started from the app (app/updater.py: /SILENT /RELAUNCH=1) starts the new version
Filename: "{app}\python\pythonw.exe"; Parameters: "-E -s -X utf8 ""{app}\Lexidion.pyw"""; WorkingDir: "{app}"; Flags: nowait; Check: Relaunch

[Code]
function Relaunch: Boolean;
begin
  Result := ExpandConstant('{param:relaunch|0}') = '1';
end;

[UninstallDelete]
; byte-code caches written at run time
Type: filesandordirs; Name: "{app}"
