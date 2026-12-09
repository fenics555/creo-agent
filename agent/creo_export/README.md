# creo_export — ВЫГРУЗКА из сессии (step, pdf, stl…)

Карточка `tool.json`: `act` `:5`, group `creo` `:6`, `needs_creo` `:7`, class `Ж` `:8`, engine `creo_export.bat` `:9`, gui `gui.py` `:10`, `cli:[]` `:13`, settings `settings/settings.json` `:57`, `deps: []` `:58`. (§3.2, закон §§)

## Назначение и принцип работы движка
Выгрузка из ЖИВОГО Creo по JLINK, CREOSON не нужен (`creo_export.bat:3`). Пути — из `creo_pdf_env.py --dump` рядом или `..\creo_pdf\` (`:19-23`), иначе реестр Creo и `javac` (`:31-37`); bat компилирует и исполняет `CreoExport` (`:47,:49`). Движок: сессия `CreoExport.java:48`, смена рабочей папки при полном пути `:59`; форматы step `:72` / iges `:77` / vrml `:82` / pdf `:85` (только чертеж) / neutral `:91` / dxf3d `:94` / stl `:97`, иной — `:105`; дефолт `.\out` `:26`; суффикс Creo `:135-141`. Окно `gui.py` собирает команду и зовёт bat (`:223`).

API — транспорт `api\in|out` (`creo_export_api.py:22,46-47`), опрос `:108-122`, захват `.busy` `:137-152`, карантин `.bad` `:147`, ротор `keep_out=200` `:58,202-212` (`SKILL_api.md`).

## Состав файлов
- `tool.json` — карточка; `creo_export.bat` — движок.
- `CreoExport.java|class` — форматы `:72-105`, `.class` пересобирается bat `:47`.
- `MassProbe.java|class` + `mass_probe.bat` — масса (`MassProbe.java:16`); `TreeProbe.java|class` + `tree_probe.bat` — дерево (`TreeProbe.java:27`).
- `gui.py` — окно (формат `:152`, модель `:157`, вывод `:162`, `open_after` `:166`, проверка Creo `:201-206`, запуск `:223`); `creo_export_gui.bat` — запуск.
- `creo_export_api.py` — каркас; `creo_export_api_adapter.py` — обработчики `:33-95`, реестр `:102-120`.
- `settings/settings.json`; `api\in|out` (пусто, журнала нет); `out\` — прошлые выгрузки.
- `pfc_solid/pfcsolid.txt` — javap-справка; `all.txt` — листинг `pfcasync.jar`.
- `_t_neu.bat`, `_test_all.bat` — проверки (`:18-27`); `_dm/_f11_run/_m*/_p1/_s1/_st*/_t*/_tn/_tt.txt` — 15 остатков проб, мусор.
- README.md. `.gitignore` нет.

## Ключи settings\settings.json
Читает только окно (`gui.py:57-84`); движок settings.json не читает (`bat:19-23`).

| ключ | тип tool.json | дефолт | на что влияет |
|---|---|---|---|
| settings_version | int `:16` | 2 | пишется `:44,83,100`, не читается — декоративный |
| format | str `:22` | `step` | поле `gui.py:152`, аргумент 1 `:223`, разбор `CreoExport.java:72-105` |
| model | str `:28` | `""` | поле `:157`, аргумент 2 `:223` |
| out | path `:34` | `...\creo_export\out` | поле `:162`, аргумент 3 `:223`, дефолт движка `.\out` `:26` |
| open_after | bool `:38` | `true` | чекбокс `:166`, открытие папки `:260-261` |
| backup_keep | int `:43` | 5 | ротация бэкапов `gui.py:34,37,119-128` |

`backup_keep` объявлен дважды (`tool.json:41-45`, `:46-51`).

## Команды API и CLI (группы A–E)
Write = `read=False` (`:81-85`); без `"apply": true` — dry_run (`:169-171`).
- **A:** `ping` `:163`, `schema` `:160`, `status` `adapter:33/104`.
- **B:** `settings_get` `:39/105`, `settings_spec` `:44/106`, `settings_set` **[WRITE]** `:48-68/107-108`; view/reset/export нет.
- **C:** `db_info` `:72/109`, `db_stats`/`db_view`/`db_query` `:114-116`, `db_export`/`db_backup`/`db_doctor` **[WRITE]** `:117-119` — отказ `no_db` (`:99-100`).
- **D:** `log_list` `:78/110` — отказ `no_logs`; `log_tail`/`window_state` нет.
- **E:** `preview` `:83/111`, `execute` **[WRITE]** `:88-95/112-113`. `run`/`apply` — не команды папки: маршрут пишет `"cmd":"run"|"apply"` (`registry.py:338-364`), в реестре их нет → «неизвестная команда» (`:168`).

CLI: whitelist `status/list/settings/db/logs/export/run` (`ctl.py:358-383`), `logs`→`reports` (`ctl.py:366`).

## Живые примеры вызова через ctl.py
- `python D:\AI\tools\agent\ctl.py sub settings creo_export` (`registry.py:290-305`).
- `python D:\AI\tools\agent\ctl.py sub export creo_export "{\"mode\":\"settings\",\"by\":\"leg18\"}"` (`:365-400`).
- `python D:\AI\tools\agent\ctl.py sub db creo_export` → 404 БД нет (`:306-317`).
- `python D:\AI\tools\agent\ctl.py sub logs creo_export` → 404 нет `reports` (`:318-326`).
- `python D:\AI\tools\agent\ctl.py sub run creo_export "{\"apply\":true,\"command\":\"execute\"}"` → очередь (`:345-364`), ответ «неизвестная команда: run», есть лишь `execute` (`adapter:112`).
