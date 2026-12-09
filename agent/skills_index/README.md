# skills_index — ИНДЕКС СКИЛЛОВ ДОМА (поиск по смыслу, эмбеддинги)

## Назначение и принцип работы движка
Семантический поиск по дому: запрос → вектор (`nomic-embed-text-v2-moe` через шлюз) (tool.json:4).
Префиксы обязательны: `search_document:` при индексации (skills_index.py:225), `search_query:` при
поиске (skills_index.py:276). Корпус — по ключу `corpora` (79–102), файлы режутся на чанки
(chunk_text 110–118). «В базу сразу не пишем»: build — в `db\staging_<дата>.db`, publish =
`os.replace` (206, 259); прежняя БД в `db\versions\`, чистка по `keep_versions` (256, 260).
Инкремент: неизменённые файлы (size+mtime) переиспользуют вектора (167–192, 223). SQLite:
meta/chunks/manifest (154–160), чтение mode=ro (163). Класс Р; шлюз — только в рантайме (gui.py:6).
Правка/API/файлы — `SKILL_edit_gotchas.md` §0, `SKILL_api.md`, `CULTURE_files.md`.

## Состав файлов
| Файл | Роль (факт) |
|---|---|
| `skills_index.py` | движок: CLI build/search/status + embed/cos/vunpack/ro |
| `skills_index_api.py` | свой API-каркас: транспорт `api\in|out` (22), exec (155–185) |
| `skills_index_api_adapter.py` | обработчики A–E, регистрация `build_api` (203–228) |
| `gui.py` | окно поиска; сохраняет `last_query`/`top` (55–61) |
| `skills_index_gui.bat` | вход: `start "" pythonw.exe gui.py` (5) |
| `tool.json` | карточка: title, commands, cli, inputs |
| `settings/settings.json` | настройки (таблица) |
| `db/skills_index.db` | своя БД — 6 045 696 байт (счётчик 09.12.2026) |
| `log\` | журнал: `log()` пишет `index_<дата>.log` (67–76) |
| `api\` | транспорт каркаса (пуст, заполняется циклом) |

## Ключи settings/settings.json (inputs tool.json:53–109)
| Ключ | Тип | По умолчанию | На что влияет (файл:строка) |
|---|---|---|---|
| last_query | str | `""` | поле запроса окна (gui.py:20,40); движок не читает |
| top | int | 5 | число результатов (py:315; gui.py:42; adapter:182) |
| model | str | из файла | модель эмбеддинга (200, 273; adapter:178) |
| gateway | str | `http://127.0.0.1:11510` | база `/api/embeddings`, без ключа — ошибка (122–124) |
| max_chars | int | 800 | размер чанка (201, 113) |
| overlap | int | 150 | перекрытие чанков (201, 117) |
| batch | int | 32 | пачка эмбеддингов в build (202, 232) |
| max_parts | int | 30 | максимум чанков на файл (201, 112) |
| keep_versions | int | 3 | версии в `db\versions\` (202, 260) |
| corpora | list | `repo` | корни корпуса (82; без ключа — все ROOTS 44–52) |
| exclude | list | `[]` | исключения путей по substring (80, 90) |

## Команды API (группы A–E) — только зарегистрированные (adapter:205–227)
- **A:** `ping`/`schema` — встроенные диспетчера каркаса (api:163, 160); `status` (42, 205).
- **B:** `settings_get` (50), `settings_spec` (54), `settings_set` **write** (58); view/reset/export — нет.
- **C:** `db_info` (83), `db_stats` (90), `db_query` SELECT-только (98–101), `db_export` **write** (107), `db_backup` **write** (117), `db_view` (121), `db_doctor` **write** (137–140) — все 7.
- **D:** `log_list` (144); `log_tail`, `window_state` — нет.
- **E:** `run` read (158), `execute` **write** → cmd_build (163–167); `preview`, `apply` — нет. Дополнительно: `search` read (171).
Write-команды требуют `"apply": true`, иначе dry_run-отказ (api:169–171).
**CLI** (tool.json:34–48; main:314–316): `build [--full] [--keep N]`, `search "<запрос>" [--top N] [--full]`, `status`.

## Живые примеры через ctl.py (только реально зарегистрированные)
Мост `sub` принимает только status/list/settings/db/logs/export/run (ctl.py:396):
```
python D:\AI\tools\agent\ctl.py sub settings skills_index
python D:\AI\tools\agent\ctl.py sub db skills_index
python D:\AI\tools\agent\ctl.py sub export skills_index '{"mode":"db","by":"leg18"}'
python D:\AI\tools\agent\ctl.py sub run skills_index '{"cmd":"run","apply":true,"by":"leg18"}'
```
POST требуют тело (ctl.py:384–387) и `"apply": true` (registry.py:345–346); `sub run` пишет в
транспорт `api\in`, исполняет цикл адаптера; `sub status` — список карт (ctl.py:371–375).
