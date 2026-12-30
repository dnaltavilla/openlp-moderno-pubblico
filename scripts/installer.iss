; The installer for Windows. It is compiled by bundle_app.py, which gives it the version and the folders:
;     ISCC /DVersion=4.0 /DNumbers=4.0.0.0 /DSource=dist\OpenLP /DOutput=dist /DName=OpenLP-4.0-Setup installer.iss
;
; The songs, the settings and everything else which belongs to the user is in another folder (%APPDATA%\openlp), and it
; is never touched here: not by an update, and not when OpenLP is removed.
;
; With /DSeparate it installs an OpenLP which can stay beside the usual one, whatever its version. It has another name,
; folder and icon, and does not open the services which are double-clicked. The file separate.txt, beside the program,
; tells it to have its own data, settings and network ports too.

#ifdef Separate
  #define AppTitle "OpenLP Separato"
  #define AppIcon "OpenLP-separate.ico"
  #define AppIdentifier "{5E2A9C14-7D3B-4F86-A1C9-3B8E60D7F452}"
#else
  #define AppTitle "OpenLP"
  #define AppIcon "OpenLP.ico"
  #define AppIdentifier "{CAD955CA-2CC9-4A58-BAC5-4D051614AEA2}"
#endif

[Setup]
; These never change: Windows recognises by them that an update belongs to what is installed
AppId={{#AppIdentifier}
AppName={#AppTitle}
AppVersion={#Version}
AppVerName={#AppTitle} {#Version}
AppPublisher=OpenLP Developers
VersionInfoVersion={#Numbers}
; For the current user no administrator is needed. "/ALLUSERS" installs it for everybody.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=commandline
DefaultDirName={autopf}\{#AppTitle}
DisableProgramGroupPage=yes
DisableDirPage=auto
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; Windows 10 1809, the oldest one which Qt supports
MinVersion=10.0.17763
#ifndef Separate
ChangesAssociations=yes
#endif
; An OpenLP which is running is closed only after asking
CloseApplications=yes
RestartApplications=no
SetupIconFile=..\resources\images\{#AppIcon}
#ifdef Separate
UninstallDisplayIcon={app}\separate.ico
#else
UninstallDisplayIcon={app}\OpenLP.exe
#endif
UninstallDisplayName={#AppTitle}
WizardStyle=modern
Compression=lzma2/normal
SolidCompression=yes
LZMAUseSeparateProcess=yes
OutputDir={#Output}
OutputBaseFilename={#Name}

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "it"; MessagesFile: "compiler:Languages\Italian.isl"
Name: "de"; MessagesFile: "compiler:Languages\German.isl"
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"
Name: "pt"; MessagesFile: "compiler:Languages\Portuguese.isl"
Name: "ptbr"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"
Name: "nl"; MessagesFile: "compiler:Languages\Dutch.isl"
Name: "pl"; MessagesFile: "compiler:Languages\Polish.isl"
Name: "cs"; MessagesFile: "compiler:Languages\Czech.isl"
Name: "ru"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "uk"; MessagesFile: "compiler:Languages\Ukrainian.isl"

[CustomMessages]
en.ServiceFile=OpenLP service
it.ServiceFile=Scaletta di OpenLP
de.ServiceFile=OpenLP-Ablauf
es.ServiceFile=Servicio de OpenLP
fr.ServiceFile=Service OpenLP
pt.ServiceFile=Culto do OpenLP
ptbr.ServiceFile=Culto do OpenLP

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; What an older version had and this one has not must not remain
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#Source}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
#ifdef Separate
Source: "separate.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\resources\images\{#AppIcon}"; DestDir: "{app}"; DestName: "separate.ico"; Flags: ignoreversion
#endif

[Icons]
#ifdef Separate
Name: "{autoprograms}\{#AppTitle}"; Filename: "{app}\OpenLP.exe"; IconFilename: "{app}\separate.ico"
Name: "{autodesktop}\{#AppTitle}"; Filename: "{app}\OpenLP.exe"; IconFilename: "{app}\separate.ico"; Tasks: desktopicon
#else
Name: "{autoprograms}\{#AppTitle}"; Filename: "{app}\OpenLP.exe"
Name: "{autodesktop}\{#AppTitle}"; Filename: "{app}\OpenLP.exe"; Tasks: desktopicon

[Registry]
Root: HKA; Subkey: "Software\Classes\.osz\OpenWithProgids"; ValueType: string; ValueName: "OpenLP.Service"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "Software\Classes\.oszl\OpenWithProgids"; ValueType: string; ValueName: "OpenLP.Service"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "Software\Classes\OpenLP.Service"; ValueType: string; ValueData: "{cm:ServiceFile}"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\OpenLP.Service\DefaultIcon"; ValueType: string; ValueData: "{app}\OpenLP.exe,0"
Root: HKA; Subkey: "Software\Classes\OpenLP.Service\shell\open\command"; ValueType: string; ValueData: """{app}\OpenLP.exe"" ""%1"""
#endif

[Run]
Filename: "{app}\OpenLP.exe"; Description: "{cm:LaunchProgram,{#AppTitle}}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}\_internal"
