@echo off
rem STOP_ALL_NET.bat - autonomous emergency kill switch, no Python, no AI
net session >nul 2>&1
if errorlevel 1 (
  powershell -NoProfile -WindowStyle Hidden -Command "try { Start-Process -FilePath '%~f0' -Verb RunAs -WindowStyle Hidden; exit 0 } catch { exit 1 }"
  if not errorlevel 1 exit /b
)
taskkill /F /IM ciadpi.exe >nul 2>&1
taskkill /F /IM winws.exe >nul 2>&1
taskkill /F /IM winws2.exe >nul 2>&1
taskkill /F /IM sing-box.exe >nul 2>&1
sc stop WinDivert >nul 2>&1
sc delete WinDivert >nul 2>&1
sc stop WinDivert14 >nul 2>&1
sc delete WinDivert14 >nul 2>&1
rem T01_PROXY_ROLLBACK_20261204 - full restore from proxy_backup.json (fallback: force-off incl. ProxyOverride)
powershell -NoProfile -WindowStyle Hidden -Command "$p='HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings'; $f='%~dp0settings\proxy_backup.json'; if (Test-Path -LiteralPath $f) { try { $j = Get-Content -LiteralPath $f -Raw -Encoding UTF8 | ConvertFrom-Json; Set-ItemProperty -Path $p -Name ProxyEnable -Value ([int]$j.proxy_enable); if ($j.proxy_server) { Set-ItemProperty -Path $p -Name ProxyServer -Value $j.proxy_server } else { Remove-ItemProperty -Path $p -Name ProxyServer -ErrorAction SilentlyContinue }; if ($j.proxy_override) { Set-ItemProperty -Path $p -Name ProxyOverride -Value $j.proxy_override } else { Remove-ItemProperty -Path $p -Name ProxyOverride -ErrorAction SilentlyContinue }; if ($j.auto_config_url) { Set-ItemProperty -Path $p -Name AutoConfigURL -Value $j.auto_config_url } else { Remove-ItemProperty -Path $p -Name AutoConfigURL -ErrorAction SilentlyContinue } } catch { Set-ItemProperty -Path $p -Name ProxyEnable -Value 0 } } else { Set-ItemProperty -Path $p -Name ProxyEnable -Value 0; Remove-ItemProperty -Path $p -Name ProxyServer -ErrorAction SilentlyContinue; Remove-ItemProperty -Path $p -Name ProxyOverride -ErrorAction SilentlyContinue; Remove-ItemProperty -Path $p -Name AutoConfigURL -ErrorAction SilentlyContinue }; Add-Type -MemberDefinition '[DllImport(\"wininet.dll\", SetLastError=true)] public static extern bool InternetSetOption(IntPtr hInternet, int dwOption, IntPtr lpBuffer, int dwBufferLength);' -Name Wininet -Namespace Kvn; [Kvn.Wininet]::InternetSetOption([IntPtr]::Zero,37,[IntPtr]::Zero,0) | Out-Null; [Kvn.Wininet]::InternetSetOption([IntPtr]::Zero,39,[IntPtr]::Zero,0) | Out-Null"
netsh advfirewall firewall delete rule name=FENnotKVN_Block_QUIC >nul 2>&1
ipconfig /flushdns >nul 2>&1
powershell -NoProfile -WindowStyle Hidden -Command "Get-NetAdapter | Where-Object { $_.Status -eq 'Up' } | ForEach-Object { try { Restart-NetAdapter -Name $_.Name -Confirm:$false } catch {} }"
echo STOP_ALL_NET: done
