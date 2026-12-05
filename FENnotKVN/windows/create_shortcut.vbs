' FENnotKVN v1.0.0 - create desktop shortcut with golden icon
Set oWS = WScript.CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
base = fso.GetParentFolderName(WScript.ScriptFullName)
sLink = oWS.SpecialFolders("Desktop") & "\FENnotKVN.lnk"
Set oLink = oWS.CreateShortcut(sLink)
oLink.TargetPath = base & "\start_FENnotKVN.bat"
oLink.WorkingDirectory = base
oLink.IconLocation = base & "\fennotkvn.ico"
oLink.Description = "FENnotKVN v1.0.0"
oLink.Save
MsgBox "FENnotKVN shortcut created on Desktop."
