@echo off
rem start_kvn.bat - one-click FENnotKVN: auto-test, proxy on, QUIC firewall block; restore at exit
rem usage: start_kvn.bat [C02|C03|C04|C05|W01]
cd /d %~dp0
set PYW=%~dp0runtime\pythonw.exe
if not exist "%PYW%" set PYW=pythonw.exe
net session >nul 2>&1
if errorlevel 1 (
  powershell -NoProfile -WindowStyle Hidden -Command "try { Start-Process '%PYW%' -ArgumentList '%~dp0fennotkvn_gui.py' -Verb RunAs -WindowStyle Hidden; exit 0 } catch { exit 1 }"
  if not errorlevel 1 exit /b
  rem UAC declined or unavailable - continue in plain user mode
)
start "" "%PYW%" "%~dp0fennotkvn_gui.py" %*
exit /b
