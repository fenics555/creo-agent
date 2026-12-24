# log_clean — УБОРКА ЛОГОВ (в корзину)

## Назначение и принцип работы движка
Класс Р (tool.json:8): смотрит каталоги `D:\AI\tmp\log\` включая вложенные `urn\`/`reports\` и файлы в корне (engine.py:84–91), сверяет возраст файлов со сроком из `retention.json` (тот же читает ночной цикл, engine.py:5). По умолчанию уносит в `_trash_clean\<дата>\` сохраняя структуру (engine.py:170–196); `delete` только явно (:186). Занятый файл пропускается по `os.rename(p,p)` (:119–126). Не трогает никогда: `_trash_clean`, `log_clean`, `retention.json` (:65–66). API: JSON в `api\in\` → handler → ответ в `api\out\` (захват `.busy`, карантин `.bad`, ротор keep_out=200; api.py:125–153,202–212); окно поднимает API-поток (gui.py:247–253). Регламент `SKILL_api.md`; закон — §§ `.clinerules`.

## Состав файлов
- `tool.json` — карточка (Р:8, engine:9, cli []:13, settings:45); `settings\settings.json` — настройки.
- `engine.py` — движок scan/clean/trash_cleanup + retention; `log_clean_api.py` — каркас; `log_clean_api_adapter.py` — 14 handlers; `gui.py` — окно V2 (ui_common), двойной щелчок пишет срок в retention (184–199).
- `log_clean.bat` — консоль: план / `--apply` / `--delete`, rc 0·2·3·4 (bat:6,14–15); `log_clean_gui.bat` — окно; `.gitignore` — gui_settings.json, api/in|out.

## Ключи settings\settings.json
Файл — 7 строк, все 5 ключей есть.
| Ключ | Тип (inputs) | По умолчанию | На что влияет (файл:строка) |
|---|---|---|---|
| root | path (:17) | D:\AI\tmp\log | движок получает параметром, иначе константа (:25,133,167); adapter :77,111; поле окна gui.py:82,144 |
| days | int (:22) | 30 | `_setting_days` (:56–63, фолбэк 30 :45) → DEFAULT_DAYS (:64); Spinbox gui.py:90; h_scan берёт дефолт движка (adapter:117) |
| mode | str (:27) | trash | clean: cmd.mode/settings/'trash' (adapter:129); радио gui.py:101–106; ветка engine.py:186 |
| trash_days | int (:32) | 7 | окно gui.py:109,216,222; CLI engine.py:234,248 → trash_cleanup (:207–223); адаптер только показывает (status :78) |
| retention_file | path (:37) | D:\AI\tmp\log\retention.json | `_retention_file` (:30–41) → RETENTION_FILE (:43) → get/save (:94–106); окно пишет (gui.py:194–196) |

## Команды API и CLI (группы A–E)
Зарегистрировано в build_api (:179–198) + встроенные ping/schema (api.py:160–165). `apply` — правило: write требует `"apply": true` (api.py:169–171); write = `read=False` (:81–85).
- **A_жизнь:** `ping` (:163), `schema` (:160), `status` (adapter:179).
- **B_настройки:** `settings_get` (:180), `settings_set` **[W]** (:181); spec/view/reset/export — нет.
- **C_база:** `db_info`:191, `db_stats`:192, `db_view`:193, `db_query`:194, `db_export`[W]:195, `db_backup`[W]:196, `db_doctor`[W]:197 — честный отказ `no_db` (своей БД нет; adapter:173–174).
- **D_логи:** `log_list` (:188), `log_tail` (:189); `window_state` — нет.
- **E_операции:** `scan` read (:183), `clean` **[W]** (:184–187); run/preview/execute — нет.
- **CLI** (`cli: []` tool.json:13): argparse движка `--root --days --apply --delete --trash-days` (engine.py:230–235), без `--apply` только план; rc 2 нет папки (:238–240), rc 3 (--days) (:241–243).

## Живые примеры через ctl.py
Whitelist: status/list/settings/db/logs/export/run (ctl.py:367,383). `scan`/`clean` через ctl не исполняются: реестр пишет `cmd:"run"` (registry.py:350), handler `run` нет; тело кроме by/command не проходит (:350–351).
- `python D:\AI\tools\agent\ctl.py sub settings log_clean` — GET настроек (registry.py:290–305)
- `python D:\AI\tools\agent\ctl.py sub status log_clean {}` — список карт, ident игнорируется (ctl.py:358–361)
- `python D:\AI\tools\agent\ctl.py sub logs log_clean` — reports: `reports\` нет, журнал `api\out\_api_journal.log` есть (registry.py:318–326)
- `python D:\AI\tools\agent\ctl.py sub db log_clean` — честный 404, своей БД нет (registry.py:306–314)
- `python D:\AI\tools\agent\ctl.py sub export log_clean "{\"by\":\"leg18\"}"` — выгрузка карточки (registry.py:365–397)
- `python D:\AI\tools\agent\ctl.py sub run log_clean "{\"by\":\"leg18\",\"apply\":true,\"command\":\"clean\"}"` — запись в транспорт (:347–364), исполнение падает (нет handler `run`)
