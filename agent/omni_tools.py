# -*- coding: utf-8 -*-
"""omni_tools.py — СКВОЗНОЙ API-ДИСПЕТЧЕР (Этап 2, пакет 2Б по AGENT_AUDIT_LIB.md).
Читает/настраивает подпрограммы дома: карта, настройки (атомарно, с бэкапом и журналом),
логи, отчёты, read-only БД, цепочки инструментов. Формат ответа: {ok, cmd, data, stamp}.
"""
import csv
import json
import os
import re
import sqlite3
import threading
import time
from pathlib import Path

import prog_tools
import settings
import tool_contract
import users
from core import DATA_DIR, DB, CONFIG_FILE, log

AGENT_DIR = Path(__file__).resolve().parent
LOGS_ROOT = Path(r"D:\AI\tmp\log")
REPORTS_DIR = LOGS_ROOT / "reports"
BACKUP_DIR = DATA_DIR / "backup"
JOURNAL = DATA_DIR / "omni_journal.csv"
_LOCK = threading.Lock()

FORBIDDEN = re.compile(r"\b(insert|update|delete|drop|alter|create|attach|detach|pragma|replace|vacuum)\b", re.I)
MAX_LIMIT = 500


def _stamp():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _res(cmd, data, error=None):
    return {"ok": error is None, "cmd": cmd, "data": data, "error": error, "stamp": _stamp()}


def _corrupt_copy(path, text):
    ts = time.strftime("%Y%m%d_%H%M%S")
    dst = path.with_name(path.name + ".corrupt_" + ts)
    dst.write_text(text, encoding="utf-8")
    return dst


def _dbs():
    import plm_bridge as _BR              # V242: пути PLM Reader — один хозяин
    plm = sorted(_BR.DB_DIR.glob("plm_reader*.db"),
                 key=lambda p: p.stat().st_mtime)
    return {
        "agent.sqlite": DB,
        "harvest.db": DATA_DIR / "harvest.db",
        "plm_reader.db": plm[-1] if plm else None,
        "skills_index.db": AGENT_DIR / "skills_index" / "db" / "skills_index.db",
    }


def tool_omni_programs():
    contracts = tool_contract.all_contracts(AGENT_DIR)
    pidmap = {p.get("name"): p.get("pid") for p in prog_tools.prog_list(as_json=True).get("programs", [])}
    out = []
    for cid, (c, cpath, err) in contracts.items():
        pid = cpath.parent
        entry = {
            "id": cid,
            "title": c.get("title"),
            "class": c.get("class"),
            "kind": c.get("kind"),
            "group": c.get("group"),
            "status": "жив (PID %d)" % pidmap.get(cid, 0) if pidmap.get(cid) else "готова",
            "pid": pidmap.get(cid, 0),
            "path": str(pid),
            "settings": str(tool_contract.resolve(c.get("settings"), pid)),
            "db": str(tool_contract.resolve(c.get("db"), pid)),
            "api_in": (pid / "api" / "in").is_dir(),
            "api_out": (pid / "api" / "out").is_dir(),
            "engine": str(tool_contract.resolve(c.get("engine"), pid)),
        }
        out.append(entry)
    return _res("omni_programs", out)


def _prog_settings_path(prog):
    if prog == "agent":
        return CONFIG_FILE
    pdir = AGENT_DIR / str(prog)
    c, err = tool_contract.load_dir(pdir)
    if not c:
        return pdir / "settings" / "settings.json"
    return Path(tool_contract.resolve(c.get("settings"), pdir))


def tool_omni_settings_get(prog, key=None):
    path = _prog_settings_path(prog)
    if not path.exists():
        return _res("omni_settings_get", None, "настроек нет: %s" % path)
    try:
        d = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except Exception as e:
        cp = _corrupt_copy(path, path.read_text(encoding="utf-8", errors="replace"))
        return _res("omni_settings_get", None, "битый JSON, копия: %s (%s)" % (cp, e))
    return _res("omni_settings_get", d.get(key) if key else d)


def _cast_val(value, old):
    if isinstance(value, bool) or isinstance(old, bool):
        return bool(value)
    if isinstance(old, int) and not isinstance(old, bool):
        try:
            return int(value)
        except (TypeError, ValueError):
            return value
    if isinstance(old, float):
        try:
            return float(value)
        except (TypeError, ValueError):
            return value
    if isinstance(old, list):
        return value if isinstance(value, list) else [value]
    return value


def tool_omni_settings_set(prog, key, value, login=""):
    if not users.can_manage_users(login or ""):
        return _res("omni_settings_set", None, "нужен админ-вход (login)")
    path = _prog_settings_path(prog)
    if not path.exists():
        return _res("omni_settings_set", None, "настроек нет: %s" % path)
    try:
        d = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except Exception as e:
        cp = _corrupt_copy(path, path.read_text(encoding="utf-8", errors="replace"))
        return _res("omni_settings_set", None, "битый JSON, копия: %s (%s)" % (cp, e))
    old = d.get(key)
    with _LOCK:
        BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        bkp = BACKUP_DIR / ("pre_%s_%s" % (time.strftime("%Y%m%d_%H%M%S"), path.name))
        bkp.write_text(path.read_text(encoding="utf-8", errors="replace"), encoding="utf-8")
        d[key] = _cast_val(value, old)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, path)
    JOURNAL.parent.mkdir(parents=True, exist_ok=True)
    row = [time.strftime("%Y-%m-%d %H:%M:%S"), prog, key, str(old), str(value)]
    new = not JOURNAL.exists()
    with open(JOURNAL, "a", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["ts", "prog", "key", "old_val", "new_val"])
        w.writerow(row)
    log("omni: %s.%s: %r -> %r (бэкап %s)" % (prog, key, old, value, bkp))
    return _res("omni_settings_set", {"prog": prog, "key": key, "old": old, "new": value, "backup": str(bkp)})


def tool_omni_logs(prog, tail=40, search=None):
    pdir = AGENT_DIR / str(prog)
    c, _ = tool_contract.load_dir(pdir)
    dirs = [LOGS_ROOT / str(prog), pdir / (c.get("log_dir") or "log")] if c else [LOGS_ROOT / str(prog)]
    files = []
    for d in dirs:
        if d.is_dir():
            files.extend(f for f in d.iterdir() if f.is_file())
    if not files:
        return _res("omni_logs", None, "логов нет: %s" % prog)
    newest = max(files, key=lambda f: f.stat().st_mtime)
    text = newest.read_text(encoding="utf-8", errors="replace").splitlines()
    data = {"file": str(newest), "tail": text[-int(tail or 40):]}
    if search:
        data["matches"] = [ln for ln in text if search.lower() in ln.lower()][-50:]
    return _res("omni_logs", data)


def tool_omni_reports(prog=None, limit=10):
    files = sorted((f for f in REPORTS_DIR.glob("*.md") if f.is_file()),
                   key=lambda f: f.stat().st_mtime, reverse=True)
    if prog:
        files = [f for f in files if prog.lower() in f.name.lower()]
    out = []
    for f in files[:int(limit or 10)]:
        out.append({"name": f.name, "size": f.stat().st_size,
                    "mtime": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(f.stat().st_mtime))})
    return _res("omni_reports", out)


def tool_omni_db_info(db="agent.sqlite"):
    path = _dbs().get(db)
    if not path or not Path(path).exists():
        return _res("omni_db_info", None, "базы нет: %s" % db)
    con = sqlite3.connect("file:%s?mode=ro" % path, uri=True)
    try:
        tables = {}
        for name, sql in con.execute("SELECT name, sql FROM sqlite_master WHERE type='table'"):
            cols = [{"name": r[1], "type": r[2]} for r in con.execute("PRAGMA table_info(%s)" % name)]
            n = con.execute("SELECT COUNT(*) FROM %s" % name).fetchone()[0]
            tables[name] = {"columns": cols, "rows": n, "sql": sql}
        return _res("omni_db_info", {"db": str(path), "tables": tables})
    finally:
        con.close()


