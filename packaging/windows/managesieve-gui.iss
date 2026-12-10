; Inno Setup script for ManageSieve GUI (Windows x64)

#ifndef AppVersion
  #define AppVersion "0.1.0"
#endif
#ifndef SourceDir
  #define SourceDir "..\..\build\windows\dist\ManageSieve GUI"
#endif
#ifndef OutputDir
  #define OutputDir "..\..\dist"
#endif
#ifndef OutputBaseFilename
  #define OutputBaseFilename "managesieve-gui-0.1.0-windows-x64-setup"
#endif
#ifndef IconFile
  #define IconFile "..\..\build\windows\managesieve-gui.ico"
#endif
#ifndef LicenseFile
  #define LicenseFile "..\..\LICENSE"
#endif

[Setup]
AppId={{8D4F6A2E-9C3B-4E1A-A5B2-7F1E9D3C4A8B}
AppName=ManageSieve GUI
AppVersion={#AppVersion}
AppVerName=ManageSieve GUI {#AppVersion}
AppPublisher=johannjdk
AppPublisherURL=https://github.com/johannjdk/ManageSieve-GUI
AppSupportURL=https://github.com/johannjdk/ManageSieve-GUI
AppUpdatesURL=https://github.com/johannjdk/ManageSieve-GUI/releases
DefaultDirName={autopf}\ManageSieve GUI
DefaultGroupName=ManageSieve GUI
AllowNoIcons=yes
LicenseFile={#LicenseFile}
OutputDir={#OutputDir}
OutputBaseFilename={#OutputBaseFilename}
SetupIconFile={#IconFile}
UninstallDisplayIcon={app}\ManageSieve GUI.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "german"; MessagesFile: "compiler:Languages\German.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\ManageSieve GUI"; Filename: "{app}\ManageSieve GUI.exe"
Name: "{group}\{cm:UninstallProgram,ManageSieve GUI}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\ManageSieve GUI"; Filename: "{app}\ManageSieve GUI.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\ManageSieve GUI.exe"; Description: "{cm:LaunchProgram,ManageSieve GUI}"; Flags: nowait postinstall skipifsilent
