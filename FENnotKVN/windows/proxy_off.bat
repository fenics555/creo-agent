@echo off
rem proxy_off.bat - emergency: full cleanup duplicated from STOP_ALL_NET.bat, proxy restored from settings\proxy_backup.json first
net session >nul 2>&1
if errorlevel 1 (
  powershell -NoProfile -WindowStyle Hidden -Command "try { Start-Process -FilePath '%~f0' -Verb RunAs -WindowStyle Hidden; exit 0 } catch { exit 1 }"
  if not errorlevel 1 exit /b
)
cd /d %~dp0
python fennotkvn_win.py --proxy-off
if errorlevel 1 powershell -NoProfile -Command "$p='HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings'; Set-ItemProperty -Path $p -Name ProxyEnable -Value 0; Remove-ItemProperty -Path $p -Name AutoConfigURL -ErrorAction SilentlyContinue"
taskkill /F /IM ciadpi.exe >nul 2>&1
taskkill /F /IM winws.exe >nul 2>&1
taskkill /F /IM winws2.exe >nul 2>&1
sc stop WinDivert >nul 2>&1
sc delete WinDivert >nul 2>&1
sc stop WinDivert14 >nul 2>&1
sc delete WinDivert14 >nul 2>&1
netsh advfirewall firewall delete rule name=FENnotKVN_Block_QUIC >nul 2>&1
ipconfig /flushdns >nul 2>&1
powershell -NoProfile -Command "Get-NetAdapter | Where-Object { $_.Status -eq 'Up' } | ForEach-Object { try { Restart-NetAdapter -Name $_.Name -Confirm:$false } catch {} }"
echo proxy_off: done
