# FENnotKVN v2.0.0 — обход DPI «всё в одном окне» (Windows + Android + iOS)

Инструмент дома: `D:\AI\tools\FENnotKVN\`. Версия **2.0.0** (18.12.2026).
Закон дома — `D:\AI\.clinerules`; карта скиллов — `D:\AI\repo\SKILL_index.md`.

## 1. Что это
Единое окно для обхода DPI и IP-блокировок провайдера:
- **Быстрый DPI** (локальная фрагментация TLS, без внешних серверов) — YouTube, X (Twitter), Discord, Telegram на полной скорости провайдера.
- **Туннель** (sing-box 1.14) по вашему ключу — Instagram, Facebook, Threads, LinkedIn и другой IP-блокируемый трафик.
- **Гибрид `AUTO`** («Всё включено», по умолчанию) — оба контура вместе: DPI + точечный туннель только для IP-блокируемых доменов.

## 2. Запуск (Windows)
1. Запустите **`start_FENnotKVN.bat`** (проверка прав администратора; при отказе от UAC — пользовательский режим).
2. В окне выберите режим (по умолчанию `AUTO`) и нажмите **СТАРТ** (или клик по планете).
3. Для Instagram/Facebook вставьте свой ключ: кнопка **«Ключ / Ссылка T01»** (`vless://`, `trojan://` или `.conf`) либо **«Сгенерировать WARP»**.
4. Остановка — **СТОП** или **`STOP_ALL_NET.bat`** (сеть возвращается в исходное состояние).

## 3. Режимы
| Режим | Что делает |
|---|---|
| **AUTO (Гибрид)** | Всегда W01 (DPI) + при наличии ключа — sing-box в точечном режиме (в туннель только IP-блокируемые домены). |
| **W01 (Быстрый DPI)** | Прозрачная фрагментация (`winws.exe`), без системного прокси: YouTube, X, Discord, Telegram. |
| **T01 (Туннель)** | Только через ключ: Instagram, Facebook, Threads, LinkedIn, TikTok и зарубежный трафик. |
| **W02_LUA (winws2)** | Локальный DPI нового поколения: `winws2.exe` + Lua-десинхронизация (`files/lua`), `--hostlist-auto` обучается под сеть. Нужны права администратора. |
| **X01 (Xray)** | VLESS/ Trojan через XHTTP/SplitHTTP/WS/gRPC: нативный `xray.exe` и `settings/xray_config.json` (для CDN-фронтинга и обхода SNI). |
| **T02 (полный туннель)** | Весь трафик через узел (страна узла) — для сервисов с WAF/гео-ограничением (Gemini/OpenRouter). |
| C02/C03 и др. | Резервные DPI-профили (ciadpi), перебор по priority. |

## 4. Переключатели
- **Обход РФ и локальной сети (`bypass_ru`, ВКЛ по умолчанию):** `.ru/.рф/.su`, Яндекс, VK, Госуслуги, банки, маркетплейсы и локальные сети (`10/8`, `172.16/12`, `192.168/16`) идут напрямую.
- **В туннель T01: только Instagram/FB (экономия трафика):** при ВКЛ через туннель идут только IP-блокируемые домены (`files\probes_top.json`), остальное — напрямую.
- **Сворачивать в трей:** иконка в системном трее (Открыть / Старт / Стоп / Выход).
- **Автозапуск при входе:** задача `schtasks FENnotKVN_AutoStart`.

## 5. Импорт ключа и замер
- Импорт `vless://` / `trojan://` / `.conf` — кнопка «Ключ / Ссылка T01»; после вставки — автозамер отклика Instagram («Узел готов • N мс»), кнопка «Проверить ключ T01».
- **Мульти-протокол (v2.0):** также `anytls://`, `hy2://`/`hysteria2://`, `tuic://` — генерация sing-box outbound; `vless://...type=xhttp|splithttp|ws|grpc` автоматически переключает на нативный Xray (`settings/xray_config.json`, движок `xray.exe`).
- **WARP:** «Сгенерировать WARP» (авторегистрация Cloudflare через эндпоинт `v0a2483`).
- **Тест линии (v2.0):** кнопка «Тест линии» — неблокирующая проверка за ~3–4 с (DNS vs DoH, TCP/TLS SNI drop vs RST, UDP:53 vs UDP:443/QUIC, IPv6, ECH, CDN edge) с окном-таблицей и кнопкой «Применить лучший режим под эту сеть».
- Хранение: `settings\warp_profile.json` (+ `settings\warp_config.json`), `settings\xray_config.json` для X01.

