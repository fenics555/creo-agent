@echo off
rem ПЕРЕНОСИМО: %~dp0 = папка этого .bat.
rem True background start: runs completely hidden via pythonw.
start "" pythonw -X utf8 "%~dp0loop_watch.py"
echo loop_watch started hidden in background.
echo Alert file: D:\AI\log\urn\cline\LOOP_ALERT.txt
timeout /t 2 >nul
