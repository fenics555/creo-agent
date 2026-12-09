# orphan_scan — ЧЕРТЕЖИ-СИРОТЫ

## Назначение и принцип работы движка
Класс Р (tool.json:8), группа human (:6). Движок `orphan_scan.py`, класс `OrphanScanner`: обходит корни (argv или `search.pro`), проверяет чертежи `X.drw[.N]` (:11); модель `X.prt/asm[.N]` рядом — не сирота (:221–227), иначе базовое имя ищется в инвентаре read-only баз `models`/`models_raw` (:111–132) → «модель в другом месте» (:230–231), иначе сирота (:233–235) с распределением по верхним папкам (:241–246). `run_report()` (:248–326): журнал `run_*.txt`, полный список `orphans_*.txt`, отчёт `REPORT_orphan_scan_*.md`; код выхода 2 при пустых корнях (:332–336). API-слой `orphan_scan_api.py`: транспорт `api\in|out`, захват `.busy` (:128–153), журнал, ротор out `keep_out=200` (:202–212). Окно `gui.py` V2 (ui_common) поднимает API-поток (:280–286). Регламент `D:\AI\repo\CORE\SKILL_api.md`; закон — §§ `.clinerules`.

## Состав файлов
- `tool.json` — карточка; `cli: []` (:13).
- `orphan_scan.py` — движок (scan/get_roots/run_report/request_stop).
- `orphan_scan_api.py` — API-каркас: транспорт, встроенные `ping`/`schema`, журнал, ротор.
- `orphan_scan_api_adapter.py` — адаптер: 13 handlers, `build_api` (:284–303).
- `gui.py` — окно V2: режим search_pro|custom, Listbox папок, СТОП, CSV.
- `settings/settings.json` — настройки (движок :17–19; адаптер :57–66; пишет окно gui.py:68).
- `gui_settings.json` — легаси, читается только при переносе (gui.py:52–54).
- `orphan_scan.bat` — CLI-рука; `orphan_scan_gui.bat` — окно (`pythonw`).
- `.gitignore` — gui_settings.json, `__pycache__`, `api/in|out`.
- `api\in|out` — создаются каркасом (api.py:61–66); `_api_journal.log` есть (7364 Б).

## Ключи settings\settings.json
| Ключ | Тип (tool.json) | По умолчанию (факт) | На что влияет |
|---|---|---|---|
| `dbs` | path | `{"agent":"data/agent.sqlite","harvest":"data/harvest.db"}` | read-only инвентарь движка (:24–32,102,107); группа C `_db_path` (adapter:188–197) |
| `search_pro` | str | `Z:\PTC\Work\search.pro` | корни режима search_pro (:34,164–186); радио окна (gui.py:102–104) |
| `work_root` | path | `Z:\PTC\Work` | верхняя папка распределения (:35,242–246); status (adapter:83) |
| `mode` | str | `custom` | только окно (gui.py:101,105,132); движок не читает |
| `roots` | list | `["D:\\AI\\data\\tmp\\orphan_t3"]` | Listbox (gui.py:114–116); run через `_as_roots` (adapter:116–120) |

## Команды API и CLI (группы A–E)
Фактически зарегистрированные (adapter build_api :284–303):
- **A_жизнь:** `ping` (api.py:163), `schema` (api.py:160), `status` (adapter:287).
- **B_настройки:** `settings_get` (:288), `settings_set` [WRITE] (:289); spec/view/reset/export — нет.
- **C_база:** `db_info` (:296), `db_stats` (:297), `db_view` (:298), `db_query` (:299, SELECT-only :242–243), `db_export` [WRITE] (:300), `db_backup` [WRITE] (:301), `db_doctor` [WRITE] (:302) — работает: settings непустой, `dbs` есть.
- **D_логи:** `log_list` (:293), `log_tail` (:294); window_state — нет.
- **E_операции:** `run` (:291; отчёт лишь при `report:true` :139–140); preview/execute — нет. `apply` — правило: write требует `"apply": true`, иначе dry_run (api.py:169–171); write = `read=False` при add (api.py:81–85).
- CLI: tool.json `cli: []` (:13); движок `main()` (:328–338), рука `orphan_scan.bat`.

## Живые примеры через ctl.py
Whitelist ctl.py — status/list/settings/db/logs/export/run (362–396); мост пишет в api\in только by/command (registry.py:350–351).
- `python D:\AI\tools\agent\ctl.py sub status orphan_scan {}` — карточка (ctl.py:371–374); handler status — через api\in.
- `python D:\AI\tools\agent\ctl.py sub settings orphan_scan {}` — settings_get (registry.py:290–305, файл есть).
- `python D:\AI\tools\agent\ctl.py sub run orphan_scan "{\"apply\":true}"` — `cmd:"run"` в api\in, roots из настроек (adapter:120).
- `python D:\AI\tools\agent\ctl.py sub logs orphan_scan {}` — маршрут reports (ctl.py:379, registry.py:318–326), журнал существует.
- `python D:\AI\tools\agent\ctl.py sub db orphan_scan {}` — честный 404: своей .sqlite/.db нет (registry.py:306–314); db_* группы C — только через api\in.
