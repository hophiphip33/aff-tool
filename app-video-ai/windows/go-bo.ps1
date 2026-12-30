# Go chuong trinh dua video len app. Khong dung toi video, khoa hay so ghi nho.
Stop-ScheduledTask -TaskName AppVideoAI -ErrorAction SilentlyContinue
Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" | Where-Object { $_.CommandLine -like '*\AppVideoAI\gui-video.ps1*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Confirm:$false }
Unregister-ScheduledTask -TaskName AppVideoAI -Confirm:$false
'Da go. App tren dien thoai van mo duoc, chi khong co video moi.'
