# -*- coding: utf-8 -*-
# R2 ENGINE BUS
"""Single tool execution path: validation, gates, structured result, logging.

The public compatibility wrapper `execute_string` keeps the old `tools_registry`
return contract. Gates are optional so existing callers do not change behavior.
"""

import json
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError

from core import log
from engine.registry import REGISTRY, ToolSpec

CANCEL = {}


def correlation_id():
    return uuid.uuid4().hex[:12]


def cancel(client):
    CANCEL[str(client)] = True
    return True


def cancelled(client):
    return bool(CANCEL.get(str(client)))


def default_role_check(client, name):
    if not client or not name:
        return None
    import users
    prof = users.get_profile(client)
    if not prof:
        return None
    role = prof.get("role", "Инженер")
    if users.role_denied(role, name):
        return "⛔ роль «%s» не может выполнить «%s» (запрет администратора)" % (role, name)
    return None


def validate_args(spec, args):
    if args is None:
        return {}, []
    if not isinstance(args, dict):
        return {}, ["args не dict: %s" % type(args).__name__]
    clean = dict(args)
    errs = []
    for key in ("params", "args"):
        schema = spec.args
        if not isinstance(schema, dict):
            continue
        for name, val in schema.items():
            if name not in clean:
                continue
            expected = str(val or "").lower()
            if not expected:
                continue
            got = type(clean[name]).__name__.lower()
            if expected in ("str", "string") and not isinstance(clean[name], str):
                errs.append("%s ожидал str, получил %s" % (name, got))
            elif expected in ("int", "integer") and not isinstance(clean[name], int):
                errs.append("%s ожидал int, получил %s" % (name, got))
            elif expected in ("bool", "boolean") and not isinstance(clean[name], bool):
                errs.append("%s ожидал bool, получил %s" % (name, got))
    return clean, errs


def log_call(entry):
    log("BUS %s ok=%s cid=%s name=%s args=%s error=%s" % (
        entry.get("stamp") or "",
        "yes" if entry.get("ok") else "no",
        entry.get("correlation_id") or "",
        entry.get("cmd") or "",
        json.dumps(entry.get("args") or {}, ensure_ascii=False, sort_keys=True),
        entry.get("error") or "",
    ))


def structured(name, args, client=None, role_check=None, approval_check=None,
              cancel_check=None, timeout=None):
    spec = REGISTRY.spec(name)
    entry = {
        "ok": False,
        "cmd": str(name or ""),
        "data": None,
        "stamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "correlation_id": correlation_id(),
        "args": args or {},
        "error": "",
    }
    if not spec:
        entry["error"] = "инструмент %s не найден" % name
        log_call(entry)
        return entry
    entry["ok"] = True

    if cancel_check and cancel_check(client):
        entry["ok"] = False
        entry["error"] = "⏹ остановлено по твоей команде"
        entry["cancelled"] = True
        log_call(entry)
        return entry

    if role_check:
        msg = role_check(client, name)
        if msg:
            entry["ok"] = False
            entry["error"] = msg
            log_call(entry)
            return entry

    if approval_check:
        msg = approval_check(spec, client)
        if msg:
            entry["ok"] = False
            entry["error"] = msg
            entry["pending"] = True
            log_call(entry)
            return entry

    clean, errs = validate_args(spec, args)
    entry["args"] = clean
    if errs:
        entry["ok"] = False
        entry["error"] = "ошибка аргументов %s: %s" % (name, "; ".join(errs))
        log_call(entry)
        return entry

    handler = spec.handler
    if not callable(handler):
        entry["ok"] = False
        entry["error"] = "ошибка исполнения %s: handler не вызываемый" % name
        log_call(entry)
        return entry

    limit = int(timeout or spec.timeout or 0)
    t0 = time.time()
    try:
        if limit > 0:
            with ThreadPoolExecutor(max_workers=1) as ex:
                fut = ex.submit(handler, **clean)
                data = fut.result(timeout=limit)
        else:
            data = handler(**clean)
        entry["data"] = str(data)
        entry["ok"] = True
    except FutureTimeoutError:
        entry["ok"] = False
        entry["error"] = "таймаут исполнения %s: %d" % (name, limit)
    except Exception as e:
        entry["ok"] = False
        entry["error"] = "ошибка исполнения %s: %s" % (name, e)
    entry["elapsed_ms"] = int((time.time() - t0) * 1000)
    log_call(entry)
    return entry


def execute_string(name, args, client=None, role_check=None, cancel_check=None,
                   timeout=None, approval_check=None):
    entry = structured(name, args, client=client, role_check=role_check or default_role_check,
                       approval_check=approval_check, cancel_check=cancel_check, timeout=timeout)
    if entry.get("ok"):
        return str(entry.get("data") or "")
    return str(entry.get("error") or "")
