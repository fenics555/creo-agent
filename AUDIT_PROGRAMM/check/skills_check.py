# -*- coding: utf-8 -*-
r"""skills_check.py — регрессионный тест шапок скиллов дома.

Назначение: проверка скиллов — шапки `name:`/`description:`, дубли имён, файлы `repo\crash`;
сверка с эталоном `tmp\log\reports\skills_check\skills_check_baseline.txt` (показывает NEW и закрытые).
Проверяемый контур: repo\crash, repo\SKILLS\SKILL_*, repo\Prog\SKILL_*, эталон.
Команда запуска: python dev\skills_check.py [корень дома]
  (RC 0 чисто · 1 нарушения или NEW · 2 нечего проверять — было 03.10.2026)
Изоляция: без аргумента — только чтение боевого; ПЕСОЧНИЦА: проверка целиком по копии
(напр. PROBA\skills_test), эталон и отчёт создаются внутри песочницы; боевое дерево
`D:\AI\repo` (цель = REPO_DIR) песочницей не считается: эталон и отчёт пишутся в
`tmp\log\reports\skills_check\` (пакет — подпапка разрешена §1), боевое дерево не создаёт
и не меняет файлов.
"""

# 03.10.2026: консоль больше не ломает кириллицу (было `\u041e\u0428\u0418\u0411\u041a\u0410`
# вместо слова «ОШИБКА»), код возврата стал 0 чисто / 1 нарушения / 2 нечего проверять
# (постоянный 0 не позволял отличить «нарушений нет» от «нарушений 13»),
# добавлен режим ПЕСОЧНИЦЫ: `python skills_check.py <корень дома>` — проверка идёт
# по копии (repo\crash, repo\SKILLS\SKILL_*, repo\Prog\SKILL_*, эталон и отчёт — внутри песочницы).
# 25.12.2026: SKILL_*.md собираются os.walk по каждому ROOT (корни вложены — дедуп),
# RC учитывает NEW из delta; резолв ссылок в песочнице — через REPO_BASE;
# голый `§N` в индексном файле (таблица) не считается битой локальной ссылкой.
import os
from pathlib import Path
from _paths import AI_ROOT, REPO_DIR, SKILLS_CHECK_DIR
import re
import sys
import time

t0 = time.time()
SANDBOX = None
for _a in sys.argv[1:]:
    if not _a.startswith("-"):
        SANDBOX = _a
        break

try:                                    # Windows-консоль cp1251: печатаем UTF-8, но без жёсткого краша
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
except Exception as e:  # noqa: BLE001 — консоль cp1251 не должна ронять вывод
    print("WARN: stdout reconfigure: %s" % e, file=sys.stderr)

REPORTS_DIR = str(SKILLS_CHECK_DIR)   # пакет в подпапке reports (путь — единый из _paths; culture_check §1: в reports прямо — только REPORT_*/DIAG_*)
LIVE = not SANDBOX or Path(SANDBOX).resolve() == REPO_DIR
if SANDBOX and not LIVE:   # песочница-копия: и проверяем, и пишем (эталон/отчёт) ТОЛЬКО внутри копии
    BASELINE = os.path.join(SANDBOX, "baseline.txt")
    REPORT = os.path.join(SANDBOX, "skills_check_report.txt")
else:                      # боевое дерево: эталон и отчёт — tmp\log\reports\ (CULTURE §1), дерево не пачкается
    BASELINE = os.path.join(REPORTS_DIR, "skills_check_baseline.txt")
    REPORT = os.path.join(REPORTS_DIR, "skills_check_report.txt")
if SANDBOX:
    CRASH = os.path.join(SANDBOX, "repo", "crash")
    ROOTS = [os.path.join(SANDBOX, "repo"), os.path.join(SANDBOX, "repo", "SKILLS"), os.path.join(SANDBOX, "repo", "CORE"), os.path.join(SANDBOX, "repo", "Prog")]
