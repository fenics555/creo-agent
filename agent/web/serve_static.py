# -*- coding: utf-8 -*-
# R3 WEB SERVE STATIC
r"""Serve-слой статики вне API (CR-001, Этап 2, Вариант А).

Только файлы из `ui\` по whitelist расширений, без «..». Слой не знает про API-роутеры.
Маршруты явные (UP-005, утверждено владельцем 07.12.2026): `/` — корень реестра,
`/ui/*` — public здесь; неизвестные GET доходят до 404 реестра (catch-all снят
по plm:228, 07.12.2026; устаревшая цитата «239–242» исправлена — там POST `/snap`).
"""
import os
from pathlib import Path

from web import auth

STATIC_EXT = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
              ".css": "text/css; charset=utf-8", ".png": "image/png", ".svg": "image/svg+xml",
              ".ico": "image/x-icon",
              # П1.3: .json/.md сняты — public-статика не отдаёт данные; API-JSON идёт через auth.json_response
              }

_UI_DIR = Path(__file__).resolve().parent.parent / "ui"


def serve_file(handler, rel):
    rel = (rel or "").replace("\\", "/").lstrip("/")
    ext = os.path.splitext(rel)[1].lower()
    if ".." in rel or ext not in STATIC_EXT:
        return auth.json_response(handler, {"error": "плохой путь: %s" % rel}, 400)
    p = _UI_DIR / rel.replace("/", os.sep)
    if not p.is_file():
        return auth.json_response(handler, {"error": "нет файла ui\\%s" % rel}, 404)
    b = p.read_bytes()
    handler.send_response(200)
    handler.send_header("Content-Type", STATIC_EXT[ext])
    # no-store обязателен: витрина меняется при каждой правке (живой дефект 03.10.2026).
    handler.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
    handler.send_header("Pragma", "no-cache")
    handler.send_header("Expires", "0")
    handler.send_header("Content-Length", str(len(b)))
    handler.end_headers()
    handler.wfile.write(b)
    return True
