#ifndef AppVersion
  #define AppVersion "0.3.12"
#endif
#ifndef BundleDir
  #define BundleDir "..\..\dist\Feedstock"
#endif
#ifndef ArtifactDir
  #define ArtifactDir "..\..\dist\artifacts"
#endif
#ifndef RequireSeed
  #define RequireSeed 1
#endif
#if Int(RequireSeed) != 1
  #error "No-seed builds are test ZIPs only; they cannot become installers."
#endif
#if !FileExists(BundleDir + "\_internal\seed\manifest.json")
  #error "A complete seed is required. Run packaging/build.py --require-seed --installer."
#endif
#if FileExists(BundleDir + "\_internal\TEST-BUILD.txt")
  #error "This is a no-seed test bundle, not an installer input."
#endif

[Setup]
AppId={{994BEFD4-A751-4B5E-B128-3B0623D31C4B}
AppName={cm:AppTitle}
AppVersion={#AppVersion}
AppPublisher=MateriaRadar
VersionInfoCompany=MateriaRadar
VersionInfoDescription=原料海巡雷達 / MateriaRadar
VersionInfoProductName=原料海巡雷達 / MateriaRadar
DefaultDirName={localappdata}\Programs\Feedstock
DefaultGroupName={cm:ShortcutName}
UsePreviousGroup=no
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir={#ArtifactDir}
OutputBaseFilename=MateriaRadar-{#AppVersion}-windows-x64-setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
SetupIconFile={#BundleDir}\_internal\feedstock\assets\branding\materia-compass.ico
UninstallDisplayIcon={app}\Feedstock.exe
CloseApplications=no
RestartApplications=no
DisableProgramGroupPage=yes
SetupLogging=yes

[Languages]
Name: "chinesetraditional"; MessagesFile: "vendor\ChineseTraditional.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:DesktopShortcut}"; Flags: unchecked

[CustomMessages]
chinesetraditional.AppTitle=原料海巡雷達｜市場價格資訊中心
english.AppTitle=MateriaRadar | Market Price Information Center
chinesetraditional.ShortcutName=原料海巡雷達
english.ShortcutName=MateriaRadar
chinesetraditional.DesktopShortcut=建立桌面捷徑
english.DesktopShortcut=Create a desktop shortcut
chinesetraditional.LaunchApp=開啟原料海巡雷達
english.LaunchApp=Open MateriaRadar
chinesetraditional.UpdateStillRunning=原料海巡雷達仍在執行。請關閉程式後再重試更新。
english.UpdateStillRunning=MateriaRadar is still running. Close it and retry the update.

[Files]
Source: "{#BundleDir}\*"; DestDir: "{app}"; Excludes: "_internal\seed\*"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#BundleDir}\_internal\seed\*"; DestDir: "{app}\_internal\seed"; Flags: ignoreversion recursesubdirs createallsubdirs nocompression
Source: "vendor\INNO-LICENSE.txt"; DestDir: "{app}\_internal\licenses\inno-setup"; Flags: ignoreversion

[Icons]
Name: "{group}\{cm:ShortcutName}"; Filename: "{app}\Feedstock.exe"; IconFilename: "{app}\_internal\feedstock\assets\branding\materia-compass.ico"
Name: "{autodesktop}\{cm:ShortcutName}"; Filename: "{app}\Feedstock.exe"; IconFilename: "{app}\_internal\feedstock\assets\branding\materia-compass.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\Feedstock.exe"; Description: "{cm:LaunchApp}"; Flags: nowait postinstall skipifsilent unchecked
Filename: "{app}\Feedstock.exe"; Flags: nowait skipifnotsilent; Check: IsMateriaRadarUpdate

[UninstallRun]
Filename: "{app}\feedstock-cli.exe"; Parameters: "desktop-schedule remove --owned-only"; WorkingDir: "{app}"; Flags: runhidden waituntilterminated skipifdoesntexist; RunOnceId: "RemoveOwnedFeedstockSchedule"

; Deliberately no [UninstallDelete]: DB, settings and exported books are user data.
; The installer never registers, replaces or starts a scheduled task.

[Code]
function OpenProcess(dwDesiredAccess: LongWord; bInheritHandle: Boolean; dwProcessId: LongWord): THandle;
  external 'OpenProcess@kernel32.dll stdcall';
function WaitForSingleObject(hHandle: THandle; dwMilliseconds: LongWord): LongWord;
  external 'WaitForSingleObject@kernel32.dll stdcall';
function CloseHandle(hObject: THandle): Boolean;
  external 'CloseHandle@kernel32.dll stdcall';

function IsMateriaRadarUpdate: Boolean;
begin
  Result := ExpandConstant('{param:MateriaRadarUpdate|0}') = '1';
end;

function InitializeSetup: Boolean;
var
  ProcessId: Integer;
  ProcessHandle: THandle;
  WaitResult: LongWord;
begin
  Result := True;
  if not IsMateriaRadarUpdate then
    Exit;
  ProcessId := StrToIntDef(ExpandConstant('{param:UpdateProcessId|0}'), 0);
  if ProcessId <= 0 then
  begin
    Result := False;
    Exit;
  end;
  { Wait for the requesting app to exit; never terminate it or another user's app. }
  ProcessHandle := OpenProcess($00100000, False, ProcessId);
  if ProcessHandle <> 0 then
  begin
    WaitResult := WaitForSingleObject(ProcessHandle, 30000);
    CloseHandle(ProcessHandle);
    Result := WaitResult = 0;
    if not Result then
      MsgBox(ExpandConstant('{cm:UpdateStillRunning}'), mbError, MB_OK);
  end;
end;

procedure RenameOwnedShortcut(const OldPath, NewPath: String);
var
  Shell, OldLink, NewLink: Variant;
  AppExecutable: String;
begin
  if (CompareText(OldPath, NewPath) = 0) or not FileExists(OldPath) then
    Exit;
  try
    Shell := CreateOleObject('WScript.Shell');
    OldLink := Shell.CreateShortcut(OldPath);
    AppExecutable := ExpandConstant('{app}\Feedstock.exe');
    if CompareText(OldLink.TargetPath, AppExecutable) <> 0 then
      Exit;
    if FileExists(NewPath) then
    begin
      NewLink := Shell.CreateShortcut(NewPath);
      if CompareText(NewLink.TargetPath, AppExecutable) <> 0 then
        Exit;
    end
    else
    begin
      ForceDirectories(ExtractFileDir(NewPath));
      NewLink := Shell.CreateShortcut(NewPath);
      NewLink.TargetPath := AppExecutable;
      NewLink.Arguments := OldLink.Arguments;
      NewLink.WorkingDirectory := OldLink.WorkingDirectory;
      NewLink.WindowStyle := OldLink.WindowStyle;
      NewLink.Description := ExpandConstant('{cm:AppTitle}');
      NewLink.IconLocation := ExpandConstant('{app}\_internal\feedstock\assets\branding\materia-compass.ico') + ',0';
      NewLink.Save;
    end;
    if not DeleteFile(OldPath) then
      Log('Unable to remove the replaced legacy shortcut: ' + OldPath);
  except
    Log('Legacy shortcut was retained: ' + OldPath + ': ' + GetExceptionMessage);
  end;
end;

procedure RemoveOwnedShortcut(const Path: String);
var
  Shell, Link: Variant;
begin
  if not FileExists(Path) then
    Exit;
  try
    Shell := CreateOleObject('WScript.Shell');
    Link := Shell.CreateShortcut(Path);
    if CompareText(Link.TargetPath, ExpandConstant('{app}\Feedstock.exe')) = 0 then
      DeleteFile(Path);
  except
    Log('Shortcut was retained: ' + Path + ': ' + GetExceptionMessage);
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then
  begin
    RemoveOwnedShortcut(ExpandConstant('{autodesktop}\原料海巡雷達.lnk'));
    RemoveOwnedShortcut(ExpandConstant('{autodesktop}\MateriaRadar.lnk'));
    RemoveOwnedShortcut(ExpandConstant('{autodesktop}\原料海巡引擎.lnk'));
    RemoveOwnedShortcut(ExpandConstant('{autodesktop}\原料羅盤.lnk'));
    RemoveOwnedShortcut(ExpandConstant('{autodesktop}\MateriaCompass.lnk'));
    RemoveOwnedShortcut(ExpandConstant('{autodesktop}\MateriaCampass.lnk'));
    RemoveOwnedShortcut(ExpandConstant('{userprograms}\原料海巡雷達\原料海巡雷達.lnk'));
    RemoveOwnedShortcut(ExpandConstant('{userprograms}\MateriaRadar\MateriaRadar.lnk'));
    RemoveOwnedShortcut(ExpandConstant('{userprograms}\原料海巡引擎\原料海巡引擎.lnk'));
    RemoveOwnedShortcut(ExpandConstant('{userprograms}\原料羅盤\原料羅盤.lnk'));
    RemoveOwnedShortcut(ExpandConstant('{userprograms}\MateriaCompass\MateriaCompass.lnk'));
    RemoveOwnedShortcut(ExpandConstant('{userprograms}\MateriaCampass\MateriaCampass.lnk'));
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  LanguageCode: String;
begin
  if CurStep = ssPostInstall then
  begin
    if ActiveLanguage = 'english' then
      LanguageCode := 'en'
    else
      LanguageCode := 'zh-TW';
    if not SaveStringToFile(ExpandConstant('{app}\ui-language.txt'), LanguageCode, False) then
      RaiseException('Unable to save the application language.');
    RenameOwnedShortcut(ExpandConstant('{autodesktop}\Feedstock.lnk'),
                        ExpandConstant('{autodesktop}\{cm:ShortcutName}.lnk'));
    RenameOwnedShortcut(ExpandConstant('{autodesktop}\原料羅盤.lnk'),
                        ExpandConstant('{autodesktop}\{cm:ShortcutName}.lnk'));
    RenameOwnedShortcut(ExpandConstant('{autodesktop}\原料海巡引擎.lnk'),
                        ExpandConstant('{autodesktop}\{cm:ShortcutName}.lnk'));
    RenameOwnedShortcut(ExpandConstant('{autodesktop}\MateriaCompass.lnk'),
                        ExpandConstant('{autodesktop}\{cm:ShortcutName}.lnk'));
    RenameOwnedShortcut(ExpandConstant('{autodesktop}\MateriaCampass.lnk'),
                        ExpandConstant('{autodesktop}\{cm:ShortcutName}.lnk'));
    RenameOwnedShortcut(ExpandConstant('{autodesktop}\原料海巡雷達.lnk'),
                        ExpandConstant('{autodesktop}\{cm:ShortcutName}.lnk'));
    RenameOwnedShortcut(ExpandConstant('{autodesktop}\MateriaRadar.lnk'),
                        ExpandConstant('{autodesktop}\{cm:ShortcutName}.lnk'));
    RenameOwnedShortcut(ExpandConstant('{userprograms}\Feedstock\Feedstock.lnk'),
                        ExpandConstant('{group}\{cm:ShortcutName}.lnk'));
    RenameOwnedShortcut(ExpandConstant('{userprograms}\原料羅盤\原料羅盤.lnk'),
                        ExpandConstant('{group}\{cm:ShortcutName}.lnk'));
    RenameOwnedShortcut(ExpandConstant('{userprograms}\原料海巡引擎\原料海巡引擎.lnk'),
                        ExpandConstant('{group}\{cm:ShortcutName}.lnk'));
    RenameOwnedShortcut(ExpandConstant('{userprograms}\MateriaCompass\MateriaCompass.lnk'),
                        ExpandConstant('{group}\{cm:ShortcutName}.lnk'));
    RenameOwnedShortcut(ExpandConstant('{userprograms}\MateriaCampass\MateriaCampass.lnk'),
                        ExpandConstant('{group}\{cm:ShortcutName}.lnk'));
    RenameOwnedShortcut(ExpandConstant('{userprograms}\原料海巡雷達\原料海巡雷達.lnk'),
                        ExpandConstant('{group}\{cm:ShortcutName}.lnk'));
    RenameOwnedShortcut(ExpandConstant('{userprograms}\MateriaRadar\MateriaRadar.lnk'),
                        ExpandConstant('{group}\{cm:ShortcutName}.lnk'));
  end;
end;
