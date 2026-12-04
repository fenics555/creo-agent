@echo off
setlocal
rem FENnotKVN house-safe AVD launcher. Red lines: -memory 2048, -gpu swiftshader_indirect only.
set EMU=D:\AI\Android\Sdk\emulator\emulator.exe
set ADB=D:\AI\Android\Sdk\platform-tools\adb.exe
set AVD=FENnotKVN_AVD
set APK=D:\AI\tools\FENnotKVN\dist\FENnotKVN-debug.apk
set OUT=D:\AI\log\urn\cline\fennotkvn_android_screen.png
set LOG=D:\AI\log\urn\cline\android_emu_run.log
set COMP=io.github.dovecoteescapee.byedpi/.activities.MainActivity
echo [%date% %time%] launch: -memory 2048 -gpu swiftshader_indirect >> "%LOG%"
start /B "" "%EMU%" -avd %AVD% -memory 2048 -gpu swiftshader_indirect -no-window -no-audio -no-boot-anim -no-snapshot-load >> "%LOG%" 2>&1
"%ADB%" wait-for-device
set T=0
:poll
set BOOT=
for /f "usebackq delims=" %%v in (`"%ADB%" -s emulator-5554 shell getprop sys.boot_completed 2^>nul`) do set BOOT=%%v
if "%BOOT%"=="1" goto booted
set /a T+=5
if %T% GEQ 90 goto fail
ping -n 6 127.0.0.1 >nul
goto poll
:booted
echo [%date% %time%] boot ok in %T%s >> "%LOG%"
"%ADB%" -s emulator-5554 install -r "%APK%" >> "%LOG%" 2>&1
"%ADB%" -s emulator-5554 shell am start -n "%COMP%" >> "%LOG%" 2>&1
ping -n 8 127.0.0.1 >nul
"%ADB%" -s emulator-5554 shell screencap -p /sdcard/fennotkvn_screen.png >> "%LOG%" 2>&1
"%ADB%" -s emulator-5554 pull /sdcard/fennotkvn_screen.png "%OUT%" >> "%LOG%" 2>&1
"%ADB%" -s emulator-5554 emu kill >> "%LOG%" 2>&1
echo [%date% %time%] emu killed, screenshot: %OUT% >> "%LOG%"
goto end
:fail
echo [%date% %time%] TIMEOUT 90s boot; killing emu >> "%LOG%"
"%ADB%" -s emulator-5554 emu kill >> "%LOG%" 2>&1
:end
endlocal
