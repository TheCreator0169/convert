; The program: Convert.exe and its runtime folder, one folder per version (build.ps1: PyInstaller --contents-directory).
; The folder of the installed version is never touched while the new one is copied, and Convert.exe is replaced last,
; so a setup that is cancelled, crashes or is killed leaves an app that still starts.
; Needs AppVersion and Payload (the PyInstaller folder). tests\test_installer.py compiles this file too.
#if !DirExists(AddBackslash(Payload) + "_internal-" + AppVersion)
  #error The payload has no runtime folder for this version: run build.ps1
#endif
#ifndef Hook
  #define Hook ""
#endif

[Files]
Source: "{#Payload}\_internal-{#AppVersion}\*"; DestDir: "{app}\_internal-{#AppVersion}"; Flags: recursesubdirs ignoreversion{#Hook}
Source: "{#Payload}\Convert.exe"; DestDir: "{app}"; Flags: ignoreversion; AfterInstall: RemoveOldRuntimes{#Hook}

[UninstallDelete]
Type: filesandordirs; Name: "{app}\_internal*"

[Code]
{ Runs once the new Convert.exe is in place: nothing uses the other runtime folders any more
  (_internal up to v0.2.10, _internal-X later, or one left by a stopped setup). }
procedure RemoveOldRuntimes();
var
  App: String;
  F: TFindRec;
begin
  App := ExpandConstant('{app}\');
  if FindFirst(App + '_internal*', F) then
  try
    repeat
      if (F.Attributes and FILE_ATTRIBUTE_DIRECTORY <> 0) and (CompareText(F.Name, '_internal-{#AppVersion}') <> 0) then
        DelTree(App + F.Name, True, True, True);
    until not FindNext(F);
  finally
    FindClose(F);
  end;
end;
