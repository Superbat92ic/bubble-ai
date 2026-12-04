; Installeur de Bubble (Inno Setup 6, gratuit). Construit avec construire_installeur.ps1.
#define NomApp "Bubble"
#define Version "1.0"

[Setup]
AppId={{59C45FB7-1810-44FC-A216-7D2BA8B8FD5F}
AppName={#NomApp}
AppVersion={#Version}
AppPublisher=Baptiste
DefaultDirName={localappdata}\Programs\Bubble
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=sortie
OutputBaseFilename=Bubble_Installeur
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
SetupIconFile=staging\pixil-frame-0-_1_.ico
UninstallDisplayIcon={app}\pixil-frame-0-_1_.ico
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "icone"; Description: "Créer une icône sur le bureau"; Flags: unchecked

[Files]
Source: "staging\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "installer_dependances.ps1"; DestDir: "{app}\installeur"; Flags: ignoreversion
Source: "requirements.txt"; DestDir: "{app}\installeur"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Bubble"; Filename: "{app}\env\Scripts\pythonw.exe"; Parameters: """{app}\bubble_reseau.py"""; WorkingDir: "{app}"; IconFilename: "{app}\pixil-frame-0-_1_.ico"
Name: "{autodesktop}\Bubble"; Filename: "{app}\env\Scripts\pythonw.exe"; Parameters: """{app}\bubble_reseau.py"""; WorkingDir: "{app}"; IconFilename: "{app}\pixil-frame-0-_1_.ico"; Tasks: icone

[Run]
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\installeur\installer_dependances.ps1"" -Dossier ""{app}"""; StatusMsg: "Installation des composants (Python, mpv, LM Studio) : quelques minutes..."; Flags: runhidden waituntilterminated
Filename: "{app}\env\Scripts\pythonw.exe"; Parameters: """{app}\bubble_reseau.py"""; WorkingDir: "{app}"; Description: "Lancer Bubble"; Flags: postinstall nowait skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}\env"
Type: filesandordirs; Name: "{app}\mpv"
Type: filesandordirs; Name: "{app}\installeur"
Type: filesandordirs; Name: "{app}\__pycache__"
