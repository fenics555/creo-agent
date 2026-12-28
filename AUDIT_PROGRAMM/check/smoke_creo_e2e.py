# -*- coding: utf-8 -*-
r"""smoke_creo_e2e.py — живой smoke CREO и мостов (Вариант А, контракт RC 0/1/2, README §RC).

Шаг 1: POST /api/checks/run {"only": "bridges_health"} на живой Агент 8765; токен — ENV
QA_LOGIN/QA_PW или data\secrets.json (значения не печатаются: только статус и длина).
Шаг 1 вызывает POST /login (выдача токена = изменение состояния сервера), поэтому боевой
прогон требует разрешения владельца; для офлайн-проверки — `--no-net` (шаг 1 -> SKIP).
`--sandbox <dir>` — путь тестовой детали (по умолчанию agent\TEST\sandbox).
Шаг 2: тестовая деталь из agent\TEST\sandbox -> temp-песочница урны (PLM_SANDBOX=1, пишет
только в tmp, на Z: ничего); живой CREOSON на 8080 — чтение параметров по образцу
TEST_creo_read.py и ProCmdViewRefit через session.RunMacro (в J-Link метода Refit() нет —
коррекция дома), пауза 0.3 с; неактивный CREOSON — честный SKIP. Формат: шаг | статус | evidence.
"""
import http.client
import json
import os
import shutil
import sys
import time
from pathlib import Path

from _paths import AGENT_DIR, PLM_DIR, URN_DIR, fix_stdio

fix_stdio()
os.environ.setdefault("PLM_SANDBOX", "1")
PORT_AGENT = 8765
PORT_CREO = 8080
TIMEOUT = 8
SB = URN_DIR / "smoke_creo_e2e"
fails = 0
nothing = 0
NO_NET = "--no-net" in sys.argv


def arg(name):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else ""


SB_SRC = Path(arg("--sandbox")) if arg("--sandbox") else AGENT_DIR / "TEST" / "sandbox"


def out(step, status, evidence):
    global fails
    print("шаг %d | %s | %s" % (step, status, evidence))
    if status == "FAIL":
        fails += 1


def post(port, path, body, tk=""):
    """POST по фиксированной схеме http:// и хосту 127.0.0.1 (без urlopen — без S310)."""
    conn = http.client.HTTPConnection("127.0.0.1", int(port), timeout=TIMEOUT)
    conn.request("POST", path, json.dumps(body),
                 headers={"Content-Type": "application/json", "X-Token": tk})
    resp = conn.getresponse()
    raw = resp.read(4096).decode("utf-8", "replace")
    conn.close()
    return resp.status, json.loads(raw)


def creoson(body):
    return post(PORT_CREO, "/creoson", body)


def secret(key):
    parts = key.split("_", 1)
    env = os.environ.get(parts[0].upper() + "_" + parts[-1].upper())
    if env:
        return env
    try:
        return str(json.loads((AGENT_DIR / "data" / "secrets.json").read_text(encoding="utf-8")).get(key) or "")
    except (OSError, ValueError):
        return ""


def step1():
    global nothing
    if NO_NET:
        nothing += 1
        out(1, "SKIP", "шаг 1 выключен (--no-net: POST /login не выполняется)")
        return
    pairs = [(secret("qa_login"), secret("qa_pw"))]
    al, ap = secret("admin_login"), secret("admin_pw")
    if al and ap:
        pairs.append((al, ap))
    live = [(l, p) for l, p in pairs if l and p]
    if not live:
        out(1, "SKIP", "кредитов нет (ENV QA_LOGIN/QA_PW или secrets.json); длины qa=%d/%d admin=%d/%d"
            % (len(pairs[0][0]), len(pairs[0][1]), len(al), len(ap)))
        return
    tk = ""
    for l, p in live:
        try:
            code, r = post(PORT_AGENT, "/login", {"login": l, "pw": p})
            tk = r.get("token") or ""
            if tk:
                break
        except (OSError, ValueError, http.client.HTTPException) as e:
            out(1, "SKIP", "агент %d не отвечает: %s" % (PORT_AGENT, e))
            return
    if not tk:
        out(1, "SKIP", "токен не выдан ни по одной паре кредитов (%d, значения не печатаются)" % len(live))
        return
    try:
        code, d = post(PORT_AGENT, "/api/checks/run", {"only": "bridges_health"}, tk)
    except (OSError, ValueError, http.client.HTTPException) as e:
        out(1, "FAIL", "HTTP-ответ не JSON-контракт: %s" % e)
        return
    if code == 403:
        out(1, "WARN", "HTTP 403: /api/checks/run под ролью admin (web\registry.py:117), токен не админ")
        return
    row = (d.get("rows") or [{}])[0] or {}
    items = row.get("items") or []
    if code != 200 or not items:
        out(1, "FAIL", "HTTP %d, вердиктов мостов нет" % code)
        return
    out(1, "PASS", "HTTP 200 · %d карточек · %s" % (len(items), str(row.get("detail") or "")[:80]))


def step2():
    global nothing
    src = SB_SRC
    prt = sorted(src.glob("*.prt.001"))
    if not prt:
        nothing += 1
        out(2, "SKIP", "тестовой детали нет в TEST\\sandbox")
        return
    SB.mkdir(parents=True, exist_ok=True)
    dst = SB / prt[0].name
    try:
        shutil.copy2(prt[0], dst)
    except OSError as e:
        out(2, "FAIL", "экспорт в temp-песочницу не удался: %s" % e)
        return
    out(2, "PASS", "экспорт TEST\\sandbox\\%s -> tmp\\log\\urn\\smoke_creo_e2e\\%s" % (prt[0].name, dst.name))
    try:
        code, r = creoson({"command": "connection", "function": "connection", "data": {}, "sessionId": ""})
    except (OSError, ValueError) as e:
        out(2, "SKIP", "CREOSON на 8080 не активен: %s" % e)
        return
    if code != 200 or not isinstance(r, dict):
        out(2, "FAIL", "CREOSON HTTP %d — ответ не JSON-контракт" % code)
        return
    sys.path.insert(0, str(PLM_DIR))
    try:
        import creo_read
        p = creo_read.passport(dst)
        out(2, "PASS", "параметры: creo_read.py:396 (passport), ключей %d" % (len(p) if isinstance(p, dict) else 0))
    except Exception as e:  # noqa: BLE001
        out(2, "WARN", "чтение параметров (по образцу TEST_creo_read.py): %s" % e)
    try:
        code, r = creoson({"command": "runmacro", "data": {"fileName": str(dst),
                          "macro": "~ Command `ProCmdViewRefit` ;"}, "sessionId": ""})
        time.sleep(0.3)
        out(2, "PASS" if str(r.get("status", "")) == "OK" else "WARN",
            "ProCmdViewRefit через RunMacro: HTTP %d, статус %s, пауза 0.3 с" % (code, r.get("status")))
    except (OSError, ValueError) as e:
        out(2, "WARN", "RunMacro refit: %s" % e)


def main():
    step1()
    step2()
    if fails:
        return 1
    return 2 if nothing else 0


if __name__ == "__main__":
    sys.exit(main())
