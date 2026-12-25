# -*- coding: utf-8 -*-
# R3 WEB REGISTRY
"""Реестр-контракт эндпоинтов панели (CR-001, Этап 2, Вариант А).

Запись контракта: путь → (уровень, владелец). Уровни: public / token / admin / role
(role — проверку делает сам роутер). Владелец — native-обработчик реестра (static, health,
contract, checks) или модуль-роутер из MODS, вызываемый ЯВНО по таблице: каскад роутеров,
catch-all и `_legacy()` сняты на Этапе 4 (К-3 закрыт). Алиасы: ALIASES_GET. Документальная
карта — PLAN_AGENT_PANEL.md (выход CR-001). Старые маршруты не удаляем без evidence (§2.8).
"""
import json
import os
import threading
import time

import tool_contract
from web import auth
from web import serve_static
from web import health
from web import routes_checks
from web import routes_chat
from web import routes_diag
from web import routes_omni
from web import routes_plm
from web import routes_river
from web import routes_sessions
from web import routes_ui

# Единственный источник контракта — таблицы ROUTES_GET / ROUTES_POST ниже: путь → (уровень, владелец).
# Уровни: public / token / admin / role (role — проверку делает сам роутер: личный ключ, роль,
# идентификация по телу). public — утверждено владельцем (UP-006), admin — UP-007.
# К-4: единый /health — старый admin-путь становится алиасом (решение по уровню — у владельца).
ALIASES_GET = {"/api/health": "/health"}

# К-3 снят на Этапе 4: каскад роутеров и catch-all больше не работают. Каждый путь
# записан в таблице один раз: (уровень, владелец). Владелец — native-обработчик реестра
# (static/health/contract/checks) или модуль-роутер из MODS, вызываемый ЯВНО по таблице.
MODS = {"chat": routes_chat, "omni": routes_omni, "plm": routes_plm, "diag": routes_diag,
        "sessions": routes_sessions, "river": routes_river, "ui": routes_ui}

# UP-017.2 (leg11, шаг 2): native-владелец "subprograms" — 5 ручек реестра по эталону
# frame_reference.json (html_page.proposed_registry_routes), в фактическом формате записи
# реестра: путь → (уровень, владелец). Динамический сегмент <id> разрешается функциями
# resolve_get/resolve_post по образцу special-case "/ui/*" в dispatch (старые маршруты
# не тронуты). Единый формат ответа — auth.json_response.
# Папки программ — через реестр tool_contract (find_dir/all_dirs), НЕ AGENT_ROOT/<id>:
# AUDIT-программы лежат глубже (AUDIT_PROGRAMM\<группа>\<id>), plm_reader вышел из папки Агента.
URN_DIR = r"D:\AI\tmp\log\urn\cline"
CLI_HANDLES = ("ping", "status", "settings_get", "settings_set", "settings_export",
               "db_view", "db_export", "log_tail", "run", "apply")