else:
    CRASH = str(REPO_DIR / "crash")
    ROOTS = [str(REPO_DIR), str(REPO_DIR / "SKILLS"), str(REPO_DIR / "CORE"), str(REPO_DIR / "Prog")]
PTR = "\u044d\u0442\u043e\u0442 \u0444\u0430\u0439\u043b \u2014 \u0443\u043a\u0430\u0437\u0430\u0442\u0435\u043b\u044c"
ERRF = "\u041e\u0428\u0418\u0411\u041a\u0410"
NAMERX = re.compile(r"^\s*#?\s*name:\s*([\w\-]+)", re.M)
HEAD_LINES = 40   # шапка — это НАЧАЛО файла: у сборников (SKILL_CHARGE*) ниже вшиты тела
                  # чужих скиллов со своими name:, и поиск по всему файлу давал ложный «mismatch»
STAGE = {"SKILL_crash_constitution.md", "SKILL_crash_index.md"}   # документы темы, а не экземпляры болезни
# 25.12.2026 (слово владельца): скилл внешнего архитектора Gemini читается владельцем
# целиком в отдельном окне — порог oversize 10 КБ (для локальных моделей) на него не действует
OVERSIZE_EXEMPT = {"SKILL_ide_gemini_architect.md"}


def head(t):
    return "\n".join(t.splitlines()[:HEAD_LINES])


def canon(s):
    # canon: дефис и подчёркивание в именах эквивалентны; переименование файла ради
    # прохождения проверки = нарушение, цитаты дома старше проверки (решение 22.09)
    return s.replace("-", "_")
ERRRX = re.compile(r"^\s*#*\s*" + ERRF + r"\s*[(:]", re.M)   # 03.10.2026: было без `#*` —
# файл `crash_path-guessed-by-analogy.md` с блоком `## ОШИБКА (дословно…)` попадал в violations,
# хотя блок есть: проверка ругалась на ЛИЧНОСТЬ оформления, а не на содержание


def read(p):
    # utf-8-sig: BOM в начале файла не должен прятать шапку name: (находка ноги 3)
    with open(p, "r", encoding="utf-8-sig", errors="replace") as f:
        return f.read()


def walk_md(root, only_skill=True):
    # 25.12.2026: рекурсивный сбор .md по корню (roots вложены — дедуп вызывающим);
    # пропускаем __pycache__, backup*, скрытые; сортировка детерминированная
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames
                             if d != "__pycache__" and not d.lower().startswith("backup")
                             and not d.startswith("."))
        for fn in sorted(filenames):
            if fn.endswith(".md") and (not only_skill or fn.startswith("SKILL_")):
                out.append(os.path.normpath(os.path.join(dirpath, fn)))
    return out


def label_of(p):
    # метка как раньше — самый конкретный ROOT-предок; вне ROOT — первый сегмент под REPO_BASE
    pn = os.path.normpath(p)
    best = ""
    for r in ROOTS:
        rp = os.path.normpath(r)
        if pn.startswith(rp + os.sep) and len(rp) > len(best):
            best = rp
    if best:
        return os.path.basename(best) or "repo"
    return os.path.relpath(pn, REPO_BASE).split(os.sep)[0] or "repo"


def is_index(fn):
    # индекс/сборник: голый `§N` здесь — строка таблицы-навигации, не ссылка на раздел файла
    return "index" in fn.lower() or fn.startswith("SKILL_CHARGE")


def line_at(t, pos):
    s = t.rfind("\n", 0, pos) + 1
    e = t.find("\n", pos)
    return t[s:e if e != -1 else len(t)]


violations = []
notes = []

