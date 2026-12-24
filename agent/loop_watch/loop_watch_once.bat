@echo off
rem ПЕРЕНОСИМО: %~dp0 = папка этого .bat.
rem Скрытый разовый прогон; вывод: D:\AI\tmp\log\urn\cline\loop_watch_once.log
start "" /wait pythonw.exe -X utf8 "%~dp0loop_watch.py" --once >> "D:\AI\tmp\log\urn\cline\loop_watch_once.log" 2>&1
exit /b