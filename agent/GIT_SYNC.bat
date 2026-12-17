@echo off
set "ROOT=D:\AI\tools"
set "SLOG=%ROOT%\git_sync.log"
cd /d "%ROOT%"
rem SAFE MODE: pathspec add/commit, nested repos never swept (SKILL_core_parallel_legs.md §3.1-3.2)
set "ADDPATHS=. :(exclude)agent_settings :(exclude)llm_router :(exclude)chrome_kilo_bridge :(exclude)session_manager :(exclude)plm_reader"
git add -- %ADDPATHS%
if %errorlevel% neq 0 exit /b %errorlevel%
git commit -m "autosave %date% %time%" -- %ADDPATHS% >> "%SLOG%" 2>&1
if %errorlevel% neq 0 exit /b %errorlevel%
git push origin master >> "%SLOG%" 2>&1
exit /b %errorlevel%

