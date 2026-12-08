# -*- coding: utf-8 -*-
# R3 WEB ROUTES CHECKS
r"""HTTP-ручки checks в контракте реестра (CR-001, К-6, Этап 2). Класс Р: читает и считает.

Файловый транспорт `api\in|out` остаётся только внутренним механизмом программы
(критерий снятия К-6 — этап 3). Движок — `checks.py` в корне агента.
"""
import glob

from web import auth


def _engine():
    import checks
    return checks


def handle_get(handler, p, qs):
    if p == "/api/checks":
        return auth.json_response(handler, {"checks": _engine().registry(as_text=False)})
    if p == "/api/checks/reports":
        e = _engine()
        files = sorted(glob.glob(str(e.REPORT_DIR / "REPORT_checks_run_*.md")))[-10:]
        return auth.json_response(handler, {"reports": files})
    return False


def handle_post(handler, p, b):
    if p == "/api/checks/run":
        d = _engine().checks_run(scope=b.get("scope") or "", only=b.get("only") or "", as_json=True)
        if b.get("report"):
            d["report"] = _engine().write_report(d)
        return auth.json_response(handler, d)
    return False
