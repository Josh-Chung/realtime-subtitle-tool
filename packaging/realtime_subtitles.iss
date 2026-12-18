; The per-user installer for Realtime Subtitles (packaging-and-release.md PK2).
;
; Build it with packaging/make_installer.py after the one-folder build: it
; passes the version and finds Inno Setup's compiler. Every directive below
; was read from Inno Setup 7.1.1's own help file and examples (2026-12-12).
;
; It installs into the user's own Programs folder with no admin rights, adds
; a Start menu entry for the app (the windowed RealtimeSubtitles.exe), and
; ships an uninstaller. Uninstalling removes the program, its downloaded
; models and the test slice Test my PC downloaded; the save folder, the
; user's settings and PC-test recordings stay: they are the user's.
; The installer is unsigned (PK6): the friends' README shows the SmartScreen
; steps.

#ifndef AppVersion
  #error Build with packaging/make_installer.py, which passes the version (/DAppVersion=...)
#endif

[Setup]
; Fixed for good: later versions find and replace this install by it.
AppId=RealtimeSubtitles-c22f767b-eb27-43df-ae92-05e4c2becd3b
AppName=Realtime Subtitles
AppVersion={#AppVersion}
AppPublisher=Josh-Chung
AppPublisherURL=https://github.com/Josh-Chung/realtime-subtitle-tool
PrivilegesRequired=lowest
DefaultDirName={autopf}\Realtime Subtitles
DisableProgramGroupPage=yes
UninstallDisplayName=Realtime Subtitles
UninstallDisplayIcon={app}\RealtimeSubtitles.exe
WizardStyle=modern dynamic
Compression=lzma2
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\build\installer
OutputBaseFilename=RealtimeSubtitles-Setup-{#AppVersion}
; Setup speaks Windows' UI language (GetUserDefaultUILanguage, as the app's Follow Windows) when it is
; one of the three below, and English otherwise -- the first listed -- without asking (issue #5).
LanguageDetectionMethod=uilanguage
ShowLanguageDialog=no

[Languages]
; Inno Setup's own message files, from its install (Inno Setup License, docs/third-party-licenses.md).
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "zh_Hans"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"
Name: "zh_Hant"; MessagesFile: "compiler:Languages\ChineseTraditional.isl"

[Files]
Source: "..\build\dist\RealtimeSubtitles\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Realtime Subtitles"; Filename: "{app}\RealtimeSubtitles.exe"

[Run]
Filename: "{app}\RealtimeSubtitles.exe"; Description: "{cm:LaunchProgram,Realtime Subtitles}"; Flags: nowait postinstall skipifsilent

[Code]
// The data folder, found as src/realtime_subtitles/infra/paths.py finds it:
// RTS_DATA_DIR when it holds a folder, else the user's local app data. An
// empty RTS_DATA_DIR must never turn into the drive's root.
function DataRoot: String;
begin
  Result := Trim(GetEnv('RTS_DATA_DIR'));
  if Result = '' then
    Result := ExpandConstant('{localappdata}\RealtimeSubtitles');
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
  begin
    DelTree(AddBackslash(DataRoot) + 'models', True, True, True);
    // only the slice Test my PC fetched; test-sets goes too, but only if nothing else is in it
    DelTree(AddBackslash(DataRoot) + 'test-sets\ascend-slice', True, True, True);
    RemoveDir(AddBackslash(DataRoot) + 'test-sets');
  end;
end;