if os.path.isdir(CRASH):
    for p in walk_md(CRASH, only_skill=False):
        fn = os.path.basename(p)
        t = read(p)
        # 22.09 decision: a one-line pointer inside crash\ is waived from the name rule
        if PTR in t and len([l for l in t.split("\n") if l.strip()]) <= 1:
            notes.append("%s: pointer, name check waived (decision 22.09)" % fn)
            continue
        exp = fn.replace("SKILL_", "").replace(".md", "")
        m = NAMERX.search(head(t))
        # КАНОН КРАХ-СКИЛЛА (09.12.2026, Волна 2): шаблон имени файла SKILL_crash_<симптом>.md;
        # поле name: допускается как «crash_<симптом>», так и «<симптом>» (без префикса crash_).
        if not m:
            notes.append("%s: crash skill, no name header (crash-template)" % fn)
        else:
            ok = {canon(exp)}
            if exp.startswith("crash_"):
                ok.add(canon(exp[6:]))
            if canon(m.group(1)) not in ok:
                violations.append("%s: name mismatch (found %s, expected %s)" % (fn, m.group(1), exp))
        if fn in STAGE:
            # конституция крахов и индекс — документы темы (навигация и рамки), полей болезни не имеют
            continue
        # по крах-шаблону поля executor/ОШИБКА — рекомендательные (в заметки, не в нарушения)
        if "executor:" not in t:
            notes.append("%s: crash-template: no executor field" % fn)
        if not ERRRX.search(t):
            notes.append("%s: crash-template: no %s block" % (fn, ERRF))

# root and Prog: outside crash\ only the name header is checked, and only when it exists;
# 25.12.2026: файлы из crash\ уже обработаны крах-проходом — здесь их не повторяем
LINKRX = re.compile(r"[A-Za-zА-Яа-я0-9_\\/.<>\-]+SKILL_[A-Za-z0-9_\-]+\.md")
HEADNUMRX = re.compile(r"^(?:==\s*(\d+)\.|#{1,3}\s*(\d+)\.)", re.M)
OLDLOGRX = re.compile(r"D:\\AI\\log\\")
REPO_BASE = os.path.join(SANDBOX, "repo") if SANDBOX else str(REPO_DIR)
REPO_CORE_PROG = [REPO_BASE] + [os.path.join(REPO_BASE, d)
                                for d in ("SKILLS", "CORE", "Prog", "IDE", "AUDIT", "LLM", "crash")]
SEK_ALL = re.compile(
    r"(?:([A-Za-zА-Яа-я0-9_\\/.\-]*SKILL_[A-Za-z0-9_\-]+\.md)|(\.clinerules)|([A-Za-z0-9_\-]+))"
    r"\s*§\s*([0-9A-Za-z]+(?:\.[0-9]+)?)"
    r"|§\s*([0-9A-Za-z]+(?:\.[0-9]+)?)")
_CL_SECTIONS = None


def _section_nums(text):
    return {str(int(a or b)) for a, b in HEADNUMRX.findall(text) if (a or b)}


def _find_skill(base):
    for b in [REPO_BASE] + REPO_CORE_PROG:
        cand = os.path.join(b, base)
        if os.path.exists(cand):
            return cand
    return ""


def _clinerules_sections():
    global _CL_SECTIONS
    if _CL_SECTIONS is None:
        root = SANDBOX if SANDBOX else str(AI_ROOT)
        _CL_SECTIONS = set()
        for cand in (os.path.join(root, ".clinerules"),
                     os.path.join(root, "repo", ".clinerules")):
            if os.path.isfile(cand):
                _CL_SECTIONS = {n for n in re.findall(r"(?m)^\s*(\d+\.\d+)\.", read(cand))}
                break
    return _CL_SECTIONS

seen = set()
CRASH_ROOT = os.path.normpath(CRASH)
for root in ROOTS:
    if not os.path.isdir(root):
        continue
    for p in walk_md(root):
        if p in seen or p.startswith(CRASH_ROOT + os.sep):
            continue                     # корни вложены друг в друга — не проверяем файл дважды
        seen.add(p)
        fn = os.path.basename(p)
        t = read(p)
        exp = fn.replace("SKILL_", "").replace(".md", "")
        m = NAMERX.search(head(t))
        if not m:
            notes.append("%s/%s: text passport, no name header (observation only)" % (label_of(p), fn))
        elif canon(m.group(1)) != canon(exp):
            # 25.12.2026 (слово ревьюера): name-mismatch — нарушение только для файлов
            # верхнего уровня корня (прежний контракт); вложенные — advisory notes
            if os.path.dirname(p) == os.path.normpath(root):
                violations.append("%s/%s: name mismatch (found %s, expected %s)" % (label_of(p), fn, m.group(1), exp))
            else:
                notes.append("NESTED: %s/%s: name mismatch (found %s, expected %s)" % (label_of(p), fn, m.group(1), exp))
        try:
            sz = os.path.getsize(p)
        except Exception as e:  # noqa: BLE001 — getsize не должен ронять прогон, пишем в stderr
            print("WARN: skills_check: getsize %s: %s" % (p, e), file=sys.stderr)
            continue
        if sz > 10240 and fn not in OVERSIZE_EXEMPT:
            notes.append("%s: oversize %d bytes (>10240)" % (fn, sz))
        for link in sorted(set(LINKRX.findall(t))):
            if any(ch in link for ch in "<>"):
                continue  # шаблон-плейсхолдер
            full = os.path.join(REPO_BASE, link.replace("/", "\\"))
            if os.path.exists(full):
                continue
            base = os.path.basename(full)
            if not any(os.path.exists(os.path.join(b, base)) for b in REPO_CORE_PROG):
                notes.append("%s: broken ref %s" % (fn, link))
        # 25.12.2026: резолв §-ссылок (локальные §N, префиксные SKILL_<имя> §N / .clinerules §N)
        local_nums = _section_nums(t)
        for m in SEK_ALL.finditer(t):
            skill_pref, cl_rules, token, pnum, lnum = (m.group(1), m.group(2), m.group(3),
                                                       m.group(4), m.group(5))
            if pnum is not None:
                if not re.fullmatch(r"\d+(?:\.\d+)?", pnum):
                    continue                                   # плейсхолдер §N / §X
                if skill_pref:
                    if "SKILL_X.md" in skill_pref or any(ch in skill_pref for ch in "<>"):
                        continue                               # плейсхолдер SKILL_X.md
                    if not re.fullmatch(r"\d+", pnum):
                        continue
                    tgt = _find_skill(os.path.basename(skill_pref.replace("/", "\\")))
                    if not tgt:
                        notes.append("%s: broken §ref %s §%s" % (fn, skill_pref, pnum))
                    elif pnum not in _section_nums(read(tgt)):
                        notes.append("%s: broken §ref %s §%s" % (fn, skill_pref, pnum))
                elif cl_rules:
                    if pnum not in _clinerules_sections():
                        notes.append("%s: broken §ref .clinerules §%s" % (fn, pnum))
                elif token:
                    # 25.12.2026 (слово владельца): префикс `имя_скилла §N` без `.md`
                    # (напр. `subagent_orchestration §10`) резолвим в `SKILL_<имя>.md`,
                    # если такой файл есть; иначе это голая §-ссылка (прежнее поведение)
                    if token.lower().startswith("skill_"):
                        fname = token + ".md"
                    else:
                        fname = "SKILL_" + token + ".md"
                    tgt = _find_skill(fname)
                    if tgt:
                        if not re.fullmatch(r"\d+", pnum):
                            continue
                        if pnum not in _section_nums(read(tgt)):
                            notes.append("%s: broken §ref %s §%s" % (fn, fname, pnum))
                    elif local_nums and re.fullmatch(r"\d+", pnum) and pnum not in local_nums:
                        if not is_index(fn):
                            notes.append("%s: broken §ref §%s (нет раздела)" % (fn, pnum))
            else:
                if lnum and re.fullmatch(r"\d+", lnum) and local_nums and lnum not in local_nums:
                    # индекс/сборник — голый §N это навигация, не ошибка;
                    # префиксные ссылки проверяются всегда (фикстура skref ловит broken §ref §99)
                    if is_index(fn):
                        continue
                    notes.append("%s: broken §ref §%s (нет раздела)" % (fn, lnum))
        nums = [int(a or b) for a, b in HEADNUMRX.findall(t) if (a or b)]
        for i in range(1, len(nums)):
            if nums[i] != nums[i - 1] + 1 and nums[i] != nums[i - 1]:
                notes.append("%s: numbering jump %d->%d" % (fn, nums[i - 1], nums[i]))
                break
        if OLDLOGRX.search(t):
            notes.append("%s: old path D:\\AI\\log\\ (should be tmp\\log)" % fn)

