' Chay dong_bo.ps1 an, khong hien cua so (dung cho lich tu dong).
Dim d
d = CreateObject("Scripting.FileSystemObject").GetParentFolderName(WScript.ScriptFullName)
WScript.Quit CreateObject("WScript.Shell").Run("powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File """ & d & "\dong_bo.ps1"" -Quiet", 0, True)
