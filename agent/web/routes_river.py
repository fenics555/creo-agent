# -*- coding: utf-8 -*-
"""web/routes_river.py — «Река времени» и «Цветок/Роза» витрины 8765 (Этап 3).

Источник правды по логике/палитре — старый GUI `plm_toolwin.py` и разведка
`D:\\AI\\tmp\\log\\reports\\REPORT_plm_extract_and_river_recon_2026-12-15.md` §3–4.
Палитра потоков Реки взята оттуда. Здесь — READ-ONLY агрегаторы (без записи, без Z:).

Ручки (уровень token, см. web/registry.py):
  GET /api/river/events  — снимок последних событий (git-репозитории, PLM-воркеры/home_log, сторож);
  GET /api/river/stream  — тот же поток по SSE (при ?poll=1 — один JSON-снимок);
  GET /api/flower/graph  — узлы-лепестки программ дома, связи (deps) и здоровье/нагрузка.

Всё защищено try/except: отсутствующий источник не роняет витрину.
"""
import json
import os
import re
import subprocess
import threading
import time

from web import auth
import core

_GUARD_ERRS = 0

# Палитра потоков Реки — из отчёта Этапа 1 (plm_toolwin.py:3721–3722).
RIVER_PALETTE = ["#5b8db8", "#6fbf7c", "#e8a33d", "#b07cd1", "#c47a3a",
                 "#4ab0b0", "#d16a8a", "#7f9c4a", "#8a7bd1", "#c9a227"]
RIVER_BG = "#fbfbfb"
TYPE_COLOR = {
    "commit": "#5b8db8", "edit": "#6fbf7c", "plm": "#b07cd1", "worker": "#4ab0b0",
    "error": "#d16a8a", "watch": "#e8a33d",
}
# V251 (слово владельца): Река — только осмысленные события (коммиты, правки, операции
# сканера/БД, запуски и ошибки). Технический мусор отсекается: строки статуса окна `[VIEW]`,
# квитации `[ACK]`, имена эстафет, поллинг Chrome-моста (`ext_poll`, `/api/ext/poll`).
JUNK_RE = re.compile(r"^\[VIEW\]|^\[ACK\]|ESTAFETA_|ext_poll|/api/ext/poll", re.I)
MEANINGFUL_RE = re.compile(r"КРАХ|ЗАЩИТА|ПЕТЛЯ|ВЫЛЕТЕЛ|ОШИБКА|ERROR|FATAL", re.I)
# Цвета колец Розы/DOWN/UP/MFG — из отчёта Этапа 1 (plm_toolwin.py:4338–4339,4356).
FLOWER_DOWN = ["#7cb87c", "#99cba9", "#b8ddc4", "#d4ecdc"]
FLOWER_UP = ["#7cb4dc", "#9cc9e8", "#bcdcee", "#d8ecf6"]
FLOWER_MFG = "#e8a33d"
FLOWER_TAIL = "#c9cfd6"

_TOOLS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_AI = os.path.dirname(_TOOLS)
REPOS = [
    ("tools", _TOOLS),
    ("repo", os.path.join(_AI, "repo")),
    ("session_manager", os.path.join(_TOOLS, "session_manager")),
    ("plm_reader", os.path.join(_TOOLS, "plm_reader")),
]
HOME_LOG_DIR = os.path.join(_AI, "log", "home")
INBOX = os.path.join(_AI, "INBOX.md")
PLM_DB_DIR = os.path.join(_TOOLS, "plm_reader", "db")
_CREATE_NO_WINDOW = 0x08000000

_CACHE = {}
_CACHE_LOCK = threading.Lock()


def _cache(key, ttl, fn):
    now = time.time()
    with _CACHE_LOCK:
        v = _CACHE.get(key)
        if v and now - v[0] < ttl:
            return v[1]
    val = fn()
    with _CACHE_LOCK:
        _CACHE[key] = (now, val)
    return val


def _run(argv, cwd=None, timeout=6):
    try:
        p = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, timeout=timeout,
                           errors="replace", creationflags=_CREATE_NO_WINDOW)
        return p.stdout or ""
    except Exception:
        return ""


