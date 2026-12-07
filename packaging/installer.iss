; Inno Setup script: wraps the PyInstaller folder into PS5AltyaziSetup.exe.
; Build with: uv run python scripts/build_app.py   (needs Inno Setup 6, ISCC.exe)

#ifndef AppVersion
  #define AppVersion "0.1.0"
#endif
#define AppName "PS5 Türkçe Altyazı"
#define AppExe "PS5Altyazi.exe"

[Setup]
AppId={{6F3D1E2A-7C1B-4F0E-9A57-2B8E5D9C4A11}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=PS5 Türkçe Altyazı
AppPublisherURL=https://github.com/EmirhanCalik/ps5-turkce-altyazi
DefaultDirName={autopf}\PS5Altyazi
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\dist
OutputBaseFilename=PS5AltyaziSetup-{#AppVersion}
SetupIconFile=app.ico
UninstallDisplayIcon={app}\{#AppExe}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "turkish"; MessagesFile: "compiler:Languages\Turkish.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

#ifdef WithModel
[Types]
Name: "full"; Description: "Tam kurulum (internetsiz çeviri modeli dahil)"
Name: "compact"; Description: "Hafif kurulum (yalnızca API ile çeviri)"
Name: "custom"; Description: "Özel"; Flags: iscustom

[Components]
Name: "app"; Description: "Uygulama"; Types: full compact custom; Flags: fixed
Name: "offline"; Description: "İnternetsiz çeviri modeli (OPUS-MT, yaklaşık 230 MB)"; Types: full
#endif

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\PS5Altyazi\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
#ifdef WithModel
Source: "..\models\opus-mt-en-tr-ct2\*"; DestDir: "{app}\models\opus-mt-en-tr-ct2"; Components: offline; Flags: ignoreversion recursesubdirs
#endif

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\{cm:UninstallProgram,{#AppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
