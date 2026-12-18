@echo off
rem FEN Android v2 test tool. Usage: TEST_ANDROID.bat --mode pc
setlocal
python -X utf8 "%~dp0test_android.py" %*
exit /b %errorlevel%
