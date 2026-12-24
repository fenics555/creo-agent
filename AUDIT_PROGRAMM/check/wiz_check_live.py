# -*- coding: utf-8 -*-
r"""Живая приёмка экрана проверок через чистый контракт реестра (Шаг 3, нога 7, UP-011).
Переведено на контракт: old w11 route /wiz_check_run больше не используется витриной
(app.js читает ручки реестра: loadSelfDiag + runChecksContract), маркеры фронта сверены
со свежим чтением (index.html: diag-selfdiag-btn, run-checks, src="/ui/app.js").
Ничего не меняет: contract ручки только читают; отчёт пишет движок по флагу report.
Проба бьёт по ОДНОЙ лёгкой проверке (only=rules), чтобы не жечь время ноги полным прогоном.
Команда запуска: cmd /c "python -X utf8 dev\wiz_check_live.py > data\tmp\wiz_check_live.txt 2>&1"
Изоляция: только чтимые ручки живого Агента; боевые файлы не писались (отчёт пишет движок
по флагу report); temp тестов dev\ — PROBA\agent8767\testtmp; порт из config.json (panel_port).
"""
import json
from _paths import AGENT_DIR, PROBA_DIR, URN_DIR, TMP_LOG_DIR, AI_ROOT, PLM_DIR, ensure_agent_on_path
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path as _P

ensure_agent_on_path()  # корень агента — резолвер settings.py
import settings  # noqa: E402

BASE = "http://127.0.0.1:%d" % int(settings.get("panel_port", 8765))
SEC = str(AGENT_DIR / "data" / "secrets.json")
APPJS = str(AGENT_DIR / "ui" / "app.js")
IDX = str(AGENT_DIR / "ui" / "index.html")

ok = [0]
fail = [0]


def crit(cond, text):
    if cond:
        ok[0] += 1
        print("  OK   %s" % text)
    else:
        fail[0] += 1
        print("  ПРОВАЛ %s" % text)


def post(path, obj, token=None, timeout=180):
    req = urllib.request.Request(BASE + path, data=json.dumps(obj).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    if token:
        req.add_header("X-Token", token)
    t = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, round(time.time() - t, 2), r.read()
    except urllib.error.HTTPError as e:
        return e.code, round(time.time() - t, 2), e.read()
    except Exception as e:
        return "ERR", round(time.time() - t, 2), str(e).encode()


def get(path, token=None, timeout=30):
    req = urllib.request.Request(BASE + path)
    if token:
        req.add_header("X-Token", token)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except Exception as e:
        return "ERR", str(e).encode()


sec = json.load(open(SEC, encoding="utf-8"))
code, dt, b = post("/login", {"login": sec.get("admin_login", "admin"), "password": sec["admin_pw"]})
tok = json.loads(b).get("token")
print("login: %s  %.2f с  токен=%s" % (code, dt, "есть" if tok else "НЕТ"))
crit(bool(tok), "вход админом, токен получен")

print("\n== ФРОНТ ВИТРИНЫ (файлы на диске, потребитель контракта) ==")
idx = open(IDX, encoding="utf-8").read()
app = open(APPJS, encoding="utf-8").read()
crit('id="diag-selfdiag-btn"' in idx, "index.html: карточка самодиагностики по контракту")
crit('id="run-checks"' in idx, "index.html: кнопка единого прогона")
crit("function loadSelfDiag()" in app, "app.js: обработчик loadSelfDiag (GET-ручки контракта)")
crit("function runChecksContract()" in app, "app.js: обработчик runChecksContract (POST контракта)")
crit("'/api/checks/run'" in app, "app.js: вызов ручки реестра /api/checks/run")
crit("var SELF_GET" in app and "var SELF_POST" in app, "app.js: список контрактных ручек SELF_GET/SELF_POST")

print("\n== ЖИВОЙ КОНТРАКТ (ручки реестра, уровень admin у прогона) ==")
c0, b0 = get("/health", tok)
g0 = json.loads(b0)
crit(c0 == 200 and not g0.get("error"), "GET /health по контракту → 200 без ошибки (уровень token прошёл)")
gl = json.loads(get("/api/contract", tok)[1])
crit((gl.get("levels_post") or {}).get("/api/checks/run") == "admin",
     "POST /api/checks/run — в реестре на уровне admin")
ck = json.loads(get("/api/checks", tok)[1])
crit(len(ck.get("checks") or []) > 0, "GET /api/checks по контракту → %d проверок" % len(ck.get("checks") or []))
c, dt, b = post("/api/checks/run", {"only": "rules"}, tok)
print("ответ: код=%s  %.2f с  %d Б" % (c, dt, len(b)))
g = json.loads(b)
crit(c == 200 and g.get("error") in (None, ""), "ручка ответила без ошибки (code=%s, error=%r)" % (c, g.get("error")))
crit(g.get("checks") == 1, "прогон ограничен одной проверкой по only (checks=%r)" % g.get("checks"))
rows = g.get("rows") or []
crit(len(rows) == 1 and rows[0]["id"] == "rules", "строка прогона вернулась: %s"
     % (rows[0]["id"] if rows else "—"))
crit(all(k in g for k in ("passed", "failed_checks", "items", "percent", "secs", "rows")),
     "в ответе все поля сводки движка (passed/failed_checks/items/percent/secs/rows)")

print("\n== ГАЛКА ОТЧЁТА (единый источник — движок) ==")
c2, dt2, b2 = post("/api/checks/run", {"only": "rules", "report": "true"}, tok)
g2 = json.loads(b2)
rep = g2.get("report")
print("report: %s" % rep)
crit(bool(rep) and rep.endswith(".md"), "отчёт записан в log\\reports движком через контракт")

print("\n== СЕРВ-СЛОЙ (реестр, вне API) ==")
c3, body = get("/", tok)
crit(c3 == 200, "главная страница отдаётся (код %s)" % c3)
# Факт витрины (свежее чтение index.html): страница подключает скрипт по /ui/app.js
# (с версией ?v=3) и этот путь отдаёт скрипт через serv-слой реестра.
c4, b4 = get("/ui/app.js", tok)
txt4 = b4[:400].decode("utf-8", "replace")
crit(c4 == 200, "скрипт /ui/app.js отдан (код %s, %d Б)" % (c4, len(b4)))
crit(len(b4) > 40000, "размер скрипта правдоподобен (%d Б)" % len(b4))
crit(not txt4.lstrip().startswith("<!DOCTYPE"), "это СКРИПТ, а не HTML-заглушка (начало: %r)"
     % txt4[:40])
crit("runChecksContract" in b4.decode("utf-8", "replace"),
     "потребитель контракта runChecksContract есть в отданном скрипте")
c5, b5 = get("/", tok)
crit(b"/ui/app.js" in b5, "страница подключает скрипт по пути /ui/app.js")
# К-3 снят (Этап 4): catch-all удалён, неизвестный GET вне реестра честно даёт 404.
c6, b6 = get("/app.js", tok)
crit(c6 == 404, "неизвестный GET вне реестра → HTTP 404 (404-контракт реестра, UP-005)")

print("\nИТОГ: критериев %d, провалов %d" % (ok[0] + fail[0], fail[0]))
print("ВЕРДИКТ: %s" % ("ГОДЕНО" if not fail[0] else "НЕ ГОДЕНО"))
raise SystemExit(1 if fail[0] else 0)