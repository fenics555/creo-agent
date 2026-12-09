# copy_server — СЛУЖБА КОПИРОВАНИЯ (порт 8000)

## Назначение и принцип работы движка
Папка — **дубль-контракт** на `..\copy\` (`tool.json:9-12` — движок, окно, `.bat`, README там). Движок здесь не живёт: `h_execute` отказывает — «write-операции исполняет каркас copy» (`copy_server_api_adapter.py:53-55`).

Работает только **файловый API-каркас**: JSON-команда в `api\in\<имя>.json` → ответ в `api\out\<имя>.json` (`copy_server_api.py:4-5`). Транспорт: папки `:61-66`; захват команды rename в `.busy` (снимает двойное исполнение) `:128-153`; карантин `.bad` `:147`; ротор `keep_out` `:202-212`; журнал `_api_journal.log` `:56`. Пути относительные, дисков нет (класс Р) `:11-12`.

## Состав файлов
| Файл | Роль (факт) |
|---|---|
| `tool.json` | контракт: ссылки на `..\copy\` (`:9-12`), `inputs` `port`/`bind` (`:14-24`), `settings` = `../copy/settings/settings.json` (`:30`) |
| `copy_server_api.py` | каркас: `add()` `:81-85`, транспорт, поток `:108-122`, правило write/`apply` `:169-171`, клиент `send`/`receive` `:251-274`; сам не запускается (`:277-278`) |
| `copy_server_api_adapter.py` | читает `tool.json` (`_tool()` `:16-18`), регистрирует ручки `build_api()` `:62-77`, печатает схему `:80-84` |
| `api\in`,`api\out` | транспорт (пусты) |

## Ключи settings\settings.json
Здесь `settings\` **нет**: `tool.json:30` объявляет чужой путь `../copy/settings/settings.json` (файл есть у copy). Ключи этим кодом **не читаются** — адаптер даёт только декларацию (`copy_server_api_adapter.py:30-35`).

| Ключ | Тип (`inputs[].type`) | По умолчанию | Влияние в коде этой папки |
|---|---|---|---|
| `port` | int | 8000 (`..\copy\settings\settings.json:3`) | не читается; только `title` `tool.json:3` |
| `bind` | str | `127.0.0.1` (`..\copy\settings\settings.json:4`) | не читается; потребляет движок `..\copy\copy_server.py:30,37` |

## Команды API и CLI (группы A–E)
`read=False` ⇒ write ⇒ обязателен `"apply": true`, иначе `dry_run`-отказ (`copy_server_api.py:169-171`).

| Группа | Ручка | Регистрация (факт) | write |
|---|---|---|---|
| A_жизнь | `ping` / `schema` | каркас `copy_server_api.py:163-165` / `:160-162` | read |
| A_жизнь | `status` | adapter:`64` (`h_status:22-26`) | read |
| B_настройки | `settings_get` | adapter:`65` (`h_settings_get:30-35`) | read |
| B_настройки | `settings_spec/view/set/reset/export` | **не зарегистрированы** | — |
| C_база_локальная | `db_info` | adapter:`66` (`h_db_info:39-40`) | read |
| C_база_локальная | `db_stats`/`db_view`/`db_query` | `:71-73` (`_h_db_no:59-60`) — отказ `no_db` | read |
| C_база_локальная | `db_export`/`db_backup`/`db_doctor` | `:74-76` — отказ `no_db` | **write** |
| D_логи | `log_list` | `:67` (`h_log_list:44-45`) — отказ `no_logs` | read |
| D_логи | `log_tail`/`window_state` | **не зарегистрированы** | — |
| E_операции | `preview` | `:68` (`h_preview:49-50`) | read |
| E_операции | `execute` | `:69-70` (`h_execute:53-55`) — отказ `no_engine` | **write** |
| E_операции | `run`/`apply` | в папке нет; очередь пишет `web\registry.py:338-364` | write |

## Живые примеры вызова через ctl.py
`python D:\AI\tools\agent\ctl.py sub <cmd> <id> <json>`, `id` = `copy_server`; cmd по `ctl.py:349-383`, тело POST обязательно (`UR-012` `ctl.py:373`).

```
python D:\AI\tools\agent\ctl.py sub status copy_server
python D:\AI\tools\agent\ctl.py sub settings copy_server
python D:\AI\tools\agent\ctl.py sub db copy_server
python D:\AI\tools\agent\ctl.py sub logs copy_server
python D:\AI\tools\agent\ctl.py sub export copy_server '{"mode":"settings","by":"leg18"}'
python D:\AI\tools\agent\ctl.py sub run copy_server '{"apply":true,"by":"leg18","command":"preview"}'
```
По `registry.py` (обработчики файловые `:275-327`, реестр адаптера не зовётся): `settings` читает объявленный путь (`:290-305`), `db` → 404 (`:306-314`), `logs` → `/reports` (`ctl.py:366`), `run` — только очередь в `api\in` (`:338-364`). `build_api()` не импортируется никем.

Ссылки: `.clinerules` §3.2, §4.9; `SKILL_index.md`; `CORE\SKILL_api.md`; `CORE\CULTURE_files.md`.

Обновлено: 09.12.2026 (нога 18, факт кода).
