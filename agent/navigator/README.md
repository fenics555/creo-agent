# navigator — НАВИГАТОР (поиск → состав → PDF)

## Назначение и принцип работы движка
Класс Р (`tool.json:8`), `needs_creo: false` (`tool.json:7`): индекс дома читается без Creo; Creo нужен только опции окна «состав из живой сессии» — `bom_live()` (`navigator.py:187-266`, deps `creo_tools` `tool.json:41`). Движок читает настройки из `settings\settings.json` (`navigator.py:33-40`) и две базы по ключу `dbs`: роли `agent`/`harvest` → `AG_DB`/`HV_DB` (`navigator.py:41-47, 80-82`). Базы — только чтение (`mode=ro`, `navigator.py:115`): таблицы `models`, `bom` (свод приаттачен как `svod`, `119-121`, запрос `293`), `models_raw`, `pairs`. Функции движка: `find` (`127-156`), `find_words` (`159-184`), `bom_root`/`bom` (`269-310`), `path_of` (`313-315`), `pdf_for`/`pdf_status` (`341-390`), `render_pdf` PyMuPDF (`393-415`), CLI `find|bom|pdf` (`418-466`). Окно `gui.py` (запуск `navigator_gui.bat`): поиск → деталировка → PDF «рыбий глаз» (`278-338`), след в журнал окна+движка (`130-136`, движок `68-76`). API-слой: JSON-команда в `api\in\*.json` → ответ в `api\out\*.json`, без скриптов-обёрток; захват `.busy` (`navigator_api.py:128-153`), карантин `.bad` (`147`), ротор `keep_out=200` (`202-212`), адаптивный опрос (`108-122`); `ping`/`schema` — встроенные (`160-165`); write требует `"apply": true`, иначе dry_run-отказ (`169-171`). API-поток поднимает только окно: `gui.py:367-369`. Регламент: `D:\AI\repo\CORE\SKILL_api.md`; закон — §§ `.clinerules`.

## Состав файлов
- `tool.json` — карточка: title (3), class Р (8), engine/gui/gui_bat/readme (9-12), `cli: []` (13), 4 ключа settings как inputs (14-35), settings (40), deps (41), notes (46).
- `navigator.py` — движок: настройки+умолчания (`27-30`, `33-56`), сохранение (`59-65`), журнал (`68-76`), поиск/деталировка/PDF (`85-415`), CLI (`418-466`).
- `navigator_api.py` — API-каркас: транспорт `api\in|out` (`21-22, 61-66`), опрос и захват (`108-153`), реестр команд и правило apply (`81-91, 169-171`), журнал и ротор out (`56, 68-80, 202-212`), клиент send/receive (`251-274`).
- `navigator_api_adapter.py` — боевой адаптер: загрузчик движка (`33-54`), читатель настроек и пути БД (`57-66`, `178-195`), только-ro соединение (`198-199`), handlers (`75-280`), `build_api` — 17 ручек (`282-306`).
- `gui.py` — окно: превью/зум из настроек (`28-29`), память запроса (`45-47, 55-58`), поиск (`163-185`), деталировка (`217-241`), живая сессия (`243-275`), PDF-канвас (`278-338`), кнопка README — каркас (`ui_common.py:195-199`).
- `navigator_gui.bat` — запуск окна (`pythonw.exe gui.py`).
- `settings\settings.json` — фактические настройки на диске (137 Б, 4 ключа).
- `api\in`, `api\out` — рабочие папки (в `.gitignore:6-7`); в `out` есть `_api_journal.log` (9 061 Б — факт 09.12.2026).
- `.gitignore`, `README.md`, `__pycache__`.

## Ключи settings\settings.json
Файл существует и непустой (`settings\settings.json:1-6`); типы — из `tool.json inputs[].type` (14-35).

