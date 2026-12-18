@echo off
rem FEN_V2_ANDROID_ADB_SMOKE_20261218 — 1-click smoke test on a real phone (no AVD).
rem Usage: connect phone via USB (adb devices must show "device"), then run this file.
setlocal enabledelayedexpansion
set PKG=io.github.dovecoteescapee.byedpi
set APK=%~dp0app\build\outputs\apk\debug\app-debug.apk
set LOG=%~dp0test_phone_logcat.txt

if not exist "%APK%" (
  echo [FAIL] APK not found: %APK%
  echo        Build it: gradlew.bat -Dorg.gradle.java.home=D:\AI\tmp\temurin17\jdk-17.0.21.1+2 :app:assembleDebug
  exit /b 1
)

adb devices | findstr /R /C:"device$" >nul
if errorlevel 1 (
  echo [FAIL] no adb device. Connect phone and enable USB debugging.
  exit /b 2
)

echo [1/5] install %APK%
adb install -r "%APK%"
if errorlevel 1 ( echo [FAIL] adb install & exit /b 3 )

echo [2/5] clear logcat + start app
adb logcat -c
adb shell am force-stop %PKG%
adb shell am start -n %PKG%/.activities.MainActivity
if errorlevel 1 ( echo [FAIL] am start & exit /b 4 )
ping -n 5 127.0.0.1 >nul

echo [3/5] dump logcat -> %LOG%
adb logcat -d -v time > "%LOG%"

echo [4/5] crash check (FATAL EXCEPTION / AndroidRuntime)
findstr /C:"FATAL EXCEPTION" /C:"AndroidRuntime" "%LOG%" >nul
if not errorlevel 1 (
  echo [FAIL] crash found in logcat. See %LOG%
  exit /b 5
)

echo [5/5] DNS leak sanity: private DNS mode
adb shell settings get global private_dns_mode
echo.
echo [PASS] install+start OK, no FATAL/AndroidRuntime in %LOG%
echo Manual step: enable VPN, open dnsleaktest.com, ensure DNS != operator.
exit /b 0
