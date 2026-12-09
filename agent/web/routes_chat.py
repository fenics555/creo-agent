# -*- coding: utf-8 -*-
# R3 WEB ROUTES CHAT
"""Thin chat/status/live routes. No HTTP server internals here.

All JSON responses go through `web.auth.json_response` so headers stay shared.
"""

import datetime
import json
import os
import queue
import socket
import threading
import time
from pathlib import Path

import chat_tools
import core
import loop as lp
import panel
import settings
import users
from agent_sched import _wd_port
from web import auth
from web import health

_CHAT_GET = {
    "/status", "/health", "/settings", "/panel", "/log",
    "/livetoks", "/livethink", "/livesteps", "/fleet/info",
    "/api/models", "/api/rules", "/api/rules_md",
}

_CHAT_POST = {
    "/login", "/register", "/ask_cancel", "/ask", "/ask_stream", "/approve",
    "/setmodel", "/setauto", "/feedback", "/setcfg", "/setrules",
    "/history/clear", "/session/handover", "/profile", "/setname",
    "/setpw", "/chat/send", "/chat/poll", "/admin/users", "/api/creoson/start",
}


def _trail_tail(lines):
    jf = core.REPO / "Трейлы" / "TRAIL_JOURNAL.md"
    try:
        if jf.exists():
            return "\n".join(jf.read_text(encoding="utf-8", errors="ignore").splitlines()[-lines:])
    except Exception:
        return ""
    return ""


def _alive(port):
    try:
        s_ = socket.create_connection(("127.0.0.1", port), timeout=1)
        s_.close()
        return True
    except Exception:
        return False


