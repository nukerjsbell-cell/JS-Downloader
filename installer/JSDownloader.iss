#ifndef Version
  #error Define Version when compiling
#endif
#ifndef Payload
  #error Define Payload when compiling
#endif
#ifndef ArtifactDir
  #error Define ArtifactDir when compiling
#endif
#ifndef BrandIcon
  #error Define BrandIcon when compiling
#endif
#ifndef ProjectLicense
  #error Define ProjectLicense when compiling
#endif

[Setup]
AppId={{8E2F91EE-8C4F-4E3C-9EFD-01D0A57395F2}
AppName=JS Downloader
AppVerName=JS Downloader {#Version} — Obsidian Edition
AppVersion={#Version}
AppPublisher=V - jsbell
VersionInfoVersion={#Version}
VersionInfoCopyright=Copyright (C) 2026 V - jsbell
DefaultDirName={localappdata}\Programs\JS Downloader
DefaultGroupName=JS Downloader
DisableProgramGroupPage=yes
DisableDirPage=no
PrivilegesRequired=lowest
ArchitecturesAllowed=x64os
ArchitecturesInstallIn64BitMode=x64os
MinVersion=10.0.17763
SetupIconFile={#BrandIcon}
UninstallDisplayIcon={app}\JSDownloader.exe
LicenseFile={#ProjectLicense}
OutputDir={#ArtifactDir}
OutputBaseFilename=JSDownloader-v{#Version}-Windows-x64-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[Files]
Source: "{#Payload}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\JS Downloader"; Filename: "{app}\JSDownloader.exe"; WorkingDir: "{app}"
Name: "{userdesktop}\JS Downloader"; Filename: "{app}\JSDownloader.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\JSDownloader.exe"; Description: "Launch JS Downloader"; Flags: nowait postinstall skipifsilent

[Code]
function HasVCDependency(Name: String): Boolean;
var
  Most, Least: Cardinal;
begin
  Result := False;
  if GetVersionNumbers(ExpandConstant('{sys}\') + Name, Most, Least) then
    Result := Most >= (14 shl 16) + 44;
end;

function InitializeSetup(): Boolean;
var
  ErrorCode: Integer;
begin
  Result := HasVCDependency('msvcp140.dll') and HasVCDependency('msvcp140_1.dll') and
            HasVCDependency('msvcp140_2.dll') and HasVCDependency('vcruntime140.dll') and
            HasVCDependency('vcruntime140_1.dll');
  if not Result then
  begin
    Log('The Microsoft Visual C++ x64 runtime (14.44 or newer) is required.');
    if not WizardSilent() then
      if MsgBox('Install the Microsoft Visual C++ x64 Redistributable before running JS Downloader Setup. Open the Microsoft download page?', mbConfirmation, MB_YESNO) = IDYES then
        ShellExec('open', 'https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist', '', '', SW_SHOWNORMAL, ewNoWait, ErrorCode);
  end;
end;
