# rules — Правила дома: редактор (текст + форма)

## Назначение и принцип работы движка
Класс Р (tool.json:5,8): правила — данные; один файл дома `data\rules.json` для агента/окна/консоли (исключение, 4 план §5.3 — engine:33-36); счётчик: правил 10, критериев 11, включено 9. Движок `..\rules_engine.py` (вне папки — adapter:48-53): вендор `repo\B&W\13_ДВИЖОК_ПРАВИЛ.md` — правило·цель·критерий, конъюнкция (:205), схема 1 (:54), 9 операций (:56-57), 7 типов (:58-59), текст IF…THEN (:232-240). Окно gui.py: вкладки Текст/Форма/Критерий/О файле (:74), порядок важен (:249-259). Транспорт rules_api.py: `api\in|out`, опрос (:108-122), `.busy` (:138-141), `.bad` (:147), keep_out 200 (:202-212), write с `"apply": true` (:169-171). rule_import.py: rule.xml, без `--apply` — отчёт (:158-161), импорт выключен (:90).

## Состав файлов
| Файл | Роль |
|---|---|
| tool.json | контракт, `cli: []` (:13) |
| ..\rules_engine.py | движок, validate перед записью (:128-130) |
| gui.py | окно (ui_common), API-поток (:293-296) |
| rules_api.py | каркас: транспорт, `add()` (:81-85), ping/schema (:160-165) |
| rules_api_adapter.py | адаптер, 16 команд (:180-203) |
| rule_import.py | импорт вендора, отчёт (:111-142) |
| rules_gui.bat | запуск pythonw (:5) |
| settings\settings.json | настройки (:2-3) |
| .gitignore | gui_settings.json (:2), api/in|out (:6-7) |
| api\in, api\out | транспорт, journal 7800 Б |

## Ключи settings\settings.json
| Ключ | Тип tool.json | По умолчанию | На что влияет |
|---|---|---|---|
| rules_file | path (:22-25) | `data\rules.json` (:18) | путь файла правил: `rules_file()` (:42-48), fallback (:36) |
| report_dir | str (:27-31, дубль :33-37) | `D:\AI\tmp\log\reports` | отчёт импорта (:36-42), движок не читает |

## Команды API и CLI (группы A–E)
16 зарегистрированных (adapter:183-202) + встроенные. [W] — с `"apply": true` (rules_api.py:169-171).
- A_жизнь: `status` (:183), встроенные `ping` (rules_api.py:163-165), `schema` (:160-162). Hit сборщика `schema`→gui.py:31 — данные, не ручка.
- B_настройки: `settings_get` (:184), `settings_set` [W] (:185), spec/view/reset — нет, export — реестр (:141,:365-399).
- C_база: `db_info`–`db_doctor` (:196-202, [W] :200-202) — честный отказ `_h_db_no` (:177-178).
- D_логи: `log_list` (:193), `log_tail` (:194) — читают `HERE\log` (:68-69), папки нет; window_state — нет.
- E_операции: `rules_get` (:187), `rules_stats` (:188), `rules_text` (:189, `preview`/`full` — параметры :129-130), `rules_check` (:191), `apply` (:171) — флаг; run/execute — нет.
- CLI: `python rule_import.py <rule.xml> [--apply]` (:145-149) против `cli: []` (:13).

## Живые примеры через ctl.py
Подкоманды моста (ctl.py:396), достижимое:
```
python D:\AI\tools\agent\ctl.py sub status rules        # карточки (ctl.py:371-374)
python D:\AI\tools\agent\ctl.py sub settings rules      # settings.json (registry.py:290-305)
python D:\AI\tools\agent\ctl.py sub logs rules          # journal есть (ctl.py:379, registry.py:318-326)
python D:\AI\tools\agent\ctl.py sub db rules            # честный 404 (registry.py:306-314)
python D:\AI\tools\agent\ctl.py sub export rules '{"mode":"settings","by":"leg18"}'  # (:141,:365-399)
```
`sub run rules` — нет: мост пишет `cmd:"run"` (registry.py:350), ручки нет (rules_api.py:166-168); команды движка — только транспортом `api\in` при живом окне (gui.py:293-296).

## Костыли
- Стоп-лист ОПРОВЕРГНУТ: движок читает настройки — engine:43 `sp = AGENT / "rules" / "settings" / "settings.json"`, :45 `.get("rules_file")`.
- gui.py нет `import time` (:10-12), использован :142,:165 → NameError в `run()`.
- `HERE\log` отсутствует (adapter:68-69).
- `settings_set` без проверки типа (adapter:93).
- tool.json дубль `report_dir` (:33-37); `cli: []` (:13) против CLI (:145-149); `facts.py` (gui.py:145) вне deps (:44-47).
- .gitignore:2 `gui_settings.json` — сирота; rule_import.py:42 жёсткий `D:\AI` против паспорта Р (rules_api.py:12).

## UPGRADE
adapter:4 (8→16); tool.json :33-37; gui.py :10-12; adapter :93; registry.py:350 `cmd:"run"` против execute (системное); сборщик rules_gui.bat 159 Б против 192 Б.
