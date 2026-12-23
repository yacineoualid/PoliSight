; Installer of PoliSight for one person, on Windows (docs/SPEC_PHASE3.md, section 5.1).
; Compiled by tools/build_windows.py, which gives Version, Source and Output. No administrator rights: everything
; goes in the user's profile. The studies are in another folder, which neither an upgrade nor a removal touches.

#define Name "PoliSight"

[Setup]
AppId={{6E0B1C52-6B0F-4C0E-9C1D-0B5B4F6A7D11}
AppName={#Name}
AppVersion={#Version}
AppPublisher=PoliSight contributors
AppPublisherURL=https://github.com/yacineoualid/PoliSight
VersionInfoVersion={#FileVersion}
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\{#Name}
DisableProgramGroupPage=yes
DisableDirPage=auto
LicenseFile={#Source}\LICENSE
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
; The program holds this mutex while it runs: the installer asks to stop it first.
AppMutex=PoliSightPersonal
OutputDir={#Output}
OutputBaseFilename=PoliSight-{#Version}-windows-x64
SetupIconFile=polisight.ico
UninstallDisplayIcon={app}\polisight.ico
UninstallDisplayName={#Name}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"

[CustomMessages]
en.Open=Start PoliSight
fr.Open=Démarrer PoliSight
en.Model=PoliSight - language model
fr.Model=PoliSight - modèle de langue
en.OpenModel=Then install a local language model (optional, 3 to 5 GB; can be done later)
fr.OpenModel=Installer ensuite un modèle de langue local (facultatif, 3 à 5 Go ; possible plus tard)
en.Desktop=Put a shortcut on the desktop
fr.Desktop=Mettre un raccourci sur le bureau
en.Kept=PoliSight has been removed. Your studies are kept in this folder:%n%n%1%n%nDelete it yourself if you no longer need them.
fr.Kept=PoliSight a été retiré. Vos études sont conservées dans ce dossier :%n%n%1%n%nSupprimez-le vous-même si vous n'en avez plus besoin.

[Tasks]
Name: "desktop"; Description: "{cm:Desktop}"; Flags: unchecked

[InstallDelete]
; An upgrade starts from an empty program folder: no module of the version before stays.
Type: filesandordirs; Name: "{app}\python"

[Files]
Source: "{#Source}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#Name}"; Filename: "{app}\python\python.exe"; Parameters: "-m polisight.cli personal"; WorkingDir: "{app}"; IconFilename: "{app}\polisight.ico"
Name: "{autoprograms}\{cm:Model}"; Filename: "{app}\python\python.exe"; Parameters: "-m polisight.cli setup"; WorkingDir: "{app}"; IconFilename: "{app}\polisight.ico"
Name: "{autodesktop}\{#Name}"; Filename: "{app}\python\python.exe"; Parameters: "-m polisight.cli personal"; WorkingDir: "{app}"; IconFilename: "{app}\polisight.ico"; Tasks: desktop

[Run]
Filename: "{app}\python\python.exe"; Parameters: "-m polisight.cli personal"; WorkingDir: "{app}"; Description: "{cm:Open}"; Flags: nowait postinstall skipifsilent
; Another program: PoliSight itself downloads nothing. It asks before it does.
Filename: "{app}\python\python.exe"; Parameters: "-m polisight.cli setup"; WorkingDir: "{app}"; Description: "{cm:OpenModel}"; Flags: nowait postinstall skipifsilent unchecked

[UninstallDelete]
Type: filesandordirs; Name: "{app}\python"
; The engine and the model that the assistant brought: nothing of the person's work is in this folder.
Type: filesandordirs; Name: "{localappdata}\{#Name}-model"

[Code]
procedure CurUninstallStepChanged(Step: TUninstallStep);
begin
  if (Step = usPostUninstall) and not UninstallSilent then
    if DirExists(ExpandConstant('{localappdata}\{#Name}')) then
      MsgBox(FmtMessage(CustomMessage('Kept'), [ExpandConstant('{localappdata}\{#Name}')]), mbInformation, MB_OK);
end;
