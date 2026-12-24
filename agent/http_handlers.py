# -*- coding: utf-8 -*-
"""АГЕНТ — http_handlers.py — тонкий фасад витрины (R3, web-слой).

Запрос разбирается здесь, затем уходит в реестр-контракт `web/registry.py`
(CR-001, Этап 2). Старые роутеры `web/routes_*` остаются временными
прокси-адаптерами за реестром (костыль К-3, до этапа 3, метка в стоп-листе
эстафеты). Контракт входа сохранён: `from http_handlers import Hd`.
"""
import json
from urllib.parse import parse_qs, urlparse
from http.server import BaseHTTPRequestHandler

from core import log
from web import auth
from web import registry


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
        auth.json_response(self, {"error": "внутренняя ошибка сервера: %s" % e}, 500)
      except Exception:
        pass

  def _j(self, d, code=200):
    auth.json_response(self, d, code)

  def _admin(self):
    return auth.admin(self)

  def _client(self, b):
    return auth.client(self, b)

  def _watchdog_card(self):
    try:
      lk = json.load(open(r"D:\AI\tmp\log\urn\cline\loop_watch.lock", encoding="utf-8"))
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
          self._bad_json = bool(raw.strip())
          return {}
      self._bad_json = bool(raw.strip())
      return {}

  def _home_begin(self):
    try:
      import home_log as h
      rid = self.headers.get("X-Run-Id") or h.new_run_id()
      h.set_run_id(rid)
      self._run_id = rid
      h.emit("SYS", "INFO", "agent", "http", "%s %s" % (self.command, self.path),
             run_id=rid, method=self.command, path=self.path)
    except ImportError:
      pass
    except Exception:
      pass

  def do_GET(self):
    self._home_begin()
    p = urlparse(self.path).path
    if p == "/router" or p.startswith("/router/"):
      from web import router_proxy
      return router_proxy.handle(self, self.path, "GET")
    qs = parse_qs(urlparse(self.path).query)
    registry.dispatch_get(self, p, qs)

  def do_POST(self):
    self._home_begin()
    p = urlparse(self.path).path
    if p.startswith("/router/"):
      n = int(self.headers.get("Content-Length") or 0)
      raw = self.rfile.read(n) if n else b""
      from web import router_proxy
      return router_proxy.handle(self, self.path, "POST", raw)
    b = self._body()
    if getattr(self, "_bad_json", False):
      return auth.json_response(self, {"ok": False, "error": "bad json"}, 400)
    registry.dispatch_post(self, p, b)

  def do_DELETE(self):
    self._home_begin()
    p = urlparse(self.path).path
    b = self._body()
    registry.dispatch_delete(self, p, b)
