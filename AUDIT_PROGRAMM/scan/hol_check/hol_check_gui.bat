@echo off
REM Окно проверки таблиц отверстий на каркасе ui_common (волна 3).
chcp 65001 >nul
cd /d "%~dp0"
start "" pythonw.exe -X utf8 "%~dp0gui.py" %*
exit /b