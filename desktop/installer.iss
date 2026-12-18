; Inno Setup script for the Windows installer, Sandhya-OS-Setup.exe.
; It installs Sandhya OS for the current user (no admin rights), puts its icon on the Desktop and in
; the Start menu, adds it to Settings > Apps with an Uninstall button, and offers to open it at the end.
#define AppName "Sandhya OS"
#define AppVersion "1.2"
#define AppExe "Sandhya OS.exe"

[Setup]
AppId={{B7C2E6A1-5D3F-4E8B-9A41-53A1D0E7C9F2}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName}
AppPublisher={#AppName}
DefaultDirName={autopf}\{#AppName}
PrivilegesRequired=lowest
DisableWelcomePage=yes
DisableDirPage=yes
DisableProgramGroupPage=yes
UsePreviousAppDir=yes
OutputDir=dist-installer
OutputBaseFilename=Sandhya-OS-Setup
SetupIconFile=icons\sandhya.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
WizardStyle=modern
Compression=lzma2
SolidCompression=yes
CloseApplications=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Files]
Source: "dist\{#AppName}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; AppUserModelID: "SandhyaOS.Desk"
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"; AppUserModelID: "SandhyaOS.Desk"

[Run]
Filename: "{app}\{#AppExe}"; Description: "Open {#AppName} now"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}"
