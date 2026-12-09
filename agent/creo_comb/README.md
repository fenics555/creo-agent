# creo_comb — ЧЕСАЛКА параметров и отношений

Факты — свежее чтение кода; закон — §§ (`SKILL_api.md`).

## Назначение и принцип работы движка
`tool.json`: kind `act` (:5), класс Ж, `needs_creo` (:7), движок `creo_comb.bat` (:9), GUI `gui.py` (:10), `cli: []` (:13), settings (:67), `approval: false` (:71).
Bat ищет Creo общим поиском (creo_find.py:22), проверяет `pro_comm_msg.exe` (bat:24), компилирует Java (:42), запускает JLINK `java -cp ".;pfcasync.jar" CreoComb %*` (:44) — без CREOSON (java:12). Сначала только чтение (java:14), пишет только `add` с флагом (:59, gui.py:8). Режим проверяется до `connect()` (:45). Коды: 0; 2 — нужен Creo (:78); 3 — Creo не найден (bat:29); 4 — неизвестный режим (:70).
API — транспорт `api\in|out` (создаётся при старте: creo_comb_api.py:22, 61-66), журнал `_api_journal.log` (:56), ротор `keep_out=200` (:58), захват `.busy` (:128-141).

## Состав файлов
| Файл | Роль |
|---|---|
| tool.json | контракт |
| settings/settings.json | ключи программы |
| creo_comb.bat | движок: поиск Creo, javac+java, флаги |
| CreoComb.java | режимы tpl-plan/refs/dump/scan/roles/typcheck/mfgcheck/add/setparam/mkparam (:43-68) |
| CreoComb.class, CreoComb$Ref.class | сборка creo_comb.bat:42 |
| pfcasync.jar | библиотека JLINK, копируется из Creo (creo_comb.bat:41) |
| creo_find.py | обёртка общего `creo_path` (:22, 26-30) |
| gui.py | окно V2 на `ui_common`: флаги → строка bat (:192-215) |
| creo_comb_gui.bat | запуск окна `pythonw gui.py` (:5) |
| creo_comb_api.py | каркас API: реестр, транспорт, правило apply (:81-91, 169-171) |
| creo_comb_api_adapter.py | ручки групп A–E, сборка реестра (:93-111) |

## Ключи settings\settings.json
тип — tool.json `inputs[].type`; дефолт — settings.json

| Ключ | Тип | По умолчанию | На что влияет |
|---|---|---|---|
| mode | str | `tpl-plan` (:2) | режим gui/bat (gui.py:27, 194; `a[0]` java:41) |
| arg1 | str | `""` (:3) | папка/файл → `a[1]` (gui.py:204; java:66) |
| arg2 | str | `""` (:4) | config.pro/имя модели (gui.py:206; java:59, 67) |
| apply | bool | `false` (:5) | `--apply` для add/setparam/mkparam (gui.py:208; java:59; правило API api.py:169-171) |
| empty_first | bool | `false` (:6) | `--empty-first` только в add (gui.py:210; java:59) |
| force | bool | `false` (:7) | gui даёт `-f` (gui.py:212), java проверяет 3 флага (java:402-404) → ключ не работает |
| save | bool | `false` (:8) | `--save` для setparam/mkparam (gui.py:214; java:65) |
| limit | int | `500` (:9) | `--limit` → `LIMIT` (gui.py:202; java:39), предел обхода (:27, 245) |

## Команды API и CLI (группы A–E)
Только эти ручки зарегистрированы (`build_api`, creo_comb_api_adapter.py:95-110); CLI-ручек нет (`cli: []`, tool.json:13). `[W]` = write, нужен `"apply": true` (api.py:169-171).

| Группа | Команда | Где |
|---|---|---|
| A | `ping` | api.py:163-165 (каркас) |
| A | `schema` | api.py:160-162 |
| A | `status` | adapter:95 |
| B | `settings_get`,`settings_spec`,`settings_set` [W] | adapter:96,97,98 (бэкап `.pre_` :53); view/reset/export — нет |
| C | `db_info` | adapter:100 — честный отказ, БД нет (:63-65) |
| C | `db_stats`,`db_view`,`db_query` | adapter:105-107 — честный отказ (:90-91) |
| C | `db_export`,`db_backup`,`db_doctor` [W] | adapter:108-110 — тот же отказ |
| D | `log_list` | adapter:101 — честный отказ (:69-70); tail/window_state — нет |
| E | `preview` | adapter:102 |
| E | `execute` [W] | adapter:103 — bat через `cmd /c` + `CREATE_NO_WINDOW` (:83-84) |
| E | `run`/`apply` | в папке нет; реестр пишет `cmd: "run"` (web/registry.py:350) ≠ `execute` |

## Живые примеры вызова через ctl.py
Подкоманды: `status/list/settings/db/logs/export/run` (ctl.py:358-383), id = имя папки.

```
python D:\AI\tools\agent\ctl.py sub status creo_comb
python D:\AI\tools\agent\ctl.py sub settings creo_comb
python D:\AI\tools\agent\ctl.py sub logs creo_comb
python D:\AI\tools\agent\ctl.py sub db creo_comb
python D:\AI\tools\agent\ctl.py sub run creo_comb '{"apply": true, "timeout": 300}'
```
`sub db`/`sub logs` — честный отказ (adapter:63-65, 69-70). Пишущая ручка папки — `execute` (:103): транспорт должен нести `"cmd": "execute"` и `"apply": true`, иначе каркас отвечает `dry_run` (api.py:170-171).
