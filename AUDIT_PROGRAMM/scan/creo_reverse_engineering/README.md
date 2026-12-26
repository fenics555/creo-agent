# creo_reverse_engineering — CR-TOOLKIT — реверс-инжиниринг Creo (набор исследовательских скриптов)

Контракт `tool.json`: class Б, kind read, needs_creo, engine `creo_orchestrator.py` (:8-9). Закон — по ссылкам: `.clinerules` §§, `SKILL_api.md`, `SKILL_recon.md`.

## 🔌 API

**API нет** (класс Б). Файлового транспорта `api\in|out` нет (папки пусты — :20), API-каркас не предоставляется; запуск — ручной CLI: `python creo_orchestrator.py` / `python run_validation.py`. Папка исследовательская. `creo_reverse_engineering_api.py`/`creo_reverse_engineering_api_adapter.py` — исторический каркас, не активный API.

## Назначение и принцип работы движка

Бинарный (без Creo) разбор `.prt/.asm/.drw`: TOC `#UGC_TOC` (creo_mapping_table_parser.py:23)
→ таблица связей `id_map_info_ptr` (:71) → декодер `0xE0` (src/creo_protocol_decoder.py:7)
→ признаки (src/creo_geom_extractor.py:19), классификация `AE_Type`
(src/creo_feature_classifier.py:89), дерево по `parent_id`/`sub_feat_id`
(src/creo_tree_builder.py:24,69). Движок — ручной скрипт: `execute()` полный цикл + отчёт
(creo_orchestrator.py:32-121). Управление из API — исторический каркас
(api.py:22, adapter.py:69-87), активный API нет (класс Б).

## Состав файлов

- `tool.json` — контракт; `creo_orchestrator.py` — движок; `creo_plm_orchestrator.py` — PLM-цикл по ролям, выход в `D:\AI\tmp\log\creo_reverse_engineering\orchestration_results` (:127); `creo_mapping_table_parser.py` — парсер TOC/таблицы; `creo_reverse_engineering_api.py` — каркас; `creo_reverse_engineering_api_adapter.py` — реестр ручек.
- Разовые пробы цикла: `analyze_depen.py`, `analyze_feat_defs.py`, `check_bom.py`, `check_extractor.py`, `check_id.py`, `check_ids_final.py`, `compare_ids.py`, `find_all_body_ids.py`, `find_body_id_locations.py`, `find_body_link.py`, `run_validation.py`, `scan_*.py`, `write_examples.py` — пишут в `validation_results\` и `EXAMPLES_CONNECTIONS.md`.
- `src/` — модули движка; `work/` — зонды формата и mock; `output/` — графы/raw_json тестовых сборок; `validation_results/` — проверки; `PODSKAZKA/`, `HANDOVER_*.md`, `RESUME_*.md`, `STRATEGY.md`, `session_log.md`, `test_case_*.md`, `target_files*.txt` — заметки/данные цикла.
- Пустые папки (проверено 09.12.2026): `docs\`, `tests\`, `api\in\`, `api\out\`.

## Ключи settings\settings.json

Честно: `settings=""` (tool.json:16), файла нет, `inputs=[]` (:14) — ключей нет;
настройки зашиты в скриптах (Z:-пути — кандидат на вынос, tool.json:19).
`settings_set` — честный отказ (adapter.py:40-41).

## Команды исторического каркаса A–E (не активный API)

Только в `build_api()` (adapter.py:70-86) + встроенные каркаса `ping`/`schema`
(api.py:163,160). Write — **[WRITE]**, нужен `"apply": true` (api.py:169-171).

- A_жизнь: `ping` (api.py:163), `schema` (api.py:160), `status` (adapter.py:23→71).
- B_настройки: `settings_get` (:31→72), `settings_spec` (:36→73), `settings_set` **[WRITE]** (:40→74); view/reset/export — нет.
- C_база: `db_info` (:45→76) — честный отказ; `db_stats/view/query/export/backup/doctor` — все через `_h_db_no` (:66→81-86), export/backup/doctor **[WRITE]**.
- D_логи: `log_list` (:51→77) — честный отказ; tail/window_state — нет.
- E_операции: `preview` (:56→78), `execute` **[WRITE]** — честный отказ, write-точки нет (:61→79); `run/apply` как команды API нет — маршрут реестра кладёт JSON в `api\in` без исполнения (web/registry.py:338-364).

## Живые примеры вызова через ctl.py

`python D:\AI\tools\agent\ctl.py sub <cmd> creo_reverse_engineering <json>`
(ctl.py:349-383, маршруты web/registry.py):

- `sub settings` — GET (registry.py:88): `settings_declared=""`, файла нет (:290-305).
- `sub db` — GET (registry.py:89): локальной БД нет → 404 (:313-314).
- `sub logs` — GET reports (ctl.py:366, registry.py:90): нет отчётов/журнала → 404 (:323-324).
- `sub export "{\"mode\":\"settings\",\"by\":\"leg18\"}"` — POST (registry.py:141), пишет выгрузку (:376-400).
- `sub run "{\"apply\": true, \"command\": \"execute\"}"` — POST (registry.py:143), `apply:true` обязателен (:345), пишет в `api\in` (:347,357), `executed:false`. Замечание: исполнителя нет — адаптер печатает список без `start()` (adapter.py:90-93); реестр пишет `cmd:"run"`, адаптер зарегистрировал `execute` (:79) → исполнитель ответил бы «неизвестная команда» (api.py:167-168).
- `sub status` не доходит до `h_status`: ctl.py трактует его как общий список карт (ctl.py:358-361).
