@echo off
start "" pythonw.exe -X utf8 D:\AI\tools\agent\ctl.py up --browser >> "D:\AI\tmp\log\agent\ctl_up.log" 2>&1
exit /b