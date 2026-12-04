@echo off
rem FENnotKVN APK install to running emulator (run after start_android_emu.bat, wait for boot).
"D:\AI\Android\Sdk\platform-tools\adb.exe" install -r "D:\AI\tools\FENnotKVN\dist\FENnotKVN-debug.apk"