ROUTES_GET = {
    # native (serve-слой вне API и обработчики реестра)
    "/": ("public", "static"),
    "/ui/*": ("public", "static"),
    "/favicon.ico": ("public", "static"),
    "/health": ("token", "health"),
    "/api/contract": ("token", "contract"),
    "/api/checks": ("token", "checks"),
    "/api/checks/reports": ("token", "checks"),
    # public — UP-006 (проверку делает сам роутер, где она есть)
    "/status": ("public", "chat"),
    "/settings": ("public", "chat"),
    "/log": ("public", "chat"),
    "/livetoks": ("public", "chat"),
    "/livethink": ("public", "chat"),
    "/livesteps": ("public", "chat"),
    "/api/tools": ("public", "omni"),
    "/panel": ("admin", "chat"),
    "/fleet/info": ("token", "chat"),
    "/api/models": ("token", "chat"),
    "/api/rules": ("token", "chat"),
    "/api/rules_md": ("token", "chat"),
    "/api/programs": ("token", "omni"),
    "/graph/data": ("token", "plm"),
    # чтение данных витрины/дашборда (факт: проверок в роутере нет — зафиксировано как есть)
    "/api/bases": ("public", "omni"),
    "/api/jobs": ("public", "omni"),
    "/api/program_readme": ("public", "omni"),
"/api/program_contract": ("token", "omni"),
    "/plm": ("public", "plm"),
    "/plm/*": ("public", "plm"),
    "/api/plm/*": ("token", "plm"),
    "/api/river/events": ("token", "river"),
    "/api/river/stream": ("token", "river"),
    "/api/flower/graph": ("token", "river"),
    "/api/ui/settings": ("token", "ui"),
    "/api/diag/*": ("token", "diag"),
    "/api/sessions": ("token", "sessions"),
    "/api/sessions/health": ("token", "sessions"),
    "/graph": ("public", "plm"),
    "/map": ("public", "plm"),
    "/map/data": ("public", "plm"),
    "/children": ("public", "plm"),
    "/pdfpages": ("public", "plm"),
    "/pdfstatus": ("public", "plm"),
    "/pdfregistry": ("public", "plm"),
    "/pdfimg": ("public", "plm"),
    # admin (UP-007)
    "/api/omni/settings": ("admin", "omni"),
    "/api/omni/logs": ("admin", "omni"),
    "/api/omni/db": ("admin", "omni"),
    "/api/omni/reports": ("admin", "omni"),
    "/api/omni/router": ("admin", "omni"),
    # UP-017.2 — реестр подпрограмм (frame_reference.json, html_page)
    "/api/subprograms": ("token", "subprograms"),
    "/api/subprograms/<id>/settings": ("token", "subprograms"),
    "/api/subprograms/<id>/db": ("admin", "subprograms"),
    "/api/subprograms/<id>/reports": ("admin", "subprograms"),
}

ROUTES_POST = {
    "/login": ("public", "chat"),
    "/api/ui/settings": ("token", "ui"),
    "/api/plm/*": ("token", "plm"),
    "/api/diag/*": ("token", "diag"),
    "/api/checks/run": ("admin", "checks"),
    "/api/checks/apply": ("admin", "checks"),
    # role — проверку делает сам роутер
    "/setcfg": ("role", "chat"),
    "/tool": ("role", "omni"),
    "/admin/users": ("role", "chat"),
    "/profile": ("role", "chat"),
    "/chat/poll": ("role", "chat"),
    # token
    "/ask": ("token", "chat"),
    "/ask_cancel": ("token", "chat"),
    "/ask_stream": ("token", "chat"),
    "/api/creoson/start": ("token", "chat"),
    "/history/clear": ("token", "chat"),
    "/session/handover": ("token", "chat"),
    "/snap": ("token", "plm"),
    "/ui_readme": ("token", "omni"),
    "/wiz_preview": ("token", "omni"),
    "/wiz_rename_preview": ("token", "omni"),
    "/wiz_orphan_preview": ("token", "omni"),
    "/wiz_config_audit": ("token", "omni"),
    "/wiz_check_run": ("token", "omni"),
    "/wiz_rules": ("token", "omni"),
    "/wiz_batch": ("token", "omni"),
    "/wiz_bparams": ("token", "omni"),
    "/wiz_setg": ("token", "omni"),
    "/wiz_search": ("token", "omni"),
    "/wiz_purge_preview": ("token", "omni"),
    # role — роутер сам идентифицирует пользователя по телу (факт: проверок уровня нет)
    "/setname": ("role", "chat"),
    "/setpw": ("role", "chat"),
    "/feedback": ("role", "chat"),
    "/chat/send": ("role", "chat"),
    # admin (UP-007)
    "/setmodel": ("admin", "chat"),
    "/setrules": ("admin", "chat"),
    "/register": ("admin", "chat"),
    "/approve": ("admin", "chat"),
    "/setauto": ("admin", "chat"),
    "/prog_run": ("admin", "omni"),
    "/prog_state": ("admin", "omni"),
    "/wiz_run_gui": ("admin", "omni"),
    "/wiz_purge_execute": ("admin", "omni"),
    "/api/omni/settings": ("admin", "omni"),
    "/api/omni/logs": ("admin", "omni"),
    "/api/omni/db": ("admin", "omni"),
    "/api/omni/router": ("admin", "omni"),
    "/api/omni/pipeline": ("token", "omni"),
    "/api/subprograms/<id>/export": ("admin", "subprograms"),
    # UP-017.3 (нога 12, шаг 3.2): пишущие ручки — транспорт api\in, без исполнения движков.
    "/api/subprograms/<id>/run": ("admin", "subprograms"),
    "/api/subprograms/<id>/apply": ("admin", "subprograms"),
}

