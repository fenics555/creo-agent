# AUDIT_PROGRAMM — дом утилит аудита и анализа кода (D:\AI\tools\AUDIT_PROGRAMM)

Закон дома: `D:\AI\.clinerules` (ссылки, не пересказ). Адреса файлов: `D:\AI\repo\CORE\CULTURE_files.md`.
Паспорта программ: `D:\AI\tools\agent\dev\PROGRAM_REGISTRY.md` + `tool.json` в папке программы.

Дом собран 24.12.2026 переносом автономных аудиторов/чекеров из `agent\` и `agent\dev\`.
Внутренние пути к агенту (`D:\AI\tools\agent`) в скриптах заменены на абсолютные — при переезде на уровень глубже относительные `parent` больше не работали бы.

## Структура
- `check\` — чекеры и гейты кода/дома (READ-ONLY, пишут только отчёт/лог).
- `scan\` — сканеры и аудит инженерных данных/сервисов.
- `cleanup\` — уборка и архивация (ПРАВЯЩИЕ, требуют `--apply`/`--do`).
- `index\` — поиск и индексация.

Осталось в `agent\dev\` намеренно: `doctor.py` (ПРАВЯЩИЙ «живое» — не запускать ради проверки), `prog_runner.py` (обёртка запуска), `skills_charge.py` (заряд знаний), `PLUGINS.md`, `PROGRAM_REGISTRY.md`, `README.md`. В `agent\qa\` — интеграционные тесты самого `/ask`.

---

## check\ — чекеры и гейты (READ-ONLY)

| Файл | Назначение | Запуск |
|---|---|---|
| run_all_gates.py | единый оркестратор гейтов: `--fast`/`--full`/`--program`, `--diff` (только гейты под изменённые файлы через `git status`/`git diff`; `--diff-paths <file>` — изолированный список для тестов), baseline `data\gates_baseline.json` (line-agnostic: `path.py:123:` нормализуется до `path.py:`; пути находок канонизируются относительно `TOOLS_DIR`, поэтому baseline не зависит от папки запуска), строгий FORBIDDEN (`F821`/invalid-syntax/`E902`/`SyntaxError`/`FAIL`/`❌` — baseline отказывается прятать FAIL; при записи в baseline остаются только живые ключи `GATES`, мёртвые чистятся; гейт `z_guard` `--fast` вместо прежнего `dead_settings`), `--update-baseline --reason`, `--matrix`; 4 гейта F-класс (F401,F821,F841) по боевым программам llm_router / chrome_kilo_bridge / session_manager / agent_settings — `--full`, legacy (B4, 26.12.2026) | `python run_all_gates.py --fast` · `python run_all_gates.py --diff` |
| audit_settings.py | честный аудит настроек: AST-чтение/выброс/неиспользованная переменная + двусторонняя сверка `REGISTRY ↔ config.json` (нет в файле / вне реестра); `only_dead` — режим для обёртки; селекторы сужены до алиасов `settings` и импортов из settings (AST) + ленивый хелпер `_settings()` | `python audit_settings.py` |
| audit_tools.py | аудит инструментов реестра | `python audit_tools.py` |
| bridge_check.py | release-гейт «Закон Четырёх Мостов» (№7) + **Закон Писаря** (AST: `_rotate_out`/`_purge_stale_in`, `keep_out=200`/`max_age=600` при `api\in|out` или `self.din/dout` — AnnAssign тоже); http/команды из `tool.json` через subprocess (маркер `@@SCHEMA@@`); argparse (RC2 по контракту); пути UNC/POSIX; инварианты: `version.json.version == ?v=V<N>` в `*.html`, class Ж — `WARN: [IDEM_TODO]` (AST `idem_key`+`os.replace`); **в pre-push** | `python bridge_check.py` |
| culture_check.py | проверка адресов/культуры файлов; `reports` — `REPORT_*/DIAG_*` (CULTURE_files §1), `retention.json` — 1..365; устойчив к пустой/отсутствующей песочнице `--root` (обходы под `is_dir()`, пустой дом не валит) | `python culture_check.py [--root DIR]` |
| log_compliance.py | закон журналов/логов: retention (ключи из CULTURE §1, home_cap_mb из AST `CAP_MB`), поля/слои/уровни/секреты JSONL (home + layers, хвост ≤200 строк/256 КБ через `seek`, обход всех str), наборы слоёв из `plm_logger.py` (`LEVELS`/`_ERR_KINDS`/`SUBLAYERS`, фолбэк — дефолты), `install_hooks` ядра (AST main-guard + `ENTRYPOINTS`), лог-пути класса Р под `TMP_LOG_DIR\<pid>`; AST-проверки (SUBLAYERS/CAP_MB/константы), CRITICAL на prod, WARN на dev/tests | `python log_compliance.py [--program id] [--json]` |
| dead_settings.py | DEPRECATED-обёртка над `audit_settings` (`only_dead`); RC 1 при мёртвых; больше НЕ гейт `run_all_gates` (в гейтах — `z_guard` `--fast` вместо него) | `python dead_settings.py` |
| design_check.py | проверка дизайна окон дома | `python design_check.py` |
| io_map.py | карта данных дома (что куда пишет) | `python io_map.py` |
| js_balance.py | лёгкая проверка JS без node: `balance()` (None/строка) + `balance_detail()` (depth, errs); без глобального `OUT` | `python js_balance.py` |
| portable_check.py | автопроверка переносимости инструмента | `python portable_check.py` |
| program_smoke.py | smoke всех программ класса Р: `python <engine> --help` (timeout 10 с, RC 0/1/2 без Traceback; `.bat` пропускаются); уборка только лог-артефактов (`*/log/run_*.txt`/`*.log` и пустые каталоги их родителей); гейт `program_smoke` в `--full` | `python program_smoke.py [--root DIR] [--timeout 10]` |
| ruff_check.py | обёртка portable `ruff` (F, E722, W605 + B, BLE, S; exclude backup); ruff запускается с `cwd=TOOLS`, пути находок всегда `AUDIT_PROGRAMM\...` (не зависят от папки запуска) | `python ruff_check.py [путь]` |
| vulture_check.py | обёртка `vulture` (мёртвые переменные/импорты/атрибуты, `--min-confidence 80`, exclude backup/work/TEST); graceful skip (RC 0), если модуль не установлен; гейт `vulture` в `--full` (legacy) | `python vulture_check.py [путь]` |
| type_complexity_check.py | обёртка `mypy` (типы, `--ignore-missing-imports --disable-error-code=var-annotated`, `--explicit-package-bases`) + `radon cc -j -n F` (критическая сложность) по `check\`+`index\`; graceful skip без модулей; гейт `type_complexity` в `--full` (legacy) | `python type_complexity_check.py` |
| ast_grep_check.py | обёртка `ast-grep` (B2): правило `ast_grep\rules\write_without_apply.yml` — `api_call`/`prog_bridge_call` write-команд (`"write": true` в tool.json) без `"apply": true` — канон дома (Эталон V3 §5); вывод находок в формате дома `путь.py:строка:столбец`; graceful skip (RC 0), если ast-grep-cli не установлен; гейт `ast_grep` в `--full` (legacy) | `python ast_grep_check.py [путь] [--rule YAML]` |
| arch_layers_check.py | обёртка `import-linter` (B2): контракт `engine_purity` в `.importlinter` — ядро `plm_reader.engine` не импортирует адаптеры/gui/web (Эталон V3 §1); root по факту — `plm_reader` (дом не pip-пакет; `agent` — не import-пакет, нет `__init__.py`); находки в формате дома; graceful skip (RC 0), если модуль не установлен; гейт `arch_layers` в `--full` (legacy) | `python arch_layers_check.py [конфиг]` |
| silent_home_log_check.py | AST-детектор тихих глотаний + severity: CRITICAL (в try `execute/commit/write/open('w')/atexit`) / MINOR; инвариант `[WARN] [PYTHONW_IO]` — `sys.stderr/stdout.write` в `*_gui/*_http/*_api` без guard (advisory, baseline не меняет) | `python silent_home_log_check.py [путь] [--json]` |
| z_guard_check.py | страж записи на `Z:`/UNC (ast для .py, построчно .ps1/.bat); гейт `z_guard` в `--fast` (заменил `dead_settings` в матрице) | `python z_guard_check.py [путь]` |
| self_test_audit_programm.py | единый тест-раннер чекеров (mutation: чистый→RC0, сломанный→RC1/2); timeout на прогоны, без рекурсии gates_fast→self_test; тест согласованности ключей карт `GATES`/`CANARIES`/`GATE_AREAS`; mutation-тест дублей ключей JSON (`--cross`) | `python self_test_audit_programm.py [--cross]` |
| skills_check.py | регрессия шапок скиллов; рекурсивный `os.walk` по корням (name-mismatch во вложенных — note `NESTED`), песочный резолв ссылок через `REPO_BASE`, `NEW` из delta учитывается в RC, §-шум снят на индексах; **в планировщике** | `python skills_check.py` |
| study_check.py | проверка инструмента конспекта; уборка пробы (строки BACKLOG + перенос папки в урну) — в `finally`, чужие конспекты не трогает | `python study_check.py` |
| ui_check.py | регрессия витрины агента; единый список `DEPRECATED`; инвариант `version.json.version == ?v=V<N>` в локальных `*.html` (`--version-check-dir DIR` — изолированный прогон); свой temp `PROBA\agent8767\testtmp_uicheck` с уборкой в `finally`, `node --check` с timeout | `python ui_check.py` |
| ui_probe.py | автотест витрины; баланс — `js_balance.balance_detail`; при node запускаются ОБА (расхождение = находка); timeout node, свой temp `PROBA\agent8767\testtmp_uiprobe` с уборкой в `finally`, ошибки собираются без досрочного `sys.exit` | `python ui_probe.py` |
| stop_button_check.py | проверка кнопки «СТОП» (песочница PROBA) | `python stop_button_check.py` |
| smoke_diag.py | smoke журнала/фильтров/отчёта + маскировка секретов (`Bearer`, `password=`, `secret=`, `key=`); `--log-dir DIR` — песочный каталог журнала (боевой не трогает) | `python smoke_diag.py [--log-dir DIR]` |
| smoke_plm_nav.py | smoke PLM Navigator (read-only) | `python smoke_plm_nav.py` |
| smoke_rules_logic.py | smoke AND/OR в rules_engine | `python smoke_rules_logic.py` |
| probe8767.py | регрессия 401/403 (П1) | `python probe8767.py` |
| probe_live_c1.py | живая C1 на локальной модели | `python probe_live_c1.py` |
| run_rules_vitrine_c1.py | rules-прогон витрины | `python run_rules_vitrine_c1.py` |
| test_loop_watch_stress.py | автотест сторожа loop_watch | `python test_loop_watch_stress.py` |
| test_rules_c1.py | C1: критерии + flag/write_report | `python test_rules_c1.py` |
| wiz_check_live.py | живая приёмка экрана проверок | `python wiz_check_live.py` |

**Автономные оффлайн-пробы (гейты `--full`, `kind=hard`):** `audit_tools`, `design_check`, `io_map`, `smoke_rules_logic`, `stop_button_check`, `study_check`, `test_loop_watch_stress`, `test_rules_c1` — подключаются в `run_all_gates.py --full`, не влияют на время `--fast`.
**Линтеры `--full` (legacy):** `vulture` (`vulture_check.py`) — мёртвый код; `type_complexity` (`type_complexity_check.py`) — mypy-типы + radon F; `ruff_arg001` (`kind=hard` с 25.12.2026) — неиспользуемые аргументы; `ast_grep` (`ast_grep_check.py`, B2) — write-вызовы без `apply:true`; `arch_layers` (`arch_layers_check.py`, B2) — чистота слоёв Hexagonal (Эталон V3 §1).
**Ручные пробы (живой сервер/БД, НЕ в авто-гейтах):** `wiz_check_live.py`, `probe8767.py`, `probe_live_c1.py`, `run_rules_vitrine_c1.py`, `smoke_plm_nav.py` — требуют работающего сервера/локальной модели/БД, запускаются вручную.

## scan\ — сканеры инженерных данных/сервисов

| Программа | Назначение | Безопасность | Creo | Запуск |
|---|---|---|---|---|
| config_audit | аудит путей config.pro | READ-ONLY | нет | `config_audit.bat [путь]` / `python config_audit.py` |
| orphan_scan | чертежи-сироты (базы agent.sqlite+harvest.db, `Z:` search.pro) | READ-ONLY | нет | `orphan_scan.bat "<папка>"` |
| drawing_audit | аудит чертежей PDF | READ-ONLY | нет | `drawing_audit.bat` |
| hol_check | проверка целостности/сборок | READ-ONLY | нет | `hol_check.bat` |
| cmnm_scan | внутренние имена (`#- CMNM`) | READ-ONLY | нет | `cmnm_scan.bat <папка>` |
| db_profile | профиль БД | READ-ONLY (check) | нет | `python db_profile.py [база…]` |
| services_live | живость служб (порт/health/pid) | READ-ONLY | нет | `python services_live.py` |
| creo_reverse_engineering | разбор модели (обратная инженерия) | READ-ONLY | **живой Creo** | `python creo_orchestrator.py` |

## cleanup\ — уборка и архивация (ПРАВЯЩИЕ)

| Программа | Что меняет | Безопасность | Запуск |
|---|---|---|---|
| log_clean | перенос логов старше срока в корзину `_trash_clean` | **ПРАВЯЩИЙ — `--apply`** (delete только явно) | `log_clean.bat [--apply] [--delete]` |
| dup_scan | двойники по sha1 → `_trash_dup` | **ПРАВЯЩИЙ — `--apply`** | `dup_scan.bat <папка> [--apply]` |
| archive_hub | архивация SHA-256 + restore в `PROBA` | **ПРАВЯЩИЙ — restore только в PROBA** | `python hub_daily.py` (планировщик) |

## index\ — поиск и индексация

| Программа | Назначение | Безопасность | Creo | Запуск |
|---|---|---|---|---|
| navigator | поиск по индексу → деталировка → PDF | READ-ONLY | для «живого состава» | `navigator_gui.bat` / `python navigator.py find\|bom\|pdf` |
| skills_index | семантический поиск по дому (вектор через шлюз LLM) | READ-ONLY | нет | `python skills_index.py` |
| ast_code_map | AST-карта классов/функций/сигнатур, граф Callers/Callees+I/O+SQL, реверс-чек сигнатур (`--skeleton`/`--graph`/`--diff-check`); **`--md-graph <repo>`** — граф ссылок по `.md`: References / Referenced by / скиллы-сироты (`Orphans`); **`--pkg-check <dir> [--strict]`** — импорты пакета: `from X import Y` без такого имени, циклы импортов (импорты уровня модуля, DFS), модули-сироты (info; `--strict` → RC1); `--dead-func` — публичные top-level функции без вызовов (advisory, с `--pkg-check`/`--graph`; использованием считается Call и Name-ссылка в Load); живые ссылки на узлы дома (`AUDIT_PROGRAMM/`, `tools/`, `repo/`, `SKILL_*.md` без шаблонов) — advisory WARN; RC 0/1/2 | READ-ONLY | нет | `python ast_code_map.py --skeleton <путь>` · `python ast_code_map.py --md-graph D:\AI\repo` · `python ast_code_map.py --pkg-check <папка> [--strict] [--dead-func]` |

## ruff\ — portable линтер (READ-ONLY)

- `ruff\ruff.exe` — официальный portable-релиз `ruff` для Windows (x86_64-pc-windows-msvc, v0.17.8). **Бинарник (~27 МБ) в git не коммитится** — исключён `.gitignore`; скачивается при развёртывании: `https://github.com/astral-sh/ruff/releases/latest/download/ruff-x86_64-pc-windows-msvc.zip`.
- `ruff\ruff.toml` — домашний конфиг: `F` (Pyflakes), `E722` (голый `except`), `W605` (escape), `B` (bugbear), `BLE` (слепой `except Exception`), `S` (bandit); отключены `E501`/`E402`/`E701`/`E702` и `S101`/`S603`/`S607`; `exclude` старых бэкапов/кешей.
- Чистота в финальной валидации: `F841`=0; `S608` закрыт whitelist-ом таблиц и `_ident()` из `sqlite_master` (остальное — noqa с обоснованием); `S314` (XML) — обоснованный noqa; `B904` — `raise ... from e`.
- `check\ruff_check.py` — обёртка (`_paths.py`, RC 0/1/2): `python ruff_check.py [<папка>]`, по умолчанию `AUDIT_PROGRAMM\check`. `0` — чисто; `1` — есть нарушения; `2` — нет ruff/цели.

## Живые связи (после переноса)
- `.git\hooks\pre-push` → `AUDIT_PROGRAMM\check\bridge_check.py` (локальный хук, вне git).
- `agent\agent_sched.py` → `AUDIT_PROGRAMM\check\skills_check.py`, `AUDIT_PROGRAMM\cleanup\archive_hub\hub_daily.py`.
- `agent\data\programs.json` → `cwd` перенесённых программ = абсолютные пути.

## Правила переноса программы
1. Копировать папку целиком (движок + `.bat` + `tool.json` + `README.md` + `settings\`).
2. Путь к агенту — только абсолютный `D:\AI\tools\agent` (не `parent`, иначе ломается при смене глубины).
3. После переноса — `py_compile`, затем `bridge_check.py` и `skills_check.py`.
4. Логи — `D:\AI\tmp\log\<имя>\`; временное — урна исполнителя (`CULTURE_files.md` §1).

## Единый контракт RC и `_paths.py`
- **`check\_paths.py`** — корни от `Path(__file__)`: `AGENT_DIR`, `PLM_DIR`, `REPO_DIR`, `TMP_DIR`, `TMP_LOG_DIR`, `URN_DIR`, `PROBA_DIR`, `AI_ROOT`, `CHECK_DIR`; общие константы `LOG_NAMES`/`SECRET_RX`/`get_subl_rx()` (ленивый кэш regex `SUBL_RX`, канон `SUBLAYERS` из `plm_logger.py` через AST); хелпер `ensure_agent_on_path()`. Литералы `D:\AI\...` в `check\*.py` запрещены (кроме docstring/комментариев) — только `_paths`.
- **RC 0 / 1 / 2** (все чекеры и раннеры): `0` — чисто/PASS; `1` — найдены дефекты/FAIL; `2` — нечего проверять/ошибка вызова. Анализаторы без RC — отчёт, вердикт ставит ревьювер; авто-гейт в nightly/pre-push — только с честным RC.
- Кодировка вывода: чекеры используют `sys.stdout.reconfigure(encoding="utf-8", errors="replace")` в try/except (не `TextIOWrapper`); WARN о reconfigure идёт в stderr.

<!-- GATES_MATRIX:BEGIN -->
| Класс дефекта | Ловит |
|---|---|
| ImportError / нет атрибута в from X import Y | pkg_plm, pkg_agent, smoke_plm (п.9) |
| Синтаксис / F821 / FAIL / ❌ (strict forbidden) | ruff_f821 (strict forbidden; baseline не прячет FAIL) |
| F401/F841/F811 (гигиена) | ruff_f821 — фон, не блокирует; F841 новых — ruff_f841 (hard с 25.12.2026) |
| F-класс по боевым программам (F401/F821/F841 вне AUDIT) | ruff_f_llm_router, ruff_f_chrome_kilo_bridge, ruff_f_session_manager, ruff_f_agent_settings (--full, legacy; B4 26.12.2026) |
| ARG001 (неиспользуемые аргументы, вне адаптеров/**kw) | ruff_arg001 (--full, hard с 25.12.2026) |
| Мёртвый код (неиспользуемые переменные/импорты) — vulture | vulture (--full, legacy) |
| Сложность/типы (mypy-ошибки, radon-ранг F) | type_complexity (--full, legacy) |
| Dead store / застрявшая old_*/new_* | ast_code_map --dead-vars --strict (advisory, вне гейтов) |
| Живые ссылки на узлы дома (live-refs) | pkg_plm, pkg_agent, self_test |
| Единство версии релиза и кэша витрины (version.json == ?v=V<N>) | bridge_check, ui_check |
| pythonw_io (sys.stderr/stdout.write без guard в *_gui/*_http/*_api) | silent_home, self_test |
| Мёртвый код / публичные функции без вызовов (--dead-func) | pkg_plm, pkg_agent |
| idem_key / атомарная запись class Ж (IDEM_TODO) | bridge_check |
| schema_parity (внешний CRITICAL) | bridge_check |
| Полнота CODE_FILES поставки plm_reader | make_version_json --verify (хук plm_reader; в гейтах не дублируется) |
| Цикл импортов | pkg_plm, pkg_agent |
| Мёртвый модуль/сирота | pkg_plm, pkg_agent |
| Закон Писаря (api in/out) | bridge_check |
| Мосты API/CLI/UI/README/HTTP | bridge_check |
| Дрейф настроек / мёртвый ключ | audit_settings |
| Тихий except (CRITICAL/MINOR) | silent_home, self_test |
| Гейт мёртв (путь/канарейка) | canaries (run_all_gates) |
| Культура файлов / retention | culture_check |
| Журнал/логи: поля, слои, секреты, install_hooks | log_compliance |
| Витрина/JS-баланс | ui_check, ui_probe |
| Сломанный --help движка программы | program_smoke (--full) |
| Запись на Z:/UNC без защиты | z_guard (--fast) |
| Пишущие вызовы api_call/prog_bridge_call без "apply": true (канон, Эталон V3 §5) | ast_grep (--full, legacy; правило write_without_apply.yml, B2) |
| Ядро импортирует адаптеры/gui/web (Hexagonal, Эталон V3 §1) | arch_layers (--full, legacy; контракт engine_purity, B2) |
<!-- GATES_MATRIX:END -->

### Пункт закона `.clinerules` → машинный гейт («правило ↔ механика»)
| Пункт закона / скилла | Гейт |
|---|---|
| §1.5 «есть лучше — скажи и предложи; риск — ПАУЗА» | нет машинного (текст; проверяет ревьювер) |
| §2.8 РАЗВЕДКА: 2 варианта А/Б + ПАУЗА | нет машинного (текст) |
| §3.2 факт = свежая цитата `файл:строка` | частично: `ast_code_map --graph` / `--pkg-check` (адреса), остальное — текст |
| §4.2/§4.10 правка закона и скиллов, мастер ↔ копия | `culture_check` (sha1 копий), `skills_check` (структура скиллов) |
| §4.6 контракт `RC 0/1/2`, реестр утилит | `run_all_gates --fast` |
| §4.9 тихие падения, логи | `silent_home_log_check` (CRITICAL/MINOR) |
| §4.11 единый корень `tmp\`, культура файлов | `culture_check` (адреса, retention 1..365, `REPORT_*/DIAG_*`) |
| §4.12 попутный аудит (обязательная строка) | нет машинного (шаблоны `AUDIT\SKILL_audit_*`), строка проверяется ревьювером |
| §7 Закон №7 «Четыре Моста» | `bridge_check` |
| Закон Писаря (`CORE\SKILL_core_api.md` §2) | `bridge_check` (AST `_rotate_out`/`_purge_stale_in`, `keep_out=200`/`max_age=600`) |
| Реестр настроек ↔ `config.json` | `audit_settings` (`dead_settings` — DEPRECATED-обёртка, не гейт) |
| Переносимость / жёсткие пути | `portable_check` (в `--full` по программам) |
| Витрина / JS-баланс | `ui_check`, `ui_probe` (node + `js_balance`) |
| «Гейт мёртв» (путь/канарейка) | `run_all_gates` CANARIES + `self_test` |

### Зоны путей (`_paths.classify_path` — единый дом)
| Зона | Маркеры |
|---|---|
| `vendor` | `.venv`, `node_modules`, `__pycache__`, `site-packages` |
| `temp` | `PROBA`, `tmp`, `urn`, `.pytest_cache` |
| `archive` | `_disabled`, `_legacy`, `_trash`, `backup`, `backup_*` |
| `tests` | каталоги `tests`/`TEST`, имена `test_*.py`, `TEST_*.py`, `verify_*.py` |
| `dev` | `AUDIT_PROGRAMM`, `tools/agent/dev` |
| `prod` | всё остальное; **не уверен → `prod`** |

Правило RC: `CRITICAL` в `prod`/`dev` — запрещён для baseline; `tests`/`archive` — «понижено» (отчёт, допустим baseline). Используют: `silent_home_log_check` (разбивка + JSON `zones`), `ast_code_map --pkg-check` (`zones.missing`/`zones.orphans`), `run_all_gates` (строка «ЗОНЫ», baseline).
