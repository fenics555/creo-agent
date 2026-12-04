# FENnotKVN V1 — локальный обход DPI без внешнего сервера

Инструмент дома: `D:\AI\tools\FENnotKVN\`. Платформы: Windows, Android, iPhone.
Внешних серверов нет: клиент сам формирует устойчивый к DPI трафик по локальным спискам (`shared\lists\`). Закон дома — `D:\AI\.clinerules`, шаблон инструмента — `Prog\SKILL_tool_template.md`, адреса — `CORE\CULTURE_files.md`.

## 1. Назначение
Обход DPI-систем провайдеров локальными средствами: фрагментация пакетов, подмена TLS/HTTP-сигнатур, обход SNI/ALPN-блокировок, фильтрованный tunnel по спискам доменов/IP. Никаких внешних VPN-серверов, прокси и чужих узлов — правила и списки живут только в папке инструмента.

## 2. Архитектура по ОС

### 2.1 Windows (`windows\`)
- Референт-движок: ciadpi / zapret (WinDivert или TAP-ловушка пакетов).
- Наш слой: CLI/python-движок + списки; движок читает `shared\lists\`, применяет правила к трафику по списку (split-route).
- WinDivert требует драйвер (`WinDivert.dll` + `WinDivert64.sys`) — подпись/тестовый режим фиксируется в отчёте.
- Руки (по SKILL_tool_template): библиотека + CLI + окно, один лог (`D:\AI\log\FENnotKVN\`).

### 2.2 Android (`android\`)
- `VpnService` (локальный tunnel без root): маршруты добавляются из `shared\lists\` (split-tunnel).
- Ядро обхода: `libbyedpi.so` (byedpi/ciadpi, сборка через Android NDK + CMake, abi `arm64-v8a`), вызывается из Kotlin-сервиса через JNI или Go-обёртку cgo.
- UI: Kotlin + foreground Service; настройки — `settings\fennotkvn_settings.json`.

### 2.3 iPhone (`ios\`)
- `NetworkExtension` / `NEPacketTunnelProvider`: пакетный туннель в пользовательском пространстве (без root).
- Провайдер читает списки (встроенный bundle) и применяет правила обхода к потоку.
- Ограничение: подпись (Developer/Enterprise), для теста — Xcode + tunnel-приложение на собственном устройстве.

## 3. Структура папок

```
D:\AI\tools\FENnotKVN\
├── README.md            (этот файл, V1)
├── windows\             движок Windows (WinDivert/zapret-слой)
├── android\             VpnService + сборка libbyedpi.so
├── ios\                 NEPacketTunnelProvider-модуль
├── shared\lists\        списки: домены/IP, формат — строка = домен или CIDR
└── settings\            fennotkvn_settings.json (settings_version + миграции)
```

## 4. Инструкция сборки

**Windows:** Python 3.12+; `pip install pydivert`; запуск: `python windows\engine\fennotkvn.py --lists shared\lists\`. Тест без драйвера — dry-run (печать правил без записи).

**Android:** NDK r26 + CMake, `arm64-v8a`; `cmake -S . -B build -DCMAKE_TOOLCHAIN_FILE=$NDK/build/cmake/android.toolchain.cmake`; сборка `libbyedpi.so`; APK через Gradle (`compileSdk 34`, minSdk 26).

**iOS:** Xcode 15+, target iOS 17+; модуль `FENnotKVNProvider` (NEPacketTunnelProvider); списки копируются в bundle приложения; сборка только локально, без серверной части.

## 5. Дорожная карта
Этап 1 — прототип Windows; Этап 2 — Android-клиент; Этап 3 — iOS-модуль. План: `D:\AI\ЭСТАФЕТЫ\PLAN_FENNOTKVN.md`.

## 6. Режимы (профили из strategies.json, перебор по priority)

Источники: `windows\strategies.json` (v2), `android\app\src\main\assets\strategies.json` (v2, только engine=ciadpi — winws-профилей на Android нет, WinDivert недоступен).

| Профиль | Engine | Priority (Win / Android) | Аргументы и суть |
|---|---|---|---|
| W02 | winws (в коде поддерживается и winws2.exe) | 1 / — | `--dpi-desync=fake,multisplit`, `--dpi-desync-split-seqovl=681`, `--fooling=badseq`, `fake-tls` (@files/tls_clienthello_www_google_com.bin), QUIC: `--filter-l7=quic`, `--wf-udp=443`; hostlist `files/list-youtube.txt` |
| W01 | winws | 2 / — | Прозрачный, без системного прокси; админ-права (WinDivert); `--wf-tcp=80,443`, `--wf-udp=443` (QUIC); `fake,fakedsplit`/`multidisorder`, `md5sig`, `badseq`, `autottl=2` |
| C02 | ciadpi | 3 / 1 | `-b 16384 --disorder 1+s --tlsrec 1+s` (пользовательский режим, без админ-прав) |
| C03 | ciadpi | 4 / 2 | `-b 16384 --split 2 --disorder 1 --tlsrec 1+s` |
| T01 | sing-box | 5 / — | Tunnel WARP через sing-box (`run -c settings/warp_config.json`), профиль генерирует `warp_gen.py`; в Android-файле профиля T01 нет |

## 7. Переключатель «Обход РФ и локальной сети» (bypass_ru)

Значение по умолчанию — ВКЛ (True) на обеих платформах; GUI-переключатель: Windows `fennotkvn_gui.py` (BYPASS_TOGGLE_20261204), Android `bypassRuSwitch` (`MainActivity.kt`). Хранение: Windows `settings\config.json`, Android SharedPreferences (`bypass_ru`).

- Windows: при ВКЛ аргументы `--hostlist` остаются в профилах winws; при ВЫКЛ `filter_args_for_bypass` их снимает (обход по всем адресам). Для T01 при ВКЛ в route.rules добавляются bypass-правила по суффиксам `.ru`, `.рф`, `.su` и списку ключевых доменов (`RU_DOMAIN_SUFFIXES` в `warp_gen.py`) + приватные сети.
- Android: при ВКЛ — `excludeRoute` для `10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16` (API 31+, `Build.VERSION_CODES.S`) и hosts-whitelist `.ru`. Whitelist byedpi — ASCII, поэтому `.рф`/`.su` в Android-белом списке отсутствуют (полный список суффиксов, включая `.рф`/`.su`, реализован только в sing-box rules на Windows).

## 8. Импорт узла (T01)

- Windows GUI: ввод ключа/ссылки T01 — `vless://` или `trojan://` (Reality/TLS) либо путь к `.conf` ([Interface]/[Peer]); автоподбор бесплатного узла из `settings/free_node_sources.json` (`warp_gen.py`), при пустых источниках/сети — mock-профиль.
- Android: кнопка импорта узла (`nodeImportButton`, `MainActivity.kt`) — принимает `vless://` или `trojan://`-ссылки; импорт `.conf`-файлов в Android-коде не реализован.

