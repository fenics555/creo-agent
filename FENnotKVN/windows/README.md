# FENnotKVN v2.0.0 — Windows-менеджер запуска DPI-обхода (закон `.clinerules`)

Запуск контрольного HTTPS-ресурса; при сбое — перебор профилей `strategies.json` по priority.

## Движки (`bin\`)
- `winws.exe` — классический zapret (W01/W02/P0x), нужен администратор (WinDivert).
- `winws2.exe` — zapret2 с Lua-десинхронизацией (`--lua-desync`, `--hostlist-auto`); скрипты в `files\lua\`; нужен администратор. Профиль **W02_LUA**.
- `ciadpi.exe` — пользовательский SOCKS5 :1080 (C01–C10), без администратора.
- `sing-box.exe` 1.14.7 — туннель T01/T02: VLESS (Reality), Trojan, AnyTLS, Hysteria2, TUIC, WireGuard; DoH через туннель.
- `xray.exe` (Xray-core 26.11.9) — движок **X01** для `vless://...type=xhttp|splithttp|ws|grpc`; конфиг `settings\xray_config.json`; `geoip.dat`/`geosite.dat` рядом.

## Файлы
- Профили: `strategies.json` (engine: hybrid|winws|winws2|ciadpi|sing-box|xray).
- Генератор: `warp_gen.py` (`parse_link`, `build_singbox`, `build_xray`, `main`).
- Диагностика линии: `line_diag.py` (DNS/DoH, SNI drop/RST, UDP:53 vs UDP:443, IPv6, ECH, CDN), кнопка «Тест линии» в GUI.
- Тесты: `tests\test_fennotkvn.py` (включая S17 FEN_V2).
- Лог: `data\log\FENnotKVN.log`.

## Запуск
`python fennotkvn_win.py` (или `start_FENnotKVN.bat` из корня проекта).
Если ни один профиль не сработал — маркер `NEED_ENGINE_UPDATE` в логе.

## v2.0.0 (18.12.2026)
- Добавлен `xray.exe` + профиль X01 (XHTTP/SplitHTTP/WS/gRPC), генерация `xray_config.json`.
- Парсинг/генерация `anytls://`, `hy2://`/`hysteria2://`, `tuic://` для sing-box.
- Профиль W02_LUA (winws2 Lua) + скрипты `files/lua/`.
- `googlevideo` вынесен из обязательного туннеля T01 в прямой DPI-слой.
- Встроенный «Тест линии» и «Применить лучший режим под эту сеть».
- **Единый тест Android (корень проекта):** `TEST_ANDROID.bat` — `--mode pc` (JVM-тесты, пресеты M01–M05/C02–C03, sing-box JSON, APK 2.0.0) и `--mode phone` (adb install/start, logcat, `tun0 mtu 1400`); лог `data\log\test_android.log`.
