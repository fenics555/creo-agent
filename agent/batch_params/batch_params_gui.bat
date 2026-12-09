@echo off
REM Окно пакетных параметров на каркасе ui_common (волна 7).
chcp 65001 >nul
cd /d "%~dp0"
start "" pythonw.exe -X utf8 "%~dp0gui.py" %*
exit /b