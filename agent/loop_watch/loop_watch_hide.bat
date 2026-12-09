@echo off
rem ПЕРЕНОСИМО: %~dp0 = папка этого .bat.
rem SKILL_python_hidden_run.md §1: только start "" pythonw + exit /b, без ожидания.
start "" pythonw.exe -X utf8 "%~dp0loop_watch.py"
exit /b