def handle_get(handler, p, qs):
    if p not in _CHAT_GET:
        return False

    if p == "/status":
        token = handler.headers.get("X-Token") or ""
        cl2 = users.token_info(token)
        prof = users.get_profile(cl2["login"]) if cl2 else None
        tail = _trail_tail(8) if cl2 else ""

        try:
            import settings_tools as _st50
            _mctx = _st50._model_info(settings.model_for("chat")).get("ctx")
            _sctx = _st50.loaded_ctx()
        except Exception:
            _mctx = None
            _sctx = None

        try:
            _prompt_chars = int(getattr(lp, "LAST_PROMPT_CHARS", 0) or 0)
        except Exception:
            _prompt_chars = 0

        _hist_chars = 0
        if cl2:
            try:
                c = core.db()
                rows = c.execute("SELECT q,a FROM history WHERE client=? ORDER BY id DESC LIMIT 40",
                                 (cl2["login"],)).fetchall()
                c.close()
                _hist_chars = sum(len(str(q or "")) + len(str(a or "")) for q, a in rows)
            except Exception:
                _hist_chars = 0

        auth.json_response(handler, {
            "host": lp.HOSTNAME,
            "model": settings.get("llm_model"),
            "blocks": len(lp.TR.BLOCKS),
            "tools": len(lp.TR.TOOLS),
            "user": prof,
            "model_ctx": _mctx,
            "ctx_requested": int(settings.get("num_ctx") or 0),
            "ctx_session": _sctx,
            "prompt_chars": _prompt_chars,
            "hist_chars": _hist_chars,
            "is_manager": users.can_manage_users(prof["login"]) if prof else False,
            "trails": tail,
            "mode": settings.get_for(cl2["login"], "chat_mode", 1) if cl2 else 1,
            "ui_layout": settings.get_for(cl2["login"], "ui_layout", "v1") if cl2 else "v1",
            "up_ollama": _alive(11434),
            "up_creoson": _alive(8080),
            "up_agent": True,
            "up_router": _alive(11510),
            "up_watchdog": handler._watchdog_card(),
        })
        return True

    if p == "/health":
        # К-4 — единый обработчик контракта (web/health.py); здесь — прокси-адаптер, до этапа 3.
        return health.handle(handler)

    if p == "/settings":
        auth.json_response(handler, {"items": settings.list_ui()})
        return True

    if p == "/panel":
        tk = users.token_info(handler.headers.get("X-Token") or "")
        if not tk:
            handler.send_response(401)
            handler.end_headers()
            return True
        d = panel.build()
        if not users.is_admin(tk["login"]):
            d["groups"] = [g for g in d.get("groups", []) if "НАСТРОЙКИ" not in str(g.get("title", "")).upper()]
            d.pop("settings", None)
        auth.json_response(handler, d)
        return True

    if p == "/log":
        tk = users.token_info(handler.headers.get("X-Token") or "")
        if tk and not users.is_admin(tk["login"]):
            c = core.db()
            rows = c.execute("SELECT q,a,ts FROM history WHERE client=? ORDER BY id DESC LIMIT 40",
                             (tk["login"],)).fetchall()
            c.close()
            auth.json_response(handler, {"log": "\n".join("%s · %s → %s" % (ts[:16], q, a[:80]) for q, a, ts in reversed(rows)) or "история пуста"})
            return True
        try:
            txt = core.LOGF.read_text(encoding="utf-8", errors="ignore").splitlines()
            auth.json_response(handler, {"log": "\n".join(txt[-80:])})
        except Exception:
            auth.json_response(handler, {"log": "лога нет"})
        return True

    if p == "/livetoks":
        cl6 = users.token_info(handler.headers.get("X-Token") or "")
        last = int((qs.get("last") or ["0"])[0])
        toks = lp.LIVE_TOK.get(cl6["login"] if cl6 else "", [])
        auth.json_response(handler, {"toks": toks[last:], "last": len(toks)})
        return True

    if p == "/livethink":
        cl7 = users.token_info(handler.headers.get("X-Token") or "")
        last7 = int((qs.get("last") or ["0"])[0])
        ths = lp.LIVE_THINK.get(cl7["login"] if cl7 else "", [])
        auth.json_response(handler, {"toks": ths[last7:], "last": len(ths)})
        return True

    if p == "/livesteps":
        cl4 = users.token_info(handler.headers.get("X-Token") or "")
        last = int((qs.get("last") or ["0"])[0])
        lines = lp.LIVE.get(cl4["login"] if cl4 else "", [])
        auth.json_response(handler, {"lines": lines[last:], "last": len(lines)})
        return True

    if p == "/fleet/info":
        if not users.token_info(handler.headers.get("X-Token") or ""):
            auth.json_response(handler, {"error": "нужен вход"}, 401)
            return True
        auth.json_response(handler, {"tail": _trail_tail(10)})
        return True

    if p == "/api/models":
        if not users.token_info(handler.headers.get("X-Token") or ""):
            auth.json_response(handler, {"error": "нужен вход", "models": []})
            return True
        try:
            ms = panel.models() or []
        except Exception:
            ms = []
        auth.json_response(handler, {"models": sorted(ms), "current": settings.get("llm_model"),
                            "num_ctx": settings.get("num_ctx"), "error": None})
        return True

    if p == "/api/rules":
        if not users.token_info(handler.headers.get("X-Token") or ""):
            auth.json_response(handler, {"error": "нужен вход", "files": []})
            return True
        try:
            files = lp.rules_state()
            text = lp.load_rules()
        except Exception as e:
            auth.json_response(handler, {"error": "правила не прочитаны: %s" % e, "files": []})
            return True
        try:
            lim = int(settings.get("rules_max_chars") or 12000)
        except Exception:
            lim = 12000
        auth.json_response(handler, {"files": files, "chars": len(text), "limit": lim,
                            "preview": text[:6000], "error": None})
        return True

    if p == "/api/rules_md":
        if not users.token_info(handler.headers.get("X-Token") or ""):
            auth.json_response(handler, {"error": "нужен вход", "files": []})
            return True
        root = Path(r"D:\AI\repo")
        rel = (qs.get("path") or [""])[0]
        if rel:
            try:
                fp = (root / rel).resolve()
                if (not str(fp).lower().startswith(str(root.resolve()).lower())
                        or fp.suffix.lower() != ".md" or not fp.is_file()):
                    auth.json_response(handler, {"ok": False, "error": "недопустимый путь"}, 400)
                    return True
                text = fp.read_text(encoding="utf-8", errors="replace")
                auth.json_response(handler, {"ok": True, "path": rel, "chars": len(text),
                                    "text": text[:8000]})
            except Exception as e:
                auth.json_response(handler, {"ok": False, "error": str(e)[:200]})
            return True
        try:
            files = sorted(fp.relative_to(root).as_posix() for fp in root.rglob("*.md"))
        except Exception as e:
            auth.json_response(handler, {"ok": False, "error": str(e)[:200], "files": []})
            return True
        auth.json_response(handler, {"ok": True, "files": files[:500], "count": len(files),
                            "root": str(root)})
        return True

    return False


