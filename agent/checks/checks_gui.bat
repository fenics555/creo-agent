@echo off
REM Окно единого прогона проверок дома (волна 5).
chcp 65001 >nul
cd /d "%~dp0.."
start "" pythonw.exe -X utf8 "%~dp0gui.py" %*
exit /b