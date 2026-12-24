# -*- coding: utf-8 -*-
"""diag_report.py — сводный диагноз дома (SYS/BRIDGE/PLM/LLM), CLI + API/UI.

Проверки: порты, сторож, health, целостность локальных БД (mode=ro), матрица мостов,
ошибки home_log за 24 ч, размер логов. Отчёт: Markdown+JSON в D:/AI/tmp/log/reports.
"""
import argparse
import ctypes
import datetime
import json
import os
import socket
import sqlite3
import sys
import threading
import time
import urllib.request
from pathlib import Path

AGENT = Path(__file__).resolve().parent
import plm_bridge as _BR                # noqa: E402  (V242: пути PLM Reader — один хозяин)
REPORTS = Path(r"D:\AI\tmp\log\reports")
PLM_DB = _BR.DB_PATH                     # самостоятельный проект plm_reader
EXCHANGE_DB = AGENT / "data" / "exchange.db"
LOCK = Path(r"D:\AI\tmp\log\diag_report.lock")
SCHED = {"thread": None}
LEVEL_OK, LEVEL_WARN, LEVEL_ERR = "OK", "WARN", "ERROR"


def _now():
    return datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")


def _check(name, status, detail, layer="SYS"):
    return {"name": name, "status": status, "detail": str(detail), "layer": layer}


def _port(port, required=True):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(0.8)
    try:
        ok = s.connect_ex(("127.0.0.1", int(port))) == 0
    finally:
        s.close()
    st = LEVEL_OK if ok else (LEVEL_ERR if required else LEVEL_WARN)
    return _check("port %s" % port, st, "слушает" if ok else "недоступен", "SYS")


def _pid_alive(pid):
    try:
        pid = int(pid)
        h = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
        if not h:
            return False
        try:
            code = ctypes.c_ulong()
            return ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(code)) and code.value == 259
        finally:
            ctypes.windll.kernel32.CloseHandle(h)
    except Exception:
        return False


def _watchdog():
    p = Path(r"D:\AI\tmp\log\urn\cline\loop_watch.lock")
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        pid = int(d.get("pid") or 0)
        return _check("loop_watch", LEVEL_OK if _pid_alive(pid) else LEVEL_ERR,
                      "pid=%s" % pid, "SYS")
    except Exception as e:
        return _check("loop_watch", LEVEL_WARN, "lock: %s" % e, "SYS")


def _health():
    for path in ("/status", "/api/health"):
        try:
            with urllib.request.urlopen("http://127.0.0.1:8765" + path, timeout=3) as r:
                d = json.loads(r.read().decode("utf-8", "replace"))
            return _check("health", LEVEL_OK if d.get("ok", True) is not False else LEVEL_WARN,
                          path + " " + json.dumps(d, ensure_ascii=False)[:160], "SYS")
        except Exception as e:
            last = e
    return _check("health", LEVEL_WARN, str(last)[:160], "SYS")


def _db_integrity():
    out = []
    for name, p in (("plm_reader.db", PLM_DB), ("exchange.db", EXCHANGE_DB)):
        if not p.is_file():
            out.append(_check("db %s" % name, LEVEL_WARN, "нет файла: %s" % p, "PLM"))
            continue
        try:
            con = sqlite3.connect("file:%s?mode=ro" % str(p).replace("\\", "/"), uri=True, timeout=5)
            r = con.execute("PRAGMA integrity_check").fetchone()[0]
            n = 0
            try:
                n = con.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0]
            except Exception:
                pass
            con.close()
            out.append(_check("db %s" % name, LEVEL_OK if r == "ok" else LEVEL_ERR, "integrity=%s" % r, "PLM"))
        except Exception as e:
            out.append(_check("db %s" % name, LEVEL_ERR, str(e)[:160], "PLM"))
    return out


def _bridge():
    try:
        import bridge_tools as bt
        txt = bt.prog_bridge_matrix()
        return _check("bridge_matrix", LEVEL_OK, txt.splitlines()[-1][:200], "BRIDGE")
    except Exception as e:
        return _check("bridge_matrix", LEVEL_WARN, str(e)[:160], "BRIDGE")


def _logs():
    try:
        import home_log as hl
        rows = hl.tail(2500)
        cutoff = (datetime.datetime.now() - datetime.timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%S")
        rows = [r for r in rows if str(r.get("ts", "")) >= cutoff]
        err = sum(1 for r in rows if r.get("level") == "ERROR")
        warn = sum(1 for r in rows if r.get("level") == "WARN")
        kinds = {}
        for r in rows:
            if r.get("level") in ("ERROR", "WARN"):
                k = r.get("err_kind") or "RUNTIME"
                kinds[k] = kinds.get(k, 0) + 1
        st = hl.stats()
        status = LEVEL_ERR if err else (LEVEL_WARN if warn else LEVEL_OK)
        return [_check("log_home", status, "ERROR=%d WARN=%d kinds=%s size=%s" % (err, warn, kinds, st.get("bytes")), "SYS")]
    except Exception as e:
        return [_check("log_home", LEVEL_WARN, str(e)[:160], "SYS")]


def run_checks():
    checks = [
        _port(8765, True), _port(11510, True), _port(11434, False), _port(8080, False),
        _watchdog(), _health(),
    ]
    checks += _db_integrity()
    checks += [_bridge()]
    checks += _logs()
    if any(c["status"] == LEVEL_ERR for c in checks):
        overall = LEVEL_ERR
    elif any(c["status"] == LEVEL_WARN for c in checks):
        overall = LEVEL_WARN
    else:
        overall = LEVEL_OK
    return {"ts": _now(), "overall": overall, "checks": checks, "host": os.environ.get("COMPUTERNAME") or ""}


def _markdown(res):
    lines = ["# Сводный диагноз дома", "", "- Время: `%s`" % res["ts"],
             "- Итог: **%s**" % res["overall"], "- Хост: `%s`" % res["host"], "",
             "| Проверка | Слой | Статус | Детали |", "|---|---|---|---|"]
    for c in res["checks"]:
        lines.append("| %s | %s | %s | %s |" % (c["name"], c["layer"], c["status"],
                                                 str(c["detail"]).replace("|", "\\|")[:240]))
    return "\n".join(lines) + "\n"


def _lock_acquire():
    try:
        fd = os.open(str(LOCK), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.write(fd, str(os.getpid()).encode("ascii"))
        os.close(fd)
        return True
    except FileExistsError:
        return False
    except Exception:
        return False


def _lock_release():
    try:
        LOCK.unlink()
    except OSError:
        pass


def run_report(save=True):
    if not _lock_acquire():
        return {"ok": False, "error": "диагностика уже идёт", "lock": str(LOCK)}
    try:
        res = run_checks()
        if save:
            REPORTS.mkdir(parents=True, exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y-%m-%d_%H%M")
            md = REPORTS / ("DIAG_%s.md" % stamp)
            js = REPORTS / ("DIAG_%s.json" % stamp)
            md.write_text(_markdown(res), encoding="utf-8")
            js.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
            res["report_md"] = str(md)
            res["report_json"] = str(js)
        res["ok"] = True
        return res
    finally:
        _lock_release()


def latest():
    try:
        files = sorted(REPORTS.glob("DIAG_*.json"), key=lambda p: p.stat().st_mtime)
        if not files:
            return {"ok": False, "error": "отчётов нет"}
        p = files[-1]
        d = json.loads(p.read_text(encoding="utf-8"))
        return {"ok": True, "report_json": str(p), "data": d}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def start_scheduler():
    if SCHED["thread"] and SCHED["thread"].is_alive():
        return
    if os.environ.get("DIAG_AUTORUN", "1") != "1":
        return

    def loop():
        time.sleep(120)
        while True:
            try:
                run_report(True)
            except Exception:
                pass
            time.sleep(86400)

    t = threading.Thread(target=loop, name="diag_report_scheduler", daemon=True)
    SCHED["thread"] = t
    t.start()


def main():
    ap = argparse.ArgumentParser(description="home diagnostics report")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--out")
    a = ap.parse_args()
    if not a.run:
        print("укажите --run")
        return 2
    r = run_report(True)
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        print(_markdown(r) if r.get("ok") else r)
    return 0 if r.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
