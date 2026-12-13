import json
import os
import sqlite3
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
CORE = os.path.join(HERE, "core")
if CORE not in sys.path:
    sys.path.insert(0, CORE)

import guards
import self_diag

DB_DEFAULT = os.environ.get("KILO_DB") or r"C:\Users\User\.local\share\kilo\kilo.db"
CFG = os.path.join(HERE, "bridge_session.json")
ATTEMPTS = 2
PAUSE = 1.5
KEY_RULE_ENV = "SESSION_MANAGER_KEY_RULE"
REGISTRY_ENV = "SESSION_MANAGER_REGISTRY"

def registry_entry(sid, registry_path=None):
    registry_path = registry_path or os.environ.get(REGISTRY_ENV) or self_diag.default_paths().get("registry")
    if not sid or not registry_path or not os.path.exists(registry_path):
        return None
    reg = self_diag.read_json(registry_path, {})
    entries = reg.get("entries") or reg if isinstance(reg, list) else []
    for r in entries:
        if r.get("sid") == sid:
            return r
    return None

def _registry_entries(registry_path):
    reg = self_diag.read_json(registry_path, {})
    entries = reg.get("entries") if isinstance(reg, dict) else reg
    return list(entries or [])

def current_root_entry(registry_path=None, db_path=None):
    entries = _registry_entries(registry_path)
    roots = [e for e in entries if e.get("kind") == "root"]

    def latest(e):
        try:
            return int(self_diag.parse_ts(e.get("last_seen")) or 0)
        except Exception:
            return 0

    active = [e for e in roots if e.get("status") == "active"]
    if active:
        return max(active, key=latest)
    if roots:
        return max(roots, key=latest)

    if db_path and os.path.isfile(db_path):
        try:
            con = sqlite3.connect("file:%s?mode=ro" % db_path, uri=True, timeout=8)
            row = con.execute(
                "SELECT id, time_updated FROM session WHERE parent_id IS NULL AND time_archived IS NULL ORDER BY time_updated DESC LIMIT 1"
            ).fetchone()
            con.close()
            if row:
                return {
                    "sid": row[0],
                    "kind": "root",
                    "status": "active",
                    "src": "db",
                    "last_seen": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(int(row[1]) / 1000)),
                }
        except Exception:
            return None
    return None

def _queue_counts(queue_path):
    counts = {"in": 0, "done": 0, "dead": 0, "protection": "OK"}
    if not queue_path:
        return counts
    for key, name in (("in", "incoming"), ("done", "archive"), ("dead", "error")):
        path = os.path.join(queue_path, name)
        try:
            counts[key] = len([f for f in os.listdir(path) if f.endswith(".json")])
        except Exception:
            pass
    if os.path.exists(os.path.join(queue_path, "dead_letter.flag")):
        counts["protection"] = "dead-letter"
    return counts

def control_line(r=None, paths=None, sid=None, registry_path=None, queue_path=None, db_path=None):
    paths = paths or self_diag.default_paths()
    if r is None:
        try:
            r = measure(sid, paths=paths)
        except TypeError:
            r = measure(sid)
    if not r:
        r = {}
    sid = r.get("session_id") or sid or "-"
    entries = _registry_entries(registry_path or paths.get("registry"))
    active_windows = len([e for e in entries if e.get("status") == "active"])
    lock_pid = self_diag.read_lock(paths.get("lock"))
    if not lock_pid or not self_diag.pid_is_loop_watch_image(lock_pid):
        pids = self_diag.loop_watch_pids()
        if pids:
            lock_pid = pids[0]
    q = _queue_counts(queue_path or paths.get("queue") or os.environ.get("SESSION_MANAGER_QUEUE"))
    band = r.get("band") or {}
    forecast = r.get("forecast") or {}
    pct = int(float(r.get("pct") or 0))
    downshift = int(band.get("downshift") or 90)
    steps = forecast.get("steps_to_downshift")
    if steps is None:
        steps = "н/д"
    else:
        steps = str(int(steps))
    return "Контроль сессий: сессия %s под контролем (%s%%, прогноз ~%s шагов до %s%%) | сторож PID %s, активных окон: %s, очередь эстафет: in=%s / done=%s / dead=%s, защита: %s" % (
        sid,
        pct,
        steps,
        downshift,
        int(lock_pid) if lock_pid else "н/д",
        active_windows,
        q["in"],
        q["done"],
        q["dead"],
        q["protection"],
    )

def measure(sid=None, key_rule_path=None, registry_path=None, db_path=None, src="argv", paths=None):
    paths = paths or self_diag.default_paths()
    key_rule_path = key_rule_path or os.environ.get(KEY_RULE_ENV) or paths.get("key_rule")
    registry_path = registry_path or os.environ.get(REGISTRY_ENV) or paths.get("registry")
    db_path = db_path or os.environ.get("KILO_DB") or paths.get("db") or DB_DEFAULT

    entry = None
    for attempt in range(1, ATTEMPTS + 1):
        entry = registry_entry(sid, registry_path) if sid else current_root_entry(registry_path, db_path)
        if entry:
            sid = entry.get("sid") or sid
            src = entry.get("src") or src or "current"
            break
        if attempt < ATTEMPTS and not sid:
            time.sleep(PAUSE)

    status = "OK_FROM_REGISTRY" if entry else "KEY_ABSENT"
    used = den = 0
    band = None
    rate = 0
    forecast = None
    series = []

    if db_path and sid and os.path.isfile(db_path):
        try:
            con = sqlite3.connect("file:%s?mode=ro" % db_path, uri=True, timeout=8)
            rows = con.execute(
                "SELECT data FROM part WHERE session_id=? AND json_extract(data,'$.type')='step-finish' ORDER BY time_created DESC LIMIT 1",
                (sid,)
            ).fetchall()
            if rows:
                d = json.loads(rows[0][0] if isinstance(rows[0][0], str) else rows[0][0].decode("utf-8", "replace"))
                tk = d.get("tokens") or {}
                used = int(tk.get("input") or 0)
                used += int((d.get("cache") or {}).get("read") or 0)
                den = int((d.get("limit") or {}).get("context") or 262144)
                dtk = d.get("tokens") or {}
                for raw in con.execute(
                    "SELECT data FROM part WHERE session_id=? AND json_extract(data,'$.type')='step-finish' ORDER BY time_created DESC LIMIT ?",
                    (sid, guards.STEP_WINDOW)
                ).fetchall():
                    try:
                        x = json.loads(raw[0] if isinstance(raw[0], str) else raw[0].decode("utf-8", "replace"))
                    except Exception:
                        continue
                    tk = x.get("tokens") or {}
                    cache = x.get("cache") or {}
                    if tk:
                        series.append(int(tk.get("input") or 0) + int(cache.get("read") or 0))
            con.close()
            if den:
                pct = round(used * 100.0 / den, 1)
            else:
                pct = 0.0
            kr = self_diag.read_json(key_rule_path, {})
            bands = kr.get("bands") or {}
            if den >= 262144:
                band = bands.get("ge_262144")
            else:
                band = bands.get("le_131072")
            rate = guards.step_rate(series)
            if band and rate > 0:
                forecast = guards.forecast(used, den, rate, band)
        except Exception:
            pct = 0.0
    else:
        entry = entry or {}
        used = int(entry.get("pct") or 0) if entry else 0
        den = int(entry.get("limit") or 262144) if entry else 262144
        pct = float(entry.get("pct") or 0) if entry else 0.0
        kr = self_diag.read_json(key_rule_path, {})
        bands = kr.get("bands") or {}
        if den >= 262144:
            band = bands.get("ge_262144")
        else:
            band = bands.get("le_131072")
        rate = float(entry.get("rate") or 0) if entry else 0
        forecast = entry.get("forecast") if entry else None

    result = {
        "ok": bool(sid),
        "session_id": sid,
        "src": src,
        "status": status,
        "used": used,
        "den": den,
        "pct": pct,
        "band": band,
        "rate": rate,
        "forecast": forecast,
        "measured_at": (entry or {}).get("measured_at") or "-",
    }
    result["control"] = control_line(result, paths=paths)
    return result

def print_human(r):
    if not r.get("session_id"):
        print("ses: нет данных status=%s NO_COMMAND attempts=%d" % (r.get("status"), ATTEMPTS))
    elif r.get("band"):
        b = r.get("band") or {}
        f = r.get("forecast") or {}
        print("session=%s src=%s used=%s limit=%s pct=%s downshift %s%% / stop %s%% status=%s measured_at=%s | rate ~%s tok/шаг | прогноз: до downshift %s шагов, до стоп %s шагов" % (
            r.get("session_id"), r.get("src"), r.get("used"), r.get("den"), r.get("pct"),
            b.get("downshift"), b.get("stop"), r.get("status"), r.get("measured_at"), r.get("rate"),
            f.get("steps_to_downshift") if f else "н/д",
            f.get("steps_to_stop") if f else "н/д",
        ))
    else:
        print("session=%s src=%s used=%s limit=%s pct=%s status=%s approx NO_COMMAND attempts=%d" % (
            r.get("session_id"), r.get("src"), r.get("used"), r.get("den"), r.get("pct"),
            r.get("status"), ATTEMPTS
        ))
    print(r.get("control") or control_line(r))

def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    json_mode = "--json" in argv
    sid = None
    for arg in argv:
        if not arg.startswith("--") and not sid:
            sid = arg
    src = "argv" if sid else None
    if not sid and os.path.exists(CFG):
        cfg = self_diag.read_json(CFG, {})
        sid = cfg.get("session_id")
        src = "config"
    if not sid:
        src = src or "registry"
    result = measure(sid, src=src)
    if json_mode:
        print(json.dumps(result, ensure_ascii=False))
    else:
        print_human(result)

if __name__ == "__main__":
    main()
