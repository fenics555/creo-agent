# -*- coding: utf-8 -*-
"""АГЕНТ v15 — http_handlers.py — тонкий фасад витрины (R3, web-слой).

Маршруты живут в `web/`: `routes_chat`, `routes_omni`, `routes_plm`.
Этот файл разбирает запрос, делегирует его роутерам и сохраняет контракт
входа: `from http_handlers import Hd`.
"""
import json
from urllib.parse import parse_qs, urlparse
from http.server import BaseHTTPRequestHandler

from core import log
from web import auth
from web import routes_chat, routes_omni, routes_plm


class Hd(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def handle_one_request(self):
        # 23.11.2026: исключение пишется в журнал и отвечает 500, а не молча рвёт соединение.
        try:
            super().handle_one_request()
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:
            try:
                import traceback
                log("HTTP %s %s: %s: %s" % (getattr(self, "command", "?"),
                                            getattr(self, "path", "?"), type(e).__name__, e))
                log(traceback.format_exc()[:1800])
            except Exception:
                pass
            try:
                auth.json(self, {"error": "внутренняя ошибка сервера: %s" % e}, 500)
            except Exception:
                pass

    def _j(self, d, code=200):
        auth.json(self, d, code)

    def _admin(self):
        return auth.admin(self)

    def _client(self, b):
        return auth.client(self, b)

    def _watchdog_card(self):
        try:
            lk = json.load(open(r"D:\AI\log\urn\cline\loop_watch.lock", encoding="utf-8"))
            pid = int(lk.get("pid") or 0)
            alive = False
            if pid:
                import ctypes
                h = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
                if h:
                    ctypes.windll.kernel32.CloseHandle(h)
                    alive = True
            return {"pid": pid, "alive": alive, "started": lk.get("started", "")}
        except Exception:
            return {"pid": 0, "alive": False, "started": ""}

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) or b"{}"
        try:
            return json.loads(raw)
        except Exception:
            s = raw.decode("utf-8-sig", "ignore")
            if s.lstrip().startswith("{"):
                try:
                    return json.loads(s.replace('\\"', '"'))
                except Exception:
                    return {}

    def do_GET(self):
        p = urlparse(self.path).path
        qs = parse_qs(urlparse(self.path).query)
        print(f"DEBUG: p={p}")
        if routes_chat.handle_get(self, p, qs):
            return
        if routes_omni.handle_get(self, p, qs):
            return
        # routes_plm — терминальный GET-роутер: статика ui\ и витрина.
        routes_plm.handle_get(self, p, qs)

    def do_POST(self):
        p = urlparse(self.path).path
        b = self._body()
        if routes_chat.handle_post(self, p, b):
            return
        if routes_omni.handle_post(self, p, b):
            return
        if routes_plm.handle_post(self, p, b):
            return
        auth.json(self, {"error": "не знаю"}, 404)
