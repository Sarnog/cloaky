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

[Languages]
Name: "nl"; MessagesFile: "compiler:Languages\Dutch.isl"

[Tasks]
Name: "bureaublad"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[InstallDelete]
; Bij een update eerst de oude bundel weg, zodat er geen verouderde DLL's achterblijven
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\{#Naam}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"

[Icons]
Name: "{autoprograms}\{#Naam}"; Filename: "{app}\{#Exe}"
Name: "{autodesktop}\{#Naam}"; Filename: "{app}\{#Exe}"; Tasks: bureaublad

[Run]
Filename: "{app}\{#Exe}"; Description: "{cm:LaunchProgram,{#Naam}}"; Flags: nowait postinstall skipifsilent
