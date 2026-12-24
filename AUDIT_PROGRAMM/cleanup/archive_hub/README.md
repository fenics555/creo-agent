# archive_hub V1 — умный архив дома

## 1. Что это
Автономный архиватор: дедупликация по SHA-256 (не хранит неизменённые файлы повторно),
манифест на каждый снимок, GFS-ротация, проверка контрольных сумм, восстановление только
в изолированную папку. Своя папка: `D:\AI\tools\agent\archive_hub\`, хранилище:
`D:\AI\backup\archive_hub\`, лог: `D:\AI\tmp\log\archive_hub\`.

## 2. Три руки
- **библиотека** — `hub_lib.py` (один лок `.write.lock`, один лог, одни настройки);
- **CLI** — `archive_hub.py`: `run`, `list`, `verify`, `restore`, `export`, `gc`;
- **пульт** — `hub_pult.py` (порт из настроек, кнопка «Создать архив сейчас», таблица снимков,
  кнопка README) + `archive_hub_api.py` (`api\in|out`, write-команды с `apply`);
- визард — под щитом (не открывать без слова владельца).

## 3. Профили
- `code` — `tools`, `repo`, `ЭСТАФЕТЫ`, `agent_settings`; исключения: `*.exe`, `*.dll`, `*.aar`,
  `*.apk`, `jdk17*`, `chrome_profile*`, `dist`, `__pycache__`, `node_modules`, `.git`, `plm_reader\db`.
- `settings` — лёгкие базы и конфиги (`agent.sqlite`, `settings.json`, `tool.json`, `kilo.jsonc`,
  `retention.json`, `version.json`); многогигабайтные снапшоты PLM-БД не берутся (`max_file_mb`).
- `folder` — любая папка по запросу: дедуп-снимок (blob + manifest) или переносимый `.zip` (`export`).

## 4. Гарантия восстановления
1. после упаковки `verify` пересчитывает SHA-256 каждого blob и сверяет с индексом;
2. манифест содержит `manifest_sha256` (сверка по содержимому без этого поля);
3. `restore` пишет только в `D:\AI\PROBA\archive_restore\<stamp>\` — поверх оригиналов не ходит;
4. `gc` по умолчанию `--dry-run`: удаляет только blob с `refcount == 0`, и только по `--do`
   со словом владельца (`.clinerules` §4.1).

## 5. GFS
`recent 10 / daily 14 / weekly 8 / monthly 6`. Ротация убирает лишние манифесты,
уменьшает refcount, затем GC. Blob, на который есть ссылка из живого снимка, не удаляется.

## 6. Кнопки
Слой 1 (настройки): файл `settings\archive_hub_settings.json` (`settings_version` 1,
старые версии в `settings\backup_settings\`).
Слой 2 (рабочие): «Сканировать/Создать архив сейчас», «Проверить целостность»,
«Список снимков», «Восстановить», «Экспорт zip», «GC (dry-run)».

## 7. Запуск
`archive_hub.bat` (тихий старт пульта: `start "" pythonw.exe`), CLI:
`python archive_hub.py run --profile code`.
