; I&I BIM Tools - installer (Inno Setup 6). Built by .github/workflows/build-installer.yml, or open in Inno Setup and press Compile.
#define AppVer "2.0.0"

[Setup]
AppId={{6E3B9C1A-1A2B-4C5D-9E7F-11AA22BB33CC}
AppName=I&I BIM Tools
AppVersion={#AppVer}
AppVerName=I&I BIM Tools {#AppVer}
AppPublisher=I&I BIM Engineering Consultant
AppPublisherURL=https://store.i-and-i-bim.com
AppSupportURL=https://store.i-and-i-bim.com
DefaultDirName={userappdata}\pyRevit\Extensions\I_and_I_BIM_Tools.extension
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputBaseFilename=I_and_I_BIM_Tools_Installer_{#AppVer}
Compression=lzma2
SolidCompression=yes
UninstallDisplayName=I&I BIM Tools for Revit
WizardStyle=modern

[InstallDelete]
; remove the files of an older version first, so renamed buttons do not stay twice
Type: filesandordirs; Name: "{app}\I&I BIM Tools.tab"
Type: filesandordirs; Name: "{app}\IandI BIM Tools.tab"
Type: filesandordirs; Name: "{app}\lib"

[Files]
Source: "I&I BIM Tools.tab\*"; DestDir: "{app}\I&I BIM Tools.tab"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "lib\*"; DestDir: "{app}\lib"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "extension.json"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist
Source: "startup.py"; DestDir: "{app}"; Flags: ignoreversion

[Messages]
FinishedLabel=I&I BIM Tools is installed.%n%nOpen Revit: the I&I BIM Tools tab appears on the ribbon. If Revit was already open, click pyRevit > Reload.%n%nTen tools are free for 30 days. To activate a licence, click Licence on the I&I BIM Tools tab.

[Code]
function PyRevitFound(): Boolean;
begin
  Result := DirExists(ExpandConstant('{userappdata}\pyRevit-Master')) or
            DirExists(ExpandConstant('{commonpf}\pyRevit-Master')) or
            DirExists(ExpandConstant('{commonpf64}\pyRevit-Master')) or
            DirExists(ExpandConstant('{userappdata}\pyRevit')) or
            RegKeyExists(HKCU, 'Software\pyRevit') or RegKeyExists(HKLM, 'Software\pyRevit');
end;

function InitializeSetup(): Boolean;
begin
  Result := True;
  if not PyRevitFound() then
  begin
    if MsgBox('pyRevit was not found on this computer.' + #13#10 + #13#10 +
              'I&I BIM Tools runs inside pyRevit (free). Install pyRevit first from' + #13#10 +
              'github.com/pyrevitlabs/pyRevit (Releases page), then run this installer again.' + #13#10 + #13#10 +
              'Install I&I BIM Tools anyway?', mbConfirmation, MB_YESNO) = IDNO then
      Result := False;
  end;
end;
