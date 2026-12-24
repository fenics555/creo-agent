# cmnm_scan — ВНУТРЕННИЕ ИМЕНА Creo (CMNM)

Класс Р, вид `act`, v3 (`tool.json`); движок `cmnm_scan.py`, окно `gui.py` (ui_common). Creo не нужен, только чтение.

## Назначение и принцип работы движка
Поле заголовка `#- CMNM` (`cmnm_scan.py:143`) сверяется с именем файла (`CREO` `:20`, `base_of` `:153`); при расхождении Creo не откроет файл по имени (`XToolkitNotFound`). `scan` (`cmnm_scan.py:157`) обходит папки, читает 2048 байт заголовка (`:137`, utf-8/cp1251/latin1 `:140`), срезает HEX-префикс длины по байтам UTF-8 (находки 23.09/02.10.2026, `:107-129`). Отчёт `run_<дата>_<время>.txt` в `log_dir` (`write_report` `:60-77`, ротация `report_keep` `:70-74`). Возврат 0/1/2; `main` → 2 при пустых roots (`:213`).

## Состав файлов
| Файл | Роль |
|---|---|
| `tool.json` | паспорт: команды, inputs, заметка «без БД» |
| `cmnm_scan.py` | движок (`scan`, CLI `main` `:201`) |
| `cmnm_scan_api.py` | каркас `AgentApi`: транспорт `api\in|out`, захват `.busy` (`:139-141`), карантин `.bad` (`:147`), `schema`/`ping` (`:160-165`), правило `apply` (`:169-171`) |
| `cmnm_scan_api_adapter.py` | адаптер: фактически 14 команд (`build_api` `:173-193`) |
| `gui.py` | окно: проверка в фоновом потоке (`:201-210`), CSV (`:244-257`), API-поток в `__main__` (`:267-272`) |
| `cmnm_scan.bat` / `cmnm_scan_gui.bat` | консоль (`-X utf8`, `cmnm_scan.bat:7`) / окно |
| `settings/settings.json` | настройки; `backup_settings` - пусто |
| `gui_settings.json` | сирота: `gui.py` читает `settings/settings.json` (`gui.py:20`) |
| `log/` | отчёты; `db/` — пустая папка (БД нет) |
| `api/in`, `api/out`, `.gitignore` | транспорт API, исключения git |

## Ключи settings\settings.json (типы — inputs из tool.json)
| Ключ | Тип | По умолчанию | На что влияет |
|---|---|---|---|
| `roots` | list | `[]` | GUI (`gui.py:38,96`); API `run` (adapter `:112`); CLI — из argv (`cmnm_scan.py:209`), в `main` ключ не читается |
| `exclude` | list | `[]` | пропуск в `scan` (`cmnm_scan.py:85-104,171,177,182`); API (adapter `:122-124`); GUI (`gui.py:45,107`) |
| `limit` | int | `0` | остановка при достижении (`cmnm_scan.py:196-197`); API (adapter `:127`); GUI (`gui.py:48,199`); CLI `--limit` (`cmnm_scan.py:205-207`) |
| `log_dir` | str | `log` | папка отчётов (`cmnm_scan.py:36-57`, откат на `HERE\log` `:50-53`); GUI (`gui.py:76`); API (adapter `:63-67,139,153`) |
| `report_keep` | int | `20` | ротация отчётов (`cmnm_scan.py:70-74`); читается при старте (`:21-33`); ENV `CMNM_REPORT_KEEP` — только изолированные пробы (`:30`) |

## Команды API и CLI (группы A-E) — только зарегистрированные
Write-команды **[W]**: нужен флаг `"apply": true` (`cmnm_scan_api.py:169-171`).
- **A_жизнь**: `ping` (`cmnm_scan_api.py:163`), `schema` (`cmnm_scan_api.py:160`), `status` (adapter `:176`).
- **B_настройки**: `settings_get` (adapter `:177`); `settings_set` **[W]** (`adapter:178`, пишет только существующий ключ `:88-89`). `settings_spec/view/reset/export` — не зарегистрированы.
- **C_база_локальная**: `db_info`/`db_stats`/`db_view`/`db_query` (`adapter:186-189`) и **[W]** `db_export`/`db_backup`/`db_doctor` (`adapter:190-192`) — все семь как честный отказ `_h_db_no` (`adapter:170-171`), БД в папке нет.
- **D_логи**: `log_list` (adapter `:183`), `log_tail` (`:184`); `window_state` — не зарегистрирована.
- **E_операции**: `run` (adapter `:180`) зарегистрирована как **read** (движок read-only, `apply` не нужен); `settings_set` — единственная рабочая **[W]**; `result` (`tool.json:22`) обработчика не имеет.

## Живые примеры вызова через ctl.py
Формат `python D:\AI\tools\agent\ctl.py sub <cmd> cmnm_scan <json>` (`ctl.py:349,460`); тело JSON обязательно для `run`/`export` (`ctl.py:372-374`):

```
python D:\AI\tools\agent\ctl.py sub status cmnm_scan
python D:\AI\tools\agent\ctl.py sub settings cmnm_scan
python D:\AI\tools\agent\ctl.py sub run cmnm_scan '{"roots": ["D:\\work"], "limit": 0}'
python D:\AI\tools\agent\ctl.py sub db cmnm_scan          # честный отказ no_db (adapter:170-171)
```

Ссылки: закон - `.clinerules`; API - `D:\AI\repo\CORE\SKILL_api.md`. Обновлено: 09.12.2026.