ROUTES_DELETE = {
    "/api/plm/*": ("token", "plm"),
}

# V252 (слово владельца 17.12.2026): свободный заводской доступ просмотра — GET витрины
# (поиск, деревья, BOM, «Где применяется», 3D-меши, аналоги, превью) работают без
# обязательного токена Агента; административные действия (настройки, скан, миграции,
# планировщик, обновление) остаются на авторизации и требуют apply=true в POST.
PLM_PUBLIC_GET = {"search", "tops", "facets", "views", "children", "parents", "node",
                  "preview", "mesh", "bom", "occurrences", "where_used", "summary",
                  "geo", "variants", "revisions"}


_SEQ = {}  # UP-017.10: монотонный счётчик очереди run/apply на pid
_SEQ_LOCK = threading.Lock()  # П1.1: ThreadingHTTPServer — инкремент под Lock


def gate(handler, level):
    if level == "token":
        if not auth.token(handler):
            auth.json_response(handler, {"error": "no token"}, 401)
            return None
        return True
    if level == "admin":
        if not auth.token(handler):
            auth.json_response(handler, {"error": "no token"}, 401)
            return None
        if not auth.admin(handler):
            auth.json_response(handler, {"error": "нужен админ-токен"}, 403)
            return None
        return True
    return True  # public/role — проверку делает сам роутер (роль/личный ключ)


def contract():
    return {"levels_get": {p: lv for p, (lv, _) in ROUTES_GET.items()},
            "levels_post": {p: lv for p, (lv, _) in ROUTES_POST.items()},
            "owners_get": {p: ow for p, (_, ow) in ROUTES_GET.items()},
            "owners_post": {p: ow for p, (_, ow) in ROUTES_POST.items()},
            "aliases_get": ALIASES_GET,
            "native_handlers": {"static": "/ и /ui/*", "health": "/health",
                                "contract": "/api/contract",
                                "checks": "/api/checks, /api/checks/run, /api/checks/reports"}}





def resolve_get(p):
    # UP-017.2: динамический сегмент <id> — запись таблицы хранится с литеральным "<id>".
    if p.startswith("/ui/"):
        return ROUTES_GET.get("/ui/*")
    if p.startswith("/api/plm/"):
        sub = p[len("/api/plm/"):].split("/")[0]
        if sub in PLM_PUBLIC_GET:
            return ("public", "plm")            # V252: свободный просмотр
        return ROUTES_GET.get("/api/plm/*")
    if p.startswith("/api/diag/"):
        return ROUTES_GET.get("/api/diag/*")
    if p.startswith("/plm/"):
        return ROUTES_GET.get("/plm/*")
    parts = p.split("/")
    if len(parts) >= 5 and parts[1:3] == ["api", "subprograms"]:
        return ROUTES_GET.get("/api/subprograms/<id>/" + "/".join(parts[4:]))
    return None


def resolve_post(p):
    parts = p.split("/")
    if len(parts) >= 5 and parts[1:3] == ["api", "subprograms"]:
        return ROUTES_POST.get("/api/subprograms/<id>/" + "/".join(parts[4:]))
    return None


