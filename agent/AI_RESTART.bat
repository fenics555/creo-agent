@echo off
taskkill /F /IM python.exe >nul 2>&1
ping -n 3 127.0.0.1 >nul
start "" pythonw.exe -X utf8 D:\AI\tools\agent\ctl.py up --hidden >> "D:\AI\tmp\log\agent\ctl_restart.log" 2>&1
powershell -NoProfile -WindowStyle Hidden -Command "$p=Get-Process ollama -ErrorAction SilentlyContinue; if($p){$n=(Get-CimInstance Win32_Processor).NumberOfLogicalProcessors; $leave=[Math]::Max(3,[int]($n*0.17)); $mask=[long]((1 -shl ($n-$leave))-1); $p.ProcessorAffinity=[IntPtr]$mask; $p.PriorityClass='BelowNormal'}"
exit /b