lines = []
lines.append("skills_check report  %s%s" % (time.strftime("%Y-%m-%d %H:%M:%S"),
                                           ("  ПЕСОЧНИЦА " + SANDBOX) if SANDBOX else ""))
lines.append("canon: дефис и подчёркивание в именах эквивалентны; переименование файла ради прохождения проверки = нарушение, цитаты дома старше проверки (решение 22.09)")
lines.append("грабли: после правки .py обязателен ПРОГОН (не только py_compile); вывод читать процессом без переадресации «>» (PowerShell отдаёт пустой файл); кириллический путь в git-командах передавать питоном")
lines.append("")
lines.append("violations: %d" % len(violations))
for v in violations:
    lines.append("- " + v)
lines.append("")
lines.append("notes (not violations): %d" % len(notes))
for n in notes:
    lines.append("- " + n)

# baseline delta (same contract as before: new violations must not drown in the background)
delta = []
new_count = 0
try:
    cur = sorted(violations)
    prev = None
    if os.path.exists(BASELINE):
        prev = [l.rstrip("\n") for l in open(BASELINE, encoding="utf-8") if l.strip()]
    if prev is None:
        open(BASELINE, "w", encoding="utf-8").write("\n".join(cur) + "\n")
        lines.append("")
        lines.append("baseline created: %d" % len(cur))
    else:
        new = [v for v in cur if v not in prev]
        fixed = [v for v in prev if v not in cur]
        new_count = len(new)
        for v in new:
            delta.append("NEW: " + v)
        lines.append("")
        lines.append("delta: new=%d closed=%d" % (len(new), len(fixed)))
        lines.extend(delta)
        if not new and not fixed:
            lines.append("stable: %d" % len(cur))
except Exception as e:  # noqa: BLE001 — ошибка delta не должна ронять отчёт
    lines.append("delta err: %r" % e)

os.makedirs(os.path.dirname(REPORT), exist_ok=True)
with open(REPORT, "w", encoding="utf-8") as f:
    f.write("\n".join(lines) + "\n")

print("violations=%d notes=%d report=%s" % (len(violations), len(notes), REPORT))
if SANDBOX and not LIVE:
    print("ПЕСОЧНИЦА: %s (боевой эталон и отчёт не тронуты)" % SANDBOX)
for v in violations:
    print("V: " + v)
for n in notes:
    print("N: " + n)
# 03.10.2026: код возврата стал различать состояния (был всегда 0 — планировщик и ночь
# не могли отличить «чисто» от «13 нарушений»).
# 25.12.2026: NEW из delta тоже RC1 — первый прогон песочницы не делает ложно-зелёным при нарушениях.
_rc = 2 if (not os.path.isdir(CRASH) and not any(os.path.isdir(r) for r in ROOTS)) else (1 if (violations or new_count) else 0)   # проверять нечего: ни крахов, ни корней скиллов
print("TIME skills_check %.2fs" % (time.time() - t0), file=sys.stderr)
sys.exit(_rc)
