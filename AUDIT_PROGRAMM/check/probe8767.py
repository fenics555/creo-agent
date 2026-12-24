# -*- coding: utf-8 -*-
r"""probe8767.py — регрессионный тест статусов авторизации Агента v16 (П1: честные 401/403).

Назначение: критерии П1 на ТЕСТ-порту 8767 без касания живого Агента — честный 401
(нет токена / плохой токен), публичная статика .json, контроль-200, уникальные имена
экспорта, честный 403 не-админа на admin-ручке.
Проверяемый контур: http_handlers + web/registry (контрактный обработчик, уровень admin).
Команда запуска: python dev\probe8767.py
Изоляция: сервер поднимается в этом же процессе на тест-порту 8767; temp —
PROBA\agent8767\testtmp (самочистимый, старт+финиш); боевые пути не писались, живой 8765 не трогается.
"""
import json
from _paths import AGENT_DIR, PROBA_DIR, URN_DIR, TMP_LOG_DIR, AI_ROOT, PLM_DIR, ensure_agent_on_path
import os
import sys
import threading
import time
import urllib.request
import urllib.error
import shutil
from concurrent.futures import ThreadPoolExecutor

# Штатный temp тестов dev\ (самочистимый, старт+финиш).
TMP = str(PROBA_DIR / "agent8767" / "testtmp")
os.makedirs(TMP, exist_ok=True)
for f in os.listdir(TMP):
    if os.path.isfile(os.path.join(TMP, f)):
        os.remove(os.path.join(TMP, f))

ensure_agent_on_path()
os.chdir(str(AGENT_DIR))
import users
import http_handlers

users.TOKENS["testadm"] = {"login": "admin", "ts": time.time()}
from http.server import ThreadingHTTPServer

srv = ThreadingHTTPServer(("127.0.0.1", 8767), http_handlers.Hd)
threading.Thread(target=srv.serve_forever, daemon=True).start()
time.sleep(0.3)

BASE = "http://127.0.0.1:8767"
out = []


def call(method, path, tok="testadm", body=None):
    headers = {}
    if tok:
        headers["X-Token"] = tok
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    try:
        r = urllib.request.urlopen(req, timeout=15)
        return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


# T1: health bez tokena -> 401 (P1.5)
st, body = call("GET", "/health", tok="")
out.append("T1 health bez tokena -> %s (ozhidaem 401) %s" % (st, "OK" if st == 401 else "FAIL"))

# T2: health s plohim tokenom -> 401
st, body = call("GET", "/health", tok="badtoken")
out.append("T2 health plohoy token -> %s (ozhidaem 401) %s" % (st, "OK" if st == 401 else "FAIL"))

# T3: public .json cherez statiku nedostupen (P1.3)
st, body = call("GET", "/ui/anything.json", tok="")
out.append("T3 GET /ui/x.json public -> %s (ozhidaem !=200) %s" % (st, "OK" if st != 200 else "FAIL"))

# T4: index.html otd aets ya (kontrol)
st, body = call("GET", "/ui/index.html", tok="")
out.append("T4 GET /ui/index.html -> %s (kontrol, ozhidaem 200) %s" % (st, "OK" if st == 200 else "FAIL"))

# T5: parallelnye export x2 -> unikalnye imena (P1.1b)
def do_export(i):
    return call("POST", "/api/subprograms/skills_index/export", body={"mode": "db", "by": "probe%d" % i})

with ThreadPoolExecutor(max_workers=4) as ex:
    res = list(ex.map(do_export, range(4)))
paths = []
for st, body in res:
    out.append("   export st=%s body=%s" % (st, body[:120]))
    try:
        j = json.loads(body)
        paths.append(j.get("queued") or j.get("exported") or j.get("error"))
    except Exception:
        paths.append("PARSE_ERR:" + body[:40])
out.append("T5 export x4 -> %s" % paths)
uniq = len(set(paths))
out.append("   unikalnyh imen: %d iz %d -> %s" % (uniq, len(paths), "OK" if uniq == len(paths) else "FAIL(kolliziya)"))

# T6: честный 403 — валидный токен НЕ-админа на admin-ручке (web/registry.py:163,
# users.json: login "555" роль "Инженер").
users.TOKENS["testview"] = {"login": "555", "ts": time.time()}
st, body = call("POST", "/api/checks/run", tok="testview", body={"only": "rules"})
out.append("T6 POST /api/checks/run ne-admin -> %s (ozhidaem 403) %s" % (st, "OK" if st == 403 else "FAIL"))

# Изоляция (нога 17): экспорты T5 — артефакты пробы, убираем за собой (файлы создала проба).
for p in paths:
    if p and os.path.isfile(p):
        os.remove(p)

srv.shutdown()
txt = "\n".join(out) + "\n"
res = os.path.join(TMP, "probe8767_result.txt")
open(res, "w", encoding="utf-8").write(txt)
sys.stdout.write(txt.encode("ascii", "replace").decode("ascii"))
for f in os.listdir(TMP):
    if os.path.isfile(os.path.join(TMP, f)):
        os.remove(os.path.join(TMP, f))
sys.exit(1 if any("FAIL" in x for x in out) else 0)
os.rmdir(TMP)
