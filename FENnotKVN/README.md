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
