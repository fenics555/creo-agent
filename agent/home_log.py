# -*- coding: utf-8 -*-
"""home_log.py — единый многослойный журнал дома (SYS/BRIDGE/PLM/LLM).

JSONL: D:/AI/tmp/log/home/YYYY-MM-DD.jsonl. Очередь + фоновый writer, маскировка секретов,
run_id, ротация daily/50 МБ, retention home=5 и общий cap 500 МБ.
Импорт мягкий: если модуль не нужен/недоступен, подпрограммы работают без него.
Машинный гейт живой приёмки: --gate --since <ts> --program <name> -> JSON со счётчиками
(errors/warns/traceback/total), exit 1 при >=1 ERROR или Traceback.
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
import traceback
from contextlib import contextmanager
from pathlib import Path

try:
    import msvcrt
except ImportError:
    msvcrt = None

ROOT = Path(r"D:\AI\tmp\log")
HOME = ROOT / "home"
RETENTION_FILE = ROOT / "retention.json"
CAP_MB = 500
DAY_MAX_MB = 50
HOME_DAYS = 5
LAYERS = {"SYS", "BRIDGE", "PLM", "LLM"}
LEVELS = {"ERROR", "WARN", "ACTION", "INFO"}
ERR_KINDS = {"NET_TIMEOUT", "DB_SQL", "AUTH_PERM", "CONTRACT", "PARSE_IO", "RUNTIME", "OK"}


def _err_kind(level, msg, event="", explicit=""):
    e = str(explicit or "").upper()
    if e in ERR_KINDS:
        return e
    s = ("%s %s %s" % (msg, event, level)).lower()
    if level in ("INFO", "ACTION"):
        return "OK"
    if any(x in s for x in ("timeout", "timed out", "таймаут", "timedout", "connection", "socket", "urllib", "network", "dns")):
        return "NET_TIMEOUT"
    if any(x in s for x in ("sqlite", "sql", "database", "db_", "no such table", "locked", "integrity")):
        return "DB_SQL"
    if any(x in s for x in ("401", "403", "auth", "token", "permission", "нужен вход", "доступ", "прав")):
        return "AUTH_PERM"
    if any(x in s for x in ("contract", "контракт", "schema", "схема", "tool.json", "format", "формат")):
        return "CONTRACT"
    if any(x in s for x in ("parse", "json", "xml", "read", "open(", "file", "io", "не читается", "битый")):
        return "PARSE_IO"
    return "RUNTIME"

_RUN = contextvars.ContextVar("home_log_run_id", default="")
_Q = queue.Queue(maxsize=5000)
_LOCK = threading.Lock()
_STARTED = False
_WRITE_ERRS = 0                      # счётчик сбоев записи журнала (он не может писать о себе)
_SECRET_KEY = re.compile(r"(token|api[_-]?key|password|passwd|secret|kilo[_-]?auth|authorization|bearer)", re.I)
_SECRET_VAL = re.compile(r"(Bearer\s+)[A-Za-z0-9._~+/=-]+", re.I)
_KV_SECRET = re.compile(
    r"(?i)(\b(?:api[_-]?key|apikey|access_token|token|password|passwd|secret|key)\b"
    r"\s*[\"']?\s*[:=]\s*[\"']?)([^\s&;,'\"}]+)")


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
    s = _KV_SECRET.sub(r"\1***", s)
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
    if isinstance(val, bytes):
        return "<bytes:%d>" % len(val)
    if isinstance(val, (int, float, bool)) or val is None:
        return val
    return _clip(str(val), 500)


def _retention():
    try:
        d = json.loads(RETENTION_FILE.read_text(encoding="utf-8-sig"))
        days = int(d.get("home", HOME_DAYS))
        cap = int(d.get("home_cap_mb", CAP_MB))
        return max(1, min(days, 365)), max(50, min(cap, 5000))
    except Exception:
        return HOME_DAYS, CAP_MB


def _files():
    try:
        return sorted(_base().glob("*.jsonl*"), key=lambda p: p.stat().st_mtime)
    except OSError:
        return []


@contextmanager
def _file_lock():
    """Межпроцессная блокировка записи/ротации (Windows msvcrt)."""
    f = None
    try:
        lock = _base() / ".write.lock"
        f = open(lock, "a+b")
        deadline = time.time() + 2.0
        while msvcrt is not None:
            try:
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                if time.time() >= deadline:
                    break
                time.sleep(0.05)
        yield
    finally:
        if f is not None:
            try:
                if msvcrt is not None:
                    f.seek(0)
                    msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
            except OSError:
                pass
            try:
                f.close()
            except OSError:
                pass


def _cleanup():
    days, cap = _retention()
    try:
        with _file_lock():
            files = _files()
            cutoff = time.time() - days * 86400
            for p in files:
                try:
                    if p.stat().st_mtime < cutoff:
                        p.unlink()
                except OSError:
                    pass
            files = _files()
            total = sum(p.stat().st_size for p in files if p.exists())
            for p in files:
                if total <= cap * 1024 * 1024:
                    break
                try:
                    sz = p.stat().st_size
                    p.unlink()
                    total -= sz
                except OSError:
                    pass
    except Exception:
        pass


def _write(obj):
    try:
        with _file_lock():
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
    except Exception as exc:          # журнал о самом себе -> stderr, однократно
        global _WRITE_ERRS
        _WRITE_ERRS += 1
        if _WRITE_ERRS == 1 and sys.stderr:
            try:
                sys.stderr.write("home_log ERROR journal_write: %s\n" % exc)
            except Exception:  # noqa: BLE001
                pass


def _worker():
    while True:
        try:
            obj = _Q.get(timeout=1.0)
            if obj is None:
                _Q.task_done()
                break
            _write(obj)
        except queue.Empty:
            _cleanup()
        except Exception:
            pass
        finally:
            if 'obj' in locals() and obj is not None:
                try:
                    _Q.task_done()
                except ValueError:
                    pass
                obj = None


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
    explicit_kind = fields.pop("err_kind", "")
    obj = {
        "ts": datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
        "layer": layer, "level": level, "program": _clip(program, 80),
        "event": _clip(event, 120), "msg": _clip(msg, 2000),
        "err_kind": _err_kind(level, msg, event, explicit_kind),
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


def tail(n=80, layer=None, level=None, program=None, since=None, q=None,
         err_kind=None, run_id=None):
    """Хвост журнала для CLI/API; читает только последние строки."""
    files = _files()
    rows = []
    for p in files[-7:]:
        try:
            lines = p.read_text(encoding="utf-8", errors="replace").splitlines()[-max(5000, int(n) * 10):]
        except OSError:
            continue
        for ln in lines:
            try:
                o = json.loads(ln)
            except Exception:
                continue
            if not o.get("err_kind"):
                o["err_kind"] = _err_kind(o.get("level", "INFO"), o.get("msg", ""), o.get("event", ""))
            if layer and o.get("layer") != layer:
                continue
            if level and o.get("level") != level:
                continue
            if program and program.lower() not in str(o.get("program", "")).lower():
                continue
            if err_kind and o.get("err_kind") != err_kind:
                continue
            if run_id and str(o.get("run_id", "")) != str(run_id):
                continue
            if since and str(o.get("ts", "")) < str(since):
                continue
            if q and q.lower() not in (str(o.get("msg", "")) + " " + str(o.get("event", ""))).lower():
                continue
            rows.append(o)
    return rows[-int(n):]


def _flush(timeout=2.0):
    try:
        deadline = time.time() + timeout
        while time.time() < deadline:
            with _Q.mutex:
                if _Q.unfinished_tasks == 0:
                    break
            time.sleep(0.05)
    except Exception:
        pass


atexit.register(_flush)


def set_keep_days(days):
    """Синхронизировать retention.json home и сразу применить очистку."""
    try:
        days = max(1, min(int(days), 365))
        d = json.loads(RETENTION_FILE.read_text(encoding="utf-8-sig")) if RETENTION_FILE.is_file() else {}
        d["home"] = days
        tmp = RETENTION_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        os.replace(str(tmp), str(RETENTION_FILE))
        _cleanup()
        return {"ok": True, "home": days}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def stats():
    files = _files()
    size = sum(p.stat().st_size for p in files if p.exists())
    return {"dir": str(_base()), "files": len(files), "bytes": size,
            "cap_mb": _retention()[1], "days": _retention()[0]}


def gate(since, program, layer=None):
    """Машинный гейт живой приёмки: считает ERROR/WARN/Traceback строго за окно теста
    и только по программе. ok=False -> exit 1."""
    rows = tail(20000, layer=layer, program=program, since=since)
    out = {"gate": "home_log", "since": str(since), "program": str(program),
           "layer": str(layer or ""), "total": len(rows),
           "errors": 0, "warns": 0, "traceback": 0, "samples": []}
    for o in rows:
        lvl = str(o.get("level", "")).upper()
        if lvl == "ERROR":
            out["errors"] += 1
            out["samples"].append({"ts": o.get("ts"), "event": o.get("event"),
                                   "msg": str(o.get("msg", ""))[:200],
                                   "err_kind": o.get("err_kind")})
        elif lvl == "WARN":
            out["warns"] += 1
        if "traceback (most recent call last)" in str(o.get("msg", "")).lower():
            out["traceback"] += 1
    out["ok"] = out["errors"] == 0 and out["traceback"] == 0
    out["samples"] = out["samples"][:10]
    return out


_HOOKS_INSTALLED = False
_HOOK_LOCAL = threading.local()


def _fmt_exc(exc_type, exc, tb):
    try:
        return "".join(traceback.format_exception(exc_type, exc, tb))
    except Exception:
        return "%s: %s" % (getattr(exc_type, "__name__", "?"), exc)


def _excepthook(exc_type, exc, tb):
    """Необработанное в главном потоке -> home_log (SYS/ERROR/RUNTIME); stderr сохраняется."""
    if issubclass(exc_type, (KeyboardInterrupt, SystemExit)):
        sys.__excepthook__(exc_type, exc, tb)
        return
    if not getattr(_HOOK_LOCAL, "busy", False):
        _HOOK_LOCAL.busy = True   # защита от рекурсии (emit сам может упасть)
        try:
            emit("SYS", "ERROR", "agent", "excepthook", _fmt_exc(exc_type, exc, tb), err_kind="RUNTIME")
        except Exception:
            pass
        finally:
            _HOOK_LOCAL.busy = False
    sys.__excepthook__(exc_type, exc, tb)


def _thread_excepthook(args):
    """Необработанное в фоновом потоке -> home_log (SYS/ERROR/RUNTIME); stderr сохраняется."""
    et = getattr(args, "exc_type", None)
    if et is not None and issubclass(et, (KeyboardInterrupt, SystemExit)):
        return
    if not getattr(_HOOK_LOCAL, "busy", False):
        _HOOK_LOCAL.busy = True
        try:
            th = getattr(args, "thread", None)
            emit("SYS", "ERROR", "agent", "thread_excepthook",
                 _fmt_exc(et, getattr(args, "exc_value", None), getattr(args, "exc_traceback", None)),
                 err_kind="RUNTIME", thread=(getattr(th, "name", "") if th else ""))
        except Exception:
            pass
        finally:
            _HOOK_LOCAL.busy = False
    threading.__excepthook__(args)


def install_hooks():
    """Поставить sys/threading excepthook: ошибки -> home_log, вывод в stderr сохраняется."""
    global _HOOKS_INSTALLED
    if _HOOKS_INSTALLED:
        return
    _HOOKS_INSTALLED = True
    sys.excepthook = _excepthook
    if hasattr(threading, "excepthook"):
        threading.excepthook = _thread_excepthook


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
    ap.add_argument("--err-kind")
    ap.add_argument("--run-id")
    ap.add_argument("--stats", action="store_true")
    ap.add_argument("--gate", action="store_true")
    ap.add_argument("--set-keep-days", type=int)
    a = ap.parse_args()
    if a.gate:
        if not a.since or not a.program:
            print(json.dumps({"gate": "home_log", "error": "--gate требует --since и --program"},
                             ensure_ascii=False))
            return 2
        res = gate(a.since, a.program, a.layer)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["ok"] else 1
    if a.set_keep_days is not None:
        print(json.dumps(set_keep_days(a.set_keep_days), ensure_ascii=False, indent=2))
        return 0
    if a.emit:
        rid = emit(*a.emit, msg=a.msg, run_id=new_run_id())
        _flush()
        print("emitted run_id=%s" % rid)
        return 0
    if a.stats:
        print(json.dumps(stats(), ensure_ascii=False, indent=2))
        return 0
    if a.tail:
        print(json.dumps(tail(a.tail, a.layer, a.level, a.program, a.since, a.q,
                              err_kind=a.err_kind, run_id=a.run_id),
                         ensure_ascii=False, indent=2))
        return 0
    print("укажите --emit/--tail/--stats/--gate/--set-keep-days")
    return 2


if __name__ == "__main__":
    atexit.register(_flush)
    raise SystemExit(main())
