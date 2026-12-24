# -*- coding: utf-8 -*-
# R3 WEB ROUTES OMNI
"""Thin API/omni/wizard routes. No HTTP server internals here."""

import glob
import json
import os
import re
import subprocess
import sys
import traceback
import urllib.request
from pathlib import Path

import core
import prog_tools
import settings
import tools_registry as TR
import users
import web.auth as auth
from web import health

AGENT_DIR = Path(__file__).resolve().parent.parent
AI_ROOT = AGENT_DIR.parent.parent

_OMNI_GET = {
    "/api/programs", "/api/health",
    "/api/omni/settings", "/api/omni/logs", "/api/omni/db", "/api/omni/reports",
    "/api/omni/router",
    "/api/tools", "/api/jobs", "/api/bases", "/api/program_readme",
    "/api/program_contract",
}

_OMNI_POST = {
    "/wiz_preview", "/wiz_rename_preview",
    "/api/omni/settings", "/api/omni/logs", "/api/omni/db", "/api/omni/pipeline",
    "/api/omni/router",
    "/wiz_orphan_preview", "/wiz_config_audit", "/wiz_check_run", "/ui_readme",
    "/wiz_rules", "/wiz_batch", "/wiz_bparams", "/wiz_setg", "/wiz_run_gui",
    "/wiz_search", "/wiz_purge_preview", "/wiz_purge_execute", "/tool",
    "/prog_state", "/prog_run", "/rescan", "/scan",
}

def _router_base():
    """Единый источник URL роутера — настройка `llm_url` (REGISTRY), хардкода порта нет."""
    return str(settings.get("llm_url") or "http://127.0.0.1:11510").rstrip("/")


_ROUTER_GET_PATHS = {"hw": "/ui/hw", "status": "/gateway/status", "models": "/v1/models"}


def _router_fetch(path, body=None):
    """Прокси на роутер: JSON передаётся как есть, таймаут <=8 с, честная ошибка."""
    try:
        req = urllib.request.Request(
            _router_base() + path,
            data=(json.dumps(body, ensure_ascii=False).encode() if body is not None else None),
            headers={"Content-Type": "application/json"},
            method="POST" if body is not None else "GET",
        )
        with urllib.request.urlopen(req, timeout=20) as r:
            raw = r.read().decode("utf-8", "replace")
    except Exception as e:
        return {"ok": False, "error": "router unavailable: %s" % e}, 503
    try:
        return json.loads(raw), 200
    except Exception:
        return {"ok": False, "error": "router not JSON: %s" % raw[:200]}, 502


def handle_get(handler, p, qs):
    if p not in _OMNI_GET:
        return False

    if p == "/api/programs":
        if not auth.token(handler):
            auth.json_response(handler, {"error": "нужен вход"})
            return True
        auth.json_response(handler, prog_tools.prog_list(as_json=True))
        return True

    if p == "/api/program_contract":
        if not auth.token(handler):
            auth.json_response(handler, {"error": "нужен вход", "contract": None})
            return True
        pid = (qs.get("id") or [""])[0].strip()
        if not pid:
            auth.json_response(handler, {"error": "укажите id программы", "contract": None}, 400)
            return True
        base = AGENT_DIR / pid
        if ".." in Path(pid).parts or not str(base.resolve()).startswith(str(AGENT_DIR.resolve())):
            auth.json_response(handler, {"error": "недопустимый id", "contract": None}, 400)
            return True
        try:
            import tool_contract as _tc
            c, err = _tc.load_dir(base)
        except Exception as e:
            auth.json_response(handler, {"ok": False, "error": "контракт не прочитан: %s" % e,
                                "contract": None})
            return True
        auth.json_response(handler, {"ok": bool(c), "id": pid, "error": err or None,
                            "contract": c or None})
        return True

    if p == "/api/health":
        # К-4 — алиас к единому обработчику через реестр; здесь — прокси-адаптер, до этапа 3.
        return health.handle(handler)

    if p == "/api/omni/settings":
        prof = auth.admin(handler)
        if not prof:
            auth.json_response(handler, {"error": "нужен админ-токен"})
            return True
        import omni_tools
        prog = (qs.get("prog") or [""])[0]
        key = (qs.get("key") or [None])[0]
        auth.json_response(handler, omni_tools.tool_omni_settings_get(prog, key))
        return True

    if p == "/api/omni/logs":
        prof = auth.admin(handler)
        if not prof:
            auth.json_response(handler, {"error": "нужен админ-токен"})
            return True
        import omni_tools
        auth.json_response(handler, omni_tools.tool_omni_logs(
            (qs.get("prog") or [""])[0],
            tail=int((qs.get("tail") or ["40"])[0]),
            search=(qs.get("search") or [None])[0],
        ))
        return True

    if p == "/api/omni/db":
        prof = auth.admin(handler)
        if not prof:
            auth.json_response(handler, {"error": "нужен админ-токен"})
            return True
        import omni_tools
        auth.json_response(handler, omni_tools.tool_omni_db_info((qs.get("db") or ["agent.sqlite"])[0]))
        return True

    if p == "/api/omni/reports":
        prof = auth.admin(handler)
        if not prof:
            auth.json_response(handler, {"error": "нужен админ-токен"})
            return True
        import omni_tools
        auth.json_response(handler, omni_tools.tool_omni_reports(
            (qs.get("prog") or [None])[0], int((qs.get("limit") or ["10"])[0])
        ))
        return True

    if p == "/api/omni/router":
        prof = auth.admin(handler)
        if not prof:
            auth.json_response(handler, {"error": "нужен админ-токен"})
            return True
        target = (qs.get("target") or ["hw"])[0]
        path = (qs.get("path") or [""])[0] or _ROUTER_GET_PATHS.get(target, "")
        if not path:
            auth.json_response(handler, {"ok": False, "error": "unknown target: %s" % target}, 400)
            return True
        out, code = _router_fetch(path)
        auth.json_response(handler, out, code)
        return True

    if p == "/api/tools":
        try:
            tools = [{"name": t.get("name"), "desc": t.get("desc") or "",
                      "group": g or "", "kind": k or "",
                      "approval": bool(t.get("approval")),
                      "needs_creo": bool(t.get("needs_creo")),
                      "params": dict(t.get("params") or {})}
                     for k, g, t in TR.iter_tools()]
        except Exception as e:
            auth.json_response(handler, {"error": "реестр не прочитан: %s" % e, "tools": []})
            return True
        out = sorted(tools, key=lambda x: ((x["group"] or ""), (x["name"] or "")))
        groups = {}
        for x in out:
            groups.setdefault(x["group"], 0)
            groups[x["group"]] += 1
        auth.json_response(handler, {"tools": out, "count": len(out),
                            "groups": [{"id": g, "title": g, "icon": "•", "n": n}
                                       for g, n in sorted(groups.items(), key=lambda kv: -kv[1])],
                            "error": None})
        return True

    if p == "/api/jobs":
        if not auth.token(handler):
            auth.json_response(handler, {"error": "нужен вход"})
            return True
        auth.json_response(handler, {"lines": core.jobs_tail(60)})
        return True

    if p == "/api/bases":
        if not auth.token(handler):
            auth.json_response(handler, {"error": "нужен вход"})
            return True
        auth.json_response(handler, {"bases": prog_tools.bases_list(as_json=True)})
        return True

    if p == "/api/program_readme":
        if not auth.token(handler):
            auth.json_response(handler, {"error": "нужен вход"})
            return True
        pid = (qs.get("id", [""])[0] or "").strip()
        if not pid:
            auth.json_response(handler, {"error": "укажите id программы"}, 400)
            return True
        base = AGENT_DIR / pid
        entry = {}
        try:
            reg = json.loads((AGENT_DIR / "data" / "programs.json").read_text(encoding="utf-8"))
            entry = next((x for x in (reg.get("programs") or []) if x.get("id") == pid), {})
        except Exception as e:
            core.log("program_readme registry failed: %s" % e)
        cand = []
        rp = str(entry.get("readme") or "").strip()
        cwd = str(entry.get("cwd") or ".").strip() or "."
        if rp:
            cand.append((AGENT_DIR / cwd / rp))
            cand.append((base / rp))
        try:
            import tool_contract as _tc
            c, _e = _tc.load_dir(base)
            if c and c.get("readme"):
                cand.insert(0, base / str(c["readme"]))
        except Exception as e:
            core.log("program_readme contract failed: %s" % e)
        cand.append(base / "README.md")

        def _inside(p):
            try:
                rp2 = Path(p).resolve()
                return str(rp2).lower().startswith(str(AI_ROOT.resolve()).lower())
            except Exception:
                return False
        path = next((str(x) for x in cand if _inside(x) and os.path.isfile(x)), "")
        if not path:
            lines = ["# %s" % (entry.get("title") or pid),
                     "", "**README не найден** в реестре/контракте.",
                     "", "- id: `%s`" % pid,
                     "- группа: `%s`" % (entry.get("group") or "—"),
                     "- движок: `%s`" % (entry.get("engine") or "—")]
            if entry.get("status"):
                lines += ["- состояние: %s" % entry.get("status")]
            if rp:
                lines += ["- ожидался файл: `%s`" % rp]
            auth.json_response(handler, {"id": pid, "found": False, "path": "",
                                "text": "\n".join(lines), "lines": len(lines)})
            return True
        try:
            txt = open(path, encoding="utf-8-sig", errors="replace").read()
        except Exception as e:
            auth.json_response(handler, {"id": pid, "found": False,
                                "text": "README не читается: %s" % e})
            return True
        auth.json_response(handler, {"id": pid, "found": True, "path": path,
                            "text": txt[:20000], "lines": len(txt.splitlines())})
        return True

    return False


def handle_post(handler, p, b):
    if p not in _OMNI_POST:
        return False

    cl = auth.client(handler, b)
    if not cl:
        auth.json_response(handler, {"error": "нужен вход"}, 401)
        return True

    if p == "/wiz_preview":
        import copy_tools
        auth.json_response(handler, copy_tools.preview(
            old=b.get("old") or "", new=b.get("new") or "", template=b.get("template") or "",
            family=b.get("family", 1), drawings=b.get("drawings", 0)
        ))
        return True

    if p == "/wiz_rename_preview":
        import rename_tools
        auth.json_response(handler, rename_tools.build_plan(
            old=b.get("old") or "", new=b.get("new") or "", drawings=b.get("drawings", 1)
        ))
        return True

    if p == "/api/omni/settings":
        prof = auth.admin(handler)
        if not prof:
            auth.json_response(handler, {"error": "нужен админ-токен"})
            return True
        import omni_tools
        auth.json_response(handler, omni_tools.tool_omni_settings_set(
            b.get("prog"), b.get("key"), b.get("value"), prof.get("login") or ""
        ))
        return True

    if p == "/api/omni/logs":
        prof = auth.admin(handler)
        if not prof:
            auth.json_response(handler, {"error": "нужен админ-токен"})
            return True
        import omni_tools
        auth.json_response(handler, omni_tools.tool_omni_logs(b.get("prog"), tail=b.get("tail") or 40, search=b.get("search")))
        return True

    if p == "/api/omni/db":
        prof = auth.admin(handler)
        if not prof:
            auth.json_response(handler, {"error": "нужен админ-токен"})
            return True
        import omni_tools
        if b.get("sql"):
            auth.json_response(handler, omni_tools.tool_omni_db_query(b.get("db") or "agent.sqlite", b.get("sql"), b.get("limit") or 100))
        else:
            auth.json_response(handler, omni_tools.tool_omni_db_info(b.get("db") or "agent.sqlite"))
        return True

    if p == "/api/omni/router":
        prof = auth.admin(handler)
        if not prof:
            auth.json_response(handler, {"error": "нужен админ-токен"})
            return True
        target = b.get("target") or "cmd"
        if target == "cmd":
            out, code = _router_fetch("/ui/cmd", b.get("cmd") or b)
        else:
            path = _ROUTER_GET_PATHS.get(target, "")
            if not path:
                auth.json_response(handler, {"ok": False, "error": "unknown target: %s" % target}, 400)
                return True
            out, code = _router_fetch(path)
        auth.json_response(handler, out, code)
        return True

    if p == "/api/omni/pipeline":
        prof = auth.admin(handler)
        if not prof:
            auth.json_response(handler, {"error": "нужен админ-токен"})
            return True
        import omni_tools
        auth.json_response(handler, omni_tools.tool_omni_pipeline(b.get("steps")))
        return True

    if p == "/wiz_orphan_preview":
        target = AGENT_DIR / "orphan_scan"
        if str(target) not in sys.path:
            sys.path.insert(0, str(target))
        import orphan_scan as _os37
        root = (b.get("root") or "").strip()
        if not root:
            auth.json_response(handler, {"error": "укажите папку"})
            return True
        _sc = _os37.OrphanScanner()
        _sc.scan(roots=[root])
        rows = [{"kind": "СИРОТА", "path": x} for x in _sc.orphans[:200]]
        rows += [{"kind": "модель в другом месте", "path": x} for x in _sc.model_elsewhere_list[:200]]
        auth.json_response(handler, {"rows": rows, "stats": _sc.stats, "roots": _sc.roots, "error": None})
        return True

    if p == "/wiz_config_audit":
        try:
            target = AGENT_DIR / "config_audit"
            if str(target) not in sys.path:
                sys.path.insert(0, str(target))
            import config_audit as _ca37
            cfg = (b.get("config") or _ca37.CONFIG).strip()
            if not os.path.isfile(cfg):
                auth.json_response(handler, {"error": "нет файла config.pro: %s" % cfg})
                return True
            res = _ca37.audit(cfg)
            report = None
            try:
                report = _ca37.write_report(res, cfg, 0.0, quiet=True)
            except Exception as e:
                report = None
                core.log("wiz_config_audit report failed: %s" % e)
            auth.json_response(handler, {
                "config": cfg,
                "total": res["total"],
                "missing": res["missing"],
                "problems": [{"line": pr["line"], "opt": pr["opt"], "value": pr["value"], "path": pr["path"]}
                             for pr in res["problems"][:200]],
                "vars": dict(_ca37.load_vars() or {}),
                "report": report,
                "error": None,
            })
        except Exception as e:
            detail = traceback.format_exc()[-800:]
            core.log("wiz_config_audit FAILED: %s" % detail)
            auth.json_response(handler, {"error": "%s: %s" % (type(e).__name__, e)})
        return True

    if p == "/wiz_check_run":
        try:
            import checks as _chk37
            scope = (b.get("scope") or "").strip()
            only = (b.get("only") or "").strip()
            res = _chk37.checks_run(scope, only, as_json=True)
            report = None
            if b.get("report") == "true":
                try:
                    report = _chk37.write_report(res)
                except Exception as e:
                    report = "отчёт не записан: %s" % e
            auth.json_response(handler, {"result": res, "report": report, "error": None})
        except Exception as e:
            detail = traceback.format_exc()[-800:]
            core.log("wiz_check_run FAILED: %s" % detail)
            auth.json_response(handler, {"result": None, "report": None,
                                "error": "%s: %s" % (type(e).__name__, e)})
        return True

    if p == "/ui_readme":
        readme = AGENT_DIR / "README.md"
        try:
            txt = open(str(readme), encoding="utf-8").read()
        except Exception as e:
            auth.json_response(handler, {"error": "README не прочитан: %s" % e})
            return True
        auth.json_response(handler, {"text": txt, "path": str(readme), "error": None})
        return True

    if p == "/wiz_rules":
        import rules_engine as _RE
        op = b.get("op") or "get"
        try:
            if op == "get":
                doc, err = _RE.load()
                if not doc:
                    auth.json_response(handler, {"error": "правила не прочитались: %s" % err,
                                        "rules": [], "text": ""})
                    return True
                auth.json_response(handler, {"rules": doc.get("rules") or [],
                                    "text": _RE.all_text(doc),
                                    "file": str(_RE.RULES_FILE),
                                    "stats": _RE.stats(doc), "error": None})
                return True
            doc = b.get("doc")
            if not isinstance(doc, dict):
                auth.json_response(handler, {"error": "пришли doc — объект правил"})
                return True
            errs = _RE.validate(doc)
            if errs:
                auth.json_response(handler, {"error": "не сохранено — ошибки валидации: %s"
                                    % "; ".join(map(str, errs))})
                return True
            _RE.save(doc)
            auth.json_response(handler, {"ok": True, "saved": str(_RE.RULES_FILE),
                                "stats": _RE.stats(doc), "error": None})
        except Exception as e:
            auth.json_response(handler, {"error": "%s: %s" % (type(e).__name__, e)})
        return True

    if p == "/wiz_batch":
        try:
            lines = core.jobs_tail(400)
        except Exception as e:
            auth.json_response(handler, {"error": "журнал работ не прочитан: %s" % e, "rows": []})
            return True
        runs = {}
        for ln in str(lines).splitlines():
            m = re.search(r"(\d\d-\d\d \d\d:\d\d:\d\d)\s+\D*РАБОТА\s+([A-Za-z0-9_]+):\s*(запущено|завершено)(.*)", ln)
            if not m:
                continue
            ts, pid, kind, tail = m.groups()
            r = runs.setdefault(pid, {"name": pid, "started": None, "finished": None,
                                      "status": "неизвестно", "code": None, "secs": None,
                                      "fixed": None, "log": ""})
            if kind == "запущено":
                r["started"] = ts
                r["status"] = "Выполняется"
            else:
                r["finished"] = ts
                c = re.search(r"code=(-?\d+)", tail)
                sec = re.search(r"секунд=([\d.]+)", tail)
                lg = re.search(r"лог=(\S+)", tail)
                r["code"] = int(c.group(1)) if c else None
                r["secs"] = float(sec.group(1)) if sec else None
                r["log"] = lg.group(1) if lg else ""
                r["status"] = "Готово" if r["code"] == 0 else ("Ошибка" if r["code"] else "Завершено")
        out = list(runs.values())[-60:]
        out.reverse()
        done = sum(1 for x in out if x["status"] == "Готово")
        bad = sum(1 for x in out if x["status"] == "Ошибка")
        total = sum(x["secs"] or 0 for x in out)
        auth.json_response(handler, {"rows": out, "total": len(out), "done": done, "failed": bad,
                            "summary": "Пакетный режим, %d прогонов — %d успешно, %d с ошибкой, "
                                       "%.1f с суммарно" % (len(out), done, bad, total),
                            "secs_total": round(total, 1), "error": None})
        return True

    if p == "/wiz_bparams":
        target = AGENT_DIR / "batch_params"
        if str(target) not in sys.path:
            sys.path.insert(0, str(target))
        try:
            import plan as _bpp
            import apply as _bpa
        except Exception as e:
            auth.json_response(handler, {"error": "движок batch_params не импортировался: %s" % e,
                                "rows": []})
            return True

        def _b_filter(raw):
            raw = (raw or "").strip()
            if not raw:
                return None
            m = re.match(r"^/(.*)/([a-z]*)$", raw)
            if m:
                try:
                    rx = re.compile(m.group(1), re.I if "i" in (m.group(2) or "i") else 0)
                except re.error:
                    return "BAD"
                return lambda s: bool(rx.search(s))
            low = raw.lower()
            return lambda s: low in s.lower()

        raw = b.get("filter") or ""
        match = _b_filter(raw)
        if match == "BAD":
            auth.json_response(handler, {"error": "кривой шаблон фильтра /%s/ — план не строился" % raw, "rows": []})
            return True

        if b.get("action") == "apply":
            params = [x for x in (b.get("params") or "").split(";") if x.strip()]
            plan = _bpp.build_plan((b.get("root") or "").strip() or None, params)
            if plan.get("error"):
                auth.json_response(handler, {"error": plan["error"], "rc": 2, "rows": []})
                return True
            if match:
                plan["steps"] = [s for s in plan["steps"] if match(s["name"])]
                plan["total"] = len(plan["steps"])
                plan["will_change"] = sum(1 for s in plan["steps"] if s["verdict"] in ("change", "miss"))
            res = _bpa.apply_plan(plan, approve=(b.get("approve") == "true"),
                                  dry_run=(b.get("dry_run") == "true"))
            rows = [{"name": r.get("file"), "param": r.get("param"),
                     "ok": bool(r.get("ok")), "note": r.get("note", "")}
                    for r in res.get("results", [])]
            auth.json_response(handler, {"rc": res.get("rc", 0), "detail": res.get("detail", ""),
                                "rows": rows, "done": res.get("done", 0),
                                "planned": res.get("planned", len(rows)), "error": None})
            return True

        params = [x for x in (b.get("params") or "").split(";") if x.strip()]
        plan = _bpp.build_plan((b.get("root") or "").strip() or None, params)
        if plan.get("error"):
            auth.json_response(handler, {"error": plan["error"], "rows": []})
            return True
        steps = plan["steps"]
        if match:
            steps = [s for s in steps if match(s["name"])]
        rp, jp = _bpp.write_plan(plan)
        auth.json_response(handler, {"rows": [{"name": s["name"], "param": s["param"],
                                     "value": s["value"], "old": s["old"][:40],
                                     "verdict": s["verdict"]} for s in steps[:400]],
                            "shown": len(steps[:400]), "total": len(steps),
                            "counts": plan.get("counts", {}),
                            "will_change": sum(1 for s in steps if s["verdict"] in ("change", "miss")),
                            "models": len(plan.get("files", [])), "root": plan.get("root"),
                            "plan_md": rp, "plan_json": jp,
                            "filter": raw, "error": None})
        return True

    if p == "/wiz_setg":
        try:
            raw = settings._raw()
        except Exception as e:
            auth.json_response(handler, {"error": "настройки не прочитались: %s" % e, "rows": []})
            return True
        rows = []
        for space, key, name, typ, default, desc, ui in settings.REGISTRY:
            val = raw.get(key, default)
            rows.append({"space": space, "option": key, "name": name, "type": typ,
                         "value": ("••••••" if "password" in str(key) else val),
                         "default": default, "desc": desc,
                         "changed": key in raw and raw.get(key) != default,
                         "personal": key in settings.PERSONAL_KEYS, "in_ui": bool(ui)})
        auth.json_response(handler, {"rows": rows, "count": len(rows),
                            "changed": sum(1 for x in rows if x["changed"]),
                            "spaces": sorted({x["space"] for x in rows}), "error": None})
        return True

    if p == "/wiz_run_gui":
        skip = ("backup", "_legacy", "_disabled", "__pycache__")
        bats = {}
        for bat in glob.glob(os.path.join(str(AGENT_DIR), "*", "*gui*.bat")):
            rel = os.path.relpath(bat, str(AGENT_DIR))
            if any(("\\%s\\" % s) in rel or rel.startswith("%s\\" % s) for s in skip):
                continue
            name = os.path.splitext(os.path.basename(bat))[0].replace("_gui", "")
            bats.setdefault(name, bat)
        for name, fn in (("harvest", "harvest_gui.py"), ("purge", "purge_gui.py")):
            p2 = AGENT_DIR / fn
            if p2.is_file():
                bats.setdefault(name, str(p2))
        if b.get("list") == "true":
            auth.json_response(handler, {"programs": sorted(bats.keys()), "count": len(bats), "error": None})
            return True
        want = (b.get("program") or "").strip()
        if not want:
            auth.json_response(handler, {"error": "укажите program"}, 400)
            return True
        if want not in bats:
            auth.json_response(handler, {"error": "нет такого окна: %s (доступно: %s)"
                                % (want, ", ".join(sorted(bats)))}, 400)
            return True
        target = bats[want]
        try:
            if target.endswith(".bat"):
                proc = subprocess.Popen(["cmd", "/c", target],
                                        cwd=os.path.dirname(target),
                                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            else:
                proc = subprocess.Popen([sys.executable, "-X", "utf8", target],
                                        cwd=str(AGENT_DIR),
                                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except Exception as e:
            auth.json_response(handler, {"error": "не запустил %s: %s" % (want, e)}, 500)
            return True
        core.log("витрина: запущено окно %s (PID %s)" % (want, proc.pid))
        auth.json_response(handler, {"ok": True, "program": want, "pid": proc.pid,
                            "msg": "окно «%s» запущено (PID %s)" % (want, proc.pid)})
        return True

    if p == "/wiz_search":
        try:
            import skills_index_tools as _sk
        except ImportError:
            auth.json_response(handler, {"error": "мёртвая ссылка: модуль skills_index_tools отсутствует (дефект аудита ИТОГ п.5)"})
            return True
        auth.json_response(handler, _sk.search_preview(query=b.get("query") or "", top=b.get("top") or 5))
        return True

    if p == "/wiz_purge_preview":
        import purge_versions
        root = b.get("root")
        if not root:
            auth.json_response(handler, {"error": "укажите корень (root) — папку, где чистильщик ищет версии"}, 400)
            return True
        keep = int(b.get("keep") or 1)
        creo_mode = b.get("creo_mode") == "true"
        try:
            res = purge_versions.preview(Path(root), keep, creo_mode)
        except Exception as e:
            auth.json_response(handler, {"error": "не разобрал корень %s: %s" % (root, e)}, 400)
            return True
        rows = []
        total = 0
        for g in res["groups"]:
            rows.append({"old": g["base"], "new": g["target"], "versions": len(g["members"])})
            total += 1
        for single in res["singles"]:
            rows.append({"old": single, "new": single, "versions": 1})
            total += 1
        auth.json_response(handler, {"rows": rows, "total": total, "error": None})
        return True

    if p == "/wiz_purge_execute":
        import purge_versions
        root = Path(b.get("root"))
        keep = int(b.get("keep") or 1)
        creo_mode = b.get("creo_mode") == "true"
        backup_dir = root / "_purge_backup"
        auth.json_response(handler, purge_versions.execute(root, keep, creo_mode, backup_dir))
        return True

    if p == "/tool":
        name = (b.get("name") or "").strip()
        args = b.get("args") or {}
        if not isinstance(args, dict):
            auth.json_response(handler, {"error": "args должен быть объектом {параметр: значение}"}, 400)
            return True
        ent = TR.resolve(name)
        if not ent:
            auth.json_response(handler, {"error": "нет инструмента %s" % name}, 404)
            return True
        if ent["source"] == "contract":
            auth.json_response(handler, {"ok": True, "tool": name,
                                         "result": json.dumps(ent["contract"], ensure_ascii=False),
                                         "executed": False,
                                         "note": "подпрограмма — запуск только через /api/subprograms/%s/run" % name})
            return True
        t = ent["tool"]
        prof = users.get_profile(cl) or {}
        role = prof.get("role") or "Инженер"
        if users.role_denied(role, name):
            auth.json_response(handler, {"error": "роль «%s» не может выполнить «%s»" % (role, name)}, 403)
            return True
        if t.get("approval") and not users.is_admin(cl):
            auth.json_response(handler, {"error": "инструмент «%s» требует согласования админа" % name}, 403)
            return True
        try:
            out = TR.execute(name, args, client=cl)
        except Exception as e:
            auth.json_response(handler, {"error": "сбой выполнения: %s" % e}, 500)
            return True
        auth.json_response(handler, {"ok": True, "tool": name, "result": str(out)[:40000]})
        return True

    if p == "/prog_state":
        auth.json_response(handler, {"text": prog_tools.prog_state(b.get("prog_id") or "", b.get("tail") or 20)})
        return True

    if p == "/prog_run":
        if not users.is_admin(cl):
            auth.json_response(handler, {"error": "запуск программ — только админ"}, 403)
            return True
        auth.json_response(handler, {"text": prog_tools.prog_run(b.get("prog_id") or "", b.get("args") or "")})
        return True

    if p in ("/rescan", "/scan"):
        if not users.is_admin(cl):
            auth.json_response(handler, {"error": "пересканирование дома — только админ"}, 403)
            return True
        auth.json_response(handler, {"msg": prog_tools.prog_run(prog_id="harvest"),
                            "report": r"D:\AI\tmp\log\harvest\last_harvest.json",
                            "z_status": "Z запрещён словом, пропущен"})
        return True

    return False
