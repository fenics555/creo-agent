# -*- coding: utf-8 -*-
"""plm_nav_api.py — READ-ONLY API нового PLM-пульта (/plm/) поверх ЛОКАЛЬНОЙ базы.

Только локальная база `plm_reader\\db\\plm_reader.db`; боевая шара Z:\\ не адресуется.
Запись — только через защищённые scan/worker-обёртки по apply=true; чтение — mode=ro.
"""
import csv
import html
import importlib.util
import io
import json
import os
import re
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

from web import auth

AGENT_DIR = Path(__file__).resolve().parent
PLM_DIR = AGENT_DIR / "plm_reader"
LOCAL_DB = PLM_DIR / "db" / "plm_reader.db"
MEDIA_DIR = LOCAL_DB.parent / "media"
PREVIEW_HTTP = "http://127.0.0.1:8767"
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_FASTENER = re.compile(r"(DIN|ISO|ГОСТ|BOLT|SCREW|NUT|WASHER|БОЛТ|ГАЙК|ШАЙБ|ШПИЛЬК|ШАЙБА)", re.I)
_SERVICE = re.compile(r"(SBORKA_MM|SBORKA_MFG|MFG_NC|MM_PART|TEMPLATE|REGEN_BACKUP|^NONE$)", re.I)
_RUN = {"scan": None, "worker": None}


def _db():
    return str(LOCAL_DB)


def _con():
    if not LOCAL_DB.is_file():
        raise FileNotFoundError("локальная база PLM не найдена: %s" % LOCAL_DB)
    uri = "file:%s?mode=ro" % urllib.parse.quote(str(LOCAL_DB).replace("\\", "/"))
    con = sqlite3.connect(uri, uri=True, timeout=8)
    con.row_factory = sqlite3.Row
    return con


def _rows(sql, args=(), limit=None):
    con = _con()
    try:
        rows = [dict(r) for r in con.execute(sql, args).fetchall()]
    finally:
        con.close()
    return rows[:limit] if limit else rows


def _one(sql, args=()):
    rows = _rows(sql, args, 1)
    return rows[0] if rows else None


def _safe_model(model):
    m = urllib.parse.unquote(str(model or "")).strip()
    if not m or len(m) > 260 or ".." in m or "/" in m or "\\" in m:
        raise ValueError("недопустимая модель")
    return m


def _is_service(text):
    return bool(_SERVICE.search(str(text or "")))


def _is_fastener(text):
    return bool(_FASTENER.search(str(text or "")))


def _node_exists(con, model):
    r = con.execute("SELECT * FROM graph_nodes WHERE model=? COLLATE NOCASE", (model,)).fetchone()
    return dict(r) if r else None


def _snapshot(con, model):
    rows = con.execute(
        "SELECT * FROM snapshots WHERE model=? COLLATE NOCASE "
        "ORDER BY (COALESCE(designation,'')<>'') DESC, (COALESCE(name,'')<>'') DESC, mtime DESC LIMIT 1",
        (model,)).fetchall()
    return dict(rows[0]) if rows else {}


def _node_card(con, model):
    g = _node_exists(con, model) or {}
    s = _snapshot(con, model)
    media = con.execute("SELECT id, preview_fmt FROM media WHERE model=? COLLATE NOCASE "
                        "AND preview_blob IS NOT NULL ORDER BY ts DESC LIMIT 1", (model,)).fetchone()
    drawing = con.execute("SELECT sheet_size FROM drawing WHERE model=? COLLATE NOCASE LIMIT 1",
                          (model,)).fetchone()
    down = con.execute(
        "SELECT COUNT(DISTINCT child) FROM links WHERE parent=? COLLATE NOCASE "
        "AND (origin IS NULL OR origin<>'built') "
        "AND (source IS NULL OR source NOT IN ('mentions','family'))", (model,)).fetchone()[0]
    up = con.execute(
        "SELECT COUNT(DISTINCT parent) FROM links WHERE child=? COLLATE NOCASE "
        "AND (origin IS NULL OR origin<>'built') "
        "AND (source IS NULL OR source NOT IN ('mentions','family'))", (model,)).fetchone()[0]
    return {
        "model": model,
        "kind": g.get("kind") or "",
        "folder": g.get("folder") or s.get("folder") or "",
        "path": g.get("path") or s.get("path") or "",
        "designation": s.get("designation") or "",
        "name": s.get("name") or "",
        "material": g.get("material") or s.get("material") or "",
        "rev": g.get("rev") or s.get("rev") or "",
        "volume": g.get("volume") or s.get("volume") or 0,
        "n_down": down or 0,
        "n_up": up or 0,
        "has_media": bool(g.get("has_media") or media),
        "media_id": media["id"] if media else None,
        "preview_fmt": media["preview_fmt"] if media else "",
        "has_drawing": bool(drawing),
        "sheet_size": drawing["sheet_size"] if drawing else "",
        "mtime": s.get("mtime") or 0,
        "role": s.get("role") or "",
    }


def _edge_rows(con, model, direction, depth, f):
    """BFS по graph_edges с фильтрами; возвращает (nodes, edges)."""
    seen = {model.upper()}
    frontier = [model]
    nodes = {}
    edges = []
    channels = set(f.get("channels") or [])
    kinds = set(f.get("kinds") or [])
    qmin = int(f.get("qty_min") or 1)
    hide_mentions = bool(f.get("hide_mentions", True))
    hide_built = bool(f.get("hide_built", True))
    hide_service = bool(f.get("hide_service", True))
    hide_fasteners = bool(f.get("hide_fasteners", False))
    for _level in range(max(1, min(int(depth or 1), 8))):
        if not frontier:
            break
        next_frontier = []
        for cur in frontier:
            if direction == "up":
                rows = con.execute(
                    'SELECT "from" AS peer, * FROM graph_edges WHERE "to"=? COLLATE NOCASE '
                    'UNION ALL SELECT "to" AS peer, * FROM graph_edges WHERE "from"=? COLLATE NOCASE AND dir=\'up\'',
                    (cur, cur)).fetchall()
            else:
                rows = con.execute(
                    'SELECT "to" AS peer, * FROM graph_edges WHERE "from"=? COLLATE NOCASE AND dir<>\'up\' '
                    'UNION ALL SELECT "from" AS peer, * FROM graph_edges WHERE "to"=? COLLATE NOCASE AND dir=\'up\'',
                    (cur, cur)).fetchall()
            for r in rows:
                d = dict(r)
                ch = d.get("channel") or ""
                k = d.get("kind") or ""
                if channels and ch not in channels:
                    continue
                if kinds and k not in kinds:
                    continue
                if hide_mentions and ch == "mentions":
                    continue
                if hide_built and d.get("origin") == "built":
                    continue
                if int(d.get("qty") or 1) < qmin:
                    continue
                peer = d.get("peer") or ""
                if not peer or _is_service(peer) and hide_service:
                    continue
                card = _node_card(con, peer)
                if hide_fasteners and _is_fastener(card.get("designation") or peer or card.get("name")):
                    continue
                nodes[peer] = card
                edges.append({"from": d.get("from"), "to": d.get("to"), "kind": k,
                              "dir": d.get("dir"), "origin": d.get("origin"),
                              "qty": d.get("qty") or 1, "channel": ch})
                if peer.upper() not in seen:
                    seen.add(peer.upper())
                    next_frontier.append(peer)
        frontier = next_frontier
    return list(nodes.values()), edges


def _filter_nodes(nodes, f):
    q = str(f.get("q") or "").lower().strip()
    kind = str(f.get("kind") or "").upper()
    material = str(f.get("material") or "").lower().strip()
    hide_service = bool(f.get("hide_service", True))
    hide_fasteners = bool(f.get("hide_fasteners", False))
    out = []
    for n in nodes:
        if kind and kind not in (n.get("kind") or "").upper():
            continue
        if material and material not in (n.get("material") or "").lower():
            continue
        if hide_service and _is_service(n.get("model")) or hide_service and _is_service(n.get("designation")):
            continue
        if hide_fasteners and _is_fastener((n.get("designation") or "") + " " + (n.get("name") or "")):
            continue
        if q and q not in ((n.get("model") or "") + " " + (n.get("designation") or "") + " " +
                           (n.get("name") or "") + " " + (n.get("material") or "") + " " +
                           (n.get("path") or "")).lower():
            continue
        out.append(n)
    return out


def _dedupe(nodes):
    seen, out = set(), []
    for n in nodes:
        key = ((n.get("designation") or "").upper().strip(),
               (n.get("rev") or "").upper().strip())
        if key != ("", "") and key in seen:
            continue
        if key != ("", ""):
            seen.add(key)
        out.append(n)
    return out


def tops(params=None):
    f = params or {}
    lim = max(1, min(int(f.get("limit") or 60), 500))
    off = max(0, int(f.get("offset") or 0))
    con = _con()
    try:
        rows = con.execute(
            "SELECT DISTINCT parent AS model FROM links "
            "WHERE (origin IS NULL OR origin<>'built') "
            "AND (source IS NULL OR source NOT IN ('mentions','family')) "
            "AND parent NOT IN (SELECT child FROM links WHERE (origin IS NULL OR origin<>'built') "
            "AND (source IS NULL OR source NOT IN ('mentions','family'))) "
            "ORDER BY parent").fetchall()
        if not rows:
            rows = con.execute(
                "SELECT model FROM graph_nodes WHERE n_down>0 ORDER BY model").fetchall()
        cards = []
        for r in rows:
            m = dict(r).get("model")
            if not m:
                continue
            cards.append(_node_card(con, m))
    finally:
        con.close()
    cards = _filter_nodes(cards, f)
    if f.get("hide_duplicates"):
        cards = _dedupe(cards)
    sort = str(f.get("sort") or "name")
    if sort == "children":
        cards.sort(key=lambda x: (-(x.get("n_down") or 0), x.get("designation") or x.get("model")))
    elif sort == "date":
        cards.sort(key=lambda x: -(x.get("mtime") or 0))
    else:
        cards.sort(key=lambda x: (x.get("designation") or x.get("model") or "").lower())
    total = len(cards)
    return {"ok": True, "items": cards[off:off + lim], "total": total,
            "shown": len(cards[off:off + lim]), "db": _db()}


def node(model):
    model = _safe_model(model)
    con = _con()
    try:
        card = _node_card(con, model)
        if not card.get("kind") and not card.get("path"):
            return {"ok": False, "error": "узел не найден", "model": model}
        return {"ok": True, "item": card}
    finally:
        con.close()


def children(params=None):
    f = params or {}
    model = _safe_model(f.get("model"))
    con = _con()
    try:
        nodes, edges = _edge_rows(con, model, "down", f.get("depth") or 1, f)
        return {"ok": True, "model": model, "items": nodes, "edges": edges,
                "total": len(nodes)}
    finally:
        con.close()


def parents(params=None):
    f = params or {}
    model = _safe_model(f.get("model"))
    con = _con()
    try:
        nodes, edges = _edge_rows(con, model, "up", f.get("depth") or 2, f)
        return {"ok": True, "model": model, "items": nodes, "edges": edges,
                "total": len(nodes)}
    finally:
        con.close()


def search(q, limit=40):
    q = str(q or "").strip()
    if not q:
        return {"ok": True, "items": [], "total": 0}
    like = "%" + q.replace("%", "\\%") + "%"
    con = _con()
    try:
        rows = con.execute(
            "SELECT model, MAX(designation) AS designation, MAX(name) AS name, "
            "MAX(material) AS material, MAX(path) AS path, MAX(mtime) AS mtime "
            "FROM snapshots WHERE model LIKE ? OR designation LIKE ? OR name LIKE ? "
            "OR material LIKE ? OR path LIKE ? GROUP BY model "
            "ORDER BY (UPPER(designation)=UPPER(?)) DESC, designation, model LIMIT ?",
            (like, like, like, like, like, q, int(limit))).fetchall()
        items = []
        for r in rows[:int(limit)]:
            d = dict(r)
            card = _node_card(con, d["model"])
            if not card.get("designation"):
                card.update(designation=d.get("designation") or "", name=d.get("name") or "",
                            material=d.get("material") or "")
            items.append(card)
        return {"ok": True, "items": items, "total": len(items), "q": q}
    finally:
        con.close()


def query(f):
    f = f or {}
    model = f.get("model")
    if model:
        model = _safe_model(model)
        con = _con()
        try:
            direction = "up" if f.get("direction") == "up" else "down"
            nodes, edges = _edge_rows(con, model, direction, f.get("depth") or 2, f)
            if f.get("hide_singles"):
                nodes = [n for n in nodes if not (n.get("n_up") == 0 or n.get("n_down") == 0)]
            nodes = _filter_nodes(nodes, f)
            return {"ok": True, "model": model, "items": nodes, "edges": edges,
                    "total": len(nodes), "shown": len(nodes)}
        finally:
            con.close()
    lim = max(1, min(int(f.get("limit") or 200), 2000))
    con = _con()
    try:
        rows = con.execute("SELECT * FROM graph_nodes ORDER BY n_down DESC, model LIMIT ?",
                           (lim * 3,)).fetchall()
        nodes = [_node_card(con, dict(r)["model"]) for r in rows]
    finally:
        con.close()
    nodes = _filter_nodes(nodes, f)
    if f.get("hide_duplicates"):
        nodes = _dedupe(nodes)
    if f.get("hide_singles"):
        nodes = [n for n in nodes if not (n.get("n_up") == 0 or n.get("n_down") == 0)]
    total = len(nodes)
    nodes = nodes[:lim]
    return {"ok": True, "items": nodes, "edges": [], "total": total, "shown": len(nodes)}


def consolidated(model, depth=8, f=None):
    model = _safe_model(model)
    f = f or {}
    depth = max(1, min(int(depth or 8), 12))
    hide_fast = bool(f.get("hide_fasteners", False))
    con = _con()
    try:
        rows = con.execute(
            "WITH RECURSIVE bom(root, child, lvl, qty, path) AS ("
            " SELECT parent, child, 1, COALESCE(qty,1), parent||'>'||child FROM links"
            "  WHERE parent=? COLLATE NOCASE AND (source IS NULL OR source NOT IN ('mentions','family'))"
            "   AND (origin IS NULL OR origin<>'built')"
            " UNION ALL"
            " SELECT b.root, l.child, b.lvl+1, b.qty*COALESCE(l.qty,1), b.path||'>'||l.child"
            "  FROM bom b JOIN links l ON l.parent=b.child"
            "  WHERE instr(b.path, '>'||l.child)=0 AND b.lvl < ?"
            "   AND (l.source IS NULL OR l.source NOT IN ('mentions','family'))"
            "   AND (l.origin IS NULL OR l.origin<>'built')"
            ") SELECT child, SUM(qty) AS total, MAX(lvl) AS max_lvl FROM bom "
            "GROUP BY child ORDER BY total DESC, child", (model, depth)).fetchall()
        items = []
        for r in rows:
            d = dict(r)
            card = _node_card(con, d["child"])
            if _is_service(card.get("model")):
                continue
            if hide_fast and _is_fastener((card.get("designation") or "") + " " + (card.get("name") or "")):
                continue
            card.update(qty=d.get("total") or 0, lvl=d.get("max_lvl") or 0)
            items.append(card)
        return {"ok": True, "model": model, "items": items, "total": len(items),
                "qty_sum": sum(int(i.get("qty") or 0) for i in items)}
    finally:
        con.close()


def preview_bytes(model):
    model = _safe_model(model)
    con = _con()
    try:
        row = con.execute("SELECT id, preview_blob, preview_fmt FROM media WHERE model=? COLLATE NOCASE "
                          "ORDER BY ts DESC LIMIT 1", (model,)).fetchone()
    finally:
        con.close()
    if row and row["preview_blob"]:
        return bytes(row["preview_blob"]), (row["preview_fmt"] or "png")
    mid = row["id"] if row else None
    if mid:
        try:
            with urllib.request.urlopen("%s/preview/%s" % (PREVIEW_HTTP, mid), timeout=3) as r:
                b = r.read()
                ct = r.headers.get("Content-Type") or "image/png"
                fmt = "jpg" if "jpeg" in ct or "jpg" in ct else "png"
                return b, fmt
        except Exception:
            pass
    return None, None


def scan_status():
    lock = LOCAL_DB.parent / "plm.lock"
    worker_state = LOCAL_DB.parent / ".db_worker.json"
    out = {"ok": True, "db": _db(), "db_exists": LOCAL_DB.is_file(),
           "db_mtime": LOCAL_DB.stat().st_mtime if LOCAL_DB.is_file() else 0,
           "db_size": LOCAL_DB.stat().st_size if LOCAL_DB.is_file() else 0,
           "scan": {}, "worker": {}}
    try:
        if lock.is_file():
            out["scan"] = json.loads(lock.read_text(encoding="utf-8"))
            out["scan"]["locked"] = True
        else:
            out["scan"] = {"locked": False}
    except Exception as e:
        out["scan"] = {"locked": False, "error": str(e)}
    try:
        if worker_state.is_file():
            out["worker"] = json.loads(worker_state.read_text(encoding="utf-8"))
    except Exception:
        pass
    try:
        con = _con()
        counts = {}
        for name in ("snapshots", "graph_nodes", "graph_edges"):
            try:
                counts[name] = con.execute("SELECT COUNT(*) FROM " + name).fetchone()[0]
            except Exception:
                counts[name] = -1
        try:
            counts["media_blob"] = con.execute(
                "SELECT COUNT(*) FROM media WHERE preview_blob IS NOT NULL").fetchone()[0]
        except Exception:
            counts["media_blob"] = -1
        con.close()
        out["counts"] = counts
    except Exception as e:
        out["counts"] = {}
        out["counts_error"] = str(e)
    out["scan_running"] = bool(out["scan"].get("locked"))
    out["worker_running"] = bool(_RUN["worker"] and _RUN["worker"].is_alive())
    return out


def _safe_roots(roots):
    good, bad = [], []
    for r in roots or []:
        s = str(r or "").strip()
        if not s:
            continue
        if re.match(r"^[Zz]:", s) or s.upper().startswith("\\\\"):
            bad.append(s)
            continue
        if re.match(r"^[Dd]:[\\/]", s):
            good.append(s)
        else:
            bad.append(s)
    return good, bad


def scan_start(roots=None, full=False, max_mb=8):
    roots = roots or []
    good, bad = _safe_roots(roots)
    if bad or not good:
        return {"ok": False, "error": "скан запрещён: только локальные D:\\ пути; Z:/UNC не трогаем",
                "bad": bad, "allowed": good}
    if _RUN["scan"] and _RUN["scan"].is_alive():
        return {"ok": False, "error": "скан уже идёт"}

    def _run():
        try:
            os.environ["PLM_DATA_DIR"] = str(LOCAL_DB.parent)
            os.environ["PLM_DB"] = str(LOCAL_DB)
            sys.path.insert(0, str(PLM_DIR))
            spec = importlib.util.spec_from_file_location("plm_nav_engine", str(PLM_DIR / "engine.py"))
            eng = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(eng)
            eng.set_base_dir(str(LOCAL_DB.parent))
            eng.scan_to_base(good, max_mb=float(max_mb), limit=0, full=bool(full),
                             exclude=[], recurse=True, latest_only=True)
        except BaseException as e:
            import traceback
            (LOCAL_DB.parent / "nav_scan_error.log").write_text(
                traceback.format_exc(), encoding="utf-8")

    t = threading.Thread(target=_run, daemon=True, name="plm-nav-scan")
    _RUN["scan"] = t
    t.start()
    return {"ok": True, "msg": "скан запущен (локальная база)", "roots": good}


def worker_run(apply=False, phases=None, batch=200):
    if _RUN["worker"] and _RUN["worker"].is_alive():
        return {"ok": False, "error": "db_worker уже идёт"}
    sys.path.insert(0, str(PLM_DIR))
    import plm_db_worker as W  # noqa: E402

    def _run():
        try:
            W.run(str(LOCAL_DB), phases=tuple(phases or ("A1", "A2", "B")),
                  apply=bool(apply), batch=int(batch))
        except Exception as e:
            (LOCAL_DB.parent / "nav_worker_error.log").write_text(str(e), encoding="utf-8")

    t = threading.Thread(target=_run, daemon=True, name="plm-nav-worker")
    _RUN["worker"] = t
    t.start()
    return {"ok": True, "msg": "db_worker запущен", "apply": bool(apply)}


def worker_diagnose():
    sys.path.insert(0, str(PLM_DIR))
    import plm_db_worker as W  # noqa: E402
    try:
        return {"ok": True, "data": W.diagnose(str(LOCAL_DB))}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def _resolve_series(values):
    if isinstance(values, list):
        return [str(v) for v in values if v]
    if isinstance(values, str) and values.strip():
        return [v for v in values.split(",") if v.strip()]
    return []


def _filters_from_qs(qs):
    f = {}
    for k in ("q", "kind", "material", "sort", "model", "direction"):
        f[k] = (qs.get(k) or [""])[0]
    for k in ("limit", "offset", "depth", "qty_min"):
        try:
            f[k] = int((qs.get(k) or ["0"])[0] or 0)
        except Exception:
            f[k] = 0
    for k in ("channels", "kinds", "dirs"):
        f[k] = _resolve_series(qs.get(k) or [])
    for k in ("hide_fasteners", "hide_singles", "hide_service", "hide_mentions", "hide_built", "hide_duplicates"):
        v = (qs.get(k) or ["1" if k in ("hide_service", "hide_mentions", "hide_built") else "0"])[0]
        f[k] = v not in ("0", "false", "False")
    return f


def _send_bytes(handler, data, ctype, filename=None):
    handler.send_response(200)
    handler.send_header("Content-Type", ctype)
    handler.send_header("Content-Length", str(len(data)))
    handler.send_header("Cache-Control", "no-store")
    if filename:
        handler.send_header("Content-Disposition", 'attachment; filename="%s"' % filename)
    handler.end_headers()
    handler.wfile.write(data)
    return True


def _bom_csv(model, items):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["model", "designation", "name", "rev", "material", "qty", "lvl", "kind", "has_drawing"])
    for i in items:
        w.writerow([i.get("model"), i.get("designation"), i.get("name"), i.get("rev"),
                    i.get("material"), i.get("qty"), i.get("lvl"), i.get("kind"),
                    "да" if i.get("has_drawing") else "нет"])
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


def _bom_html(model, items):
    esc = html.escape
    rows = "".join(
        "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
            esc(str(i.get("model") or "")), esc(i.get("designation") or ""), esc(i.get("name") or ""),
            esc(i.get("rev") or ""), esc(i.get("material") or ""), i.get("qty") or 0, i.get("lvl") or 0)
        for i in items)
    body = ("<!doctype html><meta charset='utf-8'><title>Consolidated BOM %s</title>"
            "<style>body{font:14px Segoe UI,Arial;margin:24px}table{border-collapse:collapse;width:100%%}"
            "th,td{border:1px solid #ccc;padding:6px 8px;text-align:left}th{background:#eef}"
            "h1{font-size:18px}</style><h1>Сводный BOM: %s</h1>"
            "<table><tr><th>Модель</th><th>Обозначение</th><th>Наименование</th><th>Ревизия</th>"
            "<th>Материал</th><th>Кол-во</th><th>Ур.</th></tr>%s</table>"
            "<p>Всего позиций: %d</p>") % (esc(model), esc(model), rows, len(items))
    return body.encode("utf-8")


def handle_get(handler, p, qs):
    try:
        if p == "/api/plm/tops":
            return auth.json_response(handler, tops(_filters_from_qs(qs)))
        if p == "/api/plm/search":
            q = (qs.get("q") or [""])[0]
            lim = int((qs.get("limit") or ["40"])[0] or 40)
            return auth.json_response(handler, search(q, lim))
        if p == "/api/plm/children":
            return auth.json_response(handler, children(_filters_from_qs(qs)))
        if p == "/api/plm/parents":
            return auth.json_response(handler, parents(_filters_from_qs(qs)))
        if p.startswith("/api/plm/node/"):
            return auth.json_response(handler, node(p[len("/api/plm/node/"):]))
        if p.startswith("/api/plm/preview/"):
            b, fmt = preview_bytes(p[len("/api/plm/preview/"):])
            if not b:
                return auth.json_response(handler, {"error": "превью нет"}, 404)
            ctype = "image/jpeg" if fmt == "jpg" else "image/png"
            return _send_bytes(handler, b, ctype)
        if p == "/api/plm/bom/consolidated":
            model = (qs.get("model") or [""])[0]
            depth = int((qs.get("depth") or ["8"])[0] or 8)
            fmt = (qs.get("format") or [""])[0]
            res = consolidated(model, depth, _filters_from_qs(qs))
            if not res.get("ok"):
                return auth.json_response(handler, res, 400)
            if fmt == "csv":
                return _send_bytes(handler, _bom_csv(model, res["items"]),
                                   "text/csv; charset=utf-8", "bom_%s.csv" % model)
            if fmt == "html":
                return _send_bytes(handler, _bom_html(model, res["items"]),
                                   "text/html; charset=utf-8")
            return auth.json_response(handler, res)
        if p == "/api/plm/scan/status":
            return auth.json_response(handler, scan_status())
        if p == "/api/plm/worker/diagnose":
            return auth.json_response(handler, worker_diagnose())
        return auth.json_response(handler, {"error": "нет такого PLM-пути"}, 404)
    except FileNotFoundError as e:
        return auth.json_response(handler, {"ok": False, "error": str(e)}, 404)
    except Exception as e:
        return auth.json_response(handler, {"ok": False, "error": str(e)}, 500)


def handle_post(handler, p, body):
    try:
        if isinstance(body, dict):
            data = body
        else:
            data = json.loads(body.decode("utf-8") or "{}") if body else {}
    except Exception as e:
        return auth.json_response(handler, {"ok": False, "error": "JSON: %s" % e}, 400)
    if p == "/api/plm/query":
        return auth.json_response(handler, query(data.get("filters") or data))
    if p == "/api/plm/scan/start":
        if not data.get("apply"):
            return auth.json_response(handler, {"ok": False,
                                                "error": "запись запрещена без apply=true"}, 403)
        return auth.json_response(handler, scan_start(data.get("roots"), data.get("full"),
                                                      data.get("max_mb") or 8))
    if p == "/api/plm/worker/run":
        if not data.get("apply"):
            return auth.json_response(handler, {"ok": False,
                                                "error": "запись запрещена без apply=true"}, 403)
        return auth.json_response(handler, worker_run(True, data.get("phases"), data.get("batch") or 200))
    return auth.json_response(handler, {"error": "нет такого PLM-пути"}, 404)
