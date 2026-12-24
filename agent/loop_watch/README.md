# loop_watch — сторож петель ног (актуально на 09.12.2026)

Внешний наблюдатель: читает историю сессий **сбоку** и сигналит, когда нога зациклилась.
Модель свою петлю в моменте не видит — сторож видит последовательность и ловит повтор.
Только стандартная библиотека Python, зависимостей нет.

## Файлы

| Файл | Назначение |
|---|---|
| `loop_watch.py` | сам сторож (два контура: Cline + Kilo) |
| `loop_watch_hide.bat` | фоновый запуск через `pythonw` (без окна) |
| `loop_watch.bat` | ручной запуск в видимом окне (цикл) |
| `loop_watch_once.bat` | разовая проверка Cline-контура |
| `loop_watch_test.py` | изолированные фикстуры Cline-контура (`--no-lock`, свой BASE) |
| `..\dev\test_loop_watch_stress.py` | стресс-тест Kilo-контура в песочнице `D:\AI\PROBA\stress`, `DRY_RUN` |

## Запуск и автозапуск

- **Автозапуск вместе с домом (09.12.2026):** `ctl.py up` вызывает `start_loop_watch()` →
  `loop_watch_hide.bat` → `pythonw loop_watch.py`. `AI_START.bat` (`ctl.py up --browser`) наследует это.
- **Дубли не плодятся:** встроенный `acquire_lock` (lock `D:\AI\tmp\log\urn\cline\loop_watch.lock`,
  сверка PID + имени процесса); второй экземпляр выходит с сообщением.
- Ручные входы: `python loop_watch.py` (цикл, `POLL_SEC=4`), `--once`, `--session <id>`.

## Два контура

1. **Cline** — `%USERPROFILE%\.cline\data\sessions\` (новейшая сессия) и
   `%USERPROFILE%\.cline\data\logs\code.log`.
2. **Kilo Code** — `C:\Users\User\.local\share\kilo\kilo.db` строго `mode=ro`:
   - `parent_id IS NULL` — до 8 последних главных сессий: % окна по последнему `step-finish`
     (`tokens.input + tokens.cache.read`, `limit.context`) **и детекция петель по `part`**;
   - субагенты — вердикт `loop` / `hang` / `completed` по `part` (`sub_verdict`).

## Что ловит

| `kind` | условие | порог |
|---|---|---|
| `tool-loop` | один и тот же `инструмент+input` упал ≥2 раз | `THRESHOLD=2` |
| `error-loop` | ≥3 падения с одинаковой подписью ошибки | `ERR_SIG_THRESHOLD=3` |
| `fail-loop` | ≥3 любых провала в окне | `FAIL_THRESHOLD=3` |
| `cycle-loop` | качели `A-B-A-B` (только Cline-контур) | `CYCLE_PAIRS=2` |
| `text-loop` | одинаковый текст (≥20 симв.) повторён 3 раза | `TXT_REPEAT=3`, `TXT_WINDOW=6` |
| `aborted` | обрыв хода (`code.log` `aborted`; Kilo: `step-finish reason=aborted` / tool error `aborted`) | — |
| `edit-miss`, `edit-big`, `plan-loop`, `migration`, `path-guess`, `buffer`, `context-death` | признаки из крах-скиллов (Cline-контур) | `PATTERNS` |
| `--stall` (выкл.) | сессия не растёт, бэкенд жив | `STALL_SEC=110` |
| `--spike` (выкл.) | файл сессии вырос за тик | `SPIKE_BYTES=65536` |

Окно наблюдения — последние `WINDOW=12` вызовов; крупные чтения со словом «error» ложных
срабатываний не дают (`ERR_MAX_LEN=4000`, структурная проверка `is_error_result`).

## Куда и как пишет

- `D:\AI\tmp\log\urn\cline\LOOP_ALERT.txt` — по строке на сигнал Cline-контура (с датой).
- `D:\AI\tmp\log\urn\cline\loop_watch_stats.json` — счётчики `hits` / `by_session` / `seen` (дедуп).
- `D:\AI\INBOX.md` — инъекция для модели (append; при >2048 B перезапись):
  - Cline-петли: `КРАХ — признак <kind> (повторов N). Крах-скилл: <...>`;
  - окно Kilo: `[ОКНО <pct>% | Задача: ... | dir: ... | downshift|СТОП]`;
  - петля главной Kilo-сессии (09.12.2026): `[ПЕТЛЯ KILO | Задача: ... | dir: ... | kind=<kind> (повторов N)]`;
  - субагент: `[ПЕТЛЯ СУБАГЕНТА | Родитель: ... | Задача: ... | loop|hang]`.
- Антиспам: `COOLDOWN_SEC=300` на повтор того же сигнала; дедуп по state.
- Retention: `D:\AI\tmp\log\retention.json` → ключ `urn` (14 дней), чистка при старте и после записи,
  потолок `MAX_ALERT_BYTES=1 МБ`.

## Автоэстафета (по умолчанию ВЫКЛ)

Включается флагом `--autohandover` или `enabled: true` в
`D:\AI\tools\agent\loop_watch\autohandover.json` (там же `cli`/`workspace`). `--dry-run` печатает
план без запуска. Журнал — `D:\AI\tmp\log\urn\cline\loop_watch_handover.json`.

## Тесты

```
python -m py_compile loop_watch.py                      # workdir D:\AI\tools\agent\loop_watch
python -X utf8 loop_watch\loop_watch_test.py            # Cline-фикстуры
python -X utf8 dev\test_loop_watch_stress.py            # Kilo-контур, PROBA\stress, DRY_RUN
```

## Чего сторож НЕ делает

- не останавливает ногу (только сигналит) и не правит сессии;
- не ловит смысловую петлю без повторов;
- `cycle-loop` пока только для Cline-контура;
- API у программы нет.