def _git_events(repo, root, limit=40):
    def build():
        if not os.path.isdir(os.path.join(root, ".git")):
            return []
        out = _run(["git", "-C", root, "log", "-n", str(limit),
                    "--pretty=format:%h\x1f%an\x1f%at\x1f%s"], timeout=8)
        evs = []
        for line in (out or "").splitlines():
            parts = line.split("\x1f")
            if len(parts) < 4:
                continue
            h, who, at, subj = parts[0], parts[1], parts[2], "\x1f".join(parts[3:])
            try:
                ts = float(at)
            except Exception:
                continue
            evs.append({"ts": ts, "iso": time.strftime("%Y-%m-%d %H:%M", time.localtime(ts)),
                        "repo": repo, "layer": "git", "type": "commit",
                        "title": subj[:200], "who": who, "ref": h,
                        "color": TYPE_COLOR["commit"]})
        dirty = _run(["git", "-C", root, "status", "--porcelain"], timeout=8)
        n_dirty = len([x for x in (dirty or "").splitlines() if x.strip()])
        if n_dirty:
            evs.insert(0, {"ts": time.time(), "iso": time.strftime("%Y-%m-%d %H:%M"),
                           "repo": repo, "layer": "git", "type": "edit",
                           "title": "незакоммиченных изменений: %d" % n_dirty,
                           "who": "working tree", "ref": "",
                           "color": TYPE_COLOR["edit"]})
        return evs
    return _cache("git:" + repo, 8, build)


def _tail_lines(path, max_lines=200, max_bytes=262144):
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as f:
            if size > max_bytes:
                f.seek(size - max_bytes)
                f.readline()  # отбросить обрезанную первую строку
            data = f.read()
        return data.decode("utf-8", "replace").splitlines()[-max_lines:]
    except Exception:
        return []


def _home_events(limit=120):
    def build():
        files = []
        try:
            files = sorted([f for f in os.listdir(HOME_LOG_DIR) if f.endswith(".jsonl")],
                           reverse=True)[:1]
        except Exception:
            files = []
        if not files:
            return []
        evs = []
        for line in _tail_lines(os.path.join(HOME_LOG_DIR, files[0]), 400):
            line = line.strip()
            if not line:
                continue
            try:
                d = json.loads(line)
            except Exception:
                continue
            layer = str(d.get("layer") or d.get("слой") or "").upper()
            program = str(d.get("program") or d.get("программа") or d.get("app") or "")
            level = str(d.get("level") or d.get("уровень") or "").upper()
            if layer not in ("PLM", "BRIDGE") and "plm" not in program.lower():
                continue
            sub = str(d.get("sublayer") or d.get("подслой") or "").lower()
            etype = "error" if level in ("ERROR", "FATAL") else ("worker" if sub in ("worker", "scanner", "db") else "plm")
            ts = d.get("ts") or d.get("time") or d.get("время")
            try:
                ts = float(ts)
            except Exception:
                ts = time.time()
            if ts and ts > 1e12:  # ms
                ts = ts / 1000.0
            event = str(d.get("event") or d.get("event_name") or d.get("op") or "")
            msg = str(d.get("msg") or d.get("message") or "")
            # V250: поллинг Chrome-моста — технический спам, в Реку не попадает
            # (значимые ошибки BRIDGE остаются).
            if level not in ("ERROR", "FATAL") and (event == "ext_poll" or "/api/ext/poll" in msg):
                continue
            title = (event + (" · " + msg if msg else "")).strip()[:200] or program or "PLM"
            evs.append({"ts": float(ts or time.time()),
                        "iso": time.strftime("%Y-%m-%d %H:%M", time.localtime(ts or time.time())),
                        "repo": "plm_reader", "layer": "plm", "type": etype,
                        "title": title, "who": program or layer, "ref": str(d.get("run_id") or ""),
                        "color": TYPE_COLOR[etype]})
        evs.sort(key=lambda e: e["ts"], reverse=True)
        return evs[:limit]
    return _cache("home", 6, build)


def _worker_events():
    def build():
        evs = []
        now = time.time()
        for name, label in ((".db_worker.json", "db_worker"), (".analog_worker.json", "analog_index"),
                            (".geo_worker.json", "geo_similarity"), (".features_backfill.json", "features_backfill")):
            p = os.path.join(PLM_DB_DIR, name)
            try:
                with open(p, encoding="utf-8") as f:
                    d = json.load(f)
            except Exception:
                continue
            status = str(d.get("status") or d.get("state") or "ok")
            etype = "error" if status.lower() in ("error", "fail", "failed") else "worker"
            evs.append({"ts": float(d.get("ts") or d.get("updated") or now), "iso": time.strftime("%Y-%m-%d %H:%M"),
                        "repo": "plm_reader", "layer": "worker", "type": etype,
                        "title": "%s: %s%s" % (label, status, (" · " + str(d.get("progress"))) if d.get("progress") else ""),
                        "who": "PLM worker", "ref": str(d.get("run_id") or ""),
                        "color": TYPE_COLOR[etype]})
        return evs
    return _cache("workers", 6, build)


