# -*- coding: utf-8 -*-
r"""routes_sessions.py — читатель реестра живых окон для компактного виджета витрины.

Только чтение: реестр пишет сторож (моно-писатель, CORE\\SKILL_core_watchdog_inbox.md §1.1);
зоны берутся из key_rule.json (дом чисел). Витрина ничего не пишет и lock не трогает.
"""
import datetime
import json
import os
import sys

from web import auth

REGISTRY = r"D:\AI\log\urn\cline\sessions_registry.json"
KEY_RULE = r"D:\AI\tools\session_manager\config\key_rule.json"

def _self_diag():
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "session_manager"))
    if root not in sys.path:
        sys.path.insert(0, root)
    import self_diag
    return self_diag
DEFAULT_FILTER = "active24"
SCOPE_24H = 24


def _recent(last_seen, now):
    try:
        dt = datetime.datetime.strptime(str(last_seen), "%Y-%m-%d %H:%M:%S")
        return (now - dt) <= datetime.timedelta(hours=SCOPE_24H)
    except Exception:  # noqa: BLE001
        return False


def _band(bands, limit):
    key = "ge_262144" if limit and limit >= 262144 else "le_131072"
    return bands.get(key) or bands.get("counter_fallback") or {}


def handle_get(handler, p, qs):
    if p == "/api/sessions/health":
        try:
            return auth.json_response(handler, _self_diag().health())
        except Exception as exc:
            return auth.json_response(handler, {"ok": False, "error": "self_diag: %s" % exc}, 500)
    if p != "/api/sessions":
        return False
    try:
        doc = json.load(open(REGISTRY, encoding="utf-8")) or {}
    except Exception as e:  # noqa: BLE001
        return auth.json_response(handler, {"ok": False, "error": "реестр не прочитан: %s" % e}, 500)
    try:
        rule = json.load(open(KEY_RULE, encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001
        rule = {}
    bands = rule.get("bands") or {}
    base = _band(bands, 262144) or {"downshift": 90, "stop": 95}
    try:
        n = int((qs.get("limit") or ["20"])[0] or 20)
    except Exception:  # noqa: BLE001
        n = 20
    n = max(1, min(n, 100))
    scope = ((qs.get("f") or [DEFAULT_FILTER])[0] or DEFAULT_FILTER).strip().lower()
    if scope not in ("active", "active24", "all"):
        scope = DEFAULT_FILTER
    now = datetime.datetime.now()
    total = 0
    items = []
    for e in doc.get("entries") or []:
        total += 1
        if scope == "active" and e.get("status") != "active":
            continue
        if scope == "active24" and e.get("status") != "active" and not _recent(e.get("last_seen", ""), now):
            continue
        limit = int(e.get("limit") or 0)
        b = _band(bands, limit) or base
        pct = int(e.get("pct") or 0)
        down = int(b.get("downshift") or 90)
        stop = int(b.get("stop") or 95)
        color = "red" if pct >= stop else ("yellow" if pct >= down else "green")
        f = e.get("forecast") or {}
        items.append({
            "sid": e.get("sid", ""),
            "instance": e.get("instance") or e.get("canon") or "",
            "kind": e.get("kind", ""),
            "status": e.get("status", ""),
            "pct": pct,
            "color": color,
            "rate": e.get("rate", 0),
            "steps_to_downshift": f.get("steps_to_downshift"),
            "steps_to_stop": f.get("steps_to_stop"),
            "protection": e.get("protection") or "нет данных",
            "last_seen": e.get("last_seen", ""),
        })
    active = [i for i in items if i["status"] == "active"]
    items.sort(key=lambda x: (x["status"] != "active", -x["pct"], x["sid"]))
    return auth.json_response(handler, {"ok": True, "written_at": doc.get("written_at", ""),
                                        "total": total, "filter": scope,
                                        "count": len(items), "active": len(active),
                                        "shown": min(n, len(items)),
                                        "thresholds": {"downshift": int(base.get("downshift") or 90),
                                                       "stop": int(base.get("stop") or 95)},
                                        "items": items[:n]})


def handle_post(handler, p, b):
    return False


def handle_delete(handler, p, b):
    return False
