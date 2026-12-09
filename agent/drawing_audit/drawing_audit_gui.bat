@echo off
REM Окно аудита чертежа на каркасе ui_common (волна 6).
chcp 65001 >nul
cd /d "%~dp0"
start "" pythonw.exe -X utf8 "%~dp0gui.py" %*
exit /b