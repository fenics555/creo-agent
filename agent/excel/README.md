# excel — Спецификации XLSX: чтение и сборка

Класс Р (tool.json:8), автономна: только stdlib Python. Ссылки: `.clinerules` §0, `SKILL_api.md`, `CULTURE_files.md`.

## Назначение и принцип работы движка
Чтение: `excel_import.read_specification_xlsx(content: bytes)` (:115) — XLSX как zip+XML (:119, :100), строковый пул (:50-62), первый лист (:65-75), заголовки по `COLUMN_TITLES` (:127-130), разделы по `KNOWN_SECTIONS` (:142-145) → `(sections, rows)`.
Сборка: `excel_export.create_xlsx` (:311), `create_report_xlsx` (:434) — XML внутри zip, ширина столбца от настроек (:134-135), JPEG без библиотек (:212-244), запись `.tmp`+`os.replace` (:405, :550).
Окно (`gui.py`, V2 на `ui_common` :24, `U.load_settings` :38) читает и показывает, пишет только `last_path` (:133); API-поток поднимается в `gui.py` (:180-182) на реестре `excel_api_adapter.build_api` (:187).

## Состав файлов
| Файл | Роль |
|---|---|
| `tool.json` | карточка: engine :9, gui :10, bat :11, `cli: []` :13, settings :79, rc :84-85 |
| `excel_import.py` | чтение XLSX → `(sections, rows)` (:115) |
| `excel_export.py` | сборка спецификации/отчёта (:311, :434), читает настройки (:17-21) |
| `excel_api.py` | каркас API: транспорт `api\in\|out`, `schema` (:87-90), apply (:169-171) |
| `excel_api_adapter.py` | ручки + `build_api()` (:187) |
| `gui.py` | окно просмотра V2, чтение в потоке (:127) |
| `excel_gui.bat` | запуск окна (:5) |
| `settings/settings.json` | 5 ключей (ниже) |
| `api/in`, `api/out` | транспорт, вне git (:7-8); `out\_api_journal.log` |
| `_gui_err.txt`, `__pycache__` | следы запуска, вне git (:3-5) |

## Ключи settings\settings.json
Файл есть, 5 ключей; тип — `inputs[].type` tool.json.

| Ключ | Тип | По умолчанию | На что влияет |
|---|---|---|---|
| `last_path` | str | `""` (settings.json:2) | gui.py:66 поле, gui.py:133 сохранение; adapter `status` :73 |
| `lines_default` | int | 50 | adapter:166 — `n` для `log_tail` |
| `max_lines` | int | 2000 | adapter:166 — потолок `n` |
| `width_min` | int | 10 | excel_export.py:135 |
| `width_max` | int | 60 | excel_export.py:135 |

`xlsx` (path, tool.json:16) — не ключ settings.json, а путь окна (gui.py:66). tool.json:51-73 — дубль 4 ключей. `width_min/width_max` работают только на отчётный лист: спецификационный лист пишет жёсткие `<col>` (excel_export.py:106-112).

## Команды API и CLI (группы A–E)
Пишущие — только с `"apply": true` (excel_api.py:169-171; registry.py:345-346).

| Группа | Ручка | Регистрация | Write |
|---|---|---|---|
| A_жизнь | ping / schema | каркас excel_api.py:163 / :160 | нет |
| A_жизнь | `status` | adapter:190 | нет |
| B_настройки | `settings_get` / `settings_set` | adapter:191 / :192 | нет / **write** |
| B_настройки | spec, view, reset | не зарегистрировано | — |
| C_база_локальная | `db_info`…`db_doctor` | adapter:201-207 = честный отказ `_h_db_no` (:184) | export/backup/doctor — write |
| D_логи | `log_list` / `log_tail` | adapter:198 / :199 | нет; `window_state` — ручки нет |
| E_операции | `read` / `build` | adapter:194 / :195 | нет / **write** |
| E_операции | run / preview / apply / execute | ручек нет | — |

CLI: `cli: []` (tool.json:13), `main()` нет — rc (tool.json:84-85) некому возвращать: движок бросает `ValueError` (excel_import.py:117, :122, :132), окно показывает ошибку (gui.py:137-139).

## Живые примеры вызова через ctl.py
Подкоманды ctl: status/list/settings/db/logs/export/run (ctl.py:358-383); `logs` → `reports` (ctl.py:366).

```
python D:\AI\tools\agent\ctl.py sub settings excel
python D:\AI\tools\agent\ctl.py sub logs excel
python D:\AI\tools\agent\ctl.py sub db excel
python D:\AI\tools\agent\ctl.py sub export excel "{\"mode\": \"settings\", \"by\": \"leg18\"}"
```
`settings` GET (:88, :290), `logs` → reports (:90, :318), `db` — честный 404 (:306-314), `export` POST (:141).
`read`/`build` через `sub` не проходят: ctl пишет `cmd: "run"` (registry.py:350-351), `run` у excel не зарегистрирован → «неизвестная команда» (excel_api.py:168). Исполнимы прямым JSON в `api\in`, напр. `{"cmd": "build", "directory": "D:\\spec", "designation": "АБВГ.123", "apply": true}`.

Обновлено: 09.12.2026 (нога 18).