def _watch_events(limit=40):
    def build():
        evs = []
        for line in _tail_lines(INBOX, 80):
            line = line.strip()
            if not line or JUNK_RE.search(line):
                continue          # V251: `[VIEW]`/`[ACK]`/эстафеты — технический мусор, не событие
            if not MEANINGFUL_RE.search(line):
                continue          # только осмысленное: крах, защита, петля, ошибка
            etype = "error" if ("КРАХ" in line or "ЗАЩИТА" in line) else "watch"
            m = re.search(r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})", line)
            ts = time.time()
            if m:
                try:
                    ts = time.mktime(time.strptime(m.group(1), "%Y-%m-%d %H:%M:%S"))
                except Exception:
                    ts = time.time()
            evs.append({"ts": ts, "iso": time.strftime("%Y-%m-%d %H:%M", time.localtime(ts)),
                        "repo": "watch", "layer": "watch", "type": etype,
                        "title": line[:200], "who": "loop_watch", "ref": "",
                        "color": TYPE_COLOR[etype]})
        return evs[-limit:][::-1]
    return _cache("watch", 6, build)


def _all_events():
    evs = []
    for repo, root in REPOS:
        try:
            evs += _git_events(repo, root)
        except Exception:
            pass
    for fn in (_home_events, _worker_events, _watch_events):
        try:
            evs += fn()
        except Exception:
            pass
    evs.sort(key=lambda e: e.get("ts") or 0, reverse=True)
    # V251: финальная чистка — в поток не попадают технические строки.
    return [e for e in evs if not JUNK_RE.search(str(e.get("title") or ""))]


def river_events(qs):
    repos = (qs.get("repos") or ["all"])[0]
    layers = (qs.get("layers") or ["all"])[0]
    types = (qs.get("types") or ["all"])[0]
    q = (qs.get("q") or [""])[0].lower().strip()
    try:
        limit = max(1, min(int((qs.get("limit") or ["200"])[0] or 200), 1000))
    except Exception:
        limit = 200
    try:
        hours = float((qs.get("hours") or ["0"])[0] or 0)
    except Exception:
        hours = 0
    cutoff = time.time() - hours * 3600 if hours > 0 else 0
    rset = set() if repos in ("", "all") else set(repos.split(","))
    lset = set() if layers in ("", "all") else set(layers.split(","))
    tset = set() if types in ("", "all") else set(types.split(","))
    out = []
    for e in _all_events():
        if cutoff and (e.get("ts") or 0) < cutoff:
            continue
        if rset and e.get("repo") not in rset:
            continue
        if lset and e.get("layer") not in lset:
            continue
        if tset and e.get("type") not in tset:
            continue
        if q and q not in ((e.get("title") or "") + " " + (e.get("who") or "")).lower():
            continue
        out.append(e)
        if len(out) >= limit:
            break
    counts = {}
    for e in out:
        counts[e.get("type") or "?"] = counts.get(e.get("type") or "?", 0) + 1
    return {"ok": True, "generated": time.time(),
            "generated_iso": time.strftime("%Y-%m-%d %H:%M:%S"),
            "count": len(out), "counts": counts, "palette": RIVER_PALETTE,
            "bg": RIVER_BG, "events": out}


def _count_py(d):
    n = 0
    try:
        for ent in os.scandir(d):
            if ent.is_file() and ent.name.endswith(".py"):
                n += 1
    except Exception:
        pass
    return n


def _read_tool(dirp):
    try:
        with open(os.path.join(dirp, "tool.json"), encoding="utf-8-sig") as f:
            return json.load(f)
    except Exception:
        return None


