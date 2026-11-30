# Агент — локальный инженерный помощник (порт 8765)

**Рантайм:** `D:\AI\tools\agent` · **Порт:** 8765 · **Обновлено:** 24.09.2026

**Состав:** тонкий вход `agent.py`; голова и диалог `loop.py`; тело HTTP и витрина
`http_handlers.py`; ночной цикл и сторож `agent_sched.py`; ядро `core.py`; настройки `settings.py`;
реестр `tools_registry.py` (автоподключение блоков `*_tools.py`); сканер `scanner.py`
(индекс памяти и предохранитель чистки); PDF-инструменты `pdf_tools.py`; пользователи `users.py`
(токены, администратор из секретов); управление `ctl.py` (идемпотентный подъём стека,
сторож с дедупликацией по pid-файлу).

**Контракты и каркасы (волны 1–2, 03.10.2026):** `ui_common.py` — общий каркас всех окон
(6 дизайн-констант из разбора окон B&W); `tool_contract.py` — читатель контрактов программ
(`<программа>\tool.json`: что умеет, входы, настройки, `deps` для переноса);
`creo_boot.py` — единая точка входа «найти Creo», чтобы программа при переносе не искала
модуль сама; в `tools_registry.py` появились типы инструментов (`kind/group/needs_creo/source`)
и карта `tools_card`.

**Движок правил и каркас проверок (волны 4–5, 03.10.2026):** `rules_engine.py` — правила
(`data\rules.json`, 10 правил; правило читается и JSON, и текстом IF…THEN…END_IF) + `RulesEditor`
в каркасе; `checks.py` — паспорт проверки и **единый прогон** всех проверок дома с одним
отчётом и процентом соответствия (`python checks.py`, инструменты `checks_*`).

**Аудит чертежа (волна 6, 03.10.2026):** `drawing_audit\` — проверка PDF-чертежей **без
Creo**: формат листа, читаемость текста, обязательные плашки по чек-листу, графика
(вектор или растр), пустые листы. Класс Р: ничего не рисует и не правит. Чек-лист живёт в
`data\drawing_audit_settings.json` и меняется без кода. Запуск: `drawing_audit\drawing_audit.bat`
(CLI), `drawing_audit\drawing_audit_gui.bat` (окно), инструменты `drawing_audit` /
`drawing_report`. В едином прогоне это проверки `drawing_notes` и `hatch_audit`.
Приёмка: `python dev\vol6_check.py`, живое окно: `python dev\vol6_win_live.py`.

**Пакетные параметры, класс Ж (волна 7, 03.10.2026):** `batch_params\` — план пакетной
правки параметров и переименования признаков **с планом, согласием и СТОП**. План строится
без Creo (чтение файлов через `creo_read`) и пишется в `log\reports\PLAN_batch_params_*.md`
+ JSON; запись (`batch_params\apply.bat`) требует `--approve`, идёт через доказанный
`set_param` и **при мёртвом CREOSON даёт честный отказ RC 2, а не «успех»**. Без согласия —
RC 3, `--dry_run` — RC 0 без записи. Окно: `batch_params\batch_params_gui.bat`.
Инструменты: `batch_params_plan`, `batch_params_apply`, `feature_rename_plan`.
Приёмка: `python dev\vol7_check.py`, живое окно: `python dev\vol7_win_live.py`.

## ЗАПУСК СТЕКА И ЖИВАЯ ЗАПИСЬ (03.10.2026, проверено вживую)
```bat
:: 1. Creo (живой bat на сетевом пути — источник истины по старту)
start "" /D "Z:\PTC\CREO-START\START-STD" CREO-START.bat
:: 2. CREOSON — ОТДЕЛЬНО (CREO-START его НЕ поднимает, иначе 8080 гаснет)
start "" /B /D "D:\PTC\CREO-LOCAL-SETUP\creoson" creoson_run.bat
:: 3. Проверка: стек готов?
python -X utf8 dev\creoson_probe.py
```
**Три правила CREOSON, найденные живой пробой (без них запись идёт не туда):**
1. `file:open` требует **`dirname` ОТДЕЛЬНО** от `file` — иначе файл ищется в рабочей папке
   (`Z:/PTC/CREO-START/START-STD/`) и приходит ошибка `Could not open file ... in directory ...`.
2. **Копия обязана иметь уникальное имя.** С тем же стемом, что у открытой в сессии модели,
   `file:open` не переключает окно — активируется та, что уже открыта (был инцидент).
3. `file:save` создаёт **новую версию** `prt.N`, базовый файл не меняется — проверять
   результат надо на последней версии.
4. Закрыть окна без сохранения: `file:close_window` (функции `file:close` НЕ существует).

**Щит «только копия»:** `batch_params\apply.py::ensure_active()` сверяет активную модель
**по полному пути** (имя + папка, нормализация `Z:Z:`) перед каждым шагом; не совпало —
RC 4 `wrong_active_model`, запись прервана. Проба: `python dev\shield_live.py`.

**Живая запись доказана:** `python dev\vol7_live_apply.py` — 10 критериев, 0 провалов
(запись видна в `vol7_probe.prt.N`, откат работает). Копия: `D:\AI\PROBA\vol7_copy`.

## Как работать с домом
- **Управление:** `python ctl.py up [--browser] [--hidden]` — подъём стека
  (Ollama 11434, CREOSON 8080, copy-server 8000, агент 8765).
  Статус: `python ctl.py status` · сторож: `python ctl.py --watch` ·
  стоп: `python ctl.py down` · рестарт: `python ctl.py restart`.
- **Тихий запуск (23.11.2026):** все процессы стека поднимаются **без окон** — `pythonw.exe`
  (окна не создаёт вовсе) + `DETACHED_PROCESS` + `CREATE_NO_WINDOW`, вывод пишется в
  `D:\AI\log\agent\<имя>_out.txt|_err.txt`. PowerShell и `cmd /c start` из пути запуска убраны
  (они и давали мигание). Сторож `--watch` ходит раз в 60 с; после 3 неудачных подъёмов подряд
  уходит в паузу 10 минут, а не долбит старт (в `startup.log` было 8911 записей «ctl up»
  из-за упавшего импорта `harvest_reader`).
- **Тихий автосинк GitHub (23.11.2026):** задачи `creo-sync` / `repo-sync` больше не зовут
  `wscript -> GIT_SYNC*.bat`, а запускают `pythonw.exe git_sync.py tools|repo` — git идёт
  с `CREATE_NO_WINDOW`, ввод запрещён (`GIT_TERMINAL_PROMPT=0`, `GCM_INTERACTIVE=never`),
  логи — `D:\AI\log\git_sync\`. Для прочих задач есть универсальная тихая обёртка
  `pythonw run_hidden.py <команда...>` (лог `D:\AI\log\agent\hidden_run.log`).
- **Перенос программы (23.11.2026):** `prog_export <id> [out]` собирает комплект — папку программы
  (без `__pycache__`), её `settings`, `README`, модули из `deps` и `manifest.json`
  (по умолчанию `D:\AI\log\export\<id>`, существующую папку не перезаписывает);
  `prog_verify <id|path>` проверяет комплект или живую папку: контракт, наличие
  `engine/gui/readme/settings`, `deps` и жёсткие пути `X:\` в коде.
  Контракты теперь проверяются фактами диска (`tool_contract.problems`) — проверка
  `tool_contracts` ловит битые пути движков, как было у `copy_server` и `rules`.
- **Настройки и пути программы (23.11.2026):** настройки живут в `<программа>\settings\settings.json`
  (перенос вместе с папкой); «привязки к диску» (папка таблиц, библиотека, `search.pro`, корень
  склада) читаются оттуда же с дефолтом в коде — правит владелец, а не программист.
  Переведены: `copy`, `hol_check`, `batch_params`, `orphan_scan`.
- **Правки интерфейса:** после изменений в `ui/` прогнать `python dev/ui_check.py`
  и `python dev/ui_probe.py`.
- **Стоп ответа:** пока агент «думает», в окне есть кнопка **■ СТОП** (и клавиша Esc) — она рвёт
  и запрос из окна, и саму генерацию модели (`/ask_cancel`), недоделанный обмен в историю не пишется.
  Проверка: `python dev\stop_button_check.py`.
- **Бекапы:** перед каждой правкой — копия `pre_<метка>_<файл>` в `data\backup\` (ротации нет, папка растёт
  вручную). Автоматические бэкапы боевой базы — отдельно, в `data\backups\`, каждые 6 ч с ротацией по
  настройке `retention` (7 штук по ~215 МБ). Две папки — две разные роли, не смешивать.
- **Секреты:** только `data\secrets.json`, вне git.

## Где программа пишет и откуда читает (проверено аудитом 03.10.2026)
**Базы (все целы, `PRAGMA quick_check = ok`):**
| База | Размер | Роль |
|---|---|---|
| `data\agent.sqlite` | 217,9 МБ | память агента — единственная своя база |
| `data\harvest.db` | 63,6 МБ | инвентарь моделей/файлов (`models_raw` 93 076, `pairs` 27 941) |
| `plm_reader\db\plm_reader_<ГГГГММДД_ЧЧММСС>.db` | 66,5 МБ | ПЛМ: 26 071 изделие, 46 756 снимков, 24 877 связей, 122 968 изменений (**вне `data/`**, своей папкой; активная — свежайшая по имени, ротация 3 шт.) |
| `D:\AI\continue\index\index.sqlite` | — | индекс Continue |

**Настройки:** `data\config.json` — ЕДИНЫЙ хозяин (`settings.py`, `core.CONFIG_FILE`). Остальные 9 файлов
`*_settings.json` — по одному на программу, в том же месте. Личных — `user_prefs.json`, пользователей и
секретов — `users.json`, `secrets.json`, реестр программ — `programs.json`.
**Журналы:** `D:\AI\log\agent\agent_log_<дата>.txt` и `D:\AI\log\agent\jobs.log`.
**Временное:** `data\tmp\` (вывод служб), `data\shots\` (кадры), `data\pdfcache\` (картинки PDF),
`data\drafts\skills\` (черновики), `data\chains.jsonl` (цепочки вызовов).

**Автопоиск Creo.** Установка ищется автоматически: `agent\creo_path.py` — бат запуска
`Z:\PTC\CREO-START\...\CREO-START.bat` → реестр PTC → диск `D:\PTC\CREO*\Creo *\Common Files` → настройки.
Проверка: `python agent\creo_path.py -v`. Один поиск на дом, потребители — `config_audit`, `creo_comb`,
`creo_pdf` (свои копии удалены 03.10.2026). При обновлении или переезде Creo дом подхватывает версию сам.

**Проба перед удалением данных:** `python dev\store_audit_probe.py` (целостность и счётчики баз),
`dev\data_audit_live.py` (живые ручки агента), `dev\heavy_bak_inspect.py` (метаданные тяжёлых бэкапов).

## ПЛМ (переключение на ПЛМ-READER, 03.10.2026)
Источник истины по изделиям, связям и изменениям — **автономная программа `plm_reader\`**, не таблицы агента.
Агент — тонкая обёртка `plm_reader_tools.py`: она грузит `plm_reader\engine.py` **по явному пути**
(`importlib`), потому что в доме четыре файла `engine.py` и обычный `import engine` может отдать чужой.

- **Инструменты агента:** `plm_item`, `plm_tree`, `plm_where`, `plm_changes`, `plm_history`,
  `plm_summary`, `plm_rename_plan`, `plm_scan` (apply=1 — запись, под щитом согласования),
  `plm_ii` / `plm_status` (статус и ревизия — в агентской таблице `plm_statuses`: в самом
  ПЛМ-READER полей lifecycle нет; извещения пишутся в `D:\AI\repo\Изменения\ИИ_*.md`).
- **Витрина:** `graph_tools.py` и `map_tools.py` переведены на базу ПЛМ-READER (таблица `links`);
  HTTP `/graph/data` и `/map/data` отдают тот же формат `{nodes, links}` / `{roots, top}`, что и раньше,
  поэтому `ui\graph.html` и `ui\map.html` править не пришлось.
- **Отключено 03.10.2026** (перенесено в `_disabled\`, код не удалён): `plm_tools.py` (`plm_mine`,
  `plm_bom`, `plm_audit`, `models_where`) и `usage_tools.py` (`usage_build`, `usage_state`,
  `models_where`). Причина — индекс `usage` пуст с 27.09 (`usage=0`), а `plm_bom=1324` строки держались
  на выгрузке из него.
- **Legacy-таблицы из `agent.sqlite` удалены 03.10.2026** (слово владельца «всё удаляй»):
  `plm_items` (31 670 изделий), `plm_bom` (1324), `plm_changes`, `plm_revisions`, `usage`, `usage_meta`.
  Перед удалением сделан дамп **`data\archive\plm_legacy_<дата>.sqlite`** (3,5 МБ, вне git) — удалить
  его можно одним словом. Остались: `plm_statuses` (статусы агента), `bom`/`links` агента (их ещё
  читают `navigator.py` и `http_handlers.py`). `db_state` теперь берёт цифры ПЛМ из ПЛМ-READER.
  Бэкапы боевой базы `data\backups` ужаты с 7 до 2 копий (1,47 → 0,42 ГБ): две свежайшие оставлены
  как откат.
- **Ночной прогон** больше не строит `usage` (`agent_sched.py`, `nightly_tools.py`), `db_index_links`
  отсылает к `plm_scan`.
- **Песочница приёмки:** переменные окружения `PLM_SETTINGS` (настройки) и `PLM_DB_DIR` (папка базы).
  Прогоны: `D:\AI\PROBA\plm_switch\accept_f1_20261003.py` (песочница) и `accept_f4_20261003.py` (боевая).

## Автономные программы дома
Полная карта с разбором автономности: **`D:\AI\tools\README.md`**. Коротко:
- **без Creo:** `dup_scan`, `cmnm_scan`, `make_lst`, `config_audit`, `orphan_scan` (нужны базы дома),
  `log_clean`, `purge_versions`, `copy\copy_server`, `dev\skills_check.py`, `excel\*`;
- **нужен живой Creo (JLINK, без CREOSON):** `creo_pdf`, `creo_export`, `creo_comb`;
- у каждой автономной программы **свой `README.md`** в её папке (образец — `creo_pdf\README.md`).
Автономная = запускается без агента, всё своё в своей папке, логи в `D:\AI\log\<имя>\`.

## API-слой подпрограмм (управление без вспомогательных скриптов)

**Механизм:** ИИ (или внешний вызов) кладёт JSON-команду в `<программа>\api\in\<имя>.json` — программа
исполняет её **своим методом** (как нажатие кнопки) и кладёт ответ в `<программа>\api\out\<имя>.json`.
**Внешних скриптов-обёрток нет.** Единственный исполнитель — сама программа.

- **Каркас:** `<программа>_api.py` (транспорт `in|out`, поток, реестр команд, `schema`) — **СВОЙ у каждой
  программы** (НЕ выносить в общий модуль: при переносе папки общий модуль потеряется).
- **Адаптер:** `<программа>_api_adapter.py` — тонкий, регистрирует команды и зовёт методы движка.
- **Классы:** Р и Ж — API-поток поднимается в `gui.py` (`__main__`); **класс B (нет окна)** — батником-сервером
  `<программа>_api.bat` + `<программа>_api_server.py`.
- **Безопасность:** `read` — свободно; `write` — только с флагом `"apply": true`; настройки — через реестр
  программы; `Z:`/UNC — только чтение.
- **Самодокумент:** команда `{"cmd": "schema"}` отдаёт список всех команд с параметрами.
- **🔴 ЗАКОН ПИСАРЯ (чистота):** файлы API чистит **сам каркас программы** (ротор `out` — последние 200 ответов;
  чистка `in`), **а не клиент**. Копия программы на любом диске/машине остаётся чистой сама, при любом клиенте.
- **Клиент в ядре:** `api_tools.py` — `api_call(program, cmd, params)` / `api_schema` / `api_programs` (ответ удаляется после чтения).
- **Скилл темы:** `D:\AI\repo\CORE\SKILL_api.md` (порядок подключения, грабли, шаблоны проб, закон писаря).
- **Проверка всех носителей сразу:** `python D:\AI\PROBA\agent_api_probe\_probe_all_tools.py` →
  `ALL_PROBES OK (19/19)` (запускать фоном — проба PLM ~48 с > лимит консоли 30 с).

### Носители API (19) — ключи и команды

| # | Программа | Файлы API | Команд | Ключевые команды | Тест |
|---|---|---|---|---|---|
| 1 | `plm_reader` | `plm_api.py` + `_adapter` | 21 | status/settings/db_*/log_*/op_*/scan_* (+write) | 28/28 |
| 2 | `config_audit` | `config_audit_api.py` + `_adapter` | 8 | status/settings_get/vars_get/install_get/audit/audit_protk/report_list/log_tail | 10/10 |
| 3 | `dup_scan` | `dup_scan_api.py` + `_adapter` | 6 | status/settings_get/settings_set/run/log_list/log_tail | 12/12 |
| 4 | `cmnm_scan` | `cmnm_scan_api.py` + `_adapter` | 6 | …/run (сверка CMNM)/… | 11/11 |
| 5 | `orphan_scan` | `orphan_scan_api.py` + `_adapter` | 6 | …/run (поиск сирот)/… | 13/13 |
| 6 | `hol_check` | `hol_check_api.py` + `_adapter` | 6 | …/run (проверка .hol)/… | 12/12 |
| 7 | `drawing_audit` | `drawing_audit_api.py` + `_adapter` | 6 | …/run (аудит PDF)/… | 11/11 |
| 8 | `log_clean` | `log_clean_api.py` + `_adapter` | 7 | scan (read) / clean (write+apply, корзина) | 13/13 |
| 9 | `make_lst` | `make_lst_api.py` + `_adapter` | 7 | build (read) / write (write+apply+бэкап) | 13/13 |
| 10 | `purge_versions` | `purge_versions_api.py` + `_adapter` | 7 | preview (read) / execute (write+apply+бэкап) | 12/12 |
| 11 | `navigator` | `navigator_api.py` + `_adapter` | 9 | find/find_words/bom/path (read) | 13/13 |
| 12 | `rules` | `rules_api.py` + `_adapter` | 9 | rules_get/rules_stats/rules_text/rules_check (read) | 11/11 |
| 13 | `checks` | `checks_api.py` + `_adapter` | 5 | registry/run (единый прогон проверок дома) | 8/8 |
| 14 | `excel` | `excel_api.py` + `_adapter` | 7 | read (XLSX, read) / build (write+apply) | 9/9 |
| 15 | `db_profile` | `db_profile_api.py` + `_adapter` | 7 | profile/run (профиль баз, read) · **класс B** | 9/9 |
| 16 | `services_live` | `services_live_api.py` + `_adapter` | 6 | check (проверка портов, read) · **класс B** | 8/8 |
| 17 | `batch_params` | `batch_params_api.py` + `_adapter` | 7 | plan (read) / apply (write+Creo) | 8/8 |
| 18 | `plan_run` | `plan_run_api.py` + `_adapter` | 6 | validate/from_bp (read) / run (write+Creo) | 8/8 |
| 19 | `postregen_clean` | `postregen_clean_api.py` + `_adapter` | 7 | plan / apply (write+Creo) | 7/7 |

**Примеры команд** (файл `api\in\c1.json`):
- `{"cmd": "schema"}` — все команды программы.
- `{"cmd": "run", "roots": "D:\\work", "ext": "prt,asm"}` — поиск двойников (dup_scan).
- `{"cmd": "find", "query": "prt", "limit": 20}` — поиск по базам (navigator).
- `{"cmd": "clean", "apply": true, "mode": "trash"}` — уборка логов (log_clean, write — только с `apply`).

## Принципы
- **Руки без ИИ.** Детерминированные операции (скан и индекс, пары PDF/чертёж, чистка версий,
  уборка логов) работают скриптами, планировщиком и кнопками витрины — без обращения к модели.
- **ИИ рядом с руками.** Модель подсказывает инструмент, контролирует результат против плана,
  разбирает неудачи; пишущие операции — только под щитом согласования.
- **Деградация без пустышки.** При недоступной модели прямые вызовы, поиск и панели продолжают работу.

## История
- 14.09.2026 — восстановление модулей после периода роста, обновление паспорта и ридми.
- 17.09.2026 — аудит правил дома, крах-скиллы, манифест в системный промпт.
- 21.09.2026 — голова, ночь и HTTP вынесены в отдельные модули; ридми приведён к нейтральному виду.
- 24.09.2026 — кнопка «■ СТОП» (обрыв генерации, `/ask_cancel`), переключаемые виды окна,
  единый список автономных программ (`data\programs.json`), устранено мерцание окон консоли
  (сторож и синхронизация — без видимых окон).
- 03.10.2026 — **аудит хранилища `data\`**: карта путей вынесена в README, автопоиск Creo
  (`creo_path.py`) зафиксирован как общий механизм дома. Исправлено 11 находок из 14
  (Д1–Д10, Д13, Д14), каждая — с живой проверкой «до/после». **Освобождено 6,39 ГБ**
  (гигант 6,38 ГБ оказался дублированным индексом: 1 330 971 чанк при 37 372 файлах).
  Отчёт: `D:\AI\log\reports\REPORT_agent_data_audit_2026-10-03.md`.
- **Индекс `chunks` пересобирается начисто:** `python index_repo.py` (очищает таблицу),
  `python index_repo.py --keep` — дописать. Раньше не очищал и раздувал базу в 35 раз.
- **Уборка ручных бэкапов:** `python -c "import backup; print(backup.sweep_manual(days=30))"` —
  сначала сухой прогон (ничего не удаляет), для удаления добавь `do=True`.
- 03.10.2026 — **переключение ПЛМ на автономный PLM-READER** (подробности в разделе «ПЛМ»):
  новый блок `plm_reader_tools.py` (10 инструментов), `graph`/`map` переведены на базу ПЛМ-READER,
  старые `plm_tools.py` и `usage_tools.py` отключены (перенесены в `_disabled\`), потребители старых
  имён исправлены в `loop`, `nightly_tools`, `agent_sched`, `db_tools`, `panel`, `prog_tools`,
  `diagnostic_tools`, `http_handlers` (`/wiz_plmtree` — тоже грузил движок через `sys.path`),
  `rename_tools` (родители брались из мёртвой `usage`), витрина (`app.js`, `index.html`).
  Приёмка: 9 из 9 на песочнице, 9 из 9 на боевой базе, 5 из 5 ручек HTTP-витрины, провалов 0.
  Агент перезапущен 03.10.2026 12:27 (PID 16024), приёмка рестарта трёхчастная — пройдена.
  Перезапуск делается точечно: `taskkill /PID <из agent.pid>` + `python ctl.py up --hidden`.
  `AI_RESTART.bat` и `ctl.py down` НЕ применять без нужды — они сносят CREOSON и Ollama.
- 04.10.2026 — **витрина: фильтр пакетного режима (`bt_filter`), долг волн 9–12 закрыт.**
   Окно `wiz_batch` уже было (маршрут `POST /wiz_batch`, живой журнал `core.jobs_tail()`),
   но фильтра в нём не было. Добавлено: поле `#bt_filter` в `ui\index.html` и разбор строки
   в `ui\app.js`: обычный текст — подстрока без учёта регистра; вид `/шаблон/флаги` (например
   `/^plm_.*$/i`) — регулярное выражение; кривой шаблон отсекается, а не роняет окно.
   Сводка в заголовке и счётчик «строк: N из M» пересчитываются по отфильтрованным строкам.
   **Правило: фильтр применяется к строкам, уже пришедшим с сервера, и НЕ меняет запрос** —
   иначе в окне появлялись бы цифры, которых нет в журнале.
   ГРАБЛЯ, найденная пробой: разбор флагов сначала требовал конца строки на `/` — с флагом `i`
   конец на `i`, и `/шаблон/i` молча уходил в текстовый поиск. Правильно: последняя `/`
   внутри строки. Приёмка: `probe_batch_mode.py` → **OK=10 FAIL=0** (живой `/wiz_batch`,
   4 прогона, фильтр и RegEx на живых именах `plm_reader/plm_tree/harvest/navigator`).
 - 03.10.2026 — **витрина: экран «Проверки дома» (`wiz_check_run`), долг волны 11 закрыт.**
  Маршрут `POST /wiz_check_run` в `http_handlers.py` — поля `scope` (пусто = все),
  `only` (id через запятую), `report:"true"` (записать отчёт в `log\reports`);
  отдаёт `{result, report, error}`, где `result` = `checks.checks_run(..., as_json=True)`.
  Только чтение, всё тело в `try/except` (иначе исключение рвёт соединение — тот же приём,
  что на `/wiz_config_audit`). Фронт: кнопка `open_checks` и окно `wiz_checks` в
  `ui\index.html`, три обработчика в `ui\app.js` (`open_checks` / `close_checks` /
  `wiz_check_run`; вызов идёт через `J()`, токен она берёт сама).
  Приёмка: `python dev\wiz_check_live.py` → 19 критериев, 0 провалов (живой HTTP).
