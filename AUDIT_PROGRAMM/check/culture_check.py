# -*- coding: utf-8 -*-
r"""КУЛЬТУРА ДОМА: проверка адресов файлов (24.09.2026).

Сбывшийся кандидат `culture_check` из конспекта «Культура дома»: правила —
`D:\AI\repo\CORE\CULTURE_files.md`, канон — `.clinerules` (абзац «ОТЧЁТЫ И ЛОГИ»).
Проверяем ФАКТЫ на диске, а не текст правил: отчёты — в отчётах, логи — в логах,
временное — в урне, конспекты — в памяти дома под гитом, обе копии правил совпадают.

Зов: python dev\culture_check.py                 (код возврата 0 = чисто, 1 = есть нарушения)
     python dev\culture_check.py --root D:\AI\PROBA\kultura_test
Команда запуска: python dev\culture_check.py
Изоляция: песочница `--root` (напр. PROBA\kultura_test) — проверка по копии, baseline и отчёт
внутри песочницы; без аргумента — чтение боевого дома + автоочистка стухшего
`diag_report.lock` (мёртвый PID; живой lock и чужие файлы не трогаются).
"""
import hashlib
from _paths import AI_ROOT
import sys
import time

_t0 = time.time()
from pathlib import Path

try:      # консоль Windows (cp1251/cp866) роняет вывод с эмодзи — урок краха 24.09.2026
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception as e:
    print("WARN: stdout reconfigure: %s" % e, file=sys.stderr)

# 03.10.2026: `--root` — песочница. По умолчанию боевой дом, но проверку можно целиком
# увести на копию: правки и «сломанные» образцы проверяются без риска для дома.
_args = [a for a in sys.argv[1:] if not a.startswith("-")]
ROOT = Path(_args[0]) if _args else AI_ROOT
IN_SANDBOX = ROOT != AI_ROOT
LOG = ROOT / "tmp" / "log"
URN = LOG / "urn"
REPORTS = LOG / "reports"
REPO = ROOT / "repo"
STUDY = ROOT / "ИЗУЧИТЬ"
BAD, WARN = [], []
if IN_SANDBOX:
    print("ПЕСОЧНИЦА: %s (боевой дом не читается и не пишется)\n" % ROOT)


def bad(msg):
    BAD.append(msg); print("❌ " + msg)


def warn(msg):
    WARN.append(msg); print("⚠ " + msg)


def ok(msg):
    print("✅ " + msg)


def files_under(d):
    return [f for f in d.rglob("*") if f.is_file()] if d.exists() else []


def _pid_alive(pid):
    """Живой ли PID (Windows OpenProcess). Не смогли проверить -> считаем живым."""
    try:
        import ctypes
        h = ctypes.windll.kernel32.OpenProcess(0x1000, False, int(pid))
        if not h:
            return False
        ctypes.windll.kernel32.CloseHandle(h)
        return True
    except Exception:                          # noqa: BLE001 — чужая ОС/сбой ctypes: не трогаем lock
        return True


def _reap_stale_lock():
    """diag_report.lock в корне log: если PID мёртв — автоудалить (warn, не роняя pre-push)."""
    lock = LOG / "diag_report.lock"
    if not lock.is_file():
        return
    try:
        txt = lock.read_text(encoding="ascii", errors="replace").strip()
    except OSError:
        return
    pid = int(txt) if txt.isdigit() else 0
    if pid:
        stale = not _pid_alive(pid)
    else:                                      # пустой/битый: только «старый» (не гонка записи)
        try:
            stale = (time.time() - lock.stat().st_mtime) > 300
        except OSError:
            stale = False
    if not stale:
        return
    try:
        lock.unlink()
        warn("diag_report.lock: стухший (pid=%s мёртв) — удалён" % (pid or "?"))
    except OSError as e:
        warn("diag_report.lock: стухший, но не удалён (%s)" % e)


# --- 1. отчёты: файлы прямо в reports — только REPORT_* / DIAG_* (CULTURE_files §1) -----------
others = [f.name for f in REPORTS.glob("*") if f.is_file()
          and not f.name.startswith(("REPORT_", "DIAG_"))]
if others:
    bad("reports: чужих файлов %d (там REPORT_<задача>_<исполнитель>_<дата>.md и DIAG_<...>): %s"
        % (len(others), ", ".join(others[:6])))
else:
    ok("reports: только отчёты REPORT_*/DIAG_* (пакеты в подпапках разрешены)")

