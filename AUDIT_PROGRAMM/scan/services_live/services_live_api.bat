@echo off
rem services_live - API-server launch (class B: no window, console keeps the API thread alive).
rem The API reads JSON commands from api\in\ and writes answers to api\out\.
rem Close this window (or Ctrl+C) to stop the API.
cd /d "%~dp0"
start "" pythonw.exe -X utf8 "%~dp0services_live_api_server.py" >> "D:\AI\tmp\log\services_live_api.log" 2>&1
exit /b
