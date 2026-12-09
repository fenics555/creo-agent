# drawing_audit — Аудит чертежа без Creo (плашки, штриховка, листы)

Класс Р (tool.json:8): читает, не чинит и не рисует. Ссылки: `.clinerules`, `SKILL_edit_gotchas.md` §0, `SKILL_api.md`.

## Назначение и принцип работы движка
`drawing_audit.py` открывает PDF (`pymupdf`, ленивый импорт — :144), по странице берёт формат листа (ISO A, :63-64, допуск :110), долю букв (:115-124), вектор/растр (:160-166). 6 проверок на файл: `sheet_size` (:179), `text_readable` (:184), `notes_present` — плашки чек-листа по основе марки без точки (:191-197), `graphics` — пуст = нет вектора, растра и текста (:205-212), `hatch` — страниц с графикой ≥ `hatch_pages` (:216-226), `empty_page` (:227-231). Отчёт MD/CSV — жёсткие папки `log\reports`, `log\drawing_audit` (:37-38, :269-302). RC 0/1/2 (:345/:343/:329). Окно и API зовут тот же движок.

## Состав файлов
| Файл | Роль |
|---|---|
| `tool.json` | карточка: id, title, kind=check, class Р, rc, deps |
| `drawing_audit.py` | движок + CLI `main()` (:320-345) |
| `gui.py` | окно `ui_common`: замечания, чек-лист, превью (:182-205), API-поток (:212-218) |
| `drawing_audit_api.py` | каркас API: транспорт `api\in\|out`, реестр, `schema` (:87-90), apply (:169-171) |
| `drawing_audit_api_adapter.py` | ручки + `build_api()` (:168-187) |
| `settings/settings.json` | чек-лист и папки, пишет `save_settings` (:95-99) |
| `drawing_audit.bat` / `drawing_audit_gui.bat` | CLI (RC 0/1/2) / окно |
| `api/in`, `api/out`, `.gitignore` | транспорт, не в git (.gitignore:6-7) |

## Ключи settings\settings.json
Файл есть, 7 ключей; тип — `inputs[].type` из tool.json.

| Ключ | Тип | По умолчанию | В коде |
|---|---|---|---|
| `folders` | paths | tool.json:20 = `[]`; в файле 4 папки | :86-89 → `scan` :260 → `find_files` :235-254 |
| `notes` | string | `ГОСТ;СТ;МАСС;ТВОР.;ПРОВЕР;ИЗМ.` (:75) | split :142, сверка :193 |
| `hatch_pages` | int | 1 (:76) | порог `hatch` :219-226 |
| `vector_min` | int | 50 (:77) | `vmin` :176 → `graphics` :206, `hatch` :216 |
| `show_ok` | str | `нет` (:78) | только окно (gui.py:157, :160), в отчёте движка нет (:292) |
| `preview` | str | `нет` (:79) | кодом не читается, мёртвый ключ; превью = кнопка (gui.py:47) |
| `lib` | str | путь библиотеки (settings.json:13) | `LIB` :57 → `DEFAULT_DIRS` :58-59, `status` adapter:70 |

`_cfg_val` (:45-54): дефолт только если ключа нет.

## Команды API и CLI (группы A–E)
Пишущие — только с `"apply": true` (api.py:169-171; мост registry.py:345-346).

| Группа | Ручка | Регистрация | Write |
|---|---|---|---|
| A_жизнь | ping/schema/status | api.py:163 / :160 / adapter:171 | нет |
| B_настройки | `settings_get` / `settings_set` | adapter:172 / adapter:173 | нет / **write** |
| B_настройки | spec, view, reset, export | не зарегистрировано | — |
| C_база_локальная | `db_info`…`db_doctor` | adapter:180-186 = честный отказ `_h_db_no` (:165-166) | export/backup/doctor — write |
| D_логи | `log_list` / `log_tail` | adapter:177 / :178 | нет; `window_state` — нет ручки |
| E_операции | `run` (аудит PDF; `report: true` — отчёт) | adapter:175 | read; отчёт adapter:122 |
| E_операции | preview, apply, execute | ручек нет | — |

CLI: `drawing_audit.bat [папка]`; tool.json:13-15 объявляет `--help`, `main()` (:320-321) читает аргументы как папки — `--help` нет.

## Живые примеры вызова через ctl.py
id = `drawing_audit`; подкоманды ctl: status/list/settings/db/logs/export/run (ctl.py:358-383); run/export требуют тело и `"apply": true`.

```
python D:\AI\tools\agent\ctl.py sub settings drawing_audit
python D:\AI\tools\agent\ctl.py sub db drawing_audit
python D:\AI\tools\agent\ctl.py sub run drawing_audit "{\"apply\": true, \"command\": \"run\", \"folders\": [\"Z:\\PTC\\CREO-START\\Libraries\\Библиотека_стандартных_изделий\\Заклепки\\pdf\"], \"report\": true}"
python D:\AI\tools\agent\ctl.py sub export drawing_audit "{\"mode\": \"settings\", \"by\": \"leg18\"}"
```
`sub run` пишет команду в `api\in` (registry.py:338-364), исполняет API-поток окна (gui.py:212-218); без окна ждёт в очереди. `sub db` → 404 «БД нет» (registry.py:306-317).