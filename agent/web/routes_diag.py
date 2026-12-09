# -*- coding: utf-8 -*-
"""routes_diag.py — HTTP-мост единого журнала и сводного отчёта диагностики."""
import json
import urllib.parse

from web import auth


def _qs(qs, k, default=""):
    return (qs.get(k) or [default])[0]


def handle_get(handler, p, qs):
    if p == "/api/diag/logs":
        import home_log as hl
        try:
            n = int(_qs(qs, "limit", "200") or 200)
        except Exception:
            n = 200
        since = _qs(qs, "from") or None
        rows = hl.tail(n, _qs(qs, "layer") or None, _qs(qs, "level") or None,
                       _qs(qs, "program") or None, since, _qs(qs, "q") or None,
                       err_kind=_qs(qs, "err_kind") or None,
                       run_id=_qs(qs, "run_id") or None)
        return auth.json_response(handler, {"ok": True, "items": rows, "total": len(rows),
                                            "stats": hl.stats()})
    if p == "/api/diag/report":
        import diag_report as dr
        if _qs(qs, "run") == "1":
            return auth.json_response(handler, dr.run_report(True))
        return auth.json_response(handler, dr.latest())
    return auth.json_response(handler, {"error": "no diag route"}, 404)


def handle_post(handler, p, b):
    if p == "/api/diag/report":
        import diag_report as dr
        try:
            r = dr.run_report(True)
        except Exception as e:
            return auth.json_response(handler, {"ok": False, "error": str(e)}, 500)
        return auth.json_response(handler, r)
    return auth.json_response(handler, {"error": "no diag route"}, 404)


def handle_delete(handler, p, b):
    return False
