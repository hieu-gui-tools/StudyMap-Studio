Option Explicit
Dim fso, shell, rootDir, pythonwExe, pythonExe, mainPy, cmd
Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")
rootDir = fso.GetParentFolderName(WScript.ScriptFullName)
shell.CurrentDirectory = rootDir
pythonwExe = rootDir & "\.venv\Scripts\pythonw.exe"
pythonExe = rootDir & "\.venv\Scripts\python.exe"
mainPy = rootDir & "\main.py"
If fso.FileExists(pythonwExe) Then
    cmd = Chr(34) & pythonwExe & Chr(34) & " " & Chr(34) & mainPy & Chr(34)
    shell.Run cmd, 1, False
ElseIf fso.FileExists(pythonExe) Then
    cmd = Chr(34) & pythonExe & Chr(34) & " " & Chr(34) & mainPy & Chr(34)
    shell.Run cmd, 0, False
Else
    cmd = "uv run python " & Chr(34) & mainPy & Chr(34)
    shell.Run cmd, 0, False
End If
