# -*- coding: utf-8 -*-
r"""git_sync.py — ТИХИЙ автосинк дома на GitHub (без окон).

ЗАЧЕМ (23.11.2026, слово владельца «на гитхаб расписание каждые 30 минут моргает»):
прежняя цепочка `wscript RUN_HIDDEN.vbs -> GIT_SYNC*.bat -> cmd -> git` на практике
всё равно показывала консольные окна раз в 30 минут. Метод заменён:
родитель — pythonw.exe (консоли НЕТ вовсе), все дочерние процессы идут с
CREATE_NO_WINDOW, ввод git запрещён (GIT_TERMINAL_PROMPT=0, GCM_INTERACTIVE=never),
поэтому ни git, ни Git Credential Manager окно открыть не могут.

ЗАПУСК (так его зовёт Планировщик задач):
    pythonw.exe D:\AI\tools\agent\git_sync.py tools
    pythonw.exe D:\AI\tools\agent\git_sync.py repo
    pythonw.exe D:\AI\tools\agent\git_sync.py all

Логи: D:\AI\tmp\log\git_sync\git_sync_<имя>_<дата>.log (культура дома, 30 дней).
"""
import datetime
import os
import subprocess
import sys
import time

LOG_DIR = r"D:\AI\tmp\log\git_sync"
REPOS = {
    "tools": r"D:\AI\tools",   # github.com/fenics555/creo-agent
    "repo": r"D:\AI\repo",     # github.com/fenics555\creo-repo
    "llm_router": r"D:\AI\tools\llm_router",  # github.com/fenics555/llm-router (свой репо, 02.12.2026)
}
CNW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
ENV = dict(os.environ, GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never", GIT_ASKPASS="")
MTIME_MIN_AGE = 20  # сек: свежие файлы (правка идёт прямо сейчас) не забираем в автосейв
_LOG_ERRS = 0  # счётчик отказов записи журнала


def _log(path, line):
    try:
        with open(path, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), line))
    except Exception as exc:  # журнал-о-себе: stderr, однократно (pythonw — stderr=None)
        global _LOG_ERRS
        _LOG_ERRS += 1
        if _LOG_ERRS == 1:
            try:
                if sys.stderr:
                    sys.stderr.write("git_sync ERROR log_write %s: %s\n" % (path, exc))
            except Exception:  # noqa: BLE001
                pass


def _git(cwd, args, timeout=180):
    p = subprocess.run(["git"] + args, cwd=cwd, env=ENV, stdin=subprocess.DEVNULL,
                       capture_output=True, text=True, errors="replace",
                       creationflags=CNW, timeout=timeout)
    return p.returncode, (p.stdout or "").strip(), (p.stderr or "").strip()


def _status_items(root):
    """Список (XY, отн. путь) из `git status --porcelain -uall` (включая новый файл)."""
    rc, out, err = _git(root, ["status", "--porcelain", "-uall"])
    if rc:
        return None
    items = []
    for ln in out.splitlines():
        if len(ln) < 4:
            continue
        body = ln[3:]
        if "->" in body:
            body = body.split("->", 1)[1]
        body = body.strip().strip('"')
        if body:
            items.append((ln[:2], body))
    return items


def _add_mature(root, min_age=MTIME_MIN_AGE):
    """`git add` только зрелых файлов (mtime старше min_age); удаления — всегда.

    Фоновый автосейв не должен перехватывать незавершённые правки параллельных окон.
    """
    items = _status_items(root)
    if items is None:
        return 1
    now = time.time()
    paths = []
    for _xy, rel in items:
        p = os.path.join(root, rel)
        if not os.path.exists(p):
            paths.append(rel)                       # удаление/переименование — ставим всегда
            continue
        try:
            if now - os.stat(p).st_mtime >= min_age:
                paths.append(rel)
        except OSError:
            paths.append(rel)
    if not paths:
        return 0
    rc, out, err = _git(root, ["add", "--"] + paths)
    return rc


def sync(name):
    root = REPOS.get(name)
    if not root or not os.path.isdir(os.path.join(root, ".git")):
        return 2, "репозитория нет: %s" % root
    logf = os.path.join(LOG_DIR, "git_sync_%s_%s.log"
                        % (name, datetime.date.today().strftime("%Y-%m-%d")))
    rc = _add_mature(root)
    if rc:
        _log(logf, "%s: git add (mature) упал rc=%s" % (name, rc))
        return rc, "add"
    rc, out, err = _git(root, ["diff", "--cached", "--quiet"])
    if rc == 0:
        _log(logf, "%s: нечего коммитить (дерево чистое)" % name)
        return 0, "clean"
    msg = "autosave %s" % datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    rc, out, err = _git(root, ["commit", "-m", msg])
    if rc:
        _log(logf, "%s: commit rc=%s %s %s" % (name, rc, out[:200], err[:300]))
        return rc, "commit"
    _log(logf, "%s: commit %s" % (name, msg))
    rc, out, err = _git(root, ["push", "origin", "master"], timeout=240)
    if rc:
        _log(logf, "%s: push rc=%s %s" % (name, rc, (err or out)[:400]))
        return rc, "push"
    _log(logf, "%s: push OK %s" % (name, (out or err)[-200:]))
    return 0, "pushed"


def main():
    os.makedirs(LOG_DIR, exist_ok=True)
    what = (sys.argv[1] if len(sys.argv) > 1 else "all").strip().lower()
    names = list(REPOS) if what in ("all", "") else [what]
    worst = 0
    for n in names:
        rc, why = sync(n)
        worst = max(worst, rc)
    return worst


if __name__ == "__main__":
    sys.exit(main())