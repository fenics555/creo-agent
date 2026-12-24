# make_lst — ОГРАНИЧЕНИЯ ПАРАМЕТРОВ (list.lst)

Класс Р, `act`, v1 (`tool.json:5,8`); движок `make_lst.py`, окно `gui.py` (`ui_common`), баты `make_lst.bat` / `make_lst_gui.bat`. Creo/агент не нужны.

## Назначение и принцип работы движка
Собирает `list.lst` из таблицы `DEFS` (4 параметра, `make_lst.py:66-73`): cp1251, CRLF, три пустые строки между записями, последняя без запятой (`build` `:80-94`). Запись в `target` с бэкапом в `_pre` (секунды, без перезаписи `:119-134`), ротация до `backup_keep` — только наши метки имени (`:43-62`), проверка чтением (`:137-156`), журнал `run_*.txt` общий консоли и окна (`:159-182`), сверка с `refs.txt` (`:95-116`), RC 0/2 (`main` `:185-233`). API — файловый транспорт `api\in|out` с захватом `.busy` (`make_lst_api.py:125-153`).

## Состав файлов
| Файл | Роль |
|---|---|
| `tool.json` | паспорт |
| `make_lst.py` | движок: `DEFS` `:66`, `build` `:80`, `check_against_refs` `:95`, `_backup_path` `:119`, `write_file` `:137`, `rotate_backups` `:43`, `make_logger` `:159`, `main` `:185` |
| `make_lst_api.py` | каркас `AgentApi`: транспорт `:45-47`, `schema`/`ping` `:160-165`, правило `apply` `:169-171` |
| `make_lst_api_adapter.py` | адаптер: 15 команд (`build_api` `:166-187`) |
| `gui.py` | окно V2 `ui_common`: `:28,38-43,55-63,131-201`, API-поток `:211-216` |
| `make_lst.bat` / `make_lst_gui.bat` | консоль (`-X utf8`, `exit /b %RC%`) / окно |
| `settings/settings.json` | настройки |
| `api/in|out`, `log/`, `.gitignore` | транспорт, `_api_journal.log`, журналы |

## Ключи settings.json (type — inputs tool.json)
| Ключ | Тип | По умолчанию | На что влияет |
|---|---|---|---|
| `target` | `path` (`tool.json:15-19`) | `Z:\...\ФАЙЛЫ_ОГРАНИЧЕНИЙ_ПАРАМЕТРОВ\list.lst` (`settings.json:3`) | цель движка (`make_lst.py:38,187`), `--target` `:198-200`; окно `gui.py:76`; адаптер `h_status:75`, `h_write:122` |
| `refs` | `str` (`tool.json:20-23`) | `""` (`settings.json:4`) | движок только через `--from` (`make_lst.py:195-197`); окно `:83,144-145` |
| `log_dir` | `str` (`tool.json:24-28`) | `"log"` (`settings.json:5`) = папка `log\` | журнал (`make_lst.py:39,167-168`); адаптер `:64-67`. Расхождение: `tool.json:44-45` — `D:\AI\tmp\log\make_lst` |
| `backup_keep` | `int`, default 20 (`tool.json:30-35`; **дубль** `:36-41`) | 20 (`settings.json:6`) | ротация (`make_lst.py:43-62`, вызов `:155`) |
| `schema` | не объявлен | 1 (`settings.json:2`) | маркер, движок не читает |

## Команды API и CLI (группы A–E) — только зарегистрированные
Write **[W]**: нужен `"apply": true` (`make_lst_api.py:169-171`). Регистрация `build_api` (`make_lst_api_adapter.py:166-187`):
- **A**: `ping`/`schema` — в `exec` (`make_lst_api.py:160-165`); `status` (adapter `:169`).
- **B**: `settings_get` `:170`; `settings_set` **[W]** `:171-172`; `spec/view/reset/export` — нет.
- **C**: `db_info` `:180`–`db_doctor` `:186` (три последних **[W]**) — честный отказ `_h_db_no` `:163-164` (БД нет).
- **D**: `log_list` `:177`, `log_tail` `:178-179`; `window_state` — нет.
- **E**: `build` read `:173-174` (`preview`/`full` — meta), `write` **[W]** `:175-176`; `run/preview/apply/execute` как команды — нет.
- CLI: `tool.json:13` — `cli: []`; аргументы `--dry/--from/--target` (`make_lst.py:191-205`), RC 0/2 `:204,214,227,230`.

## Живые примеры через ctl.py
Формат `python D:\AI\tools\agent\ctl.py sub <cmd> make_lst <json>` (`ctl.py:349-383,460`), cmd — ручки реестра (`registry.py:88-90,141-144`):

```
python D:\AI\tools\agent\ctl.py sub settings make_lst
python D:\AI\tools\agent\ctl.py sub logs make_lst      # GET reports (registry.py:318-326)
python D:\AI\tools\agent\ctl.py sub db make_lst        # честный 404 (`registry.py:306-314`)
python D:\AI\tools\agent\ctl.py sub export make_lst '{"mode": "settings", "by": "leg18"}'
python D:\AI\tools\agent\ctl.py sub run make_lst '{"apply": true, "command": "build"}'
```

`sub run` лишь пишет очередь (`executed: false`, `registry.py:350-364`) с `cmd="run"` → транспорт: «неизвестная команда» (`make_lst_api.py:166-168`); рабочие команды — `build`/`write` через JSON `api\in`. `sub status make_lst` — 404: GET-ручки subprograms только settings/db/reports (`registry.py:87-90,327`).

Ссылки: закон — `.clinerules` §§; API — `SKILL_api.md`. Обновлено: 09.12.2026.
