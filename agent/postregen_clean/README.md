# postregen_clean — Очистка пост-регенерации: удаление уравнений и параметров, переименование видов

Ж, act, Creo (tool.json:3,5-8). Движок plan.py, GUI gui.py. Закон — `D:\AI\.clinerules` §§.

## Назначение и принцип работы движка
Три действия (plan.py:9-14): очистка уравнений пост-регенерации `file:postregen_relations_set {relations: []}` (apply.py:86); `parameter:delete` по маске (apply.py:96); `feature:rename` (apply.py:106). План строится через CREOSON (уравнения по файлу не читаются, plan.py:5-6; только у открытой модели, plan.py:225) и ничего не пишет (plan.py:16). Запись по согласию — иначе RC 3 (apply.py:267); щит активной модели по полному пути — RC 4 (apply.py:51,297); щит записи Z:/сетевые/UNC — RC 5 (plan.py:155-182); приёмка перечитыванием с диска (apply.py:182). CREOSON-адрес один — `creoson_url` (plan.py:101-115); без CREOSON/Creo — честный RC 2 (apply.py:274).

## Состав файлов
- tool.json — контракт; settings\settings.json — настройки; .gitignore.
- plan.py — движок плана; apply.py — запись; gui.py — окно на ui_common, API-поток в `__main__` (gui.py:262-266).
- postregen_clean_api.py — каркас API (транспорт api\in|out, реестр, ротация out); postregen_clean_api_adapter.py — команды.
- plan.bat / apply.bat — CLI-обёртки; postregen_clean_gui.bat — окно; api\in, api\out — транспорт.

## Ключи settings.json
| Ключ | Тип из tool.json | По умолчанию | На что влияет |
|---|---|---|---|
| root | path | D:\AI\PROBA\postregen_clean | папка плана plan.py:54; щит корня plan.py:364 |
| mask | string | *.asm | отбор файлов plan.py:60-71 (без номера версии :66); delete name apply.py:96 |
| only | str | "" | фильтр имён plan.py:339-342 |
| postregen | bool | true | шаг clear plan.py:296-303; запись apply.py:86 |
| param_masks | string | "" | шаги param plan.py:304-314 |
| rename_map | string | "" | шаги rename plan.py:315-321 (parse_pairs :78-90) |
| limit | int | 100 | потолок файлов plan.py:43,73 — единственный ключ, читаемый движком сам |
| approve | bool | false | отказ без согласия RC 3 apply.py:267 |
| dry_run | bool | true | проба без записей apply.py:270-272 |
Из settings движок сам читает только `limit` (plan.py:38-43); остальное — из окна (gui.py:88,103 → settings.json по ui_common.py:64) и адаптера (108-118). Окно хранит «да/нет» строками (gui.py:39), файл — bool/int: разошлось, сводится yes()/adapter:113.

## Команды API и CLI (A–E)
- A_жизнь: `ping` (api.py:163), `schema` (api.py:160) — встроенные; `status` (adapter:188).
- B_настройки: `settings_get` (189), `settings_set` [W] (190); spec/view/reset — нет.
- C_база: db_info/stats/view/query [R], db_export/backup/doctor [W] — заглушка честного отказа `_h_db_no` (adapter:182-183,199-205), своей БД нет.
- D_логи: `log_list` (196), `log_tail` (197) — читают `<папка>\log` (65-66), его нет: планы пишутся в D:\AI\tmp\log\postregen_clean (plan.py:32); window_state — нет.
- E_операции: `plan` [R] (192), `apply` [W] (194); preview/execute — нет. [W] требует `"apply": true` (api.py:169).
CLI tool.json:13-20: --mask --only --param --rename --limit --no-postregen (plan.py:425-439); CLI apply: --approve --dry_run (apply.py:346). RC 0–5 — tool.json:88-95.

## Живые примеры через ctl.py (не запускались)
- `python D:\AI\tools\agent\ctl.py sub settings postregen_clean` — работает (web\registry.py:290-304).
- `... sub logs postregen_clean` — работает, журнал api\out\_api_journal.log есть (registry.py:321-324).
- `... sub export postregen_clean "{\"by\":\"leg18\"}"` — экспорт карточки в папку (registry.py:365-378).
- `... sub db postregen_clean` — честный 404, БД нет (registry.py:306-314).
- `... sub status postregen_clean` — ctl печатает карточки, не движковый status (ctl.py:371-375).
- `... sub run postregen_clean "{...}"` — реестр пишет cmd:"run" (registry.py:350), ручки `run` нет → «неизвестная команда» (api.py:167); параметры через мост не проходят, только by/command. `sub apply` ctl не принимает (ctl.py:384,396), хотя route apply есть (:338).
