#ifndef AppVersion
#define AppVersion "0.1.0"
#endif

[Setup]
AppId={{117FF9B3-7201-4021-976C-BE1872BEB6E4}
AppName=Twenty Questions Field Club
AppVersion={#AppVersion}
AppPublisher=Twenty Questions Field Club
DefaultDirName={autopf}\Twenty Questions Field Club
DefaultGroupName=Twenty Questions Field Club
OutputDir=..\dist
OutputBaseFilename=TwentyQuestions-Setup-{#AppVersion}
ArchitecturesInstallIn64BitMode=x64
ArchitecturesAllowed=x64
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\TwentyQuestions.exe

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: unchecked

[Files]
Source: "..\dist\TwentyQuestions\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Twenty Questions Field Club"; Filename: "{app}\TwentyQuestions.exe"
Name: "{autodesktop}\Twenty Questions Field Club"; Filename: "{app}\TwentyQuestions.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\TwentyQuestions.exe"; Description: "Launch Twenty Questions Field Club"; Flags: postinstall nowait skipifsilent

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
  begin
    if MsgBox('Also remove your saved game data and settings?', mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
    begin
      DelTree(ExpandConstant('{userappdata}\TwentyQuestions'), True, True, True);
    end;
  end;
end;
