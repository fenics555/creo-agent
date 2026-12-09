# navigator — НАВИГАТОР (поиск → состав → PDF)

## Назначение и принцип работы движка
Класс Р (`tool.json:8`), `needs_creo: false` `7`: индекс дома читается без Creo; Creo нужен только кнопке окна «живой состав» `navigator.py:187-266`. Движок читает настройки `33-40` и базы `dbs` `41-47, 80-82` только чтение `115`: `models`, `bom` (свод `svod` `119-121, 293`), `models_raw`, `pairs`. Функции: `find`/`find_words`/`bom`/`pdf_for`/`render_pdf` `127-415`, CLI `find|bom|pdf` `418-466`. Окно `gui.py`: поиск → деталировка → PDF «рыбий глаз» `278-338`. API: JSON в `api\in\*.json` → ответ `api\out\*.json`; захват `.busy` (`navigator_api.py:128-153`), карантин `.bad` `147`, ротор out 200 `202-212`, `ping`/`schema` встроенные `160-165`, write требует `"apply": true` `169-171`. API-поток поднимает только окно `gui.py:367-369`. Регламент `SKILL_api.md`; закон — §§.

## Состав файлов
- `tool.json` — карточка: Р `8`, engine/gui/gui_bat `9-12`, inputs `14-35`.
- `navigator.py` — движок: настройки `27-30, 33-56`, сохранение `59-65`, журнал `68-76`, поиск/состав/PDF `85-415`, CLI `418-466`.
- `navigator_api.py` — каркас API: транспорт `21-22, 61-66`, опрос/захват `108-153`, реестр+apply `81-91, 169-171`, ротор out `202-212`.
- `navigator_api_adapter.py` — адаптер: загрузчик `33-54`, настройки `57-66`, путь БД по роли `178-195`, ro `198-199`, handlers `75-280`, `build_api` `282-306`.
- `gui.py` — окно: превью/зум `28-29`, память запроса `45-47`, поиск `163-185`, деталировка `217-241`.
- `navigator_gui.bat` — запуск окна; `settings\settings.json` — 4 ключа; `api\in` пусто, `api\out` — журнал 9 061 Б; `.gitignore` (gui_settings.json), README — этот файл.

## Ключи settings\settings.json
Типы: `tool.json inputs[].type` `14-35`.

| ключ | тип | по умолчанию | на что влияет |
|---|---|---|---|
| `dbs` | path | без дефолта, обязателен: `ValueError` `41-45` | роли → `AG_DB`/`HV_DB` `81-82`; `models` `133`, `pairs` `365`; роль для C `186-195` |
| `preview_w` | int | 300 (`navigator.py:30`), кламп 120–4000 `49-51` | ширина превью `gui.py:28` → `303`; в `status` `80` |
| `max_zoom` | float | 8.0 (`navigator.py:30`), кламп 1.5–16.0 `53-55` | потолок зума `gui.py:29` → `317` |
| `last_query` | str | "turn" (`navigator.py:30`) | окно открывается на прошлом запросе `45-47, 55-58`, пишется после поиска `195-197` |

## Команды API и CLI (группы A–E)
Зарегистрированные ручки (`adapter build_api` `285-305`).
- **A:** `ping` `navigator_api.py:163`, `schema` `160`, `status` `adapter:285`.
- **B:** `settings_get` `286`, `settings_set` `287` **[WRITE]**; spec/view/reset/export — нет.
- **C** (роль из `dbs`, ro `198-199`): `db_info` `299`, `db_stats` `300`, `db_view` `301`, `db_query` `302`, `db_export` `303` **[WRITE]**, `db_backup` `304` **[WRITE]**, `db_doctor` `305` **[WRITE]** (фактически ro `280`).
- **D:** `log_list` `296`, `log_tail` `297` (папка лога жёсткая `70`); `window_state` — нет.
- **E:** read-ручки движка: `find` `289`, `find_words` `290`, `bom` `294`, `path` `295`; `run`/`preview`/`execute` — **нет**; `apply` — правило, не команда: write (`read=False` `81-85`) требует `"apply": true` `169-171`.

## Живые примеры через ctl.py
Подкоманды: status/list/settings/db/logs/export/run (`ctl.py:358-383`); мост передаёт только `by`/`command` (`web\registry.py:350-351`), параметры движка не проходят; `sub status` печатает карточки (`ctl.py:358-361`), не `status` адаптера.
- `python D:\AI\tools\agent\ctl.py sub settings navigator {}` (`web\registry.py:290-305`).
- `python D:\AI\tools\agent\ctl.py sub logs navigator {}` — журнал `api\out\_api_journal.log` `318-326`.
- `python D:\AI\tools\agent\ctl.py sub export navigator "{\"mode\":\"db\",\"by\":\"recon\"}"` — `365-399`.
- `python D:\AI\tools\agent\ctl.py sub db navigator {}` — честный 404: своей БД в папке нет, `dbs` → `tools\agent\data` `306-314`.
- `python D:\AI\tools\agent\ctl.py sub run navigator "{\"apply\":true,\"command\":\"find\",\"by\":\"recon\"}"` — файл пишется `338-364`, ответ «неизвестная команда: run» `167-168`. Рабочий путь ручек движка — JSON в `api\in`: `{"cmd":"find","query":"turn"}` → `api\out\<имя>.json`.