def dispatch_get(handler, p, qs):
    canonical = ALIASES_GET.get(p, p)
    rec = ROUTES_GET.get(canonical)
    if rec is None:
        rec = resolve_get(canonical)
    if rec is None:
        return auth.json_response(handler, {"error": "нет в реестре"}, 404)
    level, owner = rec
    if gate(handler, level) is None:
        return True
    if owner == "static":
        if canonical in ("", "/"):
            rel = "index.html"
        elif canonical.startswith("/ui/"):
            rel = canonical[4:] or "index.html"
        else:
            rel = canonical.lstrip("/")
        return serve_static.serve_file(handler, rel)
    if owner == "health":
        return health.handle(handler)
    if owner == "contract":
        return auth.json_response(handler, contract())
    if owner == "checks":
        return routes_checks.handle_get(handler, canonical, qs)
    if owner == "subprograms":
        return handle_get(handler, canonical)
    if MODS[owner].handle_get(handler, canonical, qs):
        return True
    return auth.json_response(handler, {"error": "нет в реестре"}, 404)


def dispatch_post(handler, p, b):
    rec = ROUTES_POST.get(p)
    if rec is None and p.startswith("/api/plm/"):
        rec = ROUTES_POST.get("/api/plm/*")
    if rec is None and p.startswith("/api/diag/"):
        rec = ROUTES_POST.get("/api/diag/*")
    if rec is None and p.startswith("/api/subprograms/"):
        rec = resolve_post(p)
    if rec is None:
        return auth.json_response(handler, {"error": "нет в реестре"}, 404)
    level, owner = rec
    if gate(handler, level) is None:
        return True
    if owner == "checks":
        return routes_checks.handle_post(handler, p, b)
    if owner == "subprograms":
        return handle_post(handler, p, b)
    if MODS[owner].handle_post(handler, p, b):
        return True
    return auth.json_response(handler, {"error": "нет в реестре"}, 404)


def dispatch_delete(handler, p, b):
    rec = ROUTES_DELETE.get(p)
    if rec is None and p.startswith("/api/plm/"):
        rec = ROUTES_DELETE.get("/api/plm/*")
    if rec is None:
        return auth.json_response(handler, {"error": "нет в реестре"}, 404)
    level, owner = rec
    if gate(handler, level) is None:
        return True
    if MODS[owner].handle_delete(handler, p, b):
        return True
    return auth.json_response(handler, {"error": "нет в реестре"}, 404)


# UP-017.2 — тонкие native-обработчики реестра подпрограмм. Формат ответа — только
# auth.json_response. Источники: tool.json подпрограммы по фактическому пути (папка программы),
# настройки — строго по объявленному tool.json пути; БД/отчёты — только если своя локальная
# БД/папка отчётов существует в папке программы (без завязки на общую data\ и agent.sqlite —
# по frame_reference: завязка маркирована на снятие, Этап 2). Export — файл в папку программы
# или урну D:\AI\tmp\log\urn\cline\.


def _prog_dir(pid):
    """Папка программы — из реестра tool_contract (SSOT), не AGENT_ROOT/<id>."""
    return tool_contract.find_dir(pid)


def _tool(pid):
    """Единый источник описания программы — её контракт tool.json (tool_contract)."""
    c, _err = tool_contract.load_dir(_prog_dir(pid))
    return c if isinstance(c, dict) else None


def _card(pid, d):
    return {"id": d.get("id") or pid, "title": d.get("title") or "",
            "class": d.get("class") or "", "kind": d.get("kind") or "",
            "version": d.get("version") or "", "settings": d.get("settings") or "",
            "cli_handles": d.get("cli_handles") or list(CLI_HANDLES)}


def _inside(base, target):
    """П0.5: цель внутри base только при полном совпадении или base + разделитель
    (без него `excel` пропускал `excel_evil`); разные диски (ValueError) — вне."""
    b = os.path.normcase(os.path.normpath(str(base)))
    t = os.path.normcase(os.path.normpath(str(target)))
    try:
        return os.path.commonpath([b, t]) == b
    except ValueError:
        return False


def _split(p):
    parts = p.split("/")
    if len(parts) >= 5 and parts[1:3] == ["api", "subprograms"]:
        # П0.2: pid валидируется — ".." не проходит, путь остаётся внутри папки программы (реестр).
        pid = parts[3]
        if ".." in parts:
            return None
        base = os.path.normpath(str(_prog_dir(pid)))
        if not _inside(base, os.path.join(base, pid)):
            return None
        return pid, "/".join(parts[4:])
    return None


def program_cards():
    """Список программ по реестру tool_contract — все контракты, включая AUDIT и корень tools."""
    return [_card(pid, c) for pid, (c, _path, _err) in sorted(tool_contract.all_contracts().items())]


def handle_get(handler, p):
    if p == "/api/subprograms":
        cards = program_cards()
        return auth.json_response(handler, {"count": len(cards), "subprograms": cards})
    r = _split(p)
    if r is None:
        return auth.json_response(handler, {"error": "нет в реестре"}, 404)
    pid, sub = r
    d = _tool(pid)
    if d is None:
        return auth.json_response(handler, {"error": "подпрограмма не найдена"}, 404)
    if sub == "settings":
        decl = d.get("settings") or ""
        out = {"id": pid, "settings_declared": decl, "exists": False, "data": None}
        if decl:
            # П0.3: путь из tool.json допускается только внутри папки программы (реестр).
            prog_dir = str(_prog_dir(pid))
            fp = decl if os.path.isabs(decl) else os.path.join(prog_dir, decl)
            if not _inside(prog_dir, fp):
                return auth.json_response(handler, {"error": "путь настроек вне папки программы"}, 400)
            if os.path.isfile(fp):
                out["exists"] = True
                try:
                    with open(fp, encoding="utf-8") as f:
                        out["data"] = json.load(f)
                except Exception:
                    out["settings_text"] = open(fp, encoding="utf-8", errors="replace").read(2000)
        return auth.json_response(handler, out)
    if sub == "db":
        prog = str(_prog_dir(pid))
        dbs = []
        for base in (prog, os.path.join(prog, "db")):
            if os.path.isdir(base):
                dbs += [os.path.join(base, n) for n in sorted(os.listdir(base))
                        if n.endswith(".sqlite") or n.endswith(".db")]
        if not dbs:
            return auth.json_response(handler, {"error": "своя локальная БД в папке программы отсутствует"}, 404)
        return auth.json_response(handler, {"id": pid,
                                           "files": [{"name": os.path.relpath(f, prog).replace(os.sep, "/"),
                                                      "bytes": os.path.getsize(f)} for f in sorted(dbs)]})
    if sub == "reports":
        prog = str(_prog_dir(pid))
        rep = os.path.join(prog, "reports")
        journal = os.path.join(prog, "api", "out", "_api_journal.log")
        files = sorted(os.listdir(rep)) if os.path.isdir(rep) else []
        if not files and not os.path.isfile(journal):
            return auth.json_response(handler, {"error": "папка отчётов/журнал отсутствуют"}, 404)
        return auth.json_response(handler, {"id": pid, "reports_dir": os.path.isdir(rep),
                                           "reports": files, "journal": os.path.isfile(journal)})
    return auth.json_response(handler, {"error": "нет в реестре"}, 404)


def _cmd_names(cmds):
    """Имена команд из контракта tool.json (commands): объект → name/cmd, строка → сама, прочее — пропустить."""
    out = []
    for c in cmds or []:
        if isinstance(c, dict):
            n = c.get("name") or c.get("cmd")
        elif isinstance(c, str):
            n = c
        else:
            continue
        if n:
            out.append(str(n))
    return out


