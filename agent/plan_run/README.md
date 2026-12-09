# plan_run — Планы задач: единый plan.json и исполнение по шагам (plan_run)

## Назначение и принцип работы движка

Паспорт tool.json (класс Ж), движок runner.py (tool.json:9), окно gui.py. Формат плана:
шаг = n·what·where·args·risk·rollback·verdict; rollback обязателен (plan_fmt.py:35); план
проверяется до исполнения (`plan_fmt.validate`, plan_fmt.py:62). Исполнитель знает операции,
не инструменты: `set_param`, `rename_model` (runner.py:116); запись — только доказанным путём
`batch_params\apply` (runner.py:159), своего вызова CREOSON нет. СТОП — первым, до цикла
(runner.py:128); без approve — RC 3 (runner.py:145); щит «только копия» сверяет активную
модель по полному пути — RC 4 (runner.py:179-186); нет CREOSON — честный RC 2
(runner.py:164-168); dry_run — проба (runner.py:150). RC-карта: tool.json:28-30. API-поток
поднимается в окне (gui.py:190-195).

## Состав файлов

| Файл | Роль |
|---|---|
| tool.json | паспорт: inputs (14-20), outputs (22), rc (28-30), settings пуст (24) |
| runner.py | движок: run_plan (119), exec_step (52), write_report (204), main (228) |
| plan_fmt.py | формат: validate (62), from_bp (93), load_plan (138), brief (151) |
| gui.py | окно ui_common: таблица approve/dry_run (63-69), старт API-потока (190-195) |
| plan_run_api.py | каркас API: реестр add (81), транспорт api\in|out (22), цикл (108), спец-обработчики schema/ping (160-165), флаг apply (169-171) |
| plan_run_api_adapter.py | боевые команды: обработчики (58-127), сборка build_api (134-152) |
| run.bat | CLI-рука: `python -X utf8 plan_run\runner.py %*` (run.bat:6) |
| plan_run_gui.bat | оконная рука: `python -X utf8 gui.py` (plan_run_gui.bat:5) |
| .gitignore | gui_settings.json (2), api/in/ api/out/ (6-7) |
| api\in\, api\out\ | папки транспорта, создаются на месте |

## Настройки (settings\settings.json)

Честно: settings в tool.json пуст (tool.json:24) — файла settings\settings.json нет,
группа B не работает. .gitignore:2 упоминает gui_settings.json, но ни один файл папки
его не читает; таблица окна (gui.py:63-69) — не settings-ключи.

CLI-входы tool.json (inputs):

| Ключ | Тип | По умолчанию | На что влияет |
|---|---|---|---|
| plan_json | path | (пусто) | файл плана: main читает/проверяет (runner.py:231-240) |
| approve | bool | 0 | согласие: без него RC 3 (runner.py:145); в окне «да» (gui.py:151) |
| dry_run | bool | 1 | проба без записи (runner.py:150); в окне (gui.py:155) |

## Команды API и CLI (группы A–E)

Зарегистрировано: build_api (plan_run_api_adapter.py:137-151) + спец-обработчики каркаса.
Write — [W], нужен `"apply": true` (plan_run_api.py:169-171).

- **A_жизнь**: `ping` (plan_run_api.py:163-165), `schema` (160-162), `status` (adapter:137)
- **B_настройки**: ничего не зарегистрировано — settings пуст (settings_set в
  plan_run_api.py:37 — только docstring-пример)
- **C_база**: `db_info`/`db_stats`/`db_view`/`db_query` (adapter:145-148), `db_export` [W]
  (149), `db_backup` [W] (150), `db_doctor` [W] (151) — все: честный отказ «локальной БД
  нет» (_h_db_no, adapter:131-132)
- **D_логи**: `log_list` (142), `log_tail` (143-144) — читают `<папка программы>\log`
  (adapter:53-54), не журнал движка (runner.py:32); `window_state` не зарегистрирован
- **E_операции**: `validate` read (138), `from_bp` read (139), `run` [W] (140-141);
  `preview`/`apply`/`execute` не зарегистрированы — `"apply": true` это флаг write-пропуска
  (plan_run_api.py:169-171), не команда

CLI (tool.json:13): `runner.py <plan.json> [--approve] [--dry_run]`.

## Живые примеры через ctl.py

Подкоманды моста: status/list/settings/db/logs/export/run (ctl.py:396); validate/from_bp/
log_list/log_tail мостом не передаются. Достижимы (по регистрации адаптера):

```
python D:\AI\tools\agent\ctl.py sub status plan_run
python D:\AI\tools\agent\ctl.py sub run plan_run '{"plan":{"plan_version":1,"kind":"x","steps":[{"n":1,"what":"set_param","where":"x.prt","risk":"write","rollback":"копия"}],"total":1},"dry_run":true,"apply":true}'
```

Ссылки: SKILL_api.md, закон §§.
