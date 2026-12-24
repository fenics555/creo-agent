@echo off
rem ============================================================================
rem  CREO RENDER (JLINK) - raster TIFF @600 DPI from a RUNNING GUI Creo.
rem  usage: creo_render.bat MODEL [outDir] [base|exploded|both] [W_in] [H_in]
rem  MODEL - model name as Creo sees it WITHOUT version suffix (.asm/.prt) or full path.
rem  Requires a GRAPHICAL Creo instance with J-Link (-i:rpc_input, NOT -g:no_graphics).
rem  Paths come from ..\creo_pdf\creo_pdf_env.py --dump (same source as creo_export).
rem ============================================================================
setlocal
cd /d "%~dp0"
set "ENV_PY=%~dp0..\creo_pdf\creo_pdf_env.py"
if not exist "%ENV_PY%" set "ENV_PY=%~dp0..\creo_export\creo_pdf_env.py"
if exist "%ENV_PY%" for /f "usebackq delims=" %%L in (`python -X utf8 "%ENV_PY%" --dump`) do call %%L
if not defined CREO_COMMON goto NOCOMMON
if not defined JAVA_BIN goto NOJAVA
set "ARCH=%CREO_COMMON%\x86e_win64"
set "PATH=%ARCH%\lib;%ARCH%\obj;%PATH%"
set "PRO_COMM_MSG_EXE=%ARCH%\obj\pro_comm_msg.exe"
if not exist "pfcasync.jar" if exist "%~dp0..\creo_export\pfcasync.jar" copy /Y "%~dp0..\creo_export\pfcasync.jar" "pfcasync.jar" >nul
if not exist "pfcasync.jar" if exist "%PFCA_SYNC%" copy /Y "%PFCA_SYNC%" "pfcasync.jar" >nul
if not exist "pfcasync.jar" goto NOJAR
"%JAVA_BIN%\javac.exe" -encoding UTF-8 -cp "pfcasync.jar;%ARCH%\..\text\java\otk.jar" CreoRender.java
if errorlevel 1 goto COMPILEFAIL
"%JAVA_BIN%\java.exe" -Dstdout.encoding=UTF-8 -Dstderr.encoding=UTF-8 "-Djava.library.path=%ARCH%\lib;%ARCH%\obj" -cp ".;pfcasync.jar;%ARCH%\..\text\java\otk.jar" CreoRender %*
exit /b %ERRORLEVEL%

:NOCOMMON
echo ERR: Creo Common Files not found.
exit /b 2
:NOJAVA
echo ERR: javac not found.
exit /b 2
:NOJAR
echo ERROR: pfcasync.jar not found.
exit /b 1
:COMPILEFAIL
echo COMPILE FAILED
exit /b 1
