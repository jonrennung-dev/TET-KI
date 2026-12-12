#ifndef AppVersion
	#define AppVersion "1.0.0"
#endif
#ifndef SourceDir
	#define SourceDir "dist/windows_release/TET"
#endif
#ifndef OutputDir
	#define OutputDir "dist/windows_release"
#endif
#ifndef AppIcon
	#define AppIcon "tet_icon.ico"
#endif

[Setup]
AppId={{A65F2E89-9C38-4B66-9D8F-7C4C7E326F48}
AppName=TET
AppVersion={#AppVersion}
AppPublisher=TET
DefaultDirName={localappdata}\Programs\TET
DefaultGroupName=TET
PrivilegesRequired=lowest
OutputDir={#OutputDir}
OutputBaseFilename=TET-Setup-{#AppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
SetupIconFile={#SourceDir}\\{#AppIcon}
UninstallIconFile={#SourceDir}\\{#AppIcon}
UninstallDisplayIcon={app}\TET.exe
ArchitecturesInstallIn64BitMode=x64
ArchitecturesAllowed=x64

[Languages]
Name: "german"; MessagesFile: "compiler:Languages\German.isl"

[Tasks]
Name: "desktopicon"; Description: "Desktopverknüpfung erstellen"; GroupDescription: "Zusätzliche Symbole:"; Flags: unchecked

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#SourceDir}\\{#AppIcon}"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#SourceDir}\..\README.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\TET"; Filename: "{app}\TET.exe"
Name: "{autodesktop}\TET"; Filename: "{app}\TET.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\TET.exe"; Description: "TET starten"; Flags: postinstall nowait skipifsilent