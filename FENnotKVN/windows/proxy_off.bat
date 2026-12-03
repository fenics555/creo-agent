@echo off
rem proxy_off.bat - emergency: delete QUIC rule, restore proxy from settings\proxy_backup.json (or ProxyEnable=0), kill ciadpi.exe
cd /d %~dp0
netsh advfirewall firewall show rule name=FENnotKVN_Block_QUIC >nul 2>&1
if not errorlevel 1 (
  net session >nul 2>&1
  if errorlevel 1 (
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
  )
)
python fennotkvn_win.py --proxy-off
if errorlevel 1 powershell -NoProfile -Command "Set-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings' -Name ProxyEnable -Value 0"
netsh advfirewall firewall delete rule name=FENnotKVN_Block_QUIC
