; Installateur Windows de WoW Assistant (Inno Setup 6, gratuit : https://jrsoftware.org/isinfo.php).
; Ne pas compiler à la main : `python scripts/build_installer.py --build ...` prépare le dossier `Payload`
; (application, addons, Python embarqué avec ses dépendances) puis appelle ISCC avec les bonnes définitions.
;
; - Installation par utilisateur, sans droits d'administrateur (pas de fenêtre UAC) :
;   %LOCALAPPDATA%\Programs\WoW Assistant
; - Non signé pour le moment : un certificat gratuit pour projets libres est demandé (voir les README).
;   Une fois accordé, la signature se fera après la compilation, sur le .exe produit.
; - Les réglages, l'historique et les caches écrits par l'appli restent à la désinstallation (données du joueur).
; - Rien n'est installé dans le jeu sans l'accord du joueur : la copie des addons est une case à cocher, et
;   se refait plus tard depuis Paramètres généraux > Jeu > « Installer / mettre à jour les addons ».

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef Payload
  #define Payload "..\dist\installer\payload"
#endif
#ifndef OutputDir
  #define OutputDir "..\dist\installer"
#endif

[Setup]
AppId={{6D3F2A0B-5C1E-4B7A-9E2D-0A8F4C6B1D37}
AppName=WoW Assistant
AppVersion={#AppVersion}
AppPublisher=Ov3rLoRd
AppPublisherURL=https://github.com/Ov3rLoRd-MLEngineer/AetherTwin-IF-Core
DefaultDirName={localappdata}\Programs\WoW Assistant
DefaultGroupName=WoW Assistant
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#OutputDir}
OutputBaseFilename=WoWAssistant-Setup-{#AppVersion}
SetupIconFile={#Payload}\wowassistant.ico
UninstallDisplayIcon={app}\wowassistant.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
LicenseFile={#Payload}\LICENSE.txt

[Languages]
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
fr.AddonsTask=Copier les addons (HermesAssistant, Aether Quest, Orihime) dans chaque version du jeu trouvée
en.AddonsTask=Copy the addons (HermesAssistant, Aether Quest, Orihime) into every game version found
fr.Launch=Lancer WoW Assistant
en.Launch=Start WoW Assistant
fr.AddonsRun=Copie des addons dans le jeu…
en.AddonsRun=Copying the addons into the game…

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "addons"; Description: "{cm:AddonsTask}"

[Files]
Source: "{#Payload}\app\*"; DestDir: "{app}\app"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#Payload}\addon\*"; DestDir: "{app}\addon"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#Payload}\python\*"; DestDir: "{app}\python"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#Payload}\wowassistant.ico"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Payload}\LICENSE.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Payload}\THIRD_PARTY.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Payload}\LICENCES_PYTHON.txt"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\WoW Assistant"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\app\main.py"""; WorkingDir: "{app}\app"; IconFilename: "{app}\wowassistant.ico"
Name: "{group}\{cm:UninstallProgram,WoW Assistant}"; Filename: "{uninstallexe}"
Name: "{userdesktop}\WoW Assistant"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\app\main.py"""; WorkingDir: "{app}\app"; IconFilename: "{app}\wowassistant.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\python\python.exe"; Parameters: """{app}\app\addon_install.py"""; WorkingDir: "{app}\app"; StatusMsg: "{cm:AddonsRun}"; Flags: runhidden; Tasks: addons
Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\app\main.py"""; WorkingDir: "{app}\app"; Description: "{cm:Launch}"; Flags: postinstall nowait skipifsilent

[UninstallDelete]
; seulement les caches Python ; réglages, historique et instantanés du personnage restent
Type: filesandordirs; Name: "{app}\app\__pycache__"
Type: filesandordirs; Name: "{app}\python\Lib\site-packages\__pycache__"
