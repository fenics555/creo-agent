# -*- coding: utf-8 -*-
r"""smart_search_api.py — V1 API-каркас (Писарь) smart_search, Эталон V3 §3/§5/§6/§7:
конверт JSON-RPC 2.0 (запрос {jsonrpc,id,cmd,params,trace_id,idem_key}; ответ result XOR error);
идемпотентность lookup+store строго под threading.Lock (params_hash конфликт -> 1003,
in_flight -> 1003, done -> сохранённый ответ, failed -> сохранённая ошибка, IDEM_TTL=86400);
Писарь чистит сам: _rotate_out (keep_out=200), _purge_stale_in (max_age=600), вход снимается после
исполнения, клиент api\out не трогает; журнал api\out\_api_journal.log с trace_id;
запись атомарная (tmp + os.replace); диспетч по полю cmd с fallback на имя файла.
Тихих except нет: обработчики пишут в stderr. Пути — от __file__ (переносимо, D:\ не зашит)."""
import hashlib
import json
import os
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
IDEM_TTL = 86400
APP_VERSION = "V1"


class CommandError(Exception):
    """Ошибка исполнения команды: уходит в ответ как error, но не роняет цикл."""

    def __init__(self, msg, code=1001):
        super().__init__(msg)
        self.code = int(code)


