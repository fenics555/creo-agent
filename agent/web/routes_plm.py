# -*- coding: utf-8 -*-
# R3 WEB ROUTES PLM
"""Thin PLM/showcase routes: graph, map, plm-tree, PDF registry, children, static UI.

JSON answers go through `web.auth`. Raw bytes (graph/map pages, PNG thumbs, UI
static, index) keep the original header set. This router is the terminal GET
router: a path matched by no other router serves the showcase index, as before.
"""

import contextlib
import io
import os
import re
from pathlib import Path

import core
import pdf_tools
from web import auth

_PLM_GET = {
    "/graph/data", "/graph", "/map/data", "/map",
    "/pdfpages", "/pdfstatus", "/pdfregistry", "/pdfthumb", "/pdfimg",
    "/children",
}

_PLM_POST = {"/wiz_plmtree", "/snap"}

STATIC_EXT = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
              ".css": "text/css; charset=utf-8", ".png": "image/png", ".svg": "image/svg+xml",
              ".json": "application/json; charset=utf-8", ".md": "text/plain; charset=utf-8"}

_UI_DIR = Path(__file__).resolve().parent.parent / "ui"


def serve_static(handler, rel):
    # Только из папки ui\, без «..» и левых расширений (как до R3).
    rel = (rel or "").replace("\\", "/").lstrip("/")
    ext = os.path.splitext(rel)[1].lower()
    if ".." in rel or ext not in STATIC_EXT:
        return auth.json(handler, {"error": "плохой путь: %s" % rel}, 400)
    p = _UI_DIR / rel.replace("/", os.sep)
    if not p.is_file():
        return auth.json(handler, {"error": "нет файла ui\\%s" % rel}, 404)
    b = p.read_bytes()
    handler.send_response(200)
    handler.send_header("Content-Type", STATIC_EXT[ext])
    handler.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
    handler.send_header("Pragma", "no-cache")
    handler.send_header("Expires", "0")
    handler.send_header("Content-Length", str(len(b)))
    handler.end_headers()
    handler.wfile.write(b)
    return True


def serve_index(handler):
    import loop as lp

    try:
        mt = int(os.path.getmtime(lp.UI_FILE))
        if lp._UI_CACHE[0] != mt:
            lp._UI_CACHE[0] = mt
            lp._UI_CACHE[1] = open(lp.UI_FILE, "rb").read()
        b = lp._UI_CACHE[1]
    except Exception:
        b = lp.STUB_PAGE.encode("utf-8")
    handler.send_response(200)
    handler.send_header("Content-Type", "text/html; charset=utf-8")
    # no-store обязателен: витрина меняется при каждой правке (живой дефект 03.10.2026).
    handler.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
    handler.send_header("Pragma", "no-cache")
    handler.send_header("Expires", "0")
    handler.send_header("Content-Length", str(len(b)))
    handler.end_headers()
    handler.wfile.write(b)
    return True


def _page(handler, name):
    b = (_UI_DIR / name).read_bytes()
    handler.send_response(200)
    handler.send_header("Content-Type", "text/html; charset=utf-8")
    handler.send_header("Content-Length", str(len(b)))
    handler.end_headers()
    handler.wfile.write(b)
    return True


def handle_get(handler, p, qs):
    if p in _PLM_GET:
        if p == "/graph/data":
            if not auth.token(handler):
                return auth.json(handler, {"error": "no token"})
            name = qs.get("name", [""])[0]
            if not name:
                return auth.json(handler, {"error": "no name"})
            import graph_tools
            return auth.json(handler, graph_tools.build_graph(name))
        if p == "/graph":
            if not auth.token(handler):
                handler.send_response(401)
                handler.end_headers()
                return True
            return _page(handler, "graph.html")
        if p == "/map/data":
            if not auth.token(handler):
                return auth.json(handler, {"error": "no token"})
            top = int(qs.get("top", ["100"])[0])
            import map_tools
            return auth.json(handler, map_tools.build_map(top))
        if p == "/map":
            if not auth.token(handler):
                handler.send_response(401)
                handler.end_headers()
                return True
            return _page(handler, "map.html")
        if p == "/pdfpages":
            if not auth.token(handler):
                return auth.json(handler, {"error": "no token"})
            name = qs.get("name", [""])[0]
            if not name:
                return auth.json(handler, {"error": "no name"})
            return auth.json(handler, pdf_tools.pdf_pages(name))
        if p == "/pdfstatus":
            if not auth.token(handler):
                return auth.json(handler, {"error": "no token"})
            name = qs.get("name", [""])[0]
            if not name:
                return auth.json(handler, {"error": "no name"})
            return auth.json(handler, pdf_tools.pdf_status(name))
        if p == "/pdfregistry":
            if not auth.token(handler):
                return auth.json(handler, {"error": "no token"})
            try:
                c = core.db()
                rows = c.execute("SELECT path, mtime FROM svod.files").fetchall()
                c.close()
            except Exception as e:
                return auth.json(handler, {"error": str(e)})
            bydir = {}
            for path, mt in rows:
                bydir.setdefault(os.path.dirname(path), {})[os.path.basename(path).lower()] = (path, mt)
            pairs = []
            seen_names = set()
            for d, fs in bydir.items():
                du = d.upper()
                if "\\CREO12\\" in du or "\\DATA\\" in du:
                    continue
                for nm, (path, mt) in fs.items():
                    if nm in seen_names:
                        continue
                    verdict, entry = None, {}
                    m = re.search(r"(.*?)\.(drw|asm|prt)(\.\\d+)?$", nm, re.I)
                    if m:
                        base_nm, ext, suffix = m.groups()
                        suffix = suffix or ""
                        if ext.lower() == "drw":
                            stem = base_nm
                            pdf = fs.get(stem + ".pdf")
                            verdict = "нет pdf" if not pdf else ("актуален" if pdf[1] >= mt else "УСТАРЕЛ")
                            entry = {"name": nm, "dir": d, "drw": path, "pdf": pdf[0] if pdf else "",
                                     "drw_mtime": mt, "pdf_mtime": pdf[1] if pdf else 0, "verdict": verdict}
                        else:
                            drw = fs.get(base_nm + ".drw" + suffix)
                            pdf = fs.get(base_nm + ".pdf")
                            if drw:
                                drw_p, drw_mt = drw
                                if pdf:
                                    pdf_p, pdf_mt = pdf
                                    v = "актуален" if pdf_mt >= drw_mt else "устарел"
                                    verdict = f"pdf через чертёж {base_nm}.drw{suffix}: {v}"
                                else:
                                    verdict = f"чертёж {base_nm}.drw{suffix}: нет pdf"
                                    pdf_p, pdf_mt = "", 0
                                entry = {"name": nm, "dir": d, "drw": drw_p, "pdf": pdf_p,
                                         "drw_mtime": drw_mt, "pdf_mtime": pdf_mt, "verdict": verdict}
                            else:
                                verdict = "чертежа нет"
                                entry = {"name": nm, "dir": d, "drw": "", "pdf": "",
                                         "drw_mtime": 0, "pdf_mtime": 0, "verdict": verdict}
                    if verdict:
                        pairs.append(entry)
                        seen_names.add(nm)
                        if len(pairs) >= 500:
                            break
                if len(pairs) >= 500:
                    break
            pairs.sort(key=lambda r: (r["verdict"] != "УСТАРЕЛ", r["name"]))
            return auth.json(handler, {"pairs": pairs, "total": len(pairs)})
        if p in ("/pdfthumb", "/pdfimg"):
            tk = auth.token(handler) or _qs_token(qs)
            if not tk:
                if p == "/pdfimg":
                    handler.send_response(401)
                    handler.end_headers()
                    return True
                return auth.json(handler, {"error": "token required"})
            nm = qs.get("name", [None])[0]
            pg = qs.get("page", ["1"])[0]
            res = pdf_tools.pdf_img(nm, pg)
            if "error" in res:
                return auth.json(handler, {"error": "миниатюры нет"})
            img_path = res["image_path"]
            try:
                with open(img_path, "rb") as f:
                    content = f.read()
                handler.send_response(200)
                handler.send_header("Content-Type", "image/png")
                handler.send_header("Content-Length", str(len(content)))
                handler.end_headers()
                handler.wfile.write(content)
            except Exception as e:
                return auth.json(handler, {"error": f"failed to serve image: {e}"})
            return True
        if p == "/children":
            if not auth.token(handler):
                return auth.json(handler, {"error": "no token"})
            name = qs.get("name", [""])[0]
            if not name:
                return auth.json(handler, {"error": "no name"})
            out = []
            try:
                c = core.db()
                for sql in ("SELECT child FROM svod.bom WHERE parent LIKE ?",
                            "SELECT child FROM svod.links WHERE parent LIKE ?"):
                    try:
                        rows = c.execute(sql, ("%" + name + "%",)).fetchall()
                        out = [r[0] for r in rows]
                    except Exception:
                        continue
                    if out:
                        break
                c.close()
            except Exception as e:
                return auth.json(handler, {"error": str(e)})
            return auth.json(handler, {"name": name, "children": out[:200]})

    if p.startswith("/ui/"):
        return serve_static(handler, p[4:])

    return serve_index(handler)


def _qs_token(qs):
    u = None
    try:
        import users
        u = users.token_info(qs.get("token", [""])[0])
    except Exception:
        return None
    return u


def handle_post(handler, p, b):
    if p not in _PLM_POST:
        return False

    cl = auth.client(handler, b)
    if not cl:
        return auth.json(handler, {"error": "нужен вход"}, 401)

    if p == "/snap":
        return auth.json(handler, {"msg": "скриншот принимается через Ctrl+V в поле ввода"})

    # /wiz_plmtree: единая точка входа в движок PLM — обёртка plm_reader_tools
    # грузит его по явному пути (живой фикс 03.10.2026: четыре файла engine.py в доме).
    import plm_reader_tools as _PRT
    _eng = _PRT.engine()
    cmd = b.get("cmd") or "tree"
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        if cmd == "where":
            _eng.do_where(b.get("model") or "")
        elif cmd == "rename-plan":
            _eng.do_rename_plan(b.get("model") or "", b.get("new") or "")
        else:
            _eng.do_tree(b.get("model") or "", int(b.get("depth") or 4))
    return auth.json(handler, {"text": buf.getvalue()})