# --- 2. корень log: только retention.json ---------------------------------------------------
loose = [f.name for f in LOG.glob("*") if f.is_file()
         and f.name not in ("retention.json", "diag_report.lock")]   # SKILL §2: замок diag_report — сервисный в корне
if loose:
    bad("корень log: лишние файлы %s (логи живут в log\\<программа>\\)" % ", ".join(loose[:6]))

# --- 2b. diag_report.lock: автоочистка стухшего замка по мёртвому PID ------------------------
_reap_stale_lock()
if not loose:
    ok("корень log: чисто (retention.json + сервисный diag_report.lock)")

# --- 3. урна: в корне urn — только папки исполнителей ---------------------------------------
loose_urn = [f.name for f in URN.glob("*") if f.is_file()]
if loose_urn:
    bad("urn: файлы в корне урны %s (им место в tmp\\log\\urn\\<исполнитель>\\ — перенести артефакты туда)" % ", ".join(loose_urn[:6]))
else:
    ok("urn: в корне только папки исполнителей")

# --- 4. урна: пустых папок быть не должно ---------------------------------------------------
empty_urn = ([d.name for d in URN.iterdir() if d.is_dir() and not any(d.iterdir())]
             if URN.is_dir() else [])
if empty_urn:
    warn("urn: пустые папки исполнителей %s (создаются сами при первой записи — можно убрать)"
         % ", ".join(empty_urn))
else:
    ok("urn: пустых папок нет")

# --- 5. временное вне урны ------------------------------------------------------------------
FORBIDDEN = [ROOT / "tmp_find", ROOT / "test_purge", ROOT / "data" / "tmp", ROOT / "tools" / "agent" / "tmp"]
found = []
for d in FORBIDDEN:
    n = len(files_under(d))
    if n:
        found.append("%s (%d)" % (d, n))
if found:
    bad("временное вне урны: %s — место ему в log\\urn\\<исполнитель>\\" % "; ".join(found))
else:
    ok("временное вне урны не найдено")

# PROBA — защищённая песочница (CORE\CULTURE_files.md §1): пробы/выводы внутри законны, не нарушение.
ok("PROBA: защищённая песочница (CULTURE §1) — пробы внутри законны, не проверяется")

# --- 6. конспекты живут в памяти дома (repo\ИЗУЧЕНО), а не в ИЗУЧИТЬ (тот вне гита) ----------
legacy = [d.name for d in STUDY.iterdir() if d.is_dir() and (d / "STUDY_NOTES.md").exists()] \
    if STUDY.is_dir() else []
if legacy:
    bad("конспекты вне памяти дома: %s — перенести в repo\\ИЗУЧЕНО\\<тема>\\" % ", ".join(legacy))
else:
    ok("конспектов в ИЗУЧИТЬ нет (память дома — repo\\ИЗУЧЕНО)")

notes = [d for d in (REPO / "ИЗУЧЕНО").iterdir() if d.is_dir() and (d / "STUDY_NOTES.md").exists()] \
    if (REPO / "ИЗУЧЕНО").is_dir() else []
if notes:
    ok("конспектов в repo\\ИЗУЧЕНО: %d (%s)" % (len(notes), ", ".join(d.name for d in notes)))
else:
    warn("в repo\\ИЗУЧЕНО конспектов пока нет — начни study_start")

# --- 7. обе копии .clinerules обязаны совпадать ---------------------------------------------
a, b = ROOT / ".clinerules", REPO / ".clinerules"
if not (a.is_file() and b.is_file()):
    bad(".clinerules: нет одной из копий (%s / %s)" % (a, b))
else:
    try:
        ha = hashlib.sha256(a.read_bytes()).hexdigest()
        hb = hashlib.sha256(b.read_bytes()).hexdigest()
        if ha != hb:
            time.sleep(0.6)                      # 3-строчный retry против гонки автосейва git_sync
            ha = hashlib.sha256(a.read_bytes()).hexdigest()
            hb = hashlib.sha256(b.read_bytes()).hexdigest()
            if ha != hb:
                bad(".clinerules: копии в корне и в repo РАЗОШЛИСЬ — синхронизировать")
            else:
                ok(".clinerules: копии совпали после retry (гонка git_sync)")
        else:
            ok(".clinerules: копии в корне и в repo совпадают")
    except OSError as e:
        bad(".clinerules: не читаются (%s)" % e)

# --- 8. retention.json: ключи только для существующих папок log ------------------------------
import json  # noqa: E402