## 6. Структура
```
D:\AI\tools\FENnotKVN\
├── start_FENnotKVN.bat    главный запуск (Windows)
├── windows\               движок + GUI + генератор профиля (warp_gen.py)
├── android\               Android-клиент (byedpi JNI + задел под sing-box/libbox.aar)
├── ios\FENnotKVN\         SwiftUI-каркас + PacketTunnelProvider
├── dist\                  релизы (Portable, APK, iOS-src.zip)
└── windows\files\         списки/шаблоны (list-youtube.txt, *.bin, probes_top.json)
```

## 7. Android / iOS
- **Android:** DPI-профили C02/C03 (ciadpi/`libbyedpi.so`), тумблер `bypass_ru`, импорт/экспорт ключа T01, планета с 3 состояниями анимации (`Выключено`/`Подключение`/`РЕЖИМ: …`). Встроенный туннель T01 — через `libbox.aar` (см. `android\app\libs\README_libbox.md`).
- **iOS:** SwiftUI-каркас (`ios\FENnotKVN\`) — планета, `bypass_ru`, `PacketTunnelProvider` под `Libbox.xcframework`, диплинк-экспорт ключа.

## 8. Совместимость ТОП-10 (по `windows\files\probes_top.json`)

Соцсети:

| Сервис | Режим/статус |
|---|---|
| YouTube | AUTO, W01, T01 |
| googlevideo.com | только T01 — IP-блоковка провайдера, fake-tls не помогает |
| X / Twitter | AUTO, W01, T01 |
| Instagram | только T01 |
| Facebook | только T01 |
| Threads | только T01 |
| LinkedIn | только T01 |
| TikTok | только T01 (видео-CDN) |
| Twitch | AUTO, W01, T01 |
| SoundCloud | AUTO, W01, T01 |
| Vimeo | AUTO, W01, T01 |

Мессенджеры:

| Сервис | Режим/статус |
|---|---|
| Telegram | AUTO, C02, T01 |
| Discord | AUTO, W01, T01 |
| Viber | AUTO, C02, T01 |
| Signal | AUTO, C02, T01 |
| WhatsApp | только T01 (медиа/звонки) |
| Facebook Messenger | только T01 |
| Slack | только T01 |
| Zoom | только T01 |
| Skype | только T01 (звонки UDP) |
| Microsoft Teams | только T01 (медиа-звонки) |

## 9. Проверка
Автотесты: `windows\tests\test_fennotkvn.py` через `runtime\python.exe` — **81/81 PASS**.
Дорожная карта: `D:\AI\ЭСТАФЕТЫ\PLAN_FENNOTKVN.md`; грабли — `D:\AI\repo\FENnotKVN\SKILL_fennotkvn_grabli.md`.

## 10. Тестирование Android v2.0 (единый инструмент)
`TEST_ANDROID.bat` (или `python -X utf8 test_android.py --mode pc`) — 4 проверки на ПК: JVM/Robolectric (`:app:testDebugUnitTest`), пресеты M01–M05/C02–C03 через `windows\bin\ciadpi.exe`, JSON sing-box (Reality/AnyTLS/Hy2/TUIC/hijack-dns) через `sing-box check`, `:app:assembleDebug` + проверка `versionName 2.0.0`/`CHANGE_NETWORK_STATE`. Отчёт: консоль + `data\log\test_android.log`.
Телефон: `TEST_ANDROID.bat --mode phone` (adb install/start, logcat без FATAL, `tun0 mtu 1400`, `dumpsys connectivity` UnderlyingNetworks). Требуется JDK17: `D:\AI\tools\jdk17-temurin\jdk-17.0.21.1+2` (закреплён в `android\gradle.properties`). Свежий APK после `assembleDebug` автоматически копируется в `dist\FENnotKVN-debug.apk`.
Подпись: `android\keystore\fennotkvn-debug.keystore` (alias `androiddebugkey`, SHA-256 `53:93:…:A5:68`), бэкап — `D:\AI\keys\fennotkvn-debug.keystore` + `README_signing.md`. Без этого ключа обновление поверх старого APK не встанет (`INSTALL_FAILED_UPDATE_INCOMPATIBLE`); keystore в git не коммитится.

**XHTTP (Android):** положить `libv2ray.aar` из `2dust/AndroidLibXrayLite` (v26.12.11) в `android/app/libs/`; из его `classes.jar` вырезаны `go/*` (дубли с libbox), `minSdk = 24`. VLESS `type=xhttp` импортируется в `xray_config` и запускается движком libv2ray.