## 9. Доступность ТОП-сервисов (по `windows\files\probes_top.json`, v1.0, 04.12.2026)

Соцсети:

| Сервис | Режим/статус |
|---|---|
| YouTube | W02, W01, T01 |
| googlevideo.com | только T01 — IP-блоковка провайдера (blackhole), fake-tls не помогает |
| X / Twitter | W02, W01, T01 |
| Instagram | только T01 |
| Facebook | только T01 |
| Threads | только T01 |
| LinkedIn | только T01 |
| Twitch | W02, W01, T01 |
| SoundCloud | W02, W01, T01 |
| Vimeo | W02, W01, T01 |
| TikTok | только T01 (ПРЕДПОЛОЖЕНИЕ: видео-CDN, нужен туннель) |

Мессенджеры:

| Сервис | Режим/статус |
|---|---|
| Telegram | W02, C02, T01 |
| Viber | W02, C02, T01 |
| Signal | W02, C02, T01 |
| Discord | W02, W01, T01 |
| WhatsApp | только T01 (медиа/звонки) |
| Facebook Messenger | только T01 |
| Slack | только T01 |
| Zoom | только T01 |
| Skype | только T01 (ПРЕДПОЛОЖЕНИЕ: звонки UDP, нужен туннель) |
| Microsoft Teams | только T01 (ПРЕДПОЛОЖЕНИЕ: медиа-звонки, нужен туннель) |
