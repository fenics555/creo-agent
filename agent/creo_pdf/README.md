# creo_pdf — PDF ЧЕРТЕЖЕЙ (скан и обновление)

Закон — `.clinerules` (§§); правка — `SKILL_edit_gotchas.md` §0.

## Назначение и принцип работы движка

Скан папки Creo: чертежи без PDF или с PDF старше чертежа; `export` создаёт/обновляет PDF. Движок — `creo_pdf.bat`: компилирует `CreoPdf.java` против `pfcasync.jar`, запускает java (`:44`). Пути — единый источник `creo_pdf_env.py` (`--dump`, bat `:17`). Режимы scan/export/pdf/config-read/config-load/config-find (`CreoPdf.java:78-94`); export и config-* требуют Creo, scan — нет (`creo_pdf.bat:9`). Окно — `creo_pdf_gui.py`. API — транспорт `api\in|out` + реестр (`api.py`), ручки — адаптер.

## Состав файлов

`CreoPdf.java` — движок JLINK (`:78-94`); `CreoPdf.class`, `CreoPdf$1.class` — артефакты компиляции (:39); `pfcasync.jar` — JLINK, копируется из `PFCA_SYNC` (:36); `creo_pdf.bat` — движок; `creo_pdf_env.py` — настройки V3 (`--dump/--show/--set/--find-creo/--find-java`); `creo_pdf_gui.py`/`creo_pdf_gui.bat` — окно и запуск; `creo_pdf_names.py` — индекс имён (:42); `creo_pdf_misplaced.py` — дубли (`:153-158`); `creo_pdf_orphans.py` — PDF без модели (`:111-113`); `creo_pdf_api.py` — каркас API; `creo_pdf_api_adapter.py` — ручки A–E; `tool.json` — манифест; `settings\settings.json` + `settings\backup_settings\`; `logs\`, `api\in`, `api\out`, `_trash\`.

## Ключи settings\settings.json

12 ключей; `model`/`api`/`outbox`/`runtime`/`key_sources` нет. `config` и `config_pro` оба = `Z:\PTC\CREO-START\START-STD\config.pro`.

| Ключ | тип | по умолчанию | влияет (файл:строка) |
|---|---|---|---|
| `settings_version` | int | 3 (`:2`) | пишется `env.py:391`, `gui.py:310`; не читается |
| `dbs` | path | `data/agent.sqlite`; `data/harvest.db` (`:3-6`) | `env.py:242-252` (роли→models/models_raw, от `tools\agent`); `adapter.py:120-129` |
| `config` | str | `:7` | только окно `gui.py:151,312`; движок берёт `config_pro` |
| `folder` | str | `Z:/PTC/Work` (`:8`) | только окно `gui.py:158,313`; движок берёт `work_dir` (`env.py:339`) |
| `pdf_out` | str | `""` (`:9`) | окно `gui.py:165`→`--out` (`:716`); java `PDF_OUT` не читает |
| `dup_near` | bool | false (`:10`) | окно `gui.py:168`→`--dup` (`:719`, `CreoPdf.java:116`) |
| `limit` | str | `"5000"` (`:11`) | export-аргумент `gui.py:199,724`; дефолт окна 50, java 100 (`CreoPdf.java:111`) |
| `open_pdf` | bool | false (`:12`) | окно `gui.py:202`→`open` (`:725`, `CreoPdf.java:115`) |
| `del_dups` | bool | true (`:13`) | отчёт vs уборка `gui.py:207,738,747`→`misplaced.py:153-158` |
| `del_nomodel` | bool | true (`:14`) | отчёт vs уборка `gui.py:212,756,763`→`orphans.py:111-113` |
| `creo_install` | str | `D:\PTC\CREO13\Creo 13.4.1.0\Parametric` (`:15`) | `env.py:319-331`→`CREO_INSTALL` (`:35`)→`CreoPdf.java:254,374` |
| `config_pro` | str | `:16` | `ENV_KEYS:39`→`CreoPdf.java:307,335` |

`ENV_KEYS` без значений в файле: `creo_common` `:36`, `java_bin` `:37` (:26), `pfcasync_jar` `:38`, `work_dir` `:40`, `logs_dir` `:42` (:223-240), `names_index` `:43` (`CreoPdf.java:402`).

## Команды API и CLI (группы A–E)

Реестр `adapter.py:208-225`. **WRITE** = `read=False`, без `"apply": true` — `dry_run`+отказ (`api.py:81-82,169-171`).

- A_жизнь: `ping` `api.py:163`, `schema` `:160`, `status` `adapter.py:209`
- B_настройки: `settings_get` `:210`, `settings_spec` `:211`, `settings_set` **WRITE** `:212`; view/reset/export — нет
- C_база_локальная: `db_info` `:214`, `db_stats` `:219`, `db_view` `:220`, `db_query` (SELECT-only `:165-166`) `:221`, `db_export`/`db_backup`/`db_doctor` **WRITE** `:222-224`; `mode=ro` `:132-133`
- D_логи: `log_list` `:215`; tail/window_state — нет
- E_операции: `preview` `:216`, `execute` **WRITE** `:217` (bat скрыто `:101-108`); run/apply — нет
- CLI движка: scan/export/pdf/config-read/config-load/config-find (`creo_pdf.bat:4-9`)

## Живые примеры вызова через ctl.py

```
python D:\AI\tools\agent\ctl.py sub ping creo_pdf {}
python D:\AI\tools\agent\ctl.py sub settings_set creo_pdf '{"key":"limit","value":"300","apply":true}'
python D:\AI\tools\agent\ctl.py sub db_info creo_pdf '{"role":"agent"}'
python D:\AI\tools\agent\ctl.py sub execute creo_pdf '{"apply":true,"timeout":300}'
```

Сверка: cmd — `adapter.py:209-224`; `sub` — `ctl.py:147`; `id` = имя папки.