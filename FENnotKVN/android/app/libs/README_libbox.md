# libbox.aar — встроенный туннель T01 (sing-box 1.14)

Официальный `libbox.aar` **НЕ публикуется** в ассетах релиза `SagerNet/sing-box` v1.14.7
(проверено 05.12.2026: там только APK `SFA-*` и CLI `sing-box-*-android-*.tar.gz`),
а `maven.sagernet.org` недоступен. Получить AAR можно так:

1) Сборка из исходников (Go + gomobile + Android NDK):
   ```
   git clone https://github.com/SagerNet/sing-box
   cd sing-box
   git checkout v1.14.7
   make lib_android          # создаст build/libbox.aar
   ```
   Затем скопировать его сюда: `android/app/libs/libbox.aar`.

2) Или взять AAR из SagerNet maven (если сеть позволит):
   `io.github.sagernet:sing-box:<version>` (packaging aar).

Пока файла нет, `app/build.gradle.kts` не подключает зависимость (условие `if (libboxAar.exists())`),
приложение работает на ciadpi (C02/C03). После появления `libbox.aar` активируется T01
(встроенный sing-box: DoH DNS через туннель + обход РФ `bypass_ru`).

Маркер: `LIBBOX_T01_20261205`.
