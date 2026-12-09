@echo off
cd /d "%~dp0..\.."
powershell -NoProfile -Command "$p = Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*radar.monitor*' -and $_.ProcessId -ne $PID }; if ($p) { $p | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }; Write-Host 'Radar detenido.'; exit 0 } else { Write-Host 'El radar no estaba corriendo.'; exit 1 }"
if %errorlevel%==0 python -m radar.avisar detenido
pause