def handle_post(handler, p, b):
    if p not in _CHAT_POST:
        return False

    if p == "/login":
        auth.json_response(handler, users.check_login(b.get("login"), b.get("pw") or b.get("password")) or {"ok": False})
        return True

    if p == "/register":
        reg = auth.client(handler, b)
        if not reg or not users.is_admin(reg):
            auth.json_response(handler, {"error": "регистрация — только админ"}, 403)
            return True
        okf = users.add_user(b.get("login"), b.get("pw") or b.get("password"), b.get("role") or "Инженер")
        auth.json_response(handler, {"msg": "пользователь создан" if okf else "логин занят или пустой"})
        return True

    cl = auth.client(handler, b)
    if not cl:
        auth.json_response(handler, {"error": "нужен вход"}, 401)
        return True

    if p == "/ask_cancel":
        lp.cancel(cl)
        auth.json_response(handler, {"ok": True, "msg": "стоп принят"})
        return True

    if p == "/api/creoson/start":
        try:
            import creo_tools as _ct
            ok = _ct._ensure_creoson(20)
        except Exception as e:
            ok = False
            core.log("creoson start err: %s" % e)
        auth.json_response(handler, {"ok": bool(ok), "up": _alive(8080),
                            "msg": "Creoson поднят" if ok else "Creoson не поднялся"})
        return True

    if p == "/ask":
        auth.json_response(handler, lp.ask(b.get("q") or "", cl, b.get("image"), mode=b.get("mode")))
        return True

    if p == "/ask_stream":
        qq = queue.Queue()
        holder = {}

        def _cb(line):
            qq.put(line)

        def _run():
            try:
                holder["r"] = lp.ask(b.get("q") or "", cl, b.get("image"), on_step=_cb, mode=b.get("mode"))
            except Exception as e:
                holder["r"] = {"answer": "ошибка: %s" % e, "log": []}
            finally:
                qq.put(None)

        threading.Thread(target=_run, daemon=True).start()
        handler.send_response(200)
        handler.send_header("Content-Type", "text/event-stream; charset=utf-8")
        handler.send_header("Cache-Control", "no-store")
        handler.end_headers()

        toks_on = bool(settings.get("stream_ui"))
        seen_tok = [0]
        cl8 = users.token_info(handler.headers.get("X-Token") or "")
        deadline = time.time() + 900

        while True:
            if toks_on:
                try:
                    tk = lp.LIVE_TOK.get(cl8["login"] if cl8 else "", [])
                    if len(tk) > seen_tok[0]:
                        handler.wfile.write(("data: %s\n\n" % json.dumps({"tok": tk[seen_tok[0]:]}, ensure_ascii=False)).encode())
                        handler.wfile.flush()
                        seen_tok[0] = len(tk)
                except Exception:
                    continue
            try:
                item = qq.get(timeout=0.3)
            except Exception:
                if time.time() > deadline:
                    handler.wfile.write(("data: %s\n\n" % json.dumps({"error": "превышено время ожидания"}, ensure_ascii=False)).encode())
                    handler.wfile.flush()
                    return True
                continue
            if item is None:
                break
            handler.wfile.write(("data: %s\n\n" % json.dumps({"step": item}, ensure_ascii=False)).encode())
            handler.wfile.flush()

        if toks_on:
            try:
                tk = lp.LIVE_TOK.get(cl8["login"] if cl8 else "", [])
                if len(tk) > seen_tok[0]:
                    handler.wfile.write(("data: %s\n\n" % json.dumps({"tok": tk[seen_tok[0]:]}, ensure_ascii=False)).encode())
                    handler.wfile.flush()
            except Exception as e:
                core.log("SSE tok write failed: %s" % e)
        handler.wfile.write(("data: %s\n\n" % json.dumps({"done": holder.get("r", {})}, ensure_ascii=False)).encode())
        handler.wfile.flush()
        return True

    if p == "/approve":
        if not users.is_admin(cl):
            auth.json_response(handler, {"error": "подтверждение операции — только админ"}, 403)
            return True
        auth.json_response(handler, lp.do_approve(b.get("pid"), b.get("ok")))
        return True

    if p == "/setmodel":
        if not users.is_admin(cl):
            auth.json_response(handler, {"error": "смена модели — только админ"}, 403)
            return True
        ok_names = panel.models()
        want = b.get("model") or ""
        if want not in ok_names:
            auth.json_response(handler, {"ok": False, "error": "нет такой модели", "models": ok_names}, 400)
            return True
        settings.set_val("llm_model", want)
        auth.json_response(handler, {"ok": True})
        return True

    if p == "/setauto":
        if not users.is_admin(cl):
            auth.json_response(handler, {"error": "настройки — только админ"}, 403)
            return True
        settings.set_val("auto_mode", 1 if b.get("on") else 0)
        auth.json_response(handler, {"ok": True})
        return True

    if p == "/feedback":
        try:
            c = core.db()
            c.execute("CREATE TABLE IF NOT EXISTS feedback(id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, client TEXT, query TEXT, think TEXT, tool TEXT, result TEXT, ok INTEGER, comment TEXT)")
            c.execute("INSERT INTO feedback(ts,client,query,think,tool,result,ok,comment) VALUES(?,?,?,?,?,?,?,?)",
                      (datetime.datetime.now().isoformat(), cl, (b.get("query") or "")[:2000],
                       (b.get("think") or "")[:2000], (b.get("tool") or "")[:120],
                       (b.get("result") or "")[:2000], 1 if b.get("ok") else 0,
                       (b.get("comment") or "")[:500]))
            c.commit()
            c.close()
        except Exception as e:
            auth.json_response(handler, {"ok": False, "msg": "оценка не сохранена: %s" % e}, 500)
            return True
        auth.json_response(handler, {"ok": True, "msg": "оценка сохранена"})
        return True

    if p == "/setcfg":
        if (b.get("key") or "") in settings.PERSONAL_KEYS:
            settings.set_for(cl, b.get("key"), b.get("value"))
            auth.json_response(handler, {"ok": True})
            return True
        if not users.is_admin(cl):
            auth.json_response(handler, {"error": "настройки — только админ"}, 403)
            return True
        settings.set_val(b.get("key"), b.get("value"))
        lp._SYS_CACHE.clear()
        auth.json_response(handler, {"ok": True})
        return True

    if p == "/setrules":
        if not users.is_admin(cl):
            auth.json_response(handler, {"error": "правила — только админ"}, 403)
            return True
        files = b.get("files")
        if isinstance(files, str):
            files = [x.strip() for x in files.split(";") if x.strip()]
        if not isinstance(files, list):
            auth.json_response(handler, {"error": "files должен быть списком путей"}, 400)
            return True
        settings.set_val("rules_files", [str(x).strip() for x in files if str(x).strip()])
        if b.get("max_chars"):
            settings.set_val("rules_max_chars", int(b.get("max_chars")))
        try:
            lp._RULES_CACHE["sig"] = None
        except Exception as e:
            auth.json_response(handler, {"ok": True, "files": settings.get("rules_files"),
                                "warning": "правила не пересчитаны: %s" % e})
            return True
        lp._SYS_CACHE.clear()
        auth.json_response(handler, {"ok": True, "files": settings.get("rules_files")})
        return True

    if p == "/history/clear":
        try:
            c = core.db()
            c.execute("DELETE FROM history WHERE client=?", (cl,))
            c.commit()
            c.close()
        except Exception as e:
            auth.json_response(handler, {"ok": False, "error": "не очищено: %s" % e}, 500)
            return True
        auth.json_response(handler, {"ok": True, "msg": "история сессии очищена"})
        return True

    if p == "/session/handover":
        try:
            c = core.db()
            rows = c.execute("SELECT q,a,ts FROM history WHERE client=? ORDER BY id DESC LIMIT 40",
                             (cl,)).fetchall()
            c.close()
            st = {k: settings.get(k) for k in ("llm_model", "num_ctx", "steps_max")}
            ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            folder = r"D:\AI\ЭСТАФЕТЫ"
            os.makedirs(folder, exist_ok=True)
            f_path = os.path.join(folder, "ESTAFETA_agent_%s.md" % ts)
            lines = ["# ЭСТАФЕТА агента (%s)" % cl, "",
                     "**Модель:** %s · **num_ctx:** %s · **steps_max:** %s" %
                     (st.get("llm_model"), st.get("num_ctx"), st.get("steps_max")),
                     "**Создана:** %s" % datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                     "", "## Последние реплики (старые → новые)", ""]
            for q, a, t in reversed(rows):
                lines.append("### %s" % t)
                lines.append("**Вопрос:** %s" % (q or "")[:1500])
                lines.append("")
                lines.append("**Ответ:** %s" % (a or "")[:2000])
                lines.append("")
            with open(f_path, "w", encoding="utf-8") as fh:
                fh.write("\n".join(lines))
        except Exception as e:
            core.log("эстафета: ошибка %s: %s" % (type(e).__name__, e))
            auth.json_response(handler, {"ok": False, "error": "эстафета не записана: %s" % e}, 500)
            return True
        auth.json_response(handler, {"ok": True, "path": f_path, "lines": len(rows),
                            "msg": "эстафета записана: %s" % f_path})
        return True

    if p == "/profile":
        prof = users.get_profile(cl)
        if prof:
            prof = dict(prof)
            prof["can_manage"] = users.can_manage_users(cl)
        auth.json_response(handler, prof or {"error": "нет профиля"})
        return True

    if p == "/setname":
        okf, msg = users.update_display_name(cl, b.get("name"))
        auth.json_response(handler, {"ok": okf, "msg": msg})
        return True

    if p == "/setpw":
        okf, msg = users.change_password(cl, b.get("old") or "", b.get("new") or "")
        auth.json_response(handler, {"ok": okf, "msg": msg})
        return True

    if p == "/chat/send":
        auth.json_response(handler, chat_tools.chat_send(cl, b.get("text")))
        return True

    if p == "/chat/poll":
        auth.json_response(handler, {"msgs": chat_tools.chat_poll(b.get("last") or 0)})
        return True

    if p == "/admin/users":
        if not users.can_manage_users(cl):
            auth.json_response(handler, {"error": "нет прав"}, 403)
            return True
        op = b.get("op")
        if op == "list":
            auth.json_response(handler, {"users": users.list_users(), "roles": users.ROLES})
            return True
        if op == "role":
            okf, msg = users.admin_set_role(b.get("login") or "", b.get("role") or "")
            auth.json_response(handler, {"ok": okf, "msg": msg})
            return True
        if op == "add":
            okf = users.add_user(b.get("login") or "", b.get("pw") or b.get("password") or "", b.get("role") or "Инженер")
            auth.json_response(handler, {"ok": okf, "msg": "создан" if okf else "логин занят или пустой"})
            return True
        if op == "delete":
            lg = (b.get("login") or "").strip()
            if not lg:
                auth.json_response(handler, {"ok": False, "msg": "логин пустой"}, 400)
                return True
            if lg == cl:
                auth.json_response(handler, {"ok": False, "msg": "нельзя удалить самого себя"}, 400)
                return True
            us = users.list_users()
            tgt = [x for x in us if x.get("login") == lg]
            if not tgt:
                auth.json_response(handler, {"ok": False, "msg": "логин %s не найден" % lg}, 404)
                return True
            adm = [x for x in us if x.get("role") == "Администратор" and x.get("login") != lg]
            if tgt[0].get("role") == "Администратор" and not adm:
                auth.json_response(handler, {"ok": False, "msg": "нельзя удалить последнего администратора"}, 400)
                return True
            okf = users.admin_delete_user(lg)
            auth.json_response(handler, {"ok": okf, "msg": ("пользователь %s удалён" % lg) if okf else "ошибка удаления"})
            return True
        if op == "resetpw":
            okf, msg = users.admin_reset_password(b.get("login") or "", b.get("pw") or b.get("password") or "")
            auth.json_response(handler, {"ok": okf, "msg": msg})
            return True
        auth.json_response(handler, {"error": "неизвестная op"}, 400)
        return True

    return False
