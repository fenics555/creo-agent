# audit_bridge — МОСТ АУДИТА (гейты · живые каналы · diff) — V1

Подпрограмма класса «Р» (`tool.json`: class=Р, kind=check). Мост аудита: один вход для
программного прогона гейтов AUDIT_PROGRAMM и живой проверки каналов дома. Только чтение:
ничего не правит, `Z:\` не трогает.

## Состав файлов
| Файл | Роль |
|---|---|
| `tool.json` | контракт программы (id=имя папки, commands, cli, inputs) |
| `audit_bridge_api.py` | каркас Писаря + CLI-движок (`engine`): транспорт `api\in\|out`, `_rotate_out` (keep_out=200), `_purge_stale_in` (max_age=600), `self.din`/`self.dout` |
| `audit_bridge_api_adapter.py` | тонкая обвязка: `build_api(base_dir=...)`, `register(cmd, handler)`, маркер `@@SCHEMA@@` + JSON |
| `settings\settings.json` | каналы, режим гейтов, timeout ≤3 с |
| `README.md` | этот файл |
| `.gitignore` | `api/in/`, `api/out/`, `__pycache__/` |
| `log` | `tmp\log\audit_bridge` (по tool.json), счётчик прогонов `runs.json` + журнал |

## 🔌 API: УПРАВЛЕНИЕ БЕЗ СКРИПТОВ
Каркас `audit_bridge_api.py` (класс `AgentApi`) + адаптер `audit_bridge_api_adapter.py`.
Команд ровно 4: `status`, `gates`, `bridges_health`, `diff` — == `tool.json.commands` ==
`schema()` (каждый элемент списка с ключом `cmd`, по контракту `check\bridge_check.py` 53–86).
Вкладка «API» окна: нет окна — поток держит адаптер/демон; write-команд нет (только чтение).
Пример команды: `{"cmd": "status"}`; `{"cmd": "gates", "mode": "full"}`.

## Команды
1. `status` — сводка по 4 командам и каналам (имя, порт, источник порта) + последний тренд:
   счётчик прогонов и последние 10 отметок в `tmp\log\audit_bridge\runs.json`.
2. `gates` — запуск `AUDIT_PROGRAMM\check\run_all_gates.py` через subprocess; режим
   `fast` / `full` / `diff` параметром (`--mode`); RC движка 0/1/2 — сквозной.
3. `bridges_health` — живой опрос: TCP-connect по 4 каналам (пульт/Chrome-мост, агент, PLM,
   шлюз LLM) + GET `/api/ps` канала Ollama. Порты читаются из `settings\settings.json`,
   где можно — сверяются с канонным источником (`scan\services_live.py`, `config.json` пульта);
   в коде портов нет. Timeout ≤3 с на канал, мёртвый канал — законная находка, не падение.
4. `diff` — `run_all_gates.py --diff`.

## Коды возврата
0 — чисто (все каналы живы, гейты RC 0) · 1 — находки (мёртвый канал, гейт RC 1,
пустые настройки) · 2 — ошибка вызова (argparse, неизвестная команда, таймаут гейтов).

## Замеченное (факт с диска)
В задании канал Ollama назван `11514`; канон дома — `scan\services_live\settings\settings.json`
(строка 7: Ollama 11434), тот же порт в `agent\settings_tools.py` (`core.OLL` → `/api/ps`).
Здесь порт читается из настроек/канона, поэтому фактическое число — 11434; если нужен 11514,
порт меняется в `settings\settings.json`, код не правится. Окно (`gui`) в этом ТЗ не заявлено —
пункт 1 шаблона класса Р (`SKILL_prog_tool_template.md`) пока в долге.
