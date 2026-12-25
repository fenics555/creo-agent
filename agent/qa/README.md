# qa — QA — тесты качества агента

## Назначение и принцип работы движка
Тестовое покрытие (класс Б, kind=check, окно нет — tool.json:8,22). `qa_run.py`: вход на агент по кредиту ENV или `..\data\secrets.json` (:40–50), прогон 17 кейсов через `/ask` (:115–133), вердикт: ожидаемый инструмент (:173–175), chat/agreement/отказ (:150–171), think (:178–179), латиница >25% (:180–182), Traceback (:183–185); итог в `qa_results.json` (:222–225); pid-замок (:99–108); база — ENV QA_BASE важнее `agent_url` (:11–23), посты (:29–30). `mission_test.py` — цепь ask→log→setcfg, токен только ENV (:5–9). `run_behavior.py` — `behavior_tools.run()` (:5,10). API-транспорт `api\in|out` (qa_api.py:22): адаптивный опрос (:108–122), захват `.busy` (:128–131), карантин `.bad` (:145–148), ротация keep_out=200 (:202–212); write — только с `"apply": true` (:169–171) (`SKILL_api.md`).

## 🔌 API

**API нет** (класс Б). Файлового транспорта `api\in|out` нет (папки пусты), API-каркас не предоставляется; запуск — CLI `python qa\qa_run.py` (GUI нет — tool.json:10–11). `qa_api.py`/`qa_api_adapter.py` — исторический каркас, не активный API.

## Состав файлов
| Файл | Роль |
|---|---|
| qa_run.py | движок-прогон (17 кейсов) |
| qa_api.py | API-каркас (свой, копия plm_api V221) |
| qa_api_adapter.py | регистрация команд A–E (14) |
| mission_test.py | тест миссии |
| run_behavior.py | вызов behavior_tools |
| pre_e_qa_run.py.bak | backup движка до этапа E (был хардкод BASE, .bak:5) |
| qa_results.json | последний прогон |
| tool.json | контракт |
| settings\settings.json | настройки |
| api\in, api\out | исторический каркас (папки пусты; в `out\` — след прежнего прогона `_api_journal.log`) |

## Ключи settings\settings.json
| Ключ | Тип (tool.json inputs) | По умолчанию | На что влияет |
|---|---|---|---|
| agent_url | str | http://127.0.0.1:8765 | база движка: ENV QA_BASE важнее (qa_run.py:12–14); посты (:29–30); default mission_test.py:6 |
| schema | не объявлен | 1 | кодом не читается — сирота (settings.json:2) |

## Команды исторического каркаса A–E (не активный API)
14 зарегистрированных (build_api, adapter:123–141) + встроенные. [W] — write, нужен `"apply": true` (qa_api.py:169–171).
- A_жизнь: `status` (adapter:125, handler :57–61); `ping` — встроенный (qa_api.py:163); `schema` — встроенный (:160).
- B_настройки: `settings_get` (:126), `settings_spec` (:127), `settings_set` [W] (:128, handler :76–94, бэкап `.pre_` :86–87). view/reset/export — нет.
- C_база: `db_info` (:130) — честный отказ no_db (:98–100); `db_stats` (:135), `db_view` (:136), `db_query` (:137), `db_export` [W] (:138), `db_backup` [W] (:139), `db_doctor` [W] (:140) — честный отказ `_h_db_no` (:120–121), своей БД нет.
- D_логи: `log_list` (:131) — честный отказ no_logs (:104–105); `tail`, `window_state` — нет.
- E_операции: `run` read (:132, свой `run()` :111); `execute` [W] (:133) — честный отказ no_engine (:115–116); `preview`/`apply` — ручек нет (`apply` — флаг каркаса).

## Живые примеры через ctl.py
(подкоманды моста: status/settings/db/logs/export/run — ctl.py:396; POST требует тело)
```
python D:\AI\tools\agent\ctl.py sub status qa
python D:\AI\tools\agent\ctl.py sub settings qa
python D:\AI\tools\agent\ctl.py sub run qa "{}"
python D:\AI\tools\agent\ctl.py sub db qa   # честный отказ no_db (adapter:98–100)
```
`sub logs qa` не работает как D: ctl mapирует logs→`reports` (ctl.py:379), ручки `reports` у qa нет.

## Костыли
- Жёсткие пути против паспорта Р (qa_api.py:12): qa_run.py:25 (LOG_FILE), :99 (pid), :222 (отчёт); tool.json:18 (log).
- docstring adapter:6–7 устарел — цитирует снятый хардкод (.bak:5), его нет (qa_run.py:6, mission_test.py:5 — комментарии).
- docstrings adapter:126–127 говорят settings="" — против tool.json:19 (объявлен).
- `h_run` всегда `result: null` — движок `run()` ничего не возвращает (qa_run.py:98–226; adapter:111–112).
- `settings_set` пишет value без проверки типа (adapter:91).
- qa_api.py:214 `_purge_stale_in` — мертва (вызовов нет — свежая проверка).

## UPGRADE
- adapter:6–7 и :126–127 — привести к tool.json:19.
- qa_run.py run() — вернуть results dict для h_run.
- adapter:91 — проверка типов value по tool.json.
- qa_run.py:25/99/222, tool.json:18 — относительные пути по паспорту Р или пометка «дом-исключение».
