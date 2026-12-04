@echo off
rem start_FENnotKVN.bat - main launcher (T01_STARTBAT_20261204): UAC + runtime\pythonw.exe
rem usage: start_FENnotKVN.bat [C02|C03|C04|C05|W01|T01]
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
