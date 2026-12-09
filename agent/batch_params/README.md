# batch_params — Пакетные параметры и переименование признаков (план, согласие, СТОП)

tool.json v1: class Ж, group Creo, engine plan.py, gui gui.py. Переименования признаков
в папке нет — движок выставляет параметры (ручки feature_rename — вне,
`..\batch_params_tools.py`). Ссылки: SKILL_api.md, CULTURE_files.md.

## Назначение и принцип работы движка
План строится чтением файлов через creo_read (plan.py:31), без Creo (plan.py:4-7);
запись — только с approve, только на копии, через доказанный set_param
(apply.py:5-6,141-150); СТОП — флаг между моделями (apply.py:28,157-162,183-186);
мёртвый CREOSON — честный RC 2 (apply.py:31-48,175-178); щит «активна целевая
модель» — RC 4 (apply.py:80-138,187-196). CLI: --param/--approve/--dry_run
(tool.json:13; plan.py:184-192; apply.py:233-236). API: JSON api\in → api\out
(batch_params_api.py:4-5, каркас).

## Состав файлов
tool.json — карта; plan.py — движок плана (обход .prt/.asm 70-87, вердикты 90-116,
сборка 117-141, вывод md+json 144-181); apply.py — исполнение (согласие, СТОП, щит,
set_param 141-150, save копии 198-203); gui.py — окно ui_common (таблица 52-65,
API-поток 198-204); batch_params_api.py — каркас (транспорт 125-153, ротор 202-212,
чистка 214-227); batch_params_api_adapter.py — реестр команд (178-199);
plan.bat, apply.bat, batch_params_gui.bat — пуски; settings\settings.json;
api\in|out — транспорт (gitignore).

## Ключи settings\settings.json
Факт: файл содержит один ключ `root`.

| Ключ | Тип (tool.json) | По умолчанию (факт) | На что влияет |
|---|---|---|---|
| root | path | tool.json:16 = `Z:\PTC\...\Библиотека_стандартных_изделий` (плановый дефолт кода plan.py:49-50,75) | статус adapter.py:76-77; план adapter.py:112; запись ключа adapter.py:90-104; поле окна gui.py:53-54 |
| param | string | tool.json:18 `GROUP=std`; в settings.json — нет; дефолт окна `GROUP=std;МАССА=0.1` (gui.py:56) | только CLI --param (plan.py:188-189) и поле окна (gui.py:86); из настроек не читается |

## Команды API и CLI (группы A–E)
Правило: read=False ⇒ write, нужен `"apply": true` (каркас:81-85,169-171); ping/schema —
ручки exec каркаса (160-165). Фактически зарегистрировано:
- A_жизнь: ping, schema, status — read (каркас:163,160; adapter.py:74-77,181)
- B_настройки: settings_get read (81-82,182); settings_set **write** (85-104,183-184); spec/view/reset/export — нет
- C_база_локальная: db_info…db_doctor — заглушка честного отказа `_h_db_no` (175-176,192-198), БД в папке нет; write-пометка на export/backup/doctor
- D_логи: log_list (143-153,189), log_tail (156-171,190-191); window_state — нет
- E_операции: plan read (108-123,185-186), apply **write** (127-139,187-188); run/preview/execute — нет
- CLI-ручки: plan.bat (plan.py:184-192), apply.bat (apply.py:233-247), gui.bat.
- RC: 0 проба/применено, 1 часть не вышла (apply.py:208), 2 CREOSON мёртв/план пуст (163-164,175-178), 3 нет согласия (169-171), 4 щит модели (194-196; tool.json:27 не перечисляет).

## Живые примеры вызова через ctl.py
`python D:\AI\tools\agent\ctl.py sub <cmd> batch_params <json>`; sub допускает только
status|list|settings|db|logs|export|run (ctl.py:349-383):
- `sub settings batch_params` — работает (registry.py:88,290-305: читает settings.json)
- `sub logs batch_params` — работает при журнале api\out\_api_journal.log, иначе 404 (registry.py:90,318-326)
- `sub db batch_params` — честный 404 «локальной БД нет» (registry.py:89,306-314)
- `sub export batch_params '{"mode":"settings","by":"leg18"}'` — работает (registry.py:141,365-394); пустое тело — UR-012 (331-333)
- E через ctl.py не проходит: apply нет в списке sub (ctl.py:383); `sub run` кладёт литерал cmd=`run` (registry.py:350), которого адаптер не знает → «неизвестная команда» (каркас:168). Фактический путь E — прямой транспорт при живом API-потоке окна (gui.py:198-204): `api\in\c000001.json` = `{"cmd":"plan","params":["GROUP=std"],"save":true}` → ответ `api\out\c000001.json`; write: `{"cmd":"apply","params":["GROUP=std"],"apply":true,"dry_run":true}`.
