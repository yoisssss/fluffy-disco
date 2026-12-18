; Inno Setup script for the Aiva Windows desktop installer.
; Values are supplied by tools/package_windows.py through environment variables.

#ifndef AppName
  #define AppName "Aiva"
#endif
#ifndef BuildNumber
  #define BuildNumber GetEnv("AIVA_BUILD_NUMBER")
#endif
#ifndef AppVersion
  #define AppVersion GetEnv("AIVA_APP_VERSION")
#endif
#ifndef AppVersionNumeric
  #define AppVersionNumeric GetEnv("AIVA_APP_VERSION_NUMERIC")
#endif
#ifndef AppSource
  #define AppSource GetEnv("AIVA_APP_SOURCE")
#endif
#ifndef InstallerOutput
  #define InstallerOutput GetEnv("AIVA_INSTALLER_OUTPUT")
#endif
#ifndef InstallerIcon
  #define InstallerIcon GetEnv("AIVA_INSTALLER_ICON")
#endif

[Setup]
AppId={{7B5C0E2A-4A1D-4F6D-9E29-6C2F2A2D8E31}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion} (build {#BuildNumber})
AppPublisher=LevMinecraft
AppPublisherURL=https://github.com/LevMinecraft/fluffy-disco
AppSupportURL=https://github.com/LevMinecraft/fluffy-disco/releases
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#InstallerOutput}
OutputBaseFilename=aiva-windows
SetupIconFile={#InstallerIcon}
UninstallDisplayIcon={app}\Aiva.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
VersionInfoVersion={#AppVersionNumeric}
VersionInfoProductName={#AppName}
VersionInfoProductVersion={#AppVersionNumeric}
VersionInfoDescription={#AppName} desktop installer
VersionInfoCompany=LevMinecraft

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "{#AppSource}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\Aiva.exe"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\Aiva.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Aiva.exe"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