| ключ | тип | по умолчанию | на что влияет |
|---|---|---|---|
| `dbs` | path | нет дефолта — обязательный: `ValueError` при отсутствии (`navigator.py:41-45`) | роли → `AG_DB`/`HV_DB` (`81-82`); поиск `models`/`models_raw` (`133`), пары `pairs` (`365`); в адаптере — роль `cmd.role` для группы C (`186-195`) |
| `preview_w` | int | `300` (`navigator.py:30`), кламп 120–4000 (`49-51`) | ширина превью окна (`gui.py:28` → `303`); показывается в `status` (`navigator_api_adapter.py:80`) |
| `max_zoom` | float | `8.0` (`navigator.py:30`), кламп 1.5–16.0 (`53-55`) | потолок «рыбьего глаза» (`gui.py:29` → `set_zoom` `317`) |
| `last_query` | str | `"turn"` (`navigator.py:30`) | окно открывается на прошлом запросе (`gui.py:45-47, 55-58`); пишется после поиска (`195-197`) |

## Команды API и CLI (группы A–E)
Только фактически зарегистрированные ручки (`navigator_api_adapter.py build_api`, `285-305`).
- **A_жизнь:** `ping` (`navigator_api.py:163`), `schema` (`160`), `status` (`navigator_api_adapter.py:285`).
- **B_настройки:** `settings_get` (`286`), `settings_set` (`287`) **[WRITE]**; spec/view/reset/export — не зарегистрированы.
- **C_база** (роль из `dbs`, соединение ro `198-199`): `db_info` `299`, `db_stats` `300`, `db_view` `301`, `db_query` `302` (только SELECT, `240-241`), `db_export` `303` **[WRITE]**, `db_backup` `304` **[WRITE]**, `db_doctor` `305` **[WRITE]** (по факту read-only, `280`). `db_export`/`db_backup` пишут в `reports\`/`backup\` (`259-264`, `266-272`).
- **D_логи:** `log_list` `296`, `log_tail` `297` (папка лога — жёсткая `70`, fallback `HERE\log` `71`); `window_state` — не зарегистрировано.
- **E_операции:** операционные ручки движка зарегистрированы как read: `find` `289`, `find_words` `290`, `bom` `294`, `path` `295`; `run`/`preview`/`execute` — **не зарегистрированы**. `apply` — не команда, а правило: write (`read=False`, `navigator_api.py:81-85`) требует флаг `"apply": true` (`169-171`).

## Живые примеры через ctl.py
Подкоманды моста: status/list/settings/db/logs/export/run (`ctl.py:358-383`, маршрут `460`); id — имя папки `navigator`. Мост передаёт в транспорт только `by`/`command` (`web\registry.py:350-351`), поэтому параметры движка через него не проходят.
- `python D:\AI\tools\agent\ctl.py sub settings navigator {}` — читает файл настроек (`web\registry.py:290-305`).
- `python D:\AI\tools\agent\ctl.py sub logs navigator {}` — журнал `api\out\_api_journal.log` (`web\registry.py:318-326`, файл на диске).
- `python D:\AI\tools\agent\ctl.py sub export navigator "{\"mode\":\"db\",\"by\":\"recon\"}"` — выгрузка карточки+settings, роль `dbs` (`web\registry.py:365-399`).
- `python D:\AI\tools\agent\ctl.py sub status navigator {}` — ctl печатает список карточек (`ctl.py:358-361`), не `status` адаптера.
- `python D:\AI\tools\agent\ctl.py sub db navigator {}` — честный 404: своей БД в папке нет, `dbs` ведёт в `tools\agent\data` (`web\registry.py:306-314`).
- `python D:\AI\tools\agent\ctl.py sub run navigator "{\"apply\":true,\"command\":\"find\",\"by\":\"recon\"}"` — файл пишется (`web\registry.py:338-364`), но адаптер ответит «неизвестная команда: run» (`navigator_api.py:167-168`): ручки `run` нет. Работающий путь движковых ручек — прямой JSON в `api\in`, например `{"cmd":"find","query":"turn","limit":50}` → ответ в `api\out\<имя>.json`.
