# -*- coding: utf-8 -*-
"""web/router_proxy.py — reverse-proxy Агента: /router/* -> llm_router (127.0.0.1:11510).

Зачем: llm_router слушает только 127.0.0.1 (bind_host), поэтому полная витрина
роутера не открывается с LAN-IP Агента напрямую. Прокси отдаёт HTML/API роутера
под префиксом /router/, переписывая абсолютные пути витрины на /router/... .
"""
import urllib.error
import urllib.request
from urllib.parse import urlsplit
import core

_GUARD_ERRS = 0

ROUTER_BASE = "http://127.0.0.1:11510"
PREFIX = "/router"
_REWRITES = (
    ("/ui/", "/router/ui/"),
    ("/gateway/", "/router/gateway/"),
    ("/v1/", "/router/v1/"),
    ("/api/", "/router/api/"),
)


def _upstream(raw_path):
    sp = urlsplit(raw_path)
    path = sp.path
    rest = path[len(PREFIX):]
    if not rest or rest == "/":
        rest = "/"
    elif not rest.startswith("/"):
        rest = "/" + rest
    if sp.query:
        rest += "?" + sp.query
    return rest


def handle(handler, raw_path, method, body=None):
    up = _upstream(raw_path)
    headers = {}
    ct = handler.headers.get("Content-Type")
    if ct:
        headers["Content-Type"] = ct
    req = urllib.request.Request(ROUTER_BASE + up, data=body, headers=headers,
                                 method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            code = r.getcode()
            rct = r.headers.get("Content-Type", "application/octet-stream")
            raw = r.read()
    except urllib.error.HTTPError as e:
        code = e.code
        rct = e.headers.get("Content-Type", "text/plain")
        raw = e.read()
    except Exception as e:  # noqa: BLE001
        msg = ("router proxy: %s" % e).encode("utf-8")
        handler.send_response(502)
        handler.send_header("Content-Type", "text/plain; charset=utf-8")
        handler.send_header("Content-Length", str(len(msg)))
        handler.end_headers()
        handler.wfile.write(msg)
        return True
    if "text/html" in rct.lower():
        txt = raw.decode("utf-8", "replace")
        for a, b in _REWRITES:
            txt = txt.replace(a, b)
        raw = txt.encode("utf-8")
        rct = "text/html; charset=utf-8"
    handler.send_response(code)
    handler.send_header("Content-Type", rct)
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("Content-Length", str(len(raw)))
    handler.end_headers()
    try:
        handler.wfile.write(raw)
    except Exception as e:  # noqa: BLE001
        global _GUARD_ERRS
        _GUARD_ERRS += 1
        if _GUARD_ERRS == 1:  # анти-спам: однократно
            if isinstance(e, ConnectionError):  # клиент закрыт — ожидаемо
                core.log("WARN router_proxy: вывод клиенту прерван — соединение закрыто")
            else:
                core.log("ERROR router_proxy: вывод клиенту не удался: %s" % e)
    return True
