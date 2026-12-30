# Cai chuong trinh dua video len app: chep sang thu muc rieng, tu chay khi dang nhap Windows.
$ErrorActionPreference = 'Stop'
$dich = "$env:USERPROFILE\AppVideoAI"
if (-not (Test-Path "$dich\khoa.txt")) { throw "Thieu khoa gui o $dich\khoa.txt" }
Stop-ScheduledTask -TaskName AppVideoAI -ErrorAction SilentlyContinue
Copy-Item "$PSScriptRoot\gui-video.ps1" "$dich\gui-video.ps1" -Force
# wscript chay an, khong nhay cua so den; cho toi khi chuong trinh ket thuc de Windows biet no con song
[IO.File]::WriteAllText("$dich\chay-an.vbs", 'WScript.Quit CreateObject("WScript.Shell").Run("powershell.exe -NoProfile -ExecutionPolicy Bypass -File """ & CreateObject("Scripting.FileSystemObject").GetParentFolderName(WScript.ScriptFullName) & "\gui-video.ps1""", 0, True)')
$toi = "$env:USERDOMAIN\$env:USERNAME"
$viec = New-ScheduledTaskAction -Execute "$env:SystemRoot\System32\wscript.exe" -Argument "`"$dich\chay-an.vbs`""
$luc = New-ScheduledTaskTrigger -AtLogOn -User $toi
$kieu = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 10 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew
$nguoi = New-ScheduledTaskPrincipal -UserId $toi -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName AppVideoAI -Action $viec -Trigger $luc -Settings $kieu -Principal $nguoi -Force | Out-Null
Start-ScheduledTask -TaskName AppVideoAI
'Da cai va dang chay.'
