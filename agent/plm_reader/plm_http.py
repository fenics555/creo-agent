# -*- coding: utf-8 -*-
"""plm_http.py — V225: быстрый HTTP-отдатчик превью из БД (`/preview/<id>`) для веб-витрины.

Работает только внутри папки plm_reader. Порт 8765 и витрину (ui\\*, web\\*) НЕ трогает:
порт по умолчанию 8767, переопределяется аргументом или PLM_PREVIEW_PORT.
Мягкий fallback для старых записей без BLOB: media_cache.json + папка media у базы.
"""
import json
import os
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_PORT = 8767
FTYPES = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
         "webp": "image/webp", "gif": "image/gif", "bmp": "image/bmp"}


def _settings():
    try:
        import plm_settings
        return plm_settings.load_settings_file() or {}
    except Exception:
        return {}


def _db_dir():
    s = _settings()
    d = (s.get("db_dir") or "").strip()
    return d or os.path.join(HERE, "db")


def _blob_row(db_id):
    con = sqlite3.connect("file:%s?mode=ro" % os.path.join(_db_dir(), "plm_reader.db"), uri=True, timeout=10)
    try:
        return con.execute(
            "SELECT preview_blob, preview_fmt, path FROM media WHERE id=?", (db_id,)).fetchone()
    finally:
        con.close()


def _disk_fallback(path):
    d = _db_dir()
    try:
        with open(os.path.join(d, "media_cache.json"), "r", encoding="utf-8") as f:
            cache = json.load(f)
        names = cache.get(path) or []
        for name in names:
            fp = os.path.join(d, "media", name)
            if os.path.isfile(fp):
                ext = name.rsplit(".", 1)[-1].lower()
                return fp, ext
    except Exception:
        pass
    return None, None


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if not self.path.startswith("/preview/"):
            self.send_error(404, "only /preview/<id>")
            return
        sid = self.path[len("/preview/"):].strip("/")
        blob, fmt, path = None, "", None
        try:
            row = _blob_row(int(sid))
            if row:
                blob, fmt, path = row
        except Exception:
            pass
        if not blob:
            fp, ext = _disk_fallback(path or "")
            if fp:
                blob, fmt = open(fp, "rb").read(), ext
        if not blob:
            self.send_error(404, "no preview")
            return
        ctype = FTYPES.get((fmt or "").lower(), "application/octet-stream")
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(blob)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "public, max-age=86400")
        self.end_headers()
        self.wfile.write(blob)

    def log_message(self, fmt, *args):
        pass


def main():
    port = int(os.environ.get("PLM_PREVIEW_PORT", DEFAULT_PORT))
    for a in os.sys.argv[1:]:
        if a.isdigit():
            port = int(a)
    print("plm_http: /preview/<id> на 127.0.0.1:%d (база: %s)" % (port, _db_dir()))
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
