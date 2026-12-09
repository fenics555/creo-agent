# Агент v16 — локальный инженерный помощник дома D:\AI (HTTP-панель 8765)

**Рантайм:** `D:\AI\tools\agent` · порт 8765 (`agent.py:15`) · версия v16 (`settings.py:15`). Формат — по `frame_reference.json`; закон — `.clinerules` §§.

## Назначение и принцип работы движка
- **Стрим-контур чата:** ходовый цикл `loop.py` (`run_loop` :457, шаги `steps_max`); транспорт `engine/chat_loop.py::stream_post` переводит `/api/chat` в поток при подписчике токенов и `stream_tokens` (:77-83); `loop.py:39-52` подменяет `core.post`.
- **Модель через шлюз:** `core.py:47` `OLL=http://127.0.0.1:11510` (llm_router, ключ `llm_url` `settings.py:25`); фолбэк — прямая Ollama 11434 (`core.py:48`, перебор :170). Роли: `model_for(role)` `settings.py:214-216` (вызываются фактически chat/trail/vision/index, `settings.py:107-118`).
- **Реестр/контракт:** данные — `engine/registry.py` (`ToolSpec` :48-60); исполнение — только `engine/bus.py::structured` (:84-160): валидация, гейты роли/согласования; фасад `tools_registry.py` автоподключает 48 блоков `*_tools.py` (:89) и разрешает имя в блоке или в `tool.json` (:48-59). Контракт программы — `tool.json` (обязательны id/title/engine, `tool_contract.py:31`), битый контракт = честная ошибка (:9-10).
- **Витрина:** `ui\` — `index.html`+`app.js`, `graph.html`/`map.html` (данные ПЛМ-READER, `web/registry.py:72-74`), страница «Подпрограммы» (`frame_reference.json:35`). Вход — `http_handlers.py`, фасад к реестру маршрутов (`http_handlers.py:80-84`).

## Состав
**Корень:** `agent.py` — тонкий вход (pid-файл, потоки планировщика/сторожа :67-68, сервер 8765); `loop.py` — очистка/стриминг/промт/ходовый цикл; `core.py` — пути дома и транспорт LLM; `settings.py` — единый хозяин `config.json` (REGISTRY, атомарная запись :19-21); `tool_contract.py` — читатель `tool.json`; `tools_registry.py` — фасад реестра; `agent_sched.py` — ночь и сторож; `scanner.py` — индекс; `http_handlers.py` — фасад витрины; `ctl.py` — стек + CLI-контракт; `users.py` — токены/роли; `checks.py` — единый прогон; `frame_reference.json` — эталон каркаса; `login.json` — вход CLI-токена (`ctl.py:305`).
**Слои:** `engine\` — реестр/bus/стрим-транспорт; `web\` — реестр-контракт маршрутов (CR-001), auth, health, routes_*, serve_static; `storage\` — `kv_json` (атомарная запись :41, файл-локи :59), `db` (SQLite :9); `ui\` — витрина; `data\` — config, базы, secrets; `dev\` — пробы; `dev\README.md` — **закрыт, только ссылка**; 27 папок-ног с `tool.json`.

## Ключи настроек (`data\config.json`, хозяин `settings.py`)
| ключ | тип | по умолчанию | на что влияет | файл:строка |
|---|---|---|---|---|
| llm_model | str | gemma4:26b | модель чата; на диске `strata:qwen3.8-flash-next-iq2_xs` | settings.py:24 |
| llm_url | str | http://127.0.0.1:11510 | AI-шлюз; фолбэк Ollama 11434 | settings.py:25; core.py:47-48 |
| creativity / auto_temperature | int | 40 / 10 | креатив вне авторежима / в авторежиме | settings.py:26,27 |
| auto_mode | bool | true | какой ключ применять | settings.py:33 |
| num_ctx / num_predict | int | 131072 / 4096 | окно контекста (диск 202752) / длина ответа | settings.py:29,30 |
| stream_tokens / stream_ui | bool | true / false | стрим токенов; веб (диск true) | settings.py:34,43 |
| think_mode / think_native | int / bool | 2 / false | глубина [THINK]; на диске native=true | settings.py:51,56 |
| llm_timeout | int | 240 | предел ответа модели | settings.py:52 |
| steps_max | int | 6 | шагов за ход | settings.py:100 |
| rules_files / rules_max_chars | list / int | [.clinerules] / 24000 | правила в промт | settings.py:93,95 |
| panel_port | — | 8765 | порт панели; **в REGISTRY нет**, дефолт в коде | agent.py:15; ctl.py:41-43 |
| night_enable / night_tasks | bool / str | true / scan,index,... | ночь (usage пропущен — ведёт ПЛМ-READER) | settings.py:38-41; agent_sched.py:26-28 |
| ollama_keep_alive / ollama_max_models | str / int | 1h / 1 (диск 4) | память Ollama | settings.py:103-104 |
| creoson_url / creoson_dir | str | мост 8080 / папка | CREOSON по требованию, не в `up` | settings.py:86-87; ctl.py:193 |
| retention | int | 7 | глубина бэкапов | settings.py:80 |

## Команды API и CLI (группы A–E)
Группы — `frame_reference.json:20-26`; ручки — по `web\registry.py` (путь → уровень/владелец, :25); гейт token/admin до обработчика (:152-166), public/role — сам роутер.
- **A:** `GET /health` (token; ollama/creoson/router :14-22, честный 401 :26-28), `GET /api/contract` (token, :51,169-177), `GET /api/checks` (token, :52); алиас `/api/health` (:29).
- **B:** `POST /setcfg` (role, :97), `GET/POST /api/omni/settings` (admin, :81,136).
- **C:** `GET /api/bases` (:69), `GET /api/subprograms/<id>/db` (admin; честный 404 без своей БД, :89,306-314).
- **D:** `GET /log` (:57), `GET /api/omni/logs` (admin, :82,137), `GET /api/checks/reports` (:53).
- **E:** `POST /tool` (role, :98), `POST /api/checks/run` (admin, :95), `POST /api/subprograms/<id>/run|apply` (admin, :143-144) — только запись JSON в `api\in`, исполнение движков нет; **пишущая — только с `"apply": true`** (:345-346); пустое тело POST — отказ до обработчика (UR-012, :332-333).
- **CLI (UP-011):** data-команды только через реестр (`cli_call` `ctl.py:281-291`); ручки `ping/status/settings_*/db_view/db_export/log_tail/run/apply` (`frame_reference.json:29`); прямые вызовы `*_tools.py` запрещены.

## Живые примеры через ctl.py
```bat
python ctl.py up [--browser]   :: идемпотентно: Ollama 11434, copy 8000, агент 8765; CREOSON по требованию (:193); без окон (:49-74)
python ctl.py down / restart   :: стоп по pid + CREOSON по порту (:218-233); рестарт (:468)
python ctl.py status           :: порты + приёмка: сверка держателя порта с agent.pid (:236-240, :146-172)
python ctl.py diag             :: контракт: /health, /api/contract, /api/checks, reports (:314-332)
python ctl.py selfcheck [--fast] :: полный контракт + прогон, fast = only=rules (:399-430)
python ctl.py checks [only] / reports :: прогон/каталог отчётов (:335-359)
python ctl.py sub status|settings|db|logs|export|run <id> [body] :: мост ног; export/run — POST, тело обязательно (:362-396)
python ctl.py --watch          :: сторож 60 с; 3 неудач — пауза 10 мин (:433-457)
```
Токен CLI: `AGENT_TOKEN` или `POST /login` по `login.json` (`ctl.py:294-311`).

## Ссылки
Закон `.clinerules` §§ · `frame_reference.json` · `repo\CORE\SKILL_api.md` · `repo\SKILL_recon.md` · `dev\README.md` — закрыт · `dev\PROGRAM_REGISTRY.md` · `repo\SKILL_index.md`