def _programs():
    def build():
        agent_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # .../agent
        roots = [agent_root, _TOOLS]
        progs, seen = [], set()
        for root in roots:
            try:
                names = sorted(os.listdir(root))
            except Exception:
                continue
            for name in names:
                p = os.path.join(root, name)
                if not (os.path.isdir(p) and os.path.isfile(os.path.join(p, "tool.json"))):
                    continue
                d = _read_tool(p) or {}
                pid = str(d.get("id") or name)
                if pid in seen:
                    continue
                seen.add(pid)
                progs.append({"id": pid, "dir": p, "title": d.get("title") or pid,
                              "class": str(d.get("class") or ""), "group": str(d.get("group") or ""),
                              "version": str(d.get("version") or ""),
                              "deps": [str(x) for x in (d.get("deps") or [])],
                              "files": _count_py(p)})
        return progs
    return _cache("programs", 20, build)


def flower_graph_data():
    progs = _programs()
    ids = {p["id"] for p in progs}
    # известные не-программные зависимости, которые не являются отдельной программой
    thirdparty = {"plm_bridge", "creo_ops_tools", "ui_common", "creo_read"}
    nodes, edges = [], []
    seen_edges = set()
    groups = {}
    for p in progs:
        groups.setdefault(p["group"] or p["class"] or "home", len(groups))
    for p in progs:
        gi = groups.get(p["group"] or p["class"] or "home", 0)
        color = RIVER_PALETTE[gi % len(RIVER_PALETTE)]
        health = "ok" if p["version"] else "warn"
        nodes.append({"id": p["id"], "title": p["title"], "class": p["class"],
                      "group": p["group"], "version": p["version"],
                      "weight": max(1, min(p["files"], 60)), "files": p["files"],
                      "health": health, "color": color})
    for p in progs:
        for dep in p["deps"]:
            name = str(dep).replace("\\", "/").split("/")[-1]
            if name.endswith(".py"):
                name = name[:-3]
            target = name if (name in ids or name in thirdparty) else None
            if target and target != p["id"]:
                key = (p["id"], target)
                if key not in seen_edges:
                    seen_edges.add(key)
                    edges.append({"source": p["id"], "target": target})
    # «лепестки»: круговые веса для радиальной раскладки (радиус ∝ weight)
    total = sum(n["weight"] for n in nodes) or 1
    acc = 0.0
    for n in nodes:
        n["angle0"] = round(acc / total, 4)
        acc += n["weight"]
        n["angle1"] = round(acc / total, 4)
    return {"ok": True, "generated": time.time(),
            "generated_iso": time.strftime("%Y-%m-%d %H:%M:%S"),
            "palette": RIVER_PALETTE, "down": FLOWER_DOWN, "up": FLOWER_UP,
            "mfg": FLOWER_MFG, "tail": FLOWER_TAIL,
            "nodes": nodes, "edges": edges,
            "count": len(nodes), "links": len(edges)}


# ── SSE / dispatch ──────────────────────────────────────────────────────────
def _sse_frame(obj):
    return ("data: " + json.dumps(obj, ensure_ascii=False) + "\n\n").encode("utf-8")


def _stream(handler, qs):
    poll = (qs.get("poll") or [""])[0] in ("1", "true")
    if poll:
        return auth.json_response(handler, river_events(qs))
    try:
        handler.send_response(200)
        handler.send_header("Content-Type", "text/event-stream; charset=utf-8")
        handler.send_header("Cache-Control", "no-store")
        handler.send_header("Connection", "close")
        handler.end_headers()
    except Exception:
        return True
    frames = 0
    try:
        while frames < 4:
            snap = river_events(qs)
            handler.wfile.write(_sse_frame(snap))
            handler.wfile.flush()
            frames += 1
            time.sleep(1.5)
    except Exception as e:
        global _GUARD_ERRS
        _GUARD_ERRS += 1
        if _GUARD_ERRS == 1:  # анти-спам: однократно
            if isinstance(e, ConnectionError):  # клиент закрыт — ожидаемо
                core.log("WARN river SSE: вывод клиенту прерван — соединение закрыто")
            else:
                core.log("ERROR river SSE: сбор или вывод не удался: %s" % e)
    return True


def handle_get(handler, p, qs):
    if p == "/api/river/events":
        return auth.json_response(handler, river_events(qs))
    if p == "/api/river/stream":
        return _stream(handler, qs)
    if p == "/api/flower/graph":
        return auth.json_response(handler, flower_graph_data())
    return False


def handle_post(handler, p, b):
    return False