- 03.10.2026 — **ЭТАП 9 плана (волна 10): карта плагинов `dev\PLUGINS.md` ЗАКРЫТА.**
  Блокер «конспекта нет на диске» оказался ложным: папка есть, `D:\AI\repo\B&W\` (21 файл),
  прошлая нога искала по неверному пути `D:\AI\ПЛАН_ОБНОВЛЕНИЯ_10_26\B&W`.
  Карта: живой раздел (строки `- protkdat <путь>`, их читает программа) · плагины в бою
  (VERBICUT 9.0.1 активен, KeyShot выключен) · архив B&W: что совместимо с CREO13 13.4.1.0
  (SmartHolechart 19.4.1.0, SMARTMBDTools 13.0.5.0, SmartOptics 13.0.0.0) и что не имеет сборки
  (12 из 15 модулей) · механизм установки и 6 рисков · связки с домом.
  Профилактика из плана (новый `protkdat` в бою фиксируется автоматически) —
  `config_audit\config_audit.py::audit_protk()`: сверяет строки `protkdat` (включая
  закомментированные `!`) с картой; расхождения `нет_в_карте` / `нет_на_диске` — провал,
  `нет_в_бою` — предупреждение; карта ищется в трёх местах, её отсутствие = «нет данных»,
  а не провал (иначе перенос в изоляцию всегда давал бы RC 1).
  В каркасе проверок это проверка **`plugins_registry`** → общий прогон 12/12, 357 объектов.
  Приёмка: `python dev\vol9_check.py` → **32 критерия, 0 провалов**.
- 03.10.2026 — **проверка дизайна окон (слово владельца «проверь дизайн окон»).**
  `dev\design_check.py` — полная проверка всех **22** окон, найденных на диске по bat-входам,
  против канона `repo\ОКНА\02_ДИЗАЙН_И_РАСКЛАДКА.md`: каркас, `V<N>` в заголовке, geometry,
  minsize, README-кнопка, поток, LabelFrame в пробелах, Consolas 9, `show="headings"`,
  настройки файлом, запреты (путь Creo в коде окна, лог мимо каркаса).
  В каркасе проверок это **`window_design`** (warn) → общий прогон 13/13, 379 объектов.
  Состояние на 04.10.2026: **22 окна, замечаний 0** («ОКНА СООТВЕТСТВУЮТ КАНОНУ») —
   волны 10–14 перевели все окна на каркас; до этого было 5 чистых, 17 с замечаниями, 71 замечание.
  Правка каркаса `ui_common.py`: три `LabelFrame` шли с заголовком без пробелов
  (`"ЖУРНАЛ"`, `"НАСТРОЙКИ"`, `"ПРАВИЛА …"`), хотя канон требует `" НАСТРОЙКИ "` —
  расхождение было сразу во всех 8 окнах волны 1, потому что они зовут каркас.
- 29–30.11.2026 — **API-слой подпрограмм: 19 носителей** (PLM Reader, config_audit, dup_scan, cmnm_scan,
  orphan_scan, hol_check, drawing_audit, log_clean, make_lst, purge_versions, navigator, rules, checks,
  excel, db_profile, services_live, batch_params, plan_run, postregen_clean). Механизм — файловый
  `api\in|out` без внешних скриптов-обёрток; каркас свой у каждой программы. Класс B (без окна) —
  батник-сервер. Автотест `_probe_all_tools.py` → `ALL_PROBES OK (19/19)`. Скилл `repo\CORE\SKILL_api.md`.
## ИНДЕКС СКИЛЛОВ (поиск по смыслу) — `skills_index\`

**Индексируем ТОЛЬКО `D:\AI\repo`** (решение владельца, 15.10.2026).
В `repo` живут **только скиллы** — другого в индекс попадать не должно.

- Корпус задаётся в `skills_index\settings\settings.json`: `"corpora": ["repo"]`.
  Другие корни (`tools`, `AGENT_SETTINGS`, `root`) — **ЗАПРЕЩЕНЫ**: они тянут мусор
  (чужой `VSCode\..., СПЕКИ\, Старые правила\`) и ломают выдачу.
- Движок: `skills_index\skills_index.py` (CLI) · окно: `gui.py` / `skills_index_gui.bat` ·
  витрина: кнопка 🔍 ПОИСК.
- Инструменты живого агента: **`skills_search`** (поиск по смыслу) и **`skills_status`**
  (состояние) — `skills_index_tools.py`; импортируют тот же движок и читают **ту же базу**
  `skills_index\db\skills_index.db`. Инструменты дома и CLI — ОДИНАКОВЫЕ.
- Запуск:
```
cd D:\AI\tools\agent\skills_index
python -X utf8 skills_index.py build --full      # пересборка (после правок скиллов)
python -X utf8 skills_index.py search --full --top 5 "<задача>"   # флаги ДО текста
python -X utf8 skills_index.py status
```
- Факты (15.10.2026): корпус `repo` → **190 файлов, 1 410 чанков, 5,6 МБ**, сборка 22,6 с.
  До сужения корпуса было 1445 файлов / 12 970 чанков / 51 МБ и в top-3 лез мусор.

## Ссылки
- Паспорт дома: `D:\AI\repo\CORE\PASSPORT.md` · Карта скиллов: `D:\AI\repo\SKILL_index.md`
- Правила: `D:\AI\repo\MANIFEST.md` и `D:\AI\.clinerules`
- **API-слой подпрограмм:** скилл `D:\AI\repo\CORE\SKILL_api.md` · реестр `dev\PROGRAM_REGISTRY.md` (§API-СЛОЙ) ·
  эстафета `D:\AI\ЭСТАФЕТЫ\ESTAFETA_AGENT_API.md` · автотест `D:\AI\PROBA\agent_api_probe\_probe_all_tools.py`


## Лицензия
MIT
