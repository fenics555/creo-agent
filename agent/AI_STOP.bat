@echo off
start "" pythonw.exe -X utf8 D:\AI\tools\agent\ctl.py down >> "D:\AI\tmp\log\agent\ctl_down.log" 2>&1
exit /b