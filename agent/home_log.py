# -*- coding: utf-8 -*-
"""home_log.py — единый многослойный журнал дома (SYS/BRIDGE/PLM/LLM).

JSONL: D:/AI/log/home/YYYY-MM-DD.jsonl. Очередь + фоновый writer, маскировка секретов,
run_id, ротация daily/50 МБ, retention home=30 и общий cap 500 МБ.
Импорт мягкий: если модуль не нужен/недоступен, подпрограммы работают без него.
"""
import argparse
import atexit
import contextvars
import datetime
import json
import os
import queue
import re
import sys
import threading
import time
from pathlib import Path

ROOT = Path(r"D:\AI\log")
HOME = ROOT / "home"
RETENTION_FILE = ROOT / "retention.json"
CAP_MB = 500
DAY_MAX_MB = 50
HOME_DAYS = 30
LAYERS = {"SYS", "BRIDGE", "PLM", "LLM"}
LEVELS = {"ERROR", "WARN", "ACTION", "INFO"}

_RUN = contextvars.ContextVar("home_log_run_id", default="")
_Q = queue.Queue(maxsize=5000)
_LOCK = threading.Lock()
_STARTED = False
_SECRET_KEY = re.compile(r"(token|api[_-]?key|password|passwd|secret|kilo[_-]?auth|authorization|bearer)", re.I)
_SECRET_VAL = re.compile(r"(Bearer\s+)[A-Za-z0-9._~+/=-]+", re.I)


def _base():
    try:
        ROOT.mkdir(parents=True, exist_ok=True)
        HOME.mkdir(parents=True, exist_ok=True)
        return HOME
    except OSError:
        # переносимость: рядом с модулем, не падать
        alt = Path(__file__).resolve().parent / "log" / "home"
        alt.mkdir(parents=True, exist_ok=True)
        return alt


def new_run_id(prefix="run"):
    return "%s-%s-%s" % (prefix, datetime.datetime.now().strftime("%Y%m%d%H%M%S"),
                         os.urandom(3).hex())


def set_run_id(rid):
    _RUN.set(str(rid or ""))


def get_run_id():
    return _RUN.get() or ""


def _clip(s, n=2000):
    s = str(s if s is not None else "")
    s = _SECRET_VAL.sub(r"\1***", s)
    return s[:n]


def _safe(key, val):
    if _SECRET_KEY.search(str(key or "")):
        return "***"
    if isinstance(val, dict):
        return {str(k): _safe(k, v) for k, v in list(val.items())[:50]}
    if isinstance(val, (list, tuple)):
        return [_safe("", v) for v in val[:50]]
    if isinstance(val, str):
        return _clip(val, 500)
    return val


def _retention():
    try:
        d = json.loads(RETENTION_FILE.read_text(encoding="utf-8"))
        return int(d.get("home", HOME_DAYS)), int(d.get("home_cap_mb", CAP_MB))
    except Exception:
        return HOME_DAYS, CAP_MB


def _cleanup():
    days, cap = _retention()
    try:
        files = sorted(_base().glob("*.jsonl"), key=lambda p: p.stat().st_mtime)
        cutoff = time.time() - days * 86400
        for p in files:
            try:
                if p.stat().st_mtime < cutoff:
                    p.unlink()
            except OSError:
                pass
        files = sorted(_base().glob("*.jsonl"), key=lambda p: p.stat().st_mtime)
        total = sum(p.stat().st_size for p in files if p.exists())
        for p in files:
            if total <= cap * 1024 * 1024:
                break
            try:
                total -= p.stat().st_size
                p.unlink()
            except OSError:
                pass
    except Exception:
        pass


def _write(obj):
    try:
        d = _base()
        day = datetime.datetime.now().strftime("%Y-%m-%d")
        p = d / (day + ".jsonl")
        if p.exists() and p.stat().st_size >= DAY_MAX_MB * 1024 * 1024:
            old = p.with_suffix(".jsonl.1")
            try:
                if old.exists():
                    old.unlink()
                p.replace(old)
            except OSError:
                pass
        line = json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        with open(p, "a", encoding="utf-8") as f:
            f.write(line + "\n")
            f.flush()
    except Exception:
        pass


def _worker():
    while True:
        try:
            obj = _Q.get(timeout=1.0)
            if obj is None:
                break
            _write(obj)
        except queue.Empty:
            _cleanup()
        except Exception:
            pass


def _start():
    global _STARTED
    with _LOCK:
        if _STARTED:
            return
        _STARTED = True
        t = threading.Thread(target=_worker, name="home_log_writer", daemon=True)
        t.start()
        _cleanup()


def emit(layer, level, program, event, msg="", run_id=None, **fields):
    layer = str(layer or "SYS").upper()
    level = str(level or "INFO").upper()
    if layer not in LAYERS:
        layer = "SYS"
    if level not in LEVELS:
        level = "INFO"
    rid = run_id or get_run_id()
    obj = {
        "ts": datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
        "layer": layer, "level": level, "program": _clip(program, 80),
        "event": _clip(event, 120), "msg": _clip(msg, 2000),
        "run_id": rid, "pid": os.getpid(), "host": os.environ.get("COMPUTERNAME") or "",
    }
    for k, v in fields.items():
        obj[str(k)] = _safe(k, v)
    _start()
    try:
        _Q.put_nowait(obj)
    except queue.Full:
        _write(obj)
    return rid


def tail(n=80, layer=None, level=None, program=None, since=None, q=None):
    """Хвост журнала для CLI/API; читает только последние строки."""
    files = sorted(_base().glob("*.jsonl"), key=lambda p: p.stat().st_mtime)
    rows = []
    for p in files[-7:]:
        try:
            lines = p.read_text(encoding="utf-8", errors="replace").splitlines()[-max(1, int(n)):]
        except OSError:
            continue
        for ln in lines:
            try:
                o = json.loads(ln)
            except Exception:
                continue
            if layer and o.get("layer") != layer:
                continue
            if level and o.get("level") != level:
                continue
            if program and program.lower() not in str(o.get("program", "")).lower():
                continue
            if since and str(o.get("ts", "")) < str(since):
                continue
            if q and q.lower() not in (str(o.get("msg", "")) + " " + str(o.get("event", ""))).lower():
                continue
            rows.append(o)
    return rows[-int(n):]


def _flush():
    try:
        for _ in range(40):
            if _Q.empty():
                break
            time.sleep(0.05)
        time.sleep(0.05)
    except Exception:
        pass


def stats():
    files = sorted(_base().glob("*.jsonl"))
    size = sum(p.stat().st_size for p in files if p.exists())
    return {"dir": str(_base()), "files": len(files), "bytes": size,
            "cap_mb": _retention()[1], "days": _retention()[0]}


def main():
    ap = argparse.ArgumentParser(description="home_log CLI")
    ap.add_argument("--emit", nargs=4, metavar=("LAYER", "LEVEL", "PROGRAM", "EVENT"))
    ap.add_argument("--msg", default="")
    ap.add_argument("--tail", type=int, default=0)
    ap.add_argument("--layer")
    ap.add_argument("--level")
    ap.add_argument("--program")
    ap.add_argument("--since")
    ap.add_argument("--q")
    ap.add_argument("--stats", action="store_true")
    a = ap.parse_args()
    if a.emit:
        rid = emit(*a.emit, msg=a.msg, run_id=new_run_id())
        _flush()
        print("emitted run_id=%s" % rid)
        return 0
    if a.stats:
        print(json.dumps(stats(), ensure_ascii=False, indent=2))
        return 0
    if a.tail:
        print(json.dumps(tail(a.tail, a.layer, a.level, a.program, a.since, a.q),
                         ensure_ascii=False, indent=2))
        return 0
    print("укажите --emit/--tail/--stats")
    return 2


if __name__ == "__main__":
    atexit.register(_flush)
    raise SystemExit(main())
