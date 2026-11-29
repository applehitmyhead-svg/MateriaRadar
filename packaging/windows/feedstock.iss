#ifndef AppVersion
  #error "AppVersion must be supplied by packaging/build.py."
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
Name: "japanese"; MessagesFile: "vendor\Japanese.isl"
Name: "korean"; MessagesFile: "vendor\Korean.isl"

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

japanese.AppTitle=MateriaRadar｜市場価格情報センター
korean.AppTitle=MateriaRadar｜시장 가격 정보 센터
japanese.ShortcutName=MateriaRadar
korean.ShortcutName=MateriaRadar
japanese.DesktopShortcut=デスクトップにショートカットを作成
korean.DesktopShortcut=바탕 화면 바로 가기 만들기
japanese.LaunchApp=MateriaRadarを開く
korean.LaunchApp=MateriaRadar 열기
japanese.UpdateStillRunning=MateriaRadarが実行中です。終了してから更新を再試行してください。
korean.UpdateStillRunning=MateriaRadar가 실행 중입니다. 닫은 후 업데이트를 다시 시도하세요.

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

procedure RemoveObsoleteAppMetadata;
var
  RootPath, CurrentName, VersionPart, TargetPath: String;
  FindRec, RootRec: TFindRec;
  Index, Dots: Integer;
  ValidVersion: Boolean;
begin
  RootPath := ExpandFileName(ExpandConstant('{app}\_internal'));
  CurrentName := 'feedstock-{#AppVersion}.dist-info';
  if not FindFirst(RootPath, RootRec) then
    Exit;
  try
    if (RootRec.Attributes and FILE_ATTRIBUTE_REPARSE_POINT) <> 0 then
      Exit;
  finally
    FindClose(RootRec);
  end;
  if not DirExists(RootPath + '\' + CurrentName) then
    Exit;
  if FindFirst(RootPath + '\feedstock-*.dist-info', FindRec) then
  begin
    try
      repeat
        if ((FindRec.Attributes and FILE_ATTRIBUTE_DIRECTORY) <> 0) and
           ((FindRec.Attributes and FILE_ATTRIBUTE_REPARSE_POINT) = 0) and
           (CompareText(FindRec.Name, CurrentName) <> 0) then
        begin
          VersionPart := Copy(FindRec.Name, Length('feedstock-') + 1,
                              Length(FindRec.Name) - Length('feedstock-') - Length('.dist-info'));
          ValidVersion := (VersionPart <> '') and (Pos('..', VersionPart) = 0) and
                          (Copy(VersionPart, 1, 1) <> '.') and
                          (Copy(VersionPart, Length(VersionPart), 1) <> '.');
          Dots := 0;
          for Index := 1 to Length(VersionPart) do
          begin
            if VersionPart[Index] = '.' then
              Dots := Dots + 1
            else if (VersionPart[Index] < '0') or (VersionPart[Index] > '9') then
              ValidVersion := False;
          end;
          if ValidVersion and (Dots = 2) then
          begin
            TargetPath := ExpandFileName(RootPath + '\' + FindRec.Name);
            if CompareText(ExtractFileDir(TargetPath), RootPath) = 0 then
              if not DelTree(TargetPath, True, True, True) then
                Log('Retained obsolete app metadata: ' + TargetPath);
          end;
        end;
      until not FindNext(FindRec);
    finally
      FindClose(FindRec);
    end;
  end;
end;

function IsPlainInstalledPath(const Path: String; Directory: Boolean): Boolean;
var
  Entry: TFindRec;
begin
  Result := False;
  if not FindFirst(Path, Entry) then
    Exit;
  try
    Result := ((Entry.Attributes and FILE_ATTRIBUTE_REPARSE_POINT) = 0) and
              (((Entry.Attributes and FILE_ATTRIBUTE_DIRECTORY) <> 0) = Directory);
  finally
    FindClose(Entry);
  end;
end;

procedure RemoveObsoleteRuntimeFile(const LegacyName, ReplacementName, LegacyHash: String);
var
  AppPath, RootPath, TargetPath, ReplacementPath: String;
begin
  AppPath := ExpandFileName(ExpandConstant('{app}'));
  RootPath := ExpandFileName(AppPath + '\_internal');
  TargetPath := ExpandFileName(RootPath + '\' + LegacyName);
  ReplacementPath := ExpandFileName(RootPath + '\' + ReplacementName);
  if (CompareText(ExtractFileDir(RootPath), AppPath) <> 0) or
     (CompareText(ExtractFileDir(TargetPath), RootPath) <> 0) or
     (CompareText(ExtractFileDir(ReplacementPath), RootPath) <> 0) or
     not IsPlainInstalledPath(AppPath, True) or
     not IsPlainInstalledPath(RootPath, True) or
     not IsPlainInstalledPath(TargetPath, False) or
     not IsPlainInstalledPath(ReplacementPath, False) then
    Exit;
  try
    { Only remove known bytes from the retired official Python payload. }
    if CompareText(GetSHA256OfFile(TargetPath), LegacyHash) <> 0 then
    begin
      Log('Retained unrecognized legacy runtime file: ' + TargetPath);
      Exit;
    end;
    if DeleteFile(TargetPath) then
      Log('Removed obsolete owned runtime file: ' + TargetPath)
    else
      Log('Retained locked obsolete runtime file: ' + TargetPath);
  except
    Log('Retained obsolete runtime file: ' + TargetPath + ': ' + GetExceptionMessage);
  end;
end;

procedure RemoveObsoleteRuntimeFiles;
begin
  { Compile only when this payload replaces the old names with the new ones. }
#if FileExists(BundleDir + "\_internal\libssl-3-x64.dll") && !FileExists(BundleDir + "\_internal\libssl-3.dll")
  RemoveObsoleteRuntimeFile('libssl-3.dll', 'libssl-3-x64.dll',
    '1e4bc0638682bfcbb36f4465d6a2e9944d917a60f05ecc8ddf9e96847e05e13f');
#endif
#if FileExists(BundleDir + "\_internal\libcrypto-3-x64.dll") && !FileExists(BundleDir + "\_internal\libcrypto-3.dll")
  RemoveObsoleteRuntimeFile('libcrypto-3.dll', 'libcrypto-3-x64.dll',
    'e03dd02fdcfb791981c9962827cfcf495f2a47a514c1526efb57f847a9df514a');
#endif
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  LanguageCode: String;
begin
  if CurStep = ssPostInstall then
  begin
    RemoveObsoleteAppMetadata;
    if ActiveLanguage = 'english' then
      LanguageCode := 'en'
    else if ActiveLanguage = 'japanese' then
      LanguageCode := 'ja'
    else if ActiveLanguage = 'korean' then
      LanguageCode := 'ko'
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
    RemoveObsoleteRuntimeFiles;
  end;
end;
