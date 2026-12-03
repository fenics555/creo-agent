# -*- coding: utf-8 -*-
# R2 ENGINE CHAT LOOP
"""Clean transport and tool-step core. HTTP handlers stay outside engine.

The outer loop remains compatible through thin wrappers in `loop.py`.
"""

import json
import threading
import time
import urllib.request as _ur

import core
import settings
from engine import bus
from engine.registry import REGISTRY

_ORIG_POST = core.post
LIVE_THINK = {}


def think_native_on():
    v = settings.get("think_native")
    if v in (None, "", 0, "0", "false", "False"):
        return False
    return bool(v)


def npredict():
    base = int(settings.get("num_predict") or 0)
    if base <= 0:
        base = 8192
    if int(settings.get("think_mode") or 0) > 0:
        if settings.get("think_native"):
            return max(base * 2, 12288)
        return max(base, 6144)
    return base


def llm_timeout():
    try:
        return max(30, int(settings.get("llm_timeout") or 240))
    except Exception:
        return 240


def native_think():
    return bool(settings.get("think_mode")) and bool(settings.get("think_native"))


def behaviour(role="chat"):
    steps = int(settings.get("steps_max") or 6)
    temp = (settings.get("auto_temperature") if settings.get("auto_mode") else settings.get("creativity")) or 10
    opts = {"temperature": temp / 100.0,
            "top_p": float(settings.get("top_p") or 0.9),
            "num_predict": npredict()}
    try:
        ncx = int(settings.get("num_ctx") or 0)
    except Exception:
        ncx = 0
    if ncx <= 0:
        try:
            import settings_tools as _st37
            ncx = int(_st37._model_info(settings.model_for(role)).get("ctx") or 0)
        except Exception:
            ncx = 0
    if ncx > 0:
        opts["num_ctx"] = ncx
    return opts, steps


def _cancel_here():
    client = getattr(threading.current_thread(), "_tokclient", "") or ""
    return bus.cancelled(client)


def stream_post(path, payload, *ar, **kw):
    push = getattr(threading.current_thread(), "_tokpush", None)
    if path != "/api/chat" or not push or not settings.get("stream_tokens"):
        return _ORIG_POST(path, payload, *ar, **kw)

    payload = dict(payload)
    payload["stream"] = True
    if "keep_alive" not in payload:
        payload["keep_alive"] = settings.get("ollama_keep_alive") or "1h"

    parts = []
    thparts = []
    lastj = {}
    state = {"buf": "", "mode": None}
    req = _ur.Request(core.llm_base() + path, data=json.dumps(payload).encode(),
                      headers={"Content-Type": "application/json"})
    try:
        with _ur.urlopen(req, timeout=llm_timeout()) as resp:
            for line in resp:
                if _cancel_here():
                    state["cancelled"] = True
                    break
                line = line.strip()
                if not line:
                    continue
                try:
                    j = json.loads(line)
                except Exception:
                    continue
                lastj = j
                msg = j.get("message") or {}
                content = msg.get("content") or ""
                think = msg.get("thinking") or ""
                if think:
                    thparts.append(think)
                    client = getattr(threading.current_thread(), "_tokclient", None)
                    if client is not None:
                        LIVE_THINK.setdefault(client, []).append(think)
                if think and not content:
                    continue
                if content:
                    parts.append(content)
                    if state["mode"] != "tool":
                        state["buf"] += content
                    if state["mode"] is None:
                        if len(state["buf"]) >= 8:
                            if state["buf"].lstrip().startswith("[TOOL"):
                                state["mode"] = "tool"
                            else:
                                state["mode"] = "ans"
                                push(state["buf"])
                                state["buf"] = ""
                    elif state["mode"] == "ans":
                        push(state["buf"])
                        state["buf"] = ""
    except Exception:
        p2 = dict(payload)
        p2["stream"] = False
        return _ORIG_POST(path, p2, *ar, **kw)

    r = {"message": {"content": "".join(parts), "thinking": "".join(thparts)}}
    if state.get("cancelled"):
        r["_cancelled"] = True
    for key in ("prompt_eval_count", "eval_count", "prompt_eval_duration", "eval_duration"):
        if key in lastj:
            r[key] = lastj[key]
    return r


def post_think_off(path, payload, *ar, **kw):
    if path == "/api/chat" and isinstance(payload, dict):
        payload = dict(payload)
        if (not think_native_on()) or int(settings.get("think_mode") or 0) == 0:
            payload["think"] = False
    return stream_post(path, payload, *ar, **kw)


def post_role(path, role, payload, *ar, **kw):
    if path == "/api/chat" and isinstance(payload, dict):
        payload = dict(payload)
        model = settings.model_for(role)
        if model:
            payload["model"] = model
    return core.post(path, payload, *ar, **kw)


def tool_step(name, args, client=None):
    spec = REGISTRY.spec(name)
    if not spec:
        entry = {
            "ok": False,
            "cmd": str(name or ""),
            "data": None,
            "stamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "correlation_id": bus.correlation_id(),
            "args": args or {},
            "error": "нет такого инструмента: %s" % name,
        }
        bus.log_call(entry)
        return entry
    return bus.structured(name, args, client=client)


def install_transport():
    core.post = stream_post
    core.post = post_think_off
