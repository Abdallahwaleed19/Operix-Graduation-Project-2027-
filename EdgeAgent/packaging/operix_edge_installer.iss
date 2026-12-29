; Operix EdgeAgent — Commercial 1-Click Windows Installer (Inno Setup 6)
; Compiles dist\OperixEdgeAgent\* into OperixEdgeAgent_Setup.exe with optional auto-start task.

#define MyAppName "Operix Edge Agent"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "Operix Industrial AI"
#define MyAppExeName "OperixEdgeAgent.exe"

[Setup]
AppId={{7B6F1F8E-4E91-4E53-A102-8C249F12E0A1}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\Operix\EdgeAgent
DefaultGroupName={#MyAppName}
OutputDir=..\..\dist\installer
OutputBaseFilename=OperixEdgeAgent_Setup_{#MyAppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin

[Tasks]
Name: "autostart"; Description: "Start Operix Edge Agent automatically when Windows boots"; GroupDescription: "Service Options:"

[Files]
Source: "..\..\dist\OperixEdgeAgent\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"

[Run]
Filename: "schtasks.exe"; Parameters: "/Create /TN ""OperixEdgeAgent"" /TR ""\""{app}\{#MyAppExeName}\"""" /SC ONLOGON /RL HIGHEST /F"; Flags: runhidden; Tasks: autostart
Filename: "{app}\{#MyAppExeName}"; Description: "Launch Operix Edge Agent now (Auto-Pairing Wizard)"; Flags: nowait postinstall skipifsilent
