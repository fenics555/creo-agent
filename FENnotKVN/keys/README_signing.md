# FENnotKVN Android signing key (backup)

Дата: 18.12.2026. Назначение: стабильная подпись APK FENnotKVN, чтобы обновление
поверх старого APK ставилось (`adb install -r`) и данные (SharedPreferences) сохранялись.

## Файлы
- `D:\AI\keys\fennotkvn-debug.keystore` — бэкап (НЕ в git).
- `D:\AI\tools\FENnotKVN\android\keystore\fennotkvn-debug.keystore` — рабочая копия (в `.gitignore`).

## Параметры
- alias: `androiddebugkey`
- store password: `android`
- key password: `android`
- owner: `C=US, O=Android, CN=Android Debug`
- SHA-256: `53:93:38:7C:6D:24:12:DD:FD:E0:22:46:FB:9A:79:87:AA:63:12:8C:DF:58:54:62:6D:99:C4:CB:B1:57:A5:68`
- срок: 03.12.2026 – 25.11.2056

## Зачем
`android/app/build.gradle.kts` использует этот keystore (signingConfig `fennotkvn`), если файл на месте.
Иначе на другом ПК возьмётся другой debug-ключ → `INSTALL_FAILED_UPDATE_INCOMPATIBLE`
и обновление поверх не встанет (нужен uninstall с потерей данных).

## Правила
- НЕ коммитить keystore в git.
- Держать бэкап `fennotkvn-debug.keystore` на внешнем носителе.
- Проверка: `keytool -list -v -keystore <path> -storepass android -alias androiddebugkey`.
- При потере ключа обновления поверх ломаются — сохранять бэкап.
