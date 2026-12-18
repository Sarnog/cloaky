; Inno Setup-script: maakt van de PyInstaller-map één offline Cloaky-setup.exe
; Aanroep: ISCC /DVersie=x.y.z packaging\cloaky.iss (vanuit de repo-root, na PyInstaller)

#define Naam "Cloaky"
#define Exe "Cloaky.exe"

[Setup]
; Vaste AppId: zo herkent Windows een nieuwe versie als update van dezelfde app
AppId={{6F3C1E2A-8B4D-4C7E-9A51-2D7B0E9C4F13}
AppName={#Naam}
AppVersion={#Versie}
AppPublisher=Sarnog
AppPublisherURL=https://github.com/Sarnog/cloaky
DefaultDirName={autopf}\{#Naam}
DefaultGroupName={#Naam}
DisableProgramGroupPage=yes
; Standaard alleen voor de huidige gebruiker (geen beheerdersrechten nodig); kiesbaar in de setup
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
SetupIconFile=..\cloaky\gui\cloaky.ico
UninstallDisplayIcon={app}\{#Exe}
OutputDir=..\dist
OutputBaseFilename={#Naam}-{#Versie}-setup
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
; Een draaiende Cloaky altijd afsluiten (ook zonder vraag) en na de update niet automatisch herstarten
CloseApplications=force
RestartApplications=no

[Languages]
; De naam is dezelfde code als de taalbestanden van de app (cloaky\talen\<code>.json)
Name: "nl"; MessagesFile: "compiler:Languages\Dutch.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "de"; MessagesFile: "compiler:Languages\German.isl"
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"

[CustomMessages]
nl.ExeVast=Het bestaande Cloaky.exe kan niet worden vervangen: een ander programma (bijvoorbeeld een virusscanner) houdt het vast. Wacht een halve minuut en probeer de installatie opnieuw.
en.ExeVast=The existing Cloaky.exe cannot be replaced: another program (for example a virus scanner) is holding it. Wait half a minute and try the installation again.
de.ExeVast=Die vorhandene Cloaky.exe kann nicht ersetzt werden: Ein anderes Programm (zum Beispiel ein Virenscanner) hält sie fest. Warten Sie eine halbe Minute und versuchen Sie die Installation erneut.
fr.ExeVast=Le fichier Cloaky.exe existant ne peut pas être remplacé : un autre programme (par exemple un antivirus) le retient. Attendez une demi-minute et relancez l'installation.

[Tasks]
Name: "bureaublad"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[InstallDelete]
; Bij een update eerst de oude bundel weg, zodat er geen verouderde DLL's achterblijven
Type: filesandordirs; Name: "{app}\_internal"
; Restanten van een eerder weggezet exe-bestand (zie VrijmakenExe)
Type: files; Name: "{app}\{#Exe}.oud*"

[UninstallDelete]
Type: files; Name: "{app}\{#Exe}.oud*"

[Files]
Source: "..\dist\{#Naam}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"

[Icons]
Name: "{autoprograms}\{#Naam}"; Filename: "{app}\{#Exe}"
Name: "{autodesktop}\{#Naam}"; Filename: "{app}\{#Exe}"; Tasks: bureaublad

[INI]
; De taal van de setup wordt ook de taal van de app (later te wijzigen via Beeld > Taal)
Filename: "{localappdata}\{#Naam}\instellingen.ini"; Section: "General"; Key: "taal"; String: "{language}"; Flags: createkeyifdoesntexist

[Run]
Filename: "{app}\{#Exe}"; Description: "{cm:LaunchProgram,{#Naam}}"; Flags: nowait postinstall skipifsilent

[Code]
// Maakt het oude Cloaky.exe vrij voor vervanging. "Toegang geweigerd" (code 5) komt meestal
// van een nog niet afgesloten proces of een virusscanner/foutrapportage die het bestand kort
// vasthoudt. Daarom: proces stoppen, en daarna verwijderen of anders hernoemen, met herhaling.
function VrijmakenExe(): Boolean;
var
  Pad: String;
  Resultaat, Poging: Integer;
begin
  Pad := ExpandConstant('{app}\{#Exe}');
  Result := True;
  if not FileExists(Pad) then Exit;
  // Eventuele achterblijvende Cloaky-processen (ook zonder zichtbaar venster) beëindigen
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /T /IM {#Exe}', '', SW_HIDE, ewWaitUntilTerminated, Resultaat);
  for Poging := 1 to 20 do
  begin
    // Alleen-lezen/systeemkenmerken kunnen verwijderen ook met code 5 laten mislukken
    Exec(ExpandConstant('{sys}\attrib.exe'), '-R -S -H "' + Pad + '"', '', SW_HIDE, ewWaitUntilTerminated, Resultaat);
    if DeleteFile(Pad) then Exit;
    // Een bestand dat wel gelezen maar niet verwijderd mag worden, kan vaak nog hernoemd
    if RenameFile(Pad, Pad + '.oud' + IntToStr(Random(1000000))) then Exit;
    Sleep(500);
  end;
  Result := False;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  if not VrijmakenExe() then
    Result := ExpandConstant('{cm:ExeVast}');
end;
