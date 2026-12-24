# dev — регрессионные тесты и служебные проверки Агента v16 (ревизия ноги 17, 08.12.2026)

Здесь живут только актуальные регрессионные тесты Агента v16 и служебные инструменты дома.
Каждый файл имеет шапку-докстринг: назначение / проверяемый контур / команда запуска / правило изоляции.

## Правило изоляции (единое для всех тестов)
- temp тестов — `D:\AI\PROBA\agent8767\testtmp` (самочистимый, старт+финиш);
- песочницы — `--root`/аргумент (PROBA\skills_test, PROBA\kultura_test): проверка по копии, эталон и отчёт внутри песочницы;
- боевые paths не писались; живой Агент (порт из config.json `panel_port`) и сторож — без команды не трогать;
- вывод проб — в урну `D:\AI\tmp\log\urn\cline\`; инлайн `python -c` запрещён.

## Тесты vitrine и авторизации
| Файл | Проверяемый контур | Запуск | Изоляция |
|---|---|---|---|
| ui_check.py | витрина v16 (app.js, index.html, subprograms.html): баланс JS, опорные элементы, /ui/app.js | `python dev\ui_check.py` | temp testtmp |
| ui_probe.py | JS-синтаксис витрины (node --check или python-баланс), якоря fetch | `python dev\ui_probe.py` | temp testtmp |
| js_balance.py | сканер баланса JS без node (модуль для ui_check) | импортом из ui_check | только чтение |
| probe8767.py | честные статусы П1: 401 (нет/плохой токен), честный 403 не-админа, статика .json, уникальные имена экспорта | `python dev\probe8767.py` | свой сервер на тест-порту 8767; testtmp; артефакты пробы убираются |
| stop_button_check.py | кнопка ■ СТОП: флаг по клиенту, обрыв стрима, /ask_cancel (web/routes_chat), история | `python dev\stop_button_check.py` | фейковая модель, порт 0, журнал — песочница testtmp |
| wiz_check_live.py | экран проверок через контракт реестра: SELF_GET/POST, /api/checks/run (admin), отчёт движком | `cmd /c "python -X utf8 dev\wiz_check_live.py > data\tmp\wiz_check_live.txt 2>&1"` | только чтимые ручки; порт из config.json |

## Гейты
| Файл | Контур | Запуск | Изоляция |
|---|---|---|---|
| run_r2_gates.py / run_r3_gates.py | checks.py + ui_check + ui_probe (близнецы, разница — таймаут) | `python dev\run_r2_gates.py` | отчёт — урна (сохраняется как evidence), testtmp самоочищается |

## Аудиты через ast (только чтение)
| Файл | Контур | Запуск |
|---|---|---|
| audit_settings.py | честный аудит настроек (ast, исполняемый путь vs GUI) | `cmd /c "python -X utf8 dev\audit_settings.py > out 2>&1"` |
| audit_tools.py | params реестра vs сигнатуры fn | `cmd /c "python -X utf8 dev\audit_tools.py > out 2>&1"` |
| dead_settings.py | настройки, которые никто не читает (именной поиск; врёт на динамических) | `python dev\dead_settings.py` |
| io_map.py | карта данных: писатели/читатели хранилищ | `cmd /c "python -X utf8 dev\io_map.py > out 2>&1"` |
| design_check.py | дизайн окон по канону — **живой**: его потребляет checks.py (checks.py:306) | `cmd /c "python -X utf8 dev\design_check.py > data\tmp\design.txt 2>&1"` |
| portable_check.py | переносимость инструмента по контракту tool.json | `python dev\portable_check.py <папка> [--keep]` |
| skills_check.py | шапки скиллов, дубли, crash-файлы; RC 0/1/2 | `python dev\skills_check.py [корень]` |
| culture_check.py | культура дома по фактам диска; RC 0/1 | `python dev\culture_check.py [--root песочница]` |
| study_check.py | работа инструмента конспекта (проба → уборка в урну) | `python dev\study_check.py` |
| test_loop_watch_stress.py | автотест сторожа (петля, hang, архив, авто-эстафета) | `python dev\test_loop_watch_stress.py` (песочница PROBA\stress) |

## Служебные инструменты (не тесты)
- `prog_runner.py` — обёртка запуска движка (зовёт prog_tools.prog_run) — живой, потребитель `prog_tools.py:210`.
- `doctor.py` — ⛔ правит ЖИВОЕ (Z:\PTC CREO-START.bat + GIT_SYNC), только по слову владельца (§4.2).
- `netdiag.ps1`, `GIT_SYNC_ALL.bat` — сетевой диаг и синк репо (netdiag referenced боевым CREO-START.bat через doctor).
- `PLUGINS.md`, `PROGRAM_REGISTRY.md` — исторические карты/реестр (генератор gen_registry.py удалён — таблицы здесь больше не перегенерируются).

## Статус прогона (нога 17, 08.12.2026)
ui_check — ALL GREEN; ui_probe — ALL PASS; probe8767 — T1–T6 OK (включая новый T6 честный 403);
stop_button_check — ВСЁ ЗЕЛЁНОЕ; test_loop_watch_stress — все PASS; dead_settings — 0 мёртвых;
гейты R2/R3 — отчёты в урне; checks.py: провал config_paths (CREO-среда, известное) и до 08.12
был провал window_design (восстановлен design_check.py); skills_check RC=1 (11 прежних нарушений
crash-скиллов — правка скиллов только по слову владельца §4.10), culture_check RC=1 (чужие файлы
в log\reports — прежняя гигиена дома).