try:
    ret = json.loads((LOG / "retention.json").read_text(encoding="utf-8-sig"))   # 03.10.2026: был utf-8 —
        # в файле BOM, проверка падала с «Unexpected UTF-8 BOM» и не видела остальные нарушения
    dirs = {d.name for d in LOG.iterdir() if d.is_dir()}
    dead = [k for k in ret if k not in dirs and k != "root"]
    if dead:
        bad("retention.json: ключи без папки — %s (срок ни за чем не следит)" % ", ".join(dead))
    else:
        ok("retention.json: сроки только для существующих каталогов")
    bad_range = [k for k, v in ret.items() if not isinstance(v, int) or not (1 <= v <= 365)]
    if bad_range:
        bad("retention.json: срок вне 1..365 — %s" % ", ".join(bad_range))
    else:
        ok("retention.json: все сроки в диапазоне 1..365")
except Exception as e:
    bad("retention.json: не читается (%s)" % e)

# --- 9. data\backup: пустых папок быть не должно ---------------------------------------------
bk = ROOT / "data" / "backup"
empty_bk = [d.name for d in bk.iterdir() if d.is_dir() and not any(d.iterdir())] if bk.is_dir() else []
if empty_bk:
    bad("data\\backup: пустые папки %s" % ", ".join(empty_bk[:6]))
else:
    ok("data\\backup: пустых папок нет")

# --- 10. правила и указатели на месте --------------------------------------------------------
for p in (REPO / "CORE" / "CULTURE_files.md", REPO / "ИЗУЧЕНО" / "README.md",
          REPO / "crash" / "SKILL_crash_constitution.md",
          ROOT / "tools" / "AUDIT_PROGRAMM" / "cleanup" / "log_clean" / "engine.py"):
    if not p.exists():
        bad("нет файла правил: %s" % p)
if not [1 for p in (REPO / "CORE" / "CULTURE_files.md", REPO / "ИЗУЧЕНО" / "README.md")
        if not p.exists()]:
    ok("правила и указатели на месте (карта, ИЗУЧЕНО, конституция крахов, движок уборки)")

# --- 11. §11 кодировки: .py/.md/.json/.html без UTF-8 BOM и U+FEFF в теле; .bat без NUL ------
AUDIT = ROOT / "tools" / "AUDIT_PROGRAMM"
AGENT_DIR = ROOT / "tools" / "agent"
SKIP_PARTS = ("__pycache__", "backup", "_disabled", "vendor", "_trash")
enc_bad, feff_bad = [], []
for base in (AUDIT, AGENT_DIR):
    if not base.exists():
        continue
    for f in (list(base.rglob("*.py")) + list(base.rglob("*.json"))
              + list(base.rglob("*.md")) + list(base.rglob("*.bat"))
              + list(base.rglob("*.html"))):
        if any(p in SKIP_PARTS or p.startswith(".") for p in f.parts):
            continue
        try:
            raw = f.read_bytes()
        except OSError:
            continue
        suffix = f.suffix.lower()
        if suffix in (".py", ".json", ".md", ".html") and raw.startswith(b"\xef\xbb\xbf"):
            enc_bad.append("%s (BOM)" % f.name)
        elif suffix == ".bat" and b"\x00" in raw:
            enc_bad.append("%s (NUL)" % f.name)
        if suffix in (".py", ".md", ".json", ".html"):
            # U+FEFF в ТЕЛЕ (не только BOM в начале): ломает ast.parse у читателей utf-8.
            body = raw[3:] if raw.startswith(b"\xef\xbb\xbf") else raw
            for ln, line in enumerate(body.decode("utf-8", errors="replace").splitlines(), 1):
                if "\ufeff" in line:
                    feff_bad.append("%s:%d" % (f.relative_to(ROOT), ln))
if enc_bad:
    warn("§11 кодировки: %d файл(ов), не UTF-8 — %s" % (len(enc_bad), ", ".join(enc_bad[:6])))
else:
    ok("§11 кодировки: .py/.md/.json/.html без BOM, .bat без NUL")
if feff_bad:
    bad("§11 U+FEFF в теле файла: %d — %s" % (len(feff_bad), ", ".join(feff_bad[:6])))
else:
    ok("§11 U+FEFF в теле .py/.md/.json/.html не найден")

print("")
print("ИТОГ: нарушений %d, предупреждений %d" % (len(BAD), len(WARN)))
print("КУЛЬТУРА: " + ("ЧИСТО" if not BAD else "ЕСТЬ НАРУШЕНИЯ — см. ❌ выше"))
print("TIME culture_check %.2fs" % (time.time() - _t0), file=sys.stderr)
sys.exit(1 if BAD else 0)

