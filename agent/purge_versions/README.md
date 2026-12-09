# purge_versions — ЧИСТИЛЬЩИК ВЕРСИЙ Creo

Класс Р (`tool.json:8`), v1; Creo/агент не нужны (`:7`). Движок `engine.py`, окно `gui.py` (`ui_common`, `:86`).

## Назначение и принцип работы движка
Creo плодит версии `имя.prt.1/.2…` (`EXTS`, `engine.py:5`). `get_groups` (`:33`) группирует по базовому имени; суффиксы `-01/_v2/_v3` — одиночки (`:42`). `preview` (`:77`) — план без движений; `execute` (`:95`) ПЕРЕНОСИТ лишнее в бэкап (`shutil.move`, `:121,137`), ничего не удаляет; `creo_mode` оставляет одну версию и переименовывает в `<имя>.1` (`:110-111`), иначе — последние `keep` (`:132`). Лог-папка жёсткая (`:9`): замок `purge.lock` (`:164`), журнал `run_*.txt` (`:170`), отчёт `last_purge.json` (`:183`). CLI читает только argv (`:146-150`); `SETTINGS_FILE` объявлен (`:10`) и нигде не читается. Окно читает/пишет настройки (`gui.py:45-54`), поднимает API-поток (`:224-227`). Каркас API: транспорт `api\in|out`, `.busy` (`api.py:149`), `.bad` (`:156`), опрос (`:118-131`), ротор out (`:211-219`).

## Состав файлов
- `tool.json` — карточка; `settings` (`:81`); `cli: []` (`:13`) против фактического CLI движка.
- `engine.py` — движок (`get_groups`, `preview`, `execute`, CLI `main`, замок); `purge_versions.bat` (`:7`), `purge_gui.bat` — окно.
- `gui.py` — окно; импорт `purge_versions` (`:17`) — модуля нет, работают заглушки (`:20-25`).
- `purge_versions_api.py` — каркас `AgentApi`; `_purge_stale_in` (`:223`) — не вызывается.
- `purge_versions_api_adapter.py` — адаптер, 14 регистраций (`:176-198`).
- `purge_versions.bat` (`:7` — `engine.py`), `purge_gui.bat` — окно.
- `settings/settings.json` — 8 ключей; `api/in`,`api/out` — транспорт (`api.py:70-75`), в `out` — `_api_journal.log`.
- `.gitignore` — `gui_settings.json` (`:2`) сирота: файла нет, код пишет `settings/settings.json` (`gui.py:27,54`).

## Ключи settings\settings.json (типы — tool.json)
| Ключ | Тип | По умолчанию | На что влияет |
|---|---|---|---|
| `root` | path | `D:\AI\PROBA\purge_test` | окно (`gui.py:62`), API (`adapter:108`); CLI `--root` (`engine.py:147`) — файл настроек движок не читает |
| `keep` | int | 2 | `adapter:109`, окно (`gui.py:71`); CLI дефолт 1, минимум 1 (`engine.py:147,159`) |
| `creo_mode` | bool | false | `engine.py:80,107`, `adapter:110`, окно (`gui.py:76`) |
| `backup_dir` | str | "" | `adapter:129-130` (откат `root\_trash_versions`); CLI без `--backup-dir` → `root\_purge_backup\<дата>` (`engine.py:148,181`) |
| `history` | list | [] | корни окна (`gui.py:64,116-119`); движок/адаптер не читают |
| `poll` | float | 0.02 | пауза опроса API (`api.py:57,128`) |
| `keep_out` | int | 200 | ротация `api\out` (`api.py:67,218`) |
| `idle_max` | float | 0.5 | потолок паузы простоя (`api.py:58,130`) |

## Команды API и CLI (группы A–E)
Write **[W]** требуют `"apply": true`, иначе dry_run (`api.py:178-180`).
- **A_жизнь:** `ping` (`:172`), `schema` (`:169`), `status` (adapter `:179`).
- **B_настройки:** `settings_get` (`:180`), `settings_set` **[W]** (`:181-182`, пишет без проверки типа `:89`); `spec`/`view`/`reset`/`export` — нет.
- **C_база:** `db_info`–`db_query` (`:191-194`) и **[W]** `db_export`/`db_backup`/`db_doctor` (`:195-197`) — все семь: честный отказ `_h_db_no` (`:173-174`), БД нет.
- **D_логи:** `log_list` (`:188`), `log_tail` (`:189`); `window_state` — нет; папка логов жёсткая (`:64-66`).
- **E_операции:** `preview` read (`:183`), `execute` **[W]** (`:185-187`); `run` не зарегистрирована, мост пишет `cmd:"run"` (`web\registry.py:350`) → «неизвестная команда» (`api.py:177`).

## Живые примеры через ctl.py
Подкоманды моста `status|list|settings|db|logs|export|run` (`ctl.py:371-396`); в транспорт пишутся только `by`/`command` (`registry.py:350-351`), root/keep — из настроек (`adapter:107-111`).
```
python D:\AI\tools\agent\ctl.py sub status purge_versions
python D:\AI\tools\agent\ctl.py sub settings purge_versions
python D:\AI\tools\agent\ctl.py sub logs purge_versions
python D:\AI\tools\agent\ctl.py sub db purge_versions
python D:\AI\tools\agent\ctl.py sub run purge_versions "{\"apply\": true}"
```
`db` — 404 (`registry.py:306-314`); `run` — ручки нет (`api.py:177`).

Ссылки: §§ `.clinerules`; `D:\AI\repo\CORE\SKILL_api.md`. Обновлено: 09.12.2026.
