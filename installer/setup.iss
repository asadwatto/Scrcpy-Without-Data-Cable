; Inno Setup Script for AD Wireless Studio v3.0
[Setup]
AppId={{9A4E7C12-8B3F-4D90-A123-7C8E9F012345}
AppName=AD Wireless Studio
AppVersion=3.0.0
AppPublisher=Asad Watto
AppPublisherURL=https://github.com/asadwatto
DefaultDirName={autopf}\ADWirelessStudio
DefaultGroupName=AD Wireless Studio
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\release_out
OutputBaseFilename=AD-Wireless-Studio-Setup
SetupIconFile=..\assets\app.ico
UninstallDisplayIcon={app}\ADWirelessStudio.exe
Compression=lzma2/fast
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\ADWirelessStudio\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\AD Wireless Studio"; Filename: "{app}\ADWirelessStudio.exe"
Name: "{autodesktop}\AD Wireless Studio"; Filename: "{app}\ADWirelessStudio.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\ADWirelessStudio.exe"; Description: "{cm:LaunchProgram,AD Wireless Studio}"; Flags: nowait postinstall skipifsilent
