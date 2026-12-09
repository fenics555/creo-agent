# checks — ПРОВЕРКИ ДОМА — единый прогон (движок в корне агента)

## Назначение и принцип работы движка
Папка — окно и API-слой программы №checks (класс Р, группа house). Движок `checks.py` живёт в КОРНЕ агента (`tool.json:9 engine=../checks.py`, файл `D:\AI\tools\agent\checks.py`): его импортируют агент и ночной цикл. Папка содержит только GUI и API-каркас.
Принцип: ИИ/внешний вызов кладёт JSON-команду в `api\in\<имя>.json`; каркас исполняет её СВОИМ методом и пишет ответ в `api\out\<имя>.json` (без скриптов-обёрток). Захват команды — переименованием в `.busy` (снимает двойное исполнение при нескольких ногах), битый JSON — карантин `.bad`; ротор `out` держит последние `keep_out=200` (checks_api.py:128–131, 202–212). Окно `gui.py` поднимает API-поток в `__main__` (gui.py:125–128). Регламент: `D:\AI\repo\CORE\SKILL_api.md`; закон — §§ `.clinerules`.

## Состав файлов
- `tool.json` — карточка программы (id, title, engine, gui, deps, settings="").
- `checks_api.py` — API-каркас: транспорт in|out, адаптивный опрос, реестр команд, встроенные `ping`/`schema`, журнал, ротор out.
- `checks_api_adapter.py` — боевой адаптер checks: загрузчик движка из родителя (30–52) и 12 handlers.
- `gui.py` — окно единого прогона (каркас ui_common): дерево проверок, сводка с процентом, проблемы, реестр.
- `checks_gui.bat` — запуск окна (cd к корню агента, `python -X utf8 checks\gui.py`).
- `.gitignore` — gui_settings.json, `__pycache__`, `api/in/`, `api/out/` (генерируются на месте).
- `api/` — рабочие папки `in|out` создаются каркасом (checks_api.py:61–66).
- `README.md` — этот файл.

## Ключи settings\settings.json
Настройки у checks НЕТ: `tool.json:16 "settings": ""` и `inputs": []` (14), файл настроек на диске отсутствует — факт подтверждён списком папки. Код это признаёт честно: `checks_api_adapter.py:146–148` (`_db_path`) при пустом decl бросает `CommandError 'у checks настроек нет (settings="")'` code=no_settings. Таблица пуста по факту; group C работает только если владелец объявит `settings` и `dbs` (UPGRADE ниже).

## Команды API и CLI (группы A–E)
Только ручки, фактически зарегистрированные в коде этой папки.
- **A_жизнь:** `ping` (checks_api.py:163), `schema` (checks_api.py:160), `status` (checks_api_adapter.py:247).
- **B_настройки:** none — ни одной регистрации; `settings_set` в checks_api.py:37 — только docstring-пример, не команда.
- **C_база_локальная** (read, но ⚠ работают только при объявленных settings — сейчас всегда no_settings, checks_api_adapter.py:146–148): `db_info` :254, `db_stats` :255, `db_view` :256, `db_query` :257, `db_export` :258 **[WRITE]**, `db_backup` :259 **[WRITE]**, `db_doctor` :260 **[WRITE]**.
- **D_логи:** `log_list` :251, `log_tail` :252; `window_state` — не зарегистрировано.
- **E_операции:** `registry` :248, `run` :249 (meta: scope/only/report); `preview`/`execute` — нет. `apply` — НЕ команда, а правило: write-команды требуют флаг `"apply": true`, иначе dry_run-отказ (checks_api.py:169–171); write = `read=False` при `api.add` (checks_api.py:81–85).

## Живые примеры вызова через ctl.py
Команды ниже фактически зарегистрированы (checks_api_adapter.py build_api, 244–261); id = имя папки `checks`; whitelist подкоманд ctl.py: status/list/settings/db/logs/export/run (ctl.py:358–383).
- `python D:\AI\tools\agent\ctl.py sub status checks {}`
- `python D:\AI\tools\agent\ctl.py sub run checks "{\"scope\":\"house\",\"report\":true}"`
- `python D:\AI\tools\agent\ctl.py sub run checks "{\"only\":\"hol,dup\"}"`
- `python D:\AI\tools\agent\ctl.py sub db checks "{\"role\":\"agent\"}"` — зарегистрировано (:254), но сейчас даст честный отказ no_settings (settings="").
