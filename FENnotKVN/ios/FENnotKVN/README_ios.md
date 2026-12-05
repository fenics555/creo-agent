# FENnotKVN iOS — каркас проекта (SOLO, 05.12.2026)

Единый стандарт UI: `Выключено` (планета стоит) / `Подключение` (плавный fade-пульс + шаги) /
`Активно` (непрерывное вращение планеты и спутников по 3 золотым орбитам + подпись `РЕЖИМ: <C02|T01>`).

## Состав
- `FENnotKVNApp.swift` — точка входа SwiftUI.
- `ContentView.swift` — экран: планета, статус (`Выключено`/`Подключение: шаг`/`РЕЖИМ: …`), выбор режима, тумблер `bypass_ru`, импорт/экспорт ключа T01.
- `PlanetView.swift` — планета с 3 орбитами; 3 состояния анимации.
- `TunnelManager.swift` — мост к `Libbox.xcframework` (встроенный sing-box 1.14.7).
- `PacketTunnelProvider.swift` — `NEPacketTunnelProvider` (сетевое расширение).
- `Info.plist` / `ExtensionInfo.plist` — URL-схемы (`fennotkvn`, `vless`, `trojan`) для диплинк-экспорта в Shadowrocket/Streisand/sing-box.
- `probes_top.json` — копия карточки-подсказки ТОП-10 соцсетей/мессенджеров.

## Сборка (не выполнялась — только каркас)
1. Создать Xcode-проект `FENnotKVN` (iOS App, SwiftUI) и target «Network Extension» → Packet Tunnel.
2. Добавить исходники из этой папки в соответствующие targets.
3. Подключить `Libbox.xcframework` (собрать из `SagerNet/sing-box` v1.14.7: `make lib_ios` → `Libbox.xcframework`).
4. App Group для обмена конфигом/ключом между приложением и расширением.
5. Профиль подписи с `com.apple.developer.networking.networkextension` (packet-tunnel).

Маркеры: `ANIM_STATES_20261205`, `DEEPLINK_EXPORT_20261205`, `LIBBOX_T01_20261205`.
