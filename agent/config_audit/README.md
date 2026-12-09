# config_audit — Пути config.pro: что есть, чего нет

Класс Р, `check`, v1; движок `config_audit.py`, окно `gui.py` (`ui_common`). Creo/агент не нужны, только чтение; перенос требует `creo_path`.

## Назначение и принцип работы движка
Читает config.pro, по маске `PATHY` (`config_audit.py:106`) берёт каждый путь и проверяет на диске с версиями Creo (`exists_creo` `:121-136`). Подстановки даёт единый поиск `creo_boot`/`creo_path` (`:32-35`, `load_vars` `:74-98`), из настроек — только нестандартные (`:89`). `protkdat` сверяется с картой `dev\PLUGINS.md` (`audit_protk` `:167-237`; нет карты = «нет данных» `:222-225`). Журнал/отчёт — `write_report` `:240-278`; выход 0/1/2 (`main` `:281-343`). Консоль: `config_audit.bat` (`chcp 65001`, `-X utf8` `:9-10`).

## Состав файлов
| Файл | Роль |
|---|---|
| `tool.json` | паспорт программы |
| `config_audit.py` | движок: `audit` `:138`, `audit_protk` `:167`, `write_report` `:240`, `main` `:281` |
| `config_audit_api.py` | каркас `AgentApi`: транспорт `api\in\|out`, захват `.busy` `:139-141`, карантин `.bad` `:147`, `schema`/`ping` `:160-165`, правило `apply` `:169-171` |
| `config_audit_api_adapter.py` | адаптер: 17 команд (`build_api` `:159-180`) |
| `gui.py` | окно; API-поток `:227-232` |
| `config_audit.bat` / `config_audit_gui.bat` | консоль / окно |
| `settings/settings.json` | настройки |
| `api/in`, `api/out`, `.gitignore` | транспорт API, git |

## Ключи settings\settings.json (типы — inputs из tool.json)
| Ключ | Тип | По умолчанию (факт) | На что влияет |
|---|---|---|---|
| `last_config` | `str` (`tool.json:24-26`) | `Z:\PTC\CREO-START\START-STD\config.pro` (`settings.json:2`) | поле/таблица окна (`gui.py:95-97`), сохраняется (`:127`); резервный путь `audit` (adapter `:98`) |
| `creo_vars` | `path` (`tool.json:28-32`), фактически map | `{"$PROSTD": "Z:\\PTC\\CREO-START\\НАСТРОЙКИ"}` (`settings.json:3-5`) | подстановки движка (`config_audit.py:86-90`); окно пишет обратно (`gui.py:65`) |
| `config_path` | `path`, default `""` (`tool.json:17-22`) | пусто = поиск движком | CLI argv / `BOOT.config_path()` (`config_audit.py:65`); не ключ settings |
| `plugins_card` | не объявлен | отсутствует | читается `find_plugins_card` (`config_audit.py:57`) |
| `prostd` | не объявлен | отсутствует | читается окном (`gui.py:41`), никогда не заполняется |

## Команды API и CLI (группы A–E) — только зарегистрированные
Write **[W]**: нужен `"apply": true` (`config_audit_api.py:169-171`), на POST-ручке — реестр (`registry.py:345-346`).
- **A**: `ping` (`config_audit_api.py:163-165`), `schema` (`:160-162`), `status` (adapter `:162`).
- **B**: `settings_get` (adapter `:163`); `settings_set`/`spec`/`view`/`reset`/`export` — нет (meta-ссылка `settings_set` — docstring `config_audit_api.py:37`).
- **C**: `vars_get` (`:164`), `install_get` (`:165`); `db_info`/`db_stats`/`db_view`/`db_query` (`:173-176`) и **[W]** `db_export`/`db_backup`/`db_doctor` (`:177-179`) — честный отказ `_h_db_no` (`:156-157`).
- **D**: `report_list` (`:170`), `log_tail` (`:171-172`); `log_list`/`window_state` — нет.
- **E**: `audit` (`:166-167`, read), `audit_protk` (`:168-169`, read); `run`/`preview`/`execute` — нет: ctl-`run` пишет файл с `cmd="run"` (`registry.py:350-364`) → «неизвестная команда» (`config_audit_api.py:166-168`).
- CLI: аргумент — путь config.pro (`config_audit.py:65`); `--help` объявлен (`tool.json:13-15`), обработчика нет.

## Живые примеры вызова через ctl.py
Формат `python D:\AI\tools\agent\ctl.py sub <cmd> config_audit <json>` (`ctl.py:349-383,460`):

```
python D:\AI\tools\agent\ctl.py sub status config_audit
python D:\AI\tools\agent\ctl.py sub settings config_audit
python D:\AI\tools\agent\ctl.py sub logs config_audit
python D:\AI\tools\agent\ctl.py sub db config_audit     # честный 404 (registry.py:306-314)
python D:\AI\tools\agent\ctl.py sub run config_audit '{"apply": true, "command": "audit", "path": "Z:\\PTC\\CREO-START\\START-STD\\config.pro"}'
```
Последний — очередь (`executed: false`), `run` не зарегистрирован → честный отказ; рабочая команда транспорта — `audit` (adapter `:90-107`).

Ссылки: закон — `.clinerules`; API — `SKILL_api.md`. Обновлено: 09.12.2026.
