# dup_scan — Двойники (одинаковые файлы) по содержимому

Класс Р (tool.json:8): ничего не удаляет, двойники уезжают в `_trash_dup`. Creo/агент не нужны.

## Назначение и принцип работы движка
Движок `dup_scan.py` (tool.json:9):
1. `walk` — сбор файлов нужных расширений/размера (dup_scan.py:76-96), Creo-версии `x.prt.1 → prt` (50-56), `skip_dirs` пропускаются (84).
2. `find_dups` — группы по размеру, сверка SHA-1 (99-134); образец — самый свежий (128-129).
3. По умолчанию только отчёт (консоль + `log\run_<дата>_<время>.txt`, dup_scan.py:59-62). Перенос — `move_extras`, только по явному write: CLI `--apply` (dup_scan.py:169-170) или GUI/API-режим move. GUI/API вызывают тот же движок (gui.py:196,238; adapter.py:112,126).

## Состав файлов
| Файл | Роль |
|---|---|
| tool.json | паспорт: id/title/класс Р/inputs/commands |
| dup_scan.py | движок + CLI (`--help`, `--apply`, `--min-mb`, `--ext`; dup_scan.py:158-198) |
| dup_scan.bat | запуск CLI |
| gui.py | окно на `ui_common` (`..\ui_common.py`, gui.py:17-19), поднимает API-поток (253-259) |
| dup_scan_gui.bat | запуск окна |
| dup_scan_api.py | API-каркас: файловый транспорт `api\in\|out`, захват команд `.busy` (api:129-148), ротор ответов 200 (api:203-213) |
| dup_scan_api_adapter.py | реестр команд `build_api` (adapter:171-193) |
| settings/settings.json | настройки (канон №2; tool.json:117) |
| .gitignore | api/in, api/out, __pycache__ не в git |

`dev/portable_check.py` (tool.json:132) в папке нет.

## Ключи settings\settings.json
| Ключ | Тип (tool.json) | По умолчанию | На что влияет (файл:строка) |
|---|---|---|---|
| schema | — | 1 | settings.json:2 |
| roots | paths | `[]` | папки поиска: dup_scan.py:163; adapter.py:97 |
| ext | list | `prt,asm,drw,pdf` | фильтр расширений: dup_scan.py:164; adapter.py:107 |
| min_mb | float | 0.0 | мин. размер, МБ: dup_scan.py:165,221; adapter.py:110 |
| mode | enum | `report` | движок ключ не читает (только флаг `--apply`, dup_scan.py:165); GUI gui.py:50,131,222; API ждёт значение `move` (adapter.py:122-124), `apply` из tool.json:39 не исполняется |
| log_dir | str | `log` | папка журнала, относительный путь (канон №2): dup_scan.py:24-36; adapter.py:58-62 |
| skip_dirs | list | `_trash, .git, …, backups` | пропускаемые папки: dup_scan.py:46,84 |
| creo_ext | list | `prt, …, stp` | Creo-расширения: dup_scan.py:47,50-56 |

## Команды API и CLI (группы A–E)
Правило каркаса: `[WRITE]` без `"apply": true` — dry_run-отказ (dup_scan_api.py:170-172). Зарегистрировано в `build_api` (adapter.py:171-193); `id` при вызове = `dup_scan`.

- **A_жизнь**: `ping` (api:164), `schema` (api:161), `status` (adapter.py:174).
- **B_настройки**: `settings_get` (175); `settings_set` [WRITE] (176-177); spec/view/reset/export — не зарегистрированы.
- **C_база_локальная**: честный отказ `_h_db_no` (adapter.py:168-169): `db_info`/`db_stats`/`db_view`/`db_query` (186-189), `db_export`/`db_backup`/`db_doctor` [WRITE] (190-192).
- **D_логи**: `log_list` (adapter.py:183), `log_tail` (adapter.py:184); window_state — не зарегистрирована.
- **E_операции**: `run` — read по умолчанию; перенос возможен только при `mode=move` и `apply` — защита внутри `h_run` (adapter.py:122-128, комментарий adapter.py:178-179). Отдельная `apply`-команда не зарегистрирована; `result` в tool.json:130 — обработчика в папке нет.
- **CLI**: `--help` (dup_scan.py:159-161), `--apply` (169-170), `--min-mb <МБ>` (171-185), `--ext <список>` (186-191); коды возврата 0/2/3 (176,201,207).

## Живые примеры вызова через ctl.py
(формат `sub <cmd> <id> <json>`; ctl.py:349-383)
```
python D:\AI\tools\agent\ctl.py sub status dup_scan
python D:\AI\tools\agent\ctl.py sub run dup_scan '{"roots": ["D:\\AI\\repo"], "mode": "report"}'
python D:\AI\tools\agent\ctl.py sub run dup_scan '{"roots": ["D:\\AI\\repo"], "mode": "move", "apply": true}'
python D:\AI\tools\agent\ctl.py sub db dup_scan '{}'
```
`sub db` — честный отказ группы C (adapter.py:168-169); `settings_set` через ctl.py недоступна (белый список ctl.py:367), write — api_call/JSON в `api\in` (api_tools.py:62-70).
