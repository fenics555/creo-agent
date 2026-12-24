@echo off
rem ПЕРЕНОСИМО: %~dp0 = папка этого .bat, работает на любой машине (без абсолютных путей).
rem Скрытый запуск по стандарту SKILL_python_hidden_run.md; цикл-лог: D:\AI\tmp\log\urn\cline\loop_watch_console.log
start "" pythonw.exe -X utf8 "%~dp0loop_watch.py" >> "D:\AI\tmp\log\urn\cline\loop_watch_console.log" 2>&1
exit /b