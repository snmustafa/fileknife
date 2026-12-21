; FileKnife installer (Inno Setup 6). Built by .github/workflows/build.yml:
;   iscc /DAppVersion=2.1.0 installer.iss   ->  dist\FileKnife-Setup.exe
; Installs for the current user only (no admin rights), into %LOCALAPPDATA%\Programs\FileKnife.

#ifndef AppVersion
  #define AppVersion "2.1.0"
#endif

[Setup]
AppId={{97B0B67A-FC9C-5FDF-A359-3F7D62F17485}
AppName=FileKnife
AppVersion={#AppVersion}
AppVerName=FileKnife {#AppVersion}
AppPublisher=Mustafa (snmustafa)
AppPublisherURL=https://github.com/snmustafa/fileknife
AppSupportURL=https://github.com/snmustafa/fileknife/issues
DefaultDirName={localappdata}\Programs\FileKnife
DisableDirPage=auto
DefaultGroupName=FileKnife
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=dist
OutputBaseFilename=FileKnife-Setup
SetupIconFile=static\app.ico
UninstallDisplayIcon={app}\FileKnife.exe
UninstallDisplayName=FileKnife
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
LicenseFile=LICENSE

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "turkish"; MessagesFile: "compiler:Languages\Turkish.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "contextmenu"; Description: "Add ""Convert with FileKnife"" to the right-click menu"; GroupDescription: "File Explorer:"; Flags: unchecked

[Files]
Source: "dist\FileKnife\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\FileKnife"; Filename: "{app}\FileKnife.exe"
Name: "{autodesktop}\FileKnife"; Filename: "{app}\FileKnife.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\FileKnife.exe"; Parameters: "--install --quiet --no-shortcuts"; Flags: runhidden waituntilterminated; Tasks: not contextmenu
Filename: "{app}\FileKnife.exe"; Parameters: "--install --quiet --no-shortcuts --context-menu"; Flags: runhidden waituntilterminated; Tasks: contextmenu
Filename: "{app}\FileKnife.exe"; Description: "{cm:LaunchProgram,FileKnife}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{app}\FileKnife.exe"; Parameters: "--uninstall --quiet"; Flags: runhidden waituntilterminated; RunOnceId: "FileKnifeUninstall"

[UninstallDelete]
Type: filesandordirs; Name: "{app}"
