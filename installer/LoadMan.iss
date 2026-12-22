; ตัวติดตั้ง LoadMan (ติดตั้งเฉพาะผู้ใช้นี้ ไม่ต้องใช้สิทธิ์ admin)
#define AppVer "1.0"

[Setup]
AppId={{7C4E2B1A-3F6D-4E8B-9A21-5D0C3B8E7F42}
AppName=LoadMan
AppVersion={#AppVer}
AppPublisher=LoadMan
DefaultDirName={localappdata}\Programs\LoadMan
DefaultGroupName=LoadMan
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=LoadMan-Setup-{#AppVer}
SetupIconFile=..\assets\loadman.ico
UninstallDisplayIcon={app}\LoadMan.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=force
ArchitecturesInstallIn64BitMode=x64compatible
ArchitecturesAllowed=x64compatible

[Languages]
Name: "thai"; MessagesFile: "compiler:Languages\Thai.isl"

[Tasks]
Name: "autostart"; Description: "เปิด LoadMan พร้อม Windows"
Name: "desktopicon"; Description: "สร้างไอคอนบนเดสก์ท็อป"; Flags: unchecked

[Files]
Source: "..\dist\LoadMan\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\assets\loadman.ico"; DestDir: "{app}"; DestName: "loadman-box.ico"; Flags: ignoreversion
Source: "..\extension\*"; DestDir: "{app}\extension"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\LoadMan"; Filename: "{app}\LoadMan.exe"; IconFilename: "{app}\loadman-box.ico"; AppUserModelID: "LoadMan.Downloader"
Name: "{group}\โฟลเดอร์ extension"; Filename: "{app}\extension"
Name: "{group}\ถอนการติดตั้ง LoadMan"; Filename: "{uninstallexe}"
Name: "{userdesktop}\LoadMan"; Filename: "{app}\LoadMan.exe"; IconFilename: "{app}\loadman-box.ico"; AppUserModelID: "LoadMan.Downloader"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; \
  ValueName: "LoadMan"; ValueData: """{app}\LoadMan.exe"" --tray"; Tasks: autostart; Flags: uninsdeletevalue

[Run]
Filename: "{app}\LoadMan.exe"; Description: "เปิด LoadMan"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM LoadMan.exe"; Flags: runhidden; RunOnceId: "KillLoadMan"

[UninstallDelete]
Type: filesandordirs; Name: "{app}"
