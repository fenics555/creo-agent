# hol_check — Проверка таблиц отверстий (.hol)

Класс Р (tool.json:8): читает, ничего не чинит. Ссылки: `.clinerules`, `SKILL_edit_gotchas.md` §0, `SKILL_api.md`, `CULTURE_files.md`.

## Назначение и принцип работы движка

Ловит **до** старта Creo разорванные имена колонок в шапке `THREAD_DATA` — причину `err_holechart` от 18.09.2026 (`TAPER_AN` + `GLE WASHOUT_ANGLE`, hol_check.py:4-8).
Движок: читает `.hol` в cp1251/latin-1 (:62-71), находит секции `TABLE_DATA`/`THREAD_DATA` (:89-96), режет шапку по табу или 2+ пробелам (:74-86), сверяет имена с эталоном `KNOWN_COLS` (34 имени, :49-57) — `broken_names` (:99-137) главная проверка. `check_file` (:138-216): exists, encoding, секции, шапка, `FASTENER_ID`, разделитель, разрывы, неизвестные колонки, сверка с данными; в `СТАРОЕ` ошибки → предупреждения (:146-151). `scan` (:217-233) → отчёт MD + CSV (:236-266) в жёсткие `log\reports` / `log\hol_check` (:26-27). RC 0 (:294) / 1 (:292) / 2 (:277). Окно и API зовут тот же `scan`. Мёртвое: `ETALON` (:46), `import os` (:15).

## Состав файлов

| Файл | Роль |
|---|---|
| `tool.json` | карточка: id, title, kind=check, class Р, rc, deps |
| `hol_check.py` | движок + CLI `main()` (:269-294) |
| `gui.py` | окно `ui_common`, API-поток (:168-173) |
| `hol_check_api.py` | каркас API: транспорт `api\in\|out` (:22), `add` (:83-87), `schema` (:89-93), apply-гейт (:171-173), `.busy`/`.bad` (:127-155), ротор `out` (:204-214) |
| `hol_check_api_adapter.py` | ручки + `build_api()` (:174-193) |
| `settings/settings.json` | `hole_root`, `show_ok` |
| `hol_check.bat` / `hol_check_gui.bat` | CLI (RC 0/1/2) / окно |
| `api/in`, `api/out`, `.gitignore` | транспорт, не в git (:6-7) |

## Ключи settings\settings.json

3 ключа в tool.json (`inputs[].type`), в файле фактически 2 (`folders` нет).

| Ключ | Тип | По умолчанию | На что влияет в коде |
|---|---|---|---|
| `folders` | paths | tool.json:20 = `[]`, в файле нет | только окно: gui.py:26, :73, :118-120; движок читает `DEFAULT_DIRS` hol_check.py:45 |
| `hole_root` | path | `Z:\PTC\CREO-START\НАСТРОЙКИ\ТАБЛИЦА_ОТВЕРСТИЙ` (settings.json:2) | `_settings()` :34-40 → `HOLE_ROOT` :43-44 → `DEFAULT_DIRS` :45; `status` adapter:76-77; `_as_dirs` adapter:114-116 |
| `show_ok` | str | `нет` (settings.json:3) | только окно: gui.py:138, :141 |

## Команды API и CLI (группы A–E)

Пишущие — только с `"apply": true` (api.py:171-173; гейт реестра web/registry.py:345-346). Зарегистрировано 13 ручек (`build_api` :177-192).

| Группа | Ручка | Регистрация | Write |
|---|---|---|---|
| A_жизнь | ping / schema / status | api.py:165 / :162 / adapter:177 | нет |
| B_настройки | settings_get / settings_set | adapter:178 / :179-180 | нет / **write** |
| B_настройки | spec, view, reset, export | не зарегистрировано | — |
| C_база | db_info…db_doctor | adapter:186-192 → честный отказ `_h_db_no` (:171-172) | export/backup/doctor — **write** |
| D_логи | log_list / log_tail | adapter:183 / :184-185 | нет; `window_state` — нет ручки |
| E_операции | run (`report: true` — отчёт) | adapter:181-182 | read; отчёт :128-129 |
| E_операции | preview, apply, execute | ручек нет | — |

CLI: `hol_check.bat [папка]` (bat:7); tool.json:13-15 объявляет `--help`, `main()` (:270) читает аргументы как папки — `--help` нет.

## Живые примеры через ctl.py

Подкоманды: status/list/settings/db/logs/export/run (ctl.py:358-383); нужен живой порт панели (ctl.py:43, :286-288).

```
python D:\AI\tools\agent\ctl.py sub settings hol_check
python D:\AI\tools\agent\ctl.py sub logs hol_check
python D:\AI\tools\agent\ctl.py sub db hol_check
python D:\AI\tools\agent\ctl.py sub run hol_check "{\"apply\": true, \"command\": \"run\", \"by\": \"leg18\"}"
```

- `settings` — файл настроек (registry.py:290-305); `logs` — `reports`/журнал (registry.py:318-326), у hol_check журнал `api\out\_api_journal.log`; `db` — 404 (registry.py:313-314), `db_info` отвечает тем же (adapter:186).
- `run` — очередь в `api\in` (registry.py:338-364) с `"apply": true`; мост передаёт только `by`/`command` (registry.py:350-351), `dirs`/`report` — файлом `api\in` напрямую. Исполняет API-поток окна (gui.py:168-173).
