# services_live — ЖИВАЯ ПРОВЕРКА СТЕКА (слушает ли порт, отвечает ли агент)

`tool.json`: класс Р, kind check (tool.json:9, 6), только чтение (services_live.py:8).

## Назначение и принцип работы движка
- `services_live.py` измеряет, не управляет: порт слушает — `alive()` (services_live.py:49);
  `/health` отвечает — 200/401 «жив и проверяет вход» (services_live.py:62); `agent.pid`
   совпадает с процессом на порту агента (services_live.py:91, владелец по `netstat -ano`
   — `_port_owners()` :111; pid верен, если он среди слушающих порт — `powershell -Command`
   убран по закону). Вердикт «СТЕК ЖИВ/НЕ ПОЛНОСТЬЮ ЖИВ»
  (services_live.py:158), код возврата 0/1 (:170). Службы — из настроек (:69), порт
  агента — `_agent_port()` (:80).
- API: транспорт `api\in` → `api\out` (services_live_api.py:22), захват `.busy` (:139),
  карантин `.bad` (:147), адаптивный опрос (:108), ротация out ≤200 (:58), чистка
  осиротевших >600 с (:214), журнал `api\out\_api_journal.log` (:56). Держится демоном
  `services_live_api_server.py` (12-14) или батником: `pythonw.exe` без окна, лог
  `D:\AI\tmp\log\services_live_api.log` (services_live_api.bat:6).

## Состав файлов
| Файл | Роль |
|---|---|
| `services_live.py` | движок: порты + agent.pid |
| `services_live_api.py` | каркас API: реестр (:81), транспорт, клиент send/receive (:251, 262) |
| `services_live_api_adapter.py` | боевой адаптер: обработчики + регистрация (:147-164) |
| `services_live_api_server.py` | запуск потока без окна |
| `services_live_api.bat` | батник запуска (SKILL_python_hidden_run.md §3) |
| `tool.json` | контракт программы для реестра |
| `settings\settings.json` | настройки |
| `.gitignore` | gui_settings.json, `__pycache__/`, api/in, api/out — не в git (2, 6, 7) |
| `api\in\`, `api\out\` | живой транспорт |
| `log\` | объявлен (tool.json:13), на диске нет — `log_list` честно даёт 0 (adapter:113) |

## Ключи settings\settings.json
| Ключ | Тип (inputs tool.json) | По умолчанию | На что влияет |
|---|---|---|---|
| `services` | `list` (tool.json:33-38) | диск = резерв кода (:72-77): агент 8765 обязателен, copy 8000, CREOSON 8080, Ollama 11434 | `check()` (:131-140), приёмка агента по `_agent_port()` (:82), `status` (adapter:70); поля name/port/required/health (:132-136) |

## Команды API и CLI (группы A–E)
Реестр `build_api()` (adapter:147-164); write — только с `"apply": true`
(services_live_api.py:169-171).
- **A_жизнь:** `ping` (services_live_api.py:163), `schema` (:160), `status` (adapter:148).
- **B_настройки:** `settings_get` (adapter:149), `settings_set` **[WRITE]** (adapter:150); spec/view/set/reset — нет.
- **C_база:** честный отказ `no_db` — БД в папке нет (adapter:143): `db_info`/`db_stats`/`db_view`/`db_query` (adapter:157-160), `db_export`/`db_backup`/`db_doctor` **[WRITE]** (adapter:161-163).
- **D_логи:** `log_list` (adapter:154), `log_tail` (adapter:155); `window_state` — нет (окна нет).
- **E_операции:** обработчиков `run`/`preview`/`execute` нет, только гейт `apply` (services_live_api.py:169-171).

CLI движка: `python services_live.py [--json]` (services_live.py:11-12, 162-170).

## Живые примеры через ctl.py
`sub` — status/list/settings/db/logs/export/run (ctl.py:473, 396), только HTTP,
token/admin (web\registry.py:88-90, 141-144):
```
python D:\AI\tools\agent\ctl.py sub settings services_live
python D:\AI\tools\agent\ctl.py sub logs services_live      # reports (ctl.py:379; registry.py:318-326)
python D:\AI\tools\agent\ctl.py sub db services_live        # честный 404 — БД нет (registry.py:306-314)
python D:\AI\tools\agent\ctl.py sub export services_live '{"mode":"settings","by":"leg18"}'  # карточка в папку (registry.py:365-400)
```
`run`/`apply` через ctl.py кладут команду в `api\in` (registry.py:338-364), исполнение —
в живом API-потоке; `run` в реестре адаптера нет — по транспорту только зарегистрированные
команды, напр. `{"cmd": "check", "text": true}` (adapter:152). Ногой команды не запускались.
