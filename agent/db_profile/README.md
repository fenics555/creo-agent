# db_profile — ПРОФИЛЬ БАЗ ДОМА (кто сколько весит)

Класс Р, kind=check (tool.json:6,9). Закон не пересказываю: `D:\AI\.clinerules` §§, канон №2, скилл `D:\AI\repo\CORE\SKILL_api.md`, культура files — `D:\AI\repo\CORE\CULTURE_files.md`.

## Назначение и принцип работы движка
Измеряет, что занимает место: по таблице — строки и оценка байт (`dbstat`, иначе `page_count*page_size` грубо по доле строк, db_profile.py:88-112). Зоны: **мозг** (набор BRAIN, db_profile.py:34-35, пишется в таблицу 118-120) / **свод** / **fts**; свод крупнее мозга → рекомендация переезда в локальную `db\` по канону (164-167). Только чтение `mode=ro` (71); rc 0/2 (153,168). Миграцию делает спека Волны 1 (tool.json:21). Окна нет (класс B по факту) — API-поток держит консоль-сервер `db_profile_api_server.py` (12-21) через `db_profile_api.bat:6`.

## Состав файлов
| Файл | Роль |
|---|---|
| tool.json | карточка: engine=db_profile.py (10), settings (12), commands run/status (16-17) |
| db_profile.py | движок: profile()/default_dbs()/render(), зоны |
| db_profile_api.py | каркас API: транспорт api\in→out, реестр, ping/schema, правило apply |
| db_profile_api_adapter.py | боевой адаптер: 14 команд (272-287) |
| db_profile_api_server.py | держит API-поток без окна |
| db_profile_api.bat | запуск консоль-сервера |
| settings/settings.json | ключ `dbs` |
| .gitignore | личное + api/in/ api/out/ (рабочие, генерируются на месте) |

## Ключи settings\settings.json
| Ключ | Тип (inputs) | По умолчанию (факт) | Влияние в коде |
|---|---|---|---|
| `dbs` | path (tool.json:24) | agent=data/agent.sqlite, harvest=data/harvest.db (settings.json:3) | default_dbs() читает `dbs`, относительные пути от tools\agent (db_profile.py:54,57); нет ключа → ValueError (56); в API — _db_path по роли (adapter:173-182) |
| `schema` | не объявлен | 1 (settings.json:2) | кодом не читается (маркер) |

## Команды API и CLI (группы A–E)
Только зарегистрированные `api.add` (adapter:272-287); [W]=write, нужен `"apply": true` (db_profile_api.py:169-171). ping/schema исполняет каркас (160-165).
- **A_жизнь**: status (272); ping (163), schema (160) — каркас.
- **B_настройки**: settings_get (273), settings_set [W] (274); spec/view/reset/export — нет.
- **C_база_локальная**: db_info (281), db_stats (282), db_view (283), db_query — только SELECT (227-228), db_export [W] (285, пишет reports\), db_backup [W] (286, пишет backup\), db_doctor [W] (287, фактически read-only); window_state — нет.
- **D_логи**: log_list (278), log_tail (279); своего журнала у движка нет — честный список `log\` (66-67).
- **E_операции**: run (277), profile (276); preview/apply/execute не зарегистрированы (apply — только флаг).

CLI-мост ctl.py (`python D:\AI\tools\agent\ctl.py sub <cmd> <id> <json>`, ctl.py:460) принимает лишь status/list/settings/db/logs/export/run (358-383); POST run пишет команду в api\in без исполнения (registry.py:338-364), исполняет поток при живом сервере.

## Живые примеры вызова через ctl.py
```
python D:\AI\tools\agent\ctl.py sub settings db_profile
python D:\AI\tools\agent\ctl.py sub run db_profile "{\"apply\": true, \"by\": \"leg18\"}"
python D:\AI\tools\agent\ctl.py sub logs db_profile
python D:\AI\tools\agent\ctl.py sub export db_profile "{\"mode\": \"db\", \"by\": \"leg18\"}"
```
- settings → GET по объявлению tool.json:12 (registry.py:290-305); run → очередь `cmd:"run"` (registry:345-364) → h_run (adapter:120,277); logs → reports, журнал api\out\_api_journal.log есть (registry:318-326); export → выгрузка карты+settings mode=db по `dbs` (registry:376-397). `sub db db_profile` → честный 404: своей `db\` нет, `dbs` → tools\agent\data (registry:306-314). `db_*` через ctl не ходят — только JSON в api\in при живом сервере.

Обновлено: 09.12.2026 (нога 18, по фактическому коду).
