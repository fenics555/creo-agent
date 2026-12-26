# SMART SEARCH — V1 (класс «Р»)

Индекс узлов дома: AST-символы (`ast_code_map.analyze_source`), контракты tool.json по
`D:\AI\tools`, колонки боевой БД (skills_index.db, только чтение `mode=ro`), шапки скиллов
`D:\AI\repo` (name/description/заголовки). SQLite FTS5 (`db\smart_index.db`), инкрементальный
build по manifest (size+mtime, паттерн skills_index.py:156-158). Вывод — строки `файл:строка` +
сигнатура; полный файл не печатается. Версия V1 — здесь, в шапке кода и в реестре.

## Входы (CLI)
- `python smart_search.py find "<query>" [--kind symbol|contract|column|skill|all] [--limit 20]`
- `python smart_search.py graph <symbol> [--direction callers|callees] [--depth 3]`
- `python smart_search.py rebuild [--mode full|incremental]`
- `python smart_search.py status`
- `smart_search.bat` — CLI-вход. RC: 0 ок / 1 пусто / 2 ошибка вызова.

## 🔌 API: УПРАВЛЕНИЕ БЕЗ СКРИПТОВ
Каркас `smart_search_api.py` (Писарь: `_rotate_out` keep_out=200, `_purge_stale_in` max_age=600,
журнал `api\out\_api_journal.log` с trace_id, атомарная запись tmp+os.replace; клиент `api\out`
не удаляет), адаптер `smart_search_api_adapter.py` (`build_api()`). Конверт JSON-RPC 2.0,
диспетч по полю `cmd` с fallback на имя файла. Команды (6): `status`, `rebuild` (write,
`"apply": true` + `idem_key` + `trace_id`), `find`, `graph`, `schema`, `ping`. Пример:
`{"jsonrpc": "2.0", "id": "c000001", "cmd": "status", "params": {}, "trace_id": "..."}`
в `api\in` → ответ в `api\out`. Идемпотентность (Эталон V3 §5): lookup+store строго под Lock;
конфликт params_hash → 1003, in_flight → 1003, done → сохранённый ответ, IDEM_TTL=86400.
Запуск потока: `smart_search_api.bat` (один поллер на api\in).

## Данные
- Своя база: `db\smart_index.db` (nodes/edges/files-manifest + FTS5), пишет только программа.
- `edges` — вызовы (kind `call`), разрешённые `ref`/`md` — задел; `nodes.kind`: symbol, contract,
  column, skill. Пути — от `__file__` (переносимость).