def tool_omni_db_query(db, sql, limit=100):
    path = _dbs().get(db)
    if not path or not Path(path).exists():
        return _res("omni_db_query", None, "базы нет: %s" % db)
    q = str(sql).strip().rstrip(";")
    if not q.lower().startswith("select"):
        return _res("omni_db_query", None, "только SELECT")
    if FORBIDDEN.search(q):
        return _res("omni_db_query", None, "запрещено: слова записи/PRAGMA в запросе")
    m = re.search(r"limit\s+(\d+)", q, re.I)
    if m:
        lim = int(m.group(1))
        if lim > MAX_LIMIT:
            q = re.sub(r"limit\s+\d+", "LIMIT %d" % MAX_LIMIT, q, flags=re.I)
            lim = MAX_LIMIT
    else:
        lim = min(int(limit or 100), MAX_LIMIT)
        q += " LIMIT %d" % lim
    con = sqlite3.connect("file:%s?mode=ro" % path, uri=True)
    try:
        cur = con.execute(q)
        cols = [d[0] for d in cur.description]
        rows = cur.fetchall()
        return _res("omni_db_query", {"db": str(path), "columns": cols,
                                     "rows": [list(r) for r in rows], "count": len(rows), "limit": lim})
    except Exception as e:
        return _res("omni_db_query", None, "запрос: %s" % e)
    finally:
        con.close()


def tool_omni_pipeline(steps=None):
    import tools_registry
    tools_registry.load_all()
    byname = {t["name"]: t for t in tools_registry.TOOLS}
    out = []
    for step in (steps or []):
        t = byname.get(step.get("tool"))
        if not t:
            out.append({"tool": step.get("tool"), "ok": False, "error": "инструмента нет в реестре"})
            continue
        try:
            r = t["fn"](**(step.get("params") or {}))
            out.append({"tool": t["name"], "ok": True, "result": r})
        except Exception as e:
            out.append({"tool": t["name"], "ok": False, "error": str(e)})
    ok = all(s["ok"] for s in out)
    return _res("omni_pipeline", out, None if out and ok else "цепочка пуста или есть ошибки")


TOOLS = [
    {"name": "omni_programs", "desc": "Карта подпрограмм дома: класс, статус, api/in|out, settings, база",
     "params": {}, "approval": False, "fn": tool_omni_programs},
    {"name": "omni_settings_get", "desc": "Чтение настроек подпрограммы (или одного ключа)",
     "params": {"prog": "id программы", "key": "ключ (необязательно)"}, "approval": False, "fn": tool_omni_settings_get},
    {"name": "omni_settings_set", "desc": "Атомарная запись настройки с бэкапом pre_, локом и журналом old->new",
     "params": {"prog": "id программы", "key": "ключ", "value": "значение", "login": "админ-вход"},
     "approval": True, "fn": tool_omni_settings_set},
    {"name": "omni_logs", "desc": "Хвост логов подпрограммы, поиск ошибок",
     "params": {"prog": "id программы", "tail": "строк хвоста", "search": "подстрока поиска"},
     "approval": False, "fn": tool_omni_logs},
    {"name": "omni_reports", "desc": "Список отчётов дома (по программе — необязательно)",
     "params": {"prog": "фильтр по имени", "limit": "сколько файлов"}, "approval": False, "fn": tool_omni_reports},
    {"name": "omni_db_info", "desc": "Таблицы/схемы SQLite-базы дома",
     "params": {"db": "agent.sqlite|harvest.db|plm_reader.db|skills_index.db"},
     "approval": False, "fn": tool_omni_db_info},
    {"name": "omni_db_query", "desc": "Read-only SELECT по базе дома (LIMIT <= 500)",
     "params": {"db": "имя базы", "sql": "SELECT-запрос", "limit": "лимит (макс 500)"},
     "approval": False, "fn": tool_omni_db_query},
    {"name": "omni_pipeline", "desc": "Цепочка инструментов с общим сводным отчётом",
     "params": {"steps": "[{tool, params}]"}, "approval": False, "fn": tool_omni_pipeline},
]
