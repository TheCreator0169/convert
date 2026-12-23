; Built by build.ps1: iscc /DAppVersion=0.1.0 installer\convert.iss  (needs Inno Setup 6)
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{7D3B1C52-9A4E-4F0B-8E21-5C6A0D94B7F3}
AppName=Convert
AppVersion={#AppVersion}
AppPublisher=TheCreator0169
AppCopyright=Copyright (c) 2026 TheCreator0169. MIT License.
VersionInfoVersion={#AppVersion}
VersionInfoCopyright=Copyright (c) 2026 TheCreator0169. MIT License.
VersionInfoProductName=Convert
VersionInfoDescription=Convert for Windows setup
; Program Files, admin only: setup and uninstall run scripts elevated, so no program running as the user may rewrite them.
; Never add PrivilegesRequiredOverridesAllowed: a per-user install would bring that back.
DefaultDirName={commonpf64}\Convert
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
PrivilegesRequired=admin
; HKCU and user folders are only reached as the original user (runasoriginaluser, ExecAsOriginalUser) or to clean up.
UsedUserAreasWarning=no
OutputDir=..\dist
OutputBaseFilename=Convert-Setup-v{#AppVersion}
SetupIconFile=..\assets\convert.ico
UninstallDisplayIcon={app}\Convert.exe
Compression=lzma2
SolidCompression=yes
CloseApplications=yes
LicenseFile=..\LICENSE
DisableWelcomePage=yes
DisableDirPage=yes
DisableReadyPage=yes
WizardSizePercent=100

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[CustomMessages]
english.DeleteSettings=Also delete your Convert settings?
french.DeleteSettings=Supprimer aussi les parametres de Convert ?
english.FfmpegFound=ffmpeg was found: audio and video conversion is available.
french.FfmpegFound=ffmpeg a ete trouve : la conversion audio et video est disponible.
english.FfmpegMissing=ffmpeg was not found. Images and documents work now; audio and video need ffmpeg. To install it, open a terminal and run: winget install Gyan.FFmpeg  (then restart Convert).
french.FfmpegMissing=ffmpeg est introuvable. Les images et les documents fonctionnent; l'audio et la video demandent ffmpeg. Pour l'installer, ouvrez un terminal et lancez : winget install Gyan.FFmpeg  (puis relancez Convert).
english.Win11Menu=Show Convert in the Windows 11 right-click menu (adds a certificate to this PC)
french.Win11Menu=Afficher Convert dans le menu clic droit de Windows 11 (ajoute un certificat a ce PC)
english.FfmpegTitle=ffmpeg
french.FfmpegTitle=ffmpeg
english.FfmpegWhy=Needed for audio and video.
french.FfmpegWhy=Necessaire pour l'audio et la video.
english.FfmpegNotFound=ffmpeg was not found on this PC.
french.FfmpegNotFound=ffmpeg n'a pas ete trouve sur ce PC.
english.FfmpegInstall=Install ffmpeg now (downloaded by winget, Gyan.FFmpeg; you accept its licence)
french.FfmpegInstall=Installer ffmpeg maintenant (telecharge par winget, Gyan.FFmpeg ; vous acceptez sa licence)
english.FfmpegInstalling=Installing ffmpeg, this can take a few minutes...
french.FfmpegInstalling=Installation de ffmpeg, cela peut prendre quelques minutes...
english.OpenConvert=Open Convert
french.OpenConvert=Ouvrir Convert
english.AppRunning=Convert is already running. Close it, then click OK to continue, or Cancel to quit.
french.AppRunning=Convert est deja ouvert. Fermez-le, puis cliquez sur OK pour continuer, ou sur Annuler pour quitter.

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "win11menu"; Description: "{cm:Win11Menu}"; GroupDescription: "{cm:AdditionalIcons}"; Check: IsWin11

[Files]
; Anything else PyInstaller puts beside the exe. The program itself is in runtime.iss, included last.
; The excludes start with \ : without it, "Assets\*" also dropped _internal\assets (window icon and arrows), from v0.2.4 to v0.2.8.
Source: "..\dist\Convert\*"; DestDir: "{app}"; Excludes: "\win11\*,\ConvertMenu.dll,\Assets\*,\Convert.exe,\_internal-{#AppVersion}\*"; Flags: recursesubdirs ignoreversion skipifsourcedoesntexist
; The Windows 11 menu files go only to Windows 11
Source: "..\dist\Convert\ConvertMenu.dll"; DestDir: "{app}"; Flags: ignoreversion; Check: IsWin11
Source: "..\dist\Convert\win11\*"; DestDir: "{app}\win11"; Flags: ignoreversion; Check: IsWin11
Source: "..\dist\Convert\Assets\*"; DestDir: "{app}\Assets"; Flags: ignoreversion recursesubdirs; Check: IsWin11
Source: "migrate.ps1"; DestDir: "{app}"; Flags: ignoreversion
; Convert.exe and its runtime: must stay the last [Files] entries
#define Payload AddBackslash(SourcePath) + "..\dist\Convert"
#include "runtime.iss"

[Icons]
Name: "{autoprograms}\Convert"; Filename: "{app}\Convert.exe"
Name: "{autodesktop}\Convert"; Filename: "{app}\Convert.exe"; Tasks: desktopicon

[Run]
; First, as the user: removes the per-user install of v0.2.11 and earlier. Must come before register.ps1.
Filename: "{sysnative}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\migrate.ps1"""; Flags: runhidden runasoriginaluser
; Adds "Convert" to the Explorer right-click menu (HKCU only)
Filename: "{app}\Convert.exe"; Parameters: "--install-menu"; Flags: runhidden runasoriginaluser
; Windows 11 top-level entry: a signed sparse package. Step 1 (setup is already elevated) trusts its certificate; step 2 registers the package for this account only.
; A failure leaves the classic entry working.
Filename: "{sysnative}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\win11\register.ps1"" -AppDir ""{app}"" -TrustOnly"; Flags: runhidden; Tasks: win11menu; Check: Win11Ready
Filename: "{sysnative}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\win11\register.ps1"" -AppDir ""{app}"""; Flags: runhidden runasoriginaluser; Tasks: win11menu; Check: Win11Ready
Filename: "{app}\Convert.exe"; Description: "{cm:OpenConvert}"; Flags: postinstall nowait skipifsilent runasoriginaluser

[UninstallRun]
; The uninstaller is elevated: same account, unless another administrator typed their password (see docs\known-issues.md).
Filename: "{sysnative}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\win11\unregister.ps1"""; Flags: runhidden; RunOnceId: "RemoveWin11Menu"; Check: Win11Installed
Filename: "{sysnative}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\win11\unregister.ps1"" -CertOnly"; Flags: runhidden; RunOnceId: "RemoveWin11Cert"; Check: Win11Installed
Filename: "{app}\Convert.exe"; Parameters: "--uninstall-menu"; Flags: runhidden; RunOnceId: "RemoveMenu"
; Logs are not user data: remove them (rmdir does not follow a junction). Settings (%APPDATA%\Convert) are asked below.
Filename: "{cmd}"; Parameters: "/d /c rmdir /s /q ""{localappdata}\Convert"""; Flags: runhidden; RunOnceId: "RemoveLogs"

[Code]
{ The app holds the mutex "Local\Convert-GUI-<login>" (convert_win\ui.py claim_first). Setup and the app share the session namespace,
  so the unprefixed name and the Local\ name are the same object; both are checked. }
function AppMutexNames(): String;
var
  User: String;
begin
  { Python's getpass.getuser() takes the first non-empty of LOGNAME, USER, LNAME, USERNAME; do the same, then the account name. }
  User := GetEnv('LOGNAME');
  if User = '' then User := GetEnv('USER');
  if User = '' then User := GetEnv('LNAME');
  if User = '' then User := GetEnv('USERNAME');
  if User = '' then User := GetUserNameString;
  Result := 'Convert-GUI-' + User + ',Local\Convert-GUI-' + User;
end;

{ True when Convert is running and the user clicked Cancel. Silent runs never block: CloseApplications handles the app. }
function AppBlocks(Silent: Boolean): Boolean;
var
  Msg: String;
begin
  Result := False;
  if Silent then Exit;
  Msg := CustomMessage('AppRunning');
  while CheckForMutexes(AppMutexNames()) do
  begin
    if MsgBox(Msg, mbError, MB_OKCANCEL) = IDCANCEL then
    begin
      Result := True;
      Exit;
    end;
  end;
end;

function IsWin11(): Boolean;
var
  V: TWindowsVersion;
begin
  GetWindowsVersionEx(V);
  Result := (V.Major = 10) and (V.Build >= 22000);
end;

// skipifdoesntexist is not used: it looks for the sysnative path through file redirection and can skip the entry silently.
function Win11Ready(): Boolean;
begin
  Result := IsWin11() and FileExists(ExpandConstant('{app}\win11\register.ps1'));
end;

function Win11Installed(): Boolean;
begin
  Result := FileExists(ExpandConstant('{app}\win11\unregister.ps1'));
end;

{ ffmpeg is not bundled. When it is missing and winget is there, one page offers to install it (ticked, the user may untick). }
var
  FfmpegPage: TInputOptionWizardPage;

function WingetExe(): String;
begin
  Result := ExpandConstant('{localappdata}\Microsoft\WindowsApps\winget.exe');
end;

function HasFfmpeg(): Boolean;
begin
  { winget puts ffmpeg in Links; a program started before that does not have it on its PATH yet }
  Result := (FileSearch('ffmpeg.exe', GetEnv('PATH')) <> '')
    or FileExists(ExpandConstant('{localappdata}\Microsoft\WinGet\Links\ffmpeg.exe'));
end;

{ /ffmpegpage=1 shows the page on a PC that already has ffmpeg, to try it }
function OfferFfmpeg(): Boolean;
begin
  Result := FileExists(WingetExe()) and (not HasFfmpeg() or (ExpandConstant('{param:ffmpegpage|0}') = '1'));
end;

procedure InitializeWizard();
begin
  FfmpegPage := CreateInputOptionPage(wpSelectTasks, CustomMessage('FfmpegTitle'), CustomMessage('FfmpegWhy'),
    CustomMessage('FfmpegNotFound'), False, False);
  FfmpegPage.Add(CustomMessage('FfmpegInstall'));
  FfmpegPage.Values[0] := True;
  { moving from the per-user install: setup does not remember its tasks, so keep the desktop shortcut the user had }
  if FileExists(ExpandConstant('{userdesktop}\Convert.lnk')) then WizardSelectTasks('desktopicon');
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := (PageID = FfmpegPage.ID) and not OfferFfmpeg();
end;

{ An upgrade: unregister the old package first, so Explorer's COM host lets go of ConvertMenu.dll before the files are replaced. }
procedure CurStepChanged(CurStep: TSetupStep);
var
  Script: String;
  Code: Integer;
begin
  if CurStep = ssInstall then
  begin
    Script := ExpandConstant('{app}\win11\unregister.ps1');
    if FileExists(Script) then
      ExecAsOriginalUser(ExpandConstant('{sysnative}\WindowsPowerShell\v1.0\powershell.exe'),
        '-NoProfile -ExecutionPolicy Bypass -File "' + Script + '"', '', SW_HIDE, ewWaitUntilTerminated, Code);
    { the menu was unticked: its certificate must not stay trusted. Elevated: the store is machine-wide. }
    if FileExists(Script) and not WizardIsTaskSelected('win11menu') then
      Exec(ExpandConstant('{sysnative}\WindowsPowerShell\v1.0\powershell.exe'),
        '-NoProfile -ExecutionPolicy Bypass -File "' + Script + '" -CertOnly', '', SW_HIDE, ewWaitUntilTerminated, Code);
  end;
  { never in a silent run: nobody saw the box. A failure shows on the last page, with the command to type. }
  if (CurStep = ssPostInstall) and not WizardSilent and OfferFfmpeg() and FfmpegPage.Values[0] then
  begin
    WizardForm.StatusLabel.Caption := CustomMessage('FfmpegInstalling');
    ExecAsOriginalUser(WingetExe(), 'install -e --id Gyan.FFmpeg --source winget --accept-package-agreements --accept-source-agreements',
      '', SW_SHOWNORMAL, ewWaitUntilTerminated, Code);
  end;
end;

function InitializeSetup(): Boolean;
begin
  Result := not AppBlocks(WizardSilent);
end;

function InitializeUninstall(): Boolean;
begin
  Result := not AppBlocks(UninstallSilent);
end;

{ Last page: say whether ffmpeg is there. }
procedure CurPageChanged(CurPageID: Integer);
var
  Note: String;
begin
  if CurPageID = wpFinished then
  begin
    if HasFfmpeg() then
      Note := CustomMessage('FfmpegFound')
    else
      Note := CustomMessage('FfmpegMissing');
    WizardForm.FinishedLabel.Caption := WizardForm.FinishedLabel.Caption + #13#10#13#10 + Note;
  end;
end;

{ Safety net: --uninstall-menu normally removes the Explorer verbs; if it failed, remove them here (HKCU only, only our own key). }
procedure RemoveMenuVerbs;
var
  Exts: String;
  P: Integer;
begin
  Exts := 'mp3,m4a,aac,wav,aiff,aif,flac,opus,ogg,oga,wma,ac3,wv,mp2,mp4,mov,webm,mkv,avi,m4v,wmv,flv,mpg,mpeg,3gp,jpg,jpeg,png,heic,heif,avif,webp,tif,tiff,gif,bmp,svg,ico,psd,tga,jp2,jxl,epub,cbz,srt,vtt,ass,csv,json,txt,md,markdown,html,htm,rtf,doc,docx,odt,pdf,';
  while Exts <> '' do
  begin
    P := Pos(',', Exts);
    RegDeleteKeyIncludingSubkeys(HKCU, 'Software\Classes\SystemFileAssociations\.' + Copy(Exts, 1, P - 1) + '\shell\Convert');
    Delete(Exts, 1, P);
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Code: Integer;
begin
  if CurUninstallStep = usPostUninstall then RemoveMenuVerbs;
  if (CurUninstallStep = usPostUninstall) and DirExists(ExpandConstant('{userappdata}\Convert')) then
    if SuppressibleMsgBox(CustomMessage('DeleteSettings'), mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES then  { silent: keep the settings }
      Exec(ExpandConstant('{cmd}'), ExpandConstant('/d /c rmdir /s /q "{userappdata}\Convert"'), '', SW_HIDE, ewWaitUntilTerminated, Code);
end;
