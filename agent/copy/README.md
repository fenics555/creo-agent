# copy — СЛУЖБА КОПИРОВАНИЯ (copy_server, порт 8000) — код и окно

Факты по коду, сверено чтением 09.12.2026 (формат — паспорт Этапа 3 плана PLAN_AGENT_EVOLUTION; закон — ссылки: `.clinerules` §3.2, §4.10).

## Назначение и принцип работы движка
Веб-странице (`copy_web\copy.html`) браузер запрещает копировать файлы; движок `copy_server.py` (tool.json:9) даёт ей HTTP-API: подготовка tmp-папки с планом `stem+"_copy"` (copy_server.py:169-171), копирование с отказом на побег за target (:201-205), уборка только своих папок по метке `.copy_server_tmp` (:216-222), чтение/допись `rename_copies.json`, `rename_graph.json` (:225-241). POST-маршруты :152-155; страница и `copy.css` :129-132, 136-140. Журнал `D:\AI\tmp\log\copy` (:46), tmp-урна `D:\AI\data\tmp` с префиксом/меткой (:49-51), автоуборка при старте (:253), занятый порт — выход 2 (:256-259). Окно `gui.py` — V2 на каркасе `ui_common` (gui.py:4, 25), запуск `copy_gui.bat`.

Каркас `copy_api.py`: транспорт `api\in|out`, захват `.busy`, карантин `.bad`, ротор `keep_out` (copy_api.py:125-153, 202-212). ВНИМАНИЕ: `api.start()` никем в папке не вызывается (в `__main__` адаптера только `build_api()` — copy_api_adapter.py:159-163), команды из `api\in` здесь не исполняются. `cli: []` (tool.json:13) — CLI-ручек нет.

## Состав файлов
| Файл | Роль |
|---|---|
| `copy_server.py` | движок: HTTP, POST-API, журнал, tmp-урна, проверка порта |
| `gui.py` | окно V2 (каркас `ui_common`, deps tool.json:31-33) |
| `copy_gui.bat` | запуск окна (`pythonw.exe gui.py`) |
| `copy_api.py` | API-каркас (реестр + транспорт + поток) |
| `copy_api_adapter.py` | адаптер групп A–E к движку |
| `copy_web\copy.html`, `copy.css` | страница и стиль |
| `settings\settings.json` | настройки (объявление tool.json:30) |
| `api\in`, `api\out` | транспорт команд/ответов |

## Ключи settings\settings.json
| Ключ | Тип | По умолчанию (факт) | На что влияет |
|---|---|---|---|
| `port` | int | 8000 (settings.json:3) | `load_port` copy_server.py:27-33; CLI `--port` :248; окно gui.py:33, 89 |
| `bind` | str | `127.0.0.1` (settings.json:4) | `load_bind` copy_server.py:36-43; CLI `--bind` :249; окно gui.py:94 |

`schema` (settings.json:2) кодом не читается. `sweep_hours` в файле нет и не объявлен в tool.json, читается с подменой 24 (copy_api_adapter.py:122, 128). Окно пишет файл через каркас (gui.py:50, 55).

## Команды API (группы A–E) — фактически зарегистрированные
Реестр `build_api` — copy_api_adapter.py:136-156. WRITE [W]: без `"apply": true` — отказ dry-run (copy_api.py:169-171).

- **A_жизнь**: `ping` — каркас (copy_api.py:163); `schema` — каркас (:160); `status` — адаптер :138.
- **B_настройки**: `settings_get` :139, `settings_spec` :140, `settings_set` :141 [W]; view/reset/export — нет.
- **C_база**: `db_info` :143, `db_stats` :150, `db_view` :151, `db_query` :152, `db_export` :153 [W], `db_backup` :154 [W], `db_doctor` :155 [W] — честный отказ «БД нет» (`_h_db_no` :133-134).
- **D_логи**: `log_list` :144, `log_tail` :145; `window_state` — нет.
- **E_операции**: `run` :147 (read, сводка tmp), `execute` :149 [W] (самоочистка); `preview` — нет; `apply` — флаг, не команда.

## Живые примеры вызова через ctl.py
Подкоманды `sub` фиксированы: status/list/settings/db/logs/export/run (ctl.py:367, 371, 383); run требует тело (ctl.py:372-374).
```
python D:\AI\tools\agent\ctl.py sub settings copy
  # читает settings\settings.json по объявлению tool.json (web\registry.py:290-305)
python D:\AI\tools\agent\ctl.py sub run copy '{"cmd": "run", "apply": true}'
  # `run` зарегистрирован (copy_api_adapter.py:147); apply обязателен (web\registry.py:345-346);
  # пишется в api\in, исполнение — только при работающем потоке api (в папке не поднимается)
python D:\AI\tools\agent\ctl.py sub db copy
  # честный 404: локальной БД нет (web\registry.py:306-314; copy_api_adapter.py:76-78)
```