class SmartSearchApi:
    """Файловый API подпрограммы: реестр команд + транспорт + поток."""

    def __init__(self, name="smart_search", version=APP_VERSION, base_dir=None,
                 poll=0.02, keep_out=200, max_age=600, idle_max=0.5):
        self.name = name
        self.version = version
        self.base = str(base_dir or HERE)
        self.din = os.path.join(self.base, "api", "in")
        self.dout = os.path.join(self.base, "api", "out")
        self.poll = float(poll)
        self.idle_max = float(idle_max)
        self.keep_out = int(keep_out)
        self.max_age = int(max_age)
        self._cmds = {}
        self._idem = {}
        self._lock = threading.Lock()
        self._stop = False
        self._journal = os.path.join(self.dout, "_api_journal.log")
        for d in (self.din, self.dout):
            os.makedirs(d, exist_ok=True)

    def _log(self, text):
        line = "%s %s" % (time.strftime("%H:%M:%S"), text)
        try:
            with open(self._journal, "a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        except OSError as exc:
            print("journal: %s" % exc, file=sys.stderr)

    def add(self, cmd, fn, doc, read=True, params=None):
        self._cmds[str(cmd)] = {"fn": fn, "doc": doc, "read": bool(read),
                                "params": params or {"type": "object", "properties": {},
                                                     "additionalProperties": False}}
        return self

    def schema(self):
        out = []
        for c in sorted(self._cmds):
            e = self._cmds[c]
            out.append({"cmd": c, "name": c, "doc": e["doc"], "summary": e["doc"],
                        "write": not e["read"], "params": e["params"]})
        return out

    def start(self):
        self._stop = False
        self._thread = threading.Thread(target=self._loop, name="smart_search_api", daemon=True)
        self._thread.start()
        self._log("api start: %s %s (in=%s)" % (self.name, self.version, self.din))
        return self

    def stop(self):
        self._stop = True

    def _loop(self):
        idle = self.poll
        while not self._stop:
            try:
                got = self.poll_once()
            except Exception as exc:  # noqa: BLE001 — цикл не падает, обработчик не тихий
                self._log("LOOP ERR %s: %s" % (type(exc).__name__, exc))
                got = []
            idle = self.poll if got else (min(self.idle_max, idle * 1.5) if idle > self.poll else self.poll)
            time.sleep(idle)

    def _resp(self, rid, trace, cmd, result=None, code=0, msg=""):
        out = {"jsonrpc": "2.0", "id": rid, "cmd": cmd, "trace_id": trace}
        if code:
            out["error"] = {"code": code, "message": msg}
        else:
            out["result"] = result
        return out

    def exec(self, req, fallback_cmd=""):
        req = req or {}
        act = str(req.get("cmd") or fallback_cmd or "").lower()
        trace = str(req.get("trace_id") or "")
        rid = req.get("id")
        params = req.get("params") or {}
        if not act:
            return self._resp(rid, trace, "", None, 1001, "нет поля cmd и нет имени файла")
        if act == "schema":
            return self._resp(rid, trace, act, {"name": self.name, "version": self.version,
                                                "commands": self.schema()})
        if act == "ping":
            return self._resp(rid, trace, act, {"name": self.name, "version": self.version, "alive": True})
        spec = self._cmds.get(act)
        if spec is None:
            return self._resp(rid, trace, act, None, 1001, "неизвестная команда: %s" % act)
        if spec["read"]:
            try:
                return self._resp(rid, trace, act, self._call(spec, params, act))
            except CommandError as exc:
                return self._resp(rid, trace, act, None, exc.code, str(exc))
        # write-команда (Эталон V3 §5): apply + idem_key + trace_id, карта под Lock
        if not bool(params.get("apply") or req.get("apply")):
            return self._resp(rid, trace, act, None, 1001, "write-команда: нужен apply: true")
        if not trace:
            return self._resp(rid, trace, act, None, 1001, "write-команда: нужен trace_id")
        key = str(params.get("idem_key") or req.get("idem_key") or "")
        if not key:
            return self._resp(rid, trace, act, None, 1002, "idem_key обязателен (Эталон V3 §5)")
        h = hashlib.sha256(json.dumps(params, sort_keys=True, ensure_ascii=False)
                           .encode("utf-8")).hexdigest()
        with self._lock:                              # lookup — строго под Lock
            st = self._idem.get(key)
            if st and time.time() - st.get("start", 0) > IDEM_TTL:
                st = None
            if st and st.get("params_hash") != h:
                return self._resp(rid, trace, act, None, 1003, "idem params_hash конфликт")
            if st and st["state"] == "in_flight":
                return self._resp(rid, trace, act, None, 1003, "idem in_flight конфликт")
            if st and st["state"] == "done":
                return self._resp(rid, trace, act, st.get("result"))
            if st and st["state"] == "failed":
                return self._resp(rid, trace, act, None, 1003, "idem failed ранее: %s" % st.get("error"))
            self._idem[key] = {"state": "in_flight", "params_hash": h, "start": time.time()}
        try:
            res = self._call(spec, params, act)
            with self._lock:                          # store — строго под Lock
                self._idem[key] = {"state": "done", "params_hash": h, "result": res,
                                   "start": self._idem[key].get("start", time.time())}
            return self._resp(rid, trace, act, res)
        except CommandError as exc:
            with self._lock:
                self._idem[key] = {"state": "failed", "params_hash": h, "error": str(exc),
                                   "start": self._idem[key].get("start", time.time())}
            return self._resp(rid, trace, act, None, exc.code, str(exc))

    def _call(self, spec, params, act):
        res = spec["fn"](params, self)
        return res if isinstance(res, dict) else {"result": res}

    def poll_once(self):
        results = []
        try:
            files = sorted(f for f in os.listdir(self.din) if f.endswith(".json"))
        except OSError as exc:
            print("in: %s" % exc, file=sys.stderr)
            return results
        for f in files:
            src = os.path.join(self.din, f)
            try:
                with open(src, encoding="utf-8") as fh:
                    req = json.load(fh)
            except (OSError, ValueError) as exc:
                self._answer(f, self._resp(None, "", f, None, 1001, "json: %s" % exc))
                try:
                    os.replace(src, src + ".bad")     # карантин: вне маски
                except OSError as exc2:
                    print("quarantine: %s" % exc2, file=sys.stderr)
                continue
            res = self.exec(req, fallback_cmd=os.path.splitext(f)[0])
            self._answer(f, res)
            results.append(res)
            try:
                os.remove(src)                        # Писарь: вход убирается после исполнения
            except OSError as exc:
                print("in unlink: %s" % exc, file=sys.stderr)
        self._purge_stale_in(self.max_age)
        return results

    def _answer(self, name, res):
        path = os.path.join(self.dout, name)
        tmp = path + ".tmp"
        try:                                          # атомарная запись: tmp + os.replace
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(res, fh, ensure_ascii=False, indent=2)
            os.replace(tmp, path)
        except OSError as exc:
            print("out: %s" % exc, file=sys.stderr)
            return
        err = res.get("error")
        self._log("[API] %-10s -> %s trace=%s" % (res.get("cmd") or name,
                   "ok" if not err else "err %s" % err.get("message"), res.get("trace_id") or "-"))

    def _rotate_out(self):
        try:
            files = sorted((f for f in os.listdir(self.dout) if f.endswith(".json")),
                           key=lambda f: os.path.getmtime(os.path.join(self.dout, f)),
                           reverse=True)
            for old in files[self.keep_out:]:
                os.remove(os.path.join(self.dout, old))
        except OSError as exc:
            print("rotate: %s" % exc, file=sys.stderr)

    def _purge_stale_in(self, max_age=600):
        try:
            now = time.time()
            for f in os.listdir(self.din):
                if not f.endswith((".json", ".bad", ".tmp")):
                    continue
                p = os.path.join(self.din, f)
                if now - os.path.getmtime(p) > max_age:
                    os.remove(p)
        except OSError as exc:
            print("purge: %s" % exc, file=sys.stderr)

    def send(self, cmd, **params):
        with self._lock:
            name = "c%06d.json" % (len(self._idem) + 1)
        payload = {"jsonrpc": "2.0", "id": name, "cmd": cmd, "params": params}
        with open(os.path.join(self.din, name), "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False)
        return name

    def receive(self, name, timeout=10.0):
        path = os.path.join(self.dout, name)
        t0 = time.time()
        while time.time() - t0 < timeout:
            if os.path.exists(path):
                try:
                    with open(path, encoding="utf-8") as fh:
                        return json.load(fh)
                except (OSError, ValueError) as exc:
                    print("receive: %s" % exc, file=sys.stderr)
            time.sleep(0.1)
        return None


if __name__ == "__main__":
    print("smart_search_api: каркас. См. smart_search_api_adapter.py (build_api()).")
