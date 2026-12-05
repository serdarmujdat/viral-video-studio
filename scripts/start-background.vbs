Set WshShell = CreateObject("WScript.Shell")
Set FSO = CreateObject("Scripting.FileSystemObject")
ScriptDir = FSO.GetParentFolderName(WScript.ScriptFullName)
RootDir = FSO.GetParentFolderName(ScriptDir)
WshShell.CurrentDirectory = RootDir
NodeExe = "C:\Program Files\nodejs\node.exe"
If Not FSO.FileExists(NodeExe) Then
  NodeExe = "node.exe"
End If
Cmd = """" & NodeExe & """ """ & RootDir & "\supervisor.mjs"""
WshShell.Run Cmd, 0, False
