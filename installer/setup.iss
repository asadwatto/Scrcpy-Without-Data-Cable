; Inno Setup Script for Scrcpy for Windows v2.0
[Setup]
AppId={{8F6D3A21-5C9E-4B7A-9D12-3E7B4F8A9012}
AppName=Scrcpy for Windows
AppVersion=2.0.0
AppPublisher=Asad Watto
DefaultDirName={autopf}\ScrcpyForWindows
DefaultGroupName=Scrcpy for Windows
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\release_out
OutputBaseFilename=ScrcpyForWindows-Setup
SetupIconFile=..\assets\app.ico
UninstallDisplayIcon={app}\ScrcpyForWindows.exe
Compression=lzma2/fast
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\ScrcpyForWindows\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Scrcpy for Windows"; Filename: "{app}\ScrcpyForWindows.exe"
Name: "{autodesktop}\Scrcpy for Windows"; Filename: "{app}\ScrcpyForWindows.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\ScrcpyForWindows.exe"; Description: "{cm:LaunchProgram,Scrcpy for Windows}"; Flags: nowait postinstall skipifsilent
