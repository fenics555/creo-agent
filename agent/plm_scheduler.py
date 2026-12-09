# -*- coding: utf-8 -*-
"""plm_scheduler.py — суточное расписание PLM-действий (локальная БД, без Z:/UNC).

Хранение: data/plm_schedule.json. Тикер Агента запускает задания в HH:MM один раз в сутки.
Задания: scan, build_links, graph_build, db_worker, auto_maintain, doctor.
"""
import argparse
import datetime
import json
import os
import threading
import time
from pathlib import Path

AGENT = Path(__file__).resolve().parent
SCHED_FILE = AGENT / "data" / "plm_schedule.json"
PLM = AGENT / "plm_reader"
DB = PLM / "db" / "plm_reader.db"
TASKS = ("scan", "build_links", "graph_build", "db_worker", "auto_maintain", "doctor")
_LOCK = threading.Lock()
_TICK = {"thread": None, "last": ""}


def _env():
    e = dict(os.environ)
    e["PLM_DATA_DIR"] = str(DB.parent)
    e["PLM_DB"] = str(DB)
    return e


def _read():
    try:
        d = json.loads(SCHED_FILE.read_text(encoding="utf-8-sig"))
        items = d.get("items") if isinstance(d, dict) else []
        return {"items": [x for x in (items or []) if isinstance(x, dict)]}
    except Exception:
        return {"items": []}


def _write(d):
    SCHED_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = SCHED_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps({"items": d.get("items") or []}, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8")
    os.replace(str(tmp), str(SCHED_FILE))


def _new_id():
    return "sched-" + datetime.datetime.now().strftime("%H%M%S") + "-" + os.urandom(2).hex()


def list_schedule():
    d = _read()
    return {"ok": True, "items": d["items"], "tasks": list(TASKS),
            "file": str(SCHED_FILE)}


def add_schedule(hhmm, tasks):
    try:
        datetime.datetime.strptime(hhmm, "%H:%M")
    except Exception:
        return {"ok": False, "error": "время HH:MM"}
    tasks = [t for t in (tasks or []) if t in TASKS]
    if not tasks:
        return {"ok": False, "error": "выберите задачи: " + ",".join(TASKS)}
    with _LOCK:
        d = _read()
        item = {"id": _new_id(), "time": hhmm, "enabled": True, "tasks": tasks,
                "last_run": "", "last_status": "—"}
        d["items"].append(item)
        _write(d)
    return {"ok": True, "item": item, "items": d["items"]}


def remove_schedule(sid):
    with _LOCK:
        d = _read()
        old = len(d["items"])
        d["items"] = [x for x in d["items"] if x.get("id") != sid]
        _write(d)
    return {"ok": len(d["items"]) != old, "removed": sid, "items": d["items"]}


def _run_task(task):
    try:
        if task == "scan":
            import plm_nav_api as nav
            roots = []
            try:
                import settings
                roots = [r for r in (settings.get("scan_roots") or []) if str(r).upper().startswith("D:")]
            except Exception:
                pass
            if not roots:
                roots = [r"D:\AI\PROBA\models"]
            r = nav.scan_start(roots, full=False, max_mb=64)
            return str(r.get("msg") or r.get("error") or r)
        if task in ("build_links", "graph_build", "auto_maintain", "doctor"):
            import subprocess
            import sys
            script = {"build_links": "plm_build_links.py", "graph_build": "plm_graph_build.py",
                      "auto_maintain": "plm_database.py", "doctor": "plm_database.py"}[task]
            args = [sys.executable, "-X", "utf8", str(PLM / script)]
            if task == "auto_maintain":
                args += ["migrate", "--db", str(DB)]
            elif task == "doctor":
                args += ["doctor", "--db", str(DB)]
            r = subprocess.run(args, cwd=str(PLM), env=_env(), capture_output=True,
                               text=True, timeout=900,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            tail = ((r.stdout or "") + (r.stderr or "")).strip().splitlines()
            return "OK" if r.returncode == 0 else ("rc=%s %s" % (r.returncode, (tail[-1] if tail else "")))
        if task == "db_worker":
            import plm_nav_api as nav
            r = nav.worker_run(True)
            return str(r.get("msg") or r.get("error") or r)
    except Exception as e:
        return "FAIL: %s" % e
    return "—"


def run_now(sid):
    d = _read()
    item = next((x for x in d["items"] if x.get("id") == sid), None)
    if not item:
        return {"ok": False, "error": "задание не найдено"}
    results = []
    for t in item.get("tasks") or []:
        results.append("%s=%s" % (t, _run_task(t)))
    status = "; ".join(results)
    with _LOCK:
        d = _read()
        for x in d["items"]:
            if x.get("id") == sid:
                x["last_run"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                x["last_status"] = status[:500]
        _write(d)
    return {"ok": True, "id": sid, "status": status}


def _tick_once():
    now = datetime.datetime.now()
    hhmm = now.strftime("%H:%M")
    today = now.strftime("%Y-%m-%d")
    d = _read()
    changed = False
    for it in d["items"]:
        if not it.get("enabled", True) or it.get("time") != hhmm:
            continue
        if str(it.get("last_run", "")).startswith(today + " " + hhmm):
            continue
        sid = it.get("id")
        res = run_now(sid)
        changed = True
    return changed


def start_ticker():
    if _TICK["thread"] and _TICK["thread"].is_alive():
        return
    if os.environ.get("PLM_SCHED_TICK", "1") != "1":
        return

    def loop():
        while True:
            try:
                _tick_once()
            except Exception:
                pass
            time.sleep(20)

    t = threading.Thread(target=loop, name="plm_scheduler", daemon=True)
    _TICK["thread"] = t
    t.start()


def main():
    ap = argparse.ArgumentParser(description="PLM scheduler")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--add", nargs=2, metavar=("HH:MM", "tasks"))
    ap.add_argument("--remove")
    ap.add_argument("--run-now")
    a = ap.parse_args()
    if a.list:
        print(json.dumps(list_schedule(), ensure_ascii=False, indent=2))
        return 0
    if a.add:
        print(json.dumps(add_schedule(a.add[0], a.add[1].split(",")), ensure_ascii=False, indent=2))
        return 0
    if a.remove:
        print(json.dumps(remove_schedule(a.remove), ensure_ascii=False, indent=2))
        return 0
    if a.run_now:
        print(json.dumps(run_now(a.run_now), ensure_ascii=False, indent=2))
        return 0
    print("--list | --add HH:MM task1,task2 | --remove ID | --run-now ID")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
