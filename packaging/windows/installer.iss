#ifndef AppVersion
  #error AppVersion is required
#endif
#define AppName "MacroNet Transport"

[Setup]
AppId={{E867E23E-D3AD-4BE1-B249-ABF8243EAC60}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=Héctor Alonso Benítez García
AppPublisherURL=https://github.com/VanLinux/macronet-transport
AppSupportURL=mailto:prof.benitezgh@gmail.com
DefaultDirName={localappdata}\Programs\MacroNet Transport
DefaultGroupName={#AppName}
UsePreviousAppDir=yes
UsePreviousGroup=yes
DisableDirPage=auto
UninstallLogMode=append
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=..\..\dist\installer
OutputBaseFilename=MacroNet-Transport-{#AppVersion}-Windows-x64-Setup
SetupIconFile=..\..\build\windows\MacroNet.ico
UninstallDisplayIcon={app}\MacroNet.exe
LicenseFile=..\..\LICENSE
InfoAfterFile=LEEME.txt
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
AppMutex=MacroNetTransport-E867E23E-D3AD-4BE1-B249-ABF8243EAC60
SetupMutex=MacroNetTransport-Setup-E867E23E-D3AD-4BE1-B249-ABF8243EAC60
RestartApplications=no
UninstallDisplayName={#AppName} (incluye SUMO)

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Files]
Source: "..\..\dist\MacroNet\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\MacroNet Transport"; Filename: "{app}\MacroNet.exe"; WorkingDir: "{userdocs}"; IconFilename: "{app}\MacroNet.ico"
Name: "{autodesktop}\MacroNet Transport"; Filename: "{app}\MacroNet.exe"; WorkingDir: "{userdocs}"; IconFilename: "{app}\MacroNet.ico"
Name: "{group}\Desinstalar MacroNet Transport"; Filename: "{uninstallexe}"

[Run]
Filename: "{app}\MacroNet.exe"; Description: "Abrir MacroNet Transport"; Flags: nowait postinstall skipifsilent

[Code]
const
  UninstallKey = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{E867E23E-D3AD-4BE1-B249-ABF8243EAC60}_is1';

var
  PreviousDir: String;
  PreviousFiles: TArrayOfString;

// Las versiones ya distribuidas no creaban el mutex. Detectarlas sin cerrarlas.
function MacroNetRunning: Boolean;
var
  Locator, Services, Processes: Variant;
begin
  Result := False;
  try
    Locator := CreateOleObject('WbemScripting.SWbemLocator');
    Services := Locator.ConnectServer('.', 'root\CIMV2');
    Processes := Services.ExecQuery('SELECT Name FROM Win32_Process WHERE Name = ''MacroNet.exe''');
    Result := Processes.Count > 0;
  except
    Log('No se pudo consultar WMI; Restart Manager revisará los archivos en uso.');
  end;
end;

function InitializeSetup: Boolean;
var
  InstalledVersion: String;
  Current, Installed, ExecutableVersion: Int64;
begin
  Result := False;
  if RegKeyExists(HKCU, UninstallKey) then begin
    if not RegQueryStringValue(HKCU, UninstallKey, 'InstallLocation', PreviousDir) or
       (PreviousDir = '') then begin
      SuppressibleMsgBox('No se pudo identificar la instalación existente.', mbError, MB_OK, IDOK);
      exit;
    end;
    if not RegQueryStringValue(HKCU, UninstallKey, 'DisplayVersion', InstalledVersion) or
       not StrToVersion(InstalledVersion, Installed) or
       not StrToVersion('{#AppVersion}', Current) then begin
      SuppressibleMsgBox('No se pudo identificar la versión instalada.', mbError, MB_OK, IDOK);
      exit;
    end;
    if GetPackedVersion(AddBackslash(PreviousDir) + 'MacroNet.exe', ExecutableVersion) and
       (ComparePackedVersion(ExecutableVersion, Installed) > 0) then
      Installed := ExecutableVersion;
    if ComparePackedVersion(Installed, Current) > 0 then begin
      SuppressibleMsgBox('Ya tiene instalada una versión más reciente de MacroNet. ' +
        'No se permite instalar una versión anterior.', mbError, MB_OK, IDOK);
      exit;
    end;
    // Inno reutiliza la ubicación; el paso de preparación también la verifica.
    LoadStringsFromFile(AddBackslash(PreviousDir) + 'installed-files.txt', PreviousFiles);
  end;
  while MacroNetRunning do begin
    if WizardSilent then exit;
    if MsgBox('Guarde su ejercicio y cierre todas las ventanas de MacroNet Transport ' +
      'antes de continuar. Pulse Reintentar una vez cerrado.', mbConfirmation,
      MB_RETRYCANCEL) <> IDRETRY then exit;
  end;
  Result := True;
end;

procedure InitializeWizard;
begin
  if PreviousDir <> '' then
    WizardForm.DirEdit.Text := RemoveBackslashUnlessRoot(PreviousDir);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  if (PreviousDir <> '') and
     (CompareText(RemoveBackslashUnlessRoot(PreviousDir), WizardDirValue) <> 0) then
    Result := 'La actualización debe conservar la carpeta de instalación anterior.'
  else if MacroNetRunning then
    Result := 'Guarde su ejercicio y cierre MacroNet Transport antes de continuar.';
end;

// Evitar seguir enlaces simbólicos o uniones de directorios durante la limpieza.
function GetFileAttributesW(Name: String): LongWord;
  external 'GetFileAttributesW@kernel32.dll stdcall';

function SafeManagedFile(const RelativeName: String): Boolean;
var
  Segment, Remaining, Path: String;
  P: Integer;
  Attributes: LongWord;
begin
  Result := False;
  if (RelativeName = '') or (Pos(':', RelativeName) > 0) or
     (Pos('/', RelativeName) > 0) or (Pos('*', RelativeName) > 0) or
     (Pos('?', RelativeName) > 0) then exit;
  Path := RemoveBackslashUnlessRoot(ExpandConstant('{app}'));
  Remaining := RelativeName;
  repeat
    P := Pos('\', Remaining);
    if P > 0 then begin
      Segment := Copy(Remaining, 1, P - 1);
      Delete(Remaining, 1, P);
    end else
      Segment := Remaining;
    if (Segment = '') or (Segment = '.') or (Segment = '..') or
       (Segment <> Trim(Segment)) then exit;
    if Segment[Length(Segment)] = '.' then exit;
    Path := AddBackslash(Path) + Segment;
    Attributes := GetFileAttributesW(Path);
    if (Attributes = $FFFFFFFF) or ((Attributes and $400) <> 0) then exit;
  until P = 0;
  Result := FileExists(Path);
end;

procedure RemoveObsoleteFiles;
var
  NewFiles: TArrayOfString;
  Names: TStringList;
  I, Separator: Integer;
  RelativeName, OldHash, FullName: String;
begin
  if GetArrayLength(PreviousFiles) = 0 then exit;
  if not LoadStringsFromFile(ExpandConstant('{app}\installed-files.txt'), NewFiles) then exit;
  Names := TStringList.Create;
  try
    Names.Sorted := True;
    for I := 0 to GetArrayLength(NewFiles) - 1 do begin
      Separator := Pos('|', NewFiles[I]);
      if Separator = 0 then exit;
      Names.Add(Copy(NewFiles[I], 1, Separator - 1));
    end;
    for I := 0 to GetArrayLength(PreviousFiles) - 1 do begin
      Separator := Pos('|', PreviousFiles[I]);
      if Separator = 0 then continue;
      RelativeName := Copy(PreviousFiles[I], 1, Separator - 1);
      OldHash := Copy(PreviousFiles[I], Separator + 1, 64);
      if (Names.IndexOf(RelativeName) >= 0) or (Length(OldHash) <> 64) or
         not SafeManagedFile(RelativeName) then continue;
      FullName := ExpandConstant('{app}\') + RelativeName;
      // No eliminar archivos modificados por el usuario ni carpetas completas.
      try
        if CompareText(GetSHA256OfFile(FullName), OldHash) = 0 then begin
          if DeleteFile(FullName) then Log('Componente obsoleto retirado: ' + RelativeName);
        end;
      except
        Log('Se conserva el archivo que no se pudo verificar: ' + RelativeName);
      end;
    end;
  finally
    Names.Free;
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then RemoveObsoleteFiles;
end;