def handle_post(handler, p, body):
    # UR-012 (frame_reference.cli): обязательная проверка body is not None.
    if body is None:
        return auth.json_response(handler, {"error": "body is not None failed"}, 400)
    r = _split(p)
    if r is None:
        return auth.json_response(handler, {"error": "нет в реестре"}, 404)
    pid, sub = r
    if sub in ("run", "apply"):
        # UP-017.3 (нога 12, шаг 3.2): только запись JSON-команды в транспорт api\in программы
        # (маска *.json, путь от папки программы), никакого исполнения движков. Пишущая операция —
        # обязательный флаг "apply": true (правило группы E). Гейт уровня — до обработчика.
        d = _tool(pid)
        if d is None:
            return auth.json_response(handler, {"error": "подпрограмма не найдена"}, 404)
        if body.get("apply") is not True:
            return auth.json_response(handler, {"error": "пишущая операция: нужен флаг \"apply\": true"}, 400)
        api_in = os.path.join(str(_prog_dir(pid)), "api", "in")
        if not os.path.isdir(api_in):
            return auth.json_response(handler, {"id": pid, "error": "каркас api\\ не объявлен — run/apply не принимается"}, 400)
        # Н18: имя команды — фактическая из контракта tool.json (commands), без зашитого "run".
        cmds = _cmd_names((d or {}).get("commands"))
        name = sub
        if cmds and sub not in cmds:
            name = "execute" if "execute" in cmds else ("apply" if "apply" in cmds else sub)
        cmd = {"id": pid, "cmd": name, "apply": True, "by": body.get("by") or "",
               "command": body.get("command") or body.get("cmd") or ""}
        # UP-017.10 (нога 13, шаг 2): имя очереди — timestamp + монотонный счётчик на pid.
        # Костыль снят (было: "%s_%s.json" — перезапись при одновременных вызовах).
        with _SEQ_LOCK:
            _SEQ[pid] = _SEQ.get(pid, 0) + 1
            n = _SEQ[pid]
        path = os.path.join(api_in, "%s_%s_%s_%06d.json" % (
            pid, sub, time.strftime("%Y%m%d%H%M%S"), n))
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(cmd, f, ensure_ascii=False, indent=1)
        except Exception as e:
            return auth.json_response(handler, {"error": "запись в транспорт api\\in не удалась: %s" % e}, 500)
        return auth.json_response(handler, {"id": pid, "cmd": name, "queued": path, "executed": False})
    if sub != "export":
        return auth.json_response(handler, {"error": "нет в реестре"}, 404)
    d = _tool(pid)
    if d is None:
        return auth.json_response(handler, {"error": "подпрограмма не найдена"}, 404)
    prog = str(_prog_dir(pid))
    target = prog if os.path.isdir(prog) else URN_DIR
    # П1.1b: уникальное имя — timestamp+PID+счётчик под _SEQ_LOCK (затирание при параллельных вызовах снято).
    with _SEQ_LOCK:
        _SEQ[pid] = _SEQ.get(pid, 0) + 1
        n = _SEQ[pid]
    path = os.path.join(target, "%s_export_%s_%d_%06d.json" % (pid, time.strftime("%Y%m%d%H%M%S"), os.getpid(), n))
    data = {"card": _card(pid, d), "mode": body.get("mode") or "settings",
            "settings": d.get("settings") or "", "by": body.get("by") or ""}
    if data["mode"] == "db":
        # П0.4: реальный экспорт БД — роль из settings dbs или локальный файл программы.
        sj = data["settings"]
        sjp = sj if os.path.isabs(sj) else os.path.join(prog, sj)
        dbs = {}
        try:
            with open(sjp, encoding="utf-8") as f:
                dbs = json.load(f).get("dbs") or {}
        except Exception:
            pass
        cand = list(dbs.values()) + [os.path.join(prog, "%s.sqlite" % pid), os.path.join(prog, "db", "%s.db" % pid)]
        dbp = next((c for c in cand if c and os.path.isfile(c) and _inside(prog, c)), None)
        data["db_path"] = dbp
        data["db_exists"] = bool(dbp)
        if dbp:
            data["db_size"] = os.path.getsize(dbp)
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
    except Exception as e:
        return auth.json_response(handler, {"error": "выгрузка не удалась: %s" % e}, 500)
    return auth.json_response(handler, {"id": pid, "exported": path})