# -*- coding: utf-8 -*-
r"""ПРОГРАММЫ ДОМА И БАЗЫ (prog_tools.py)

Мост между ЕДИНЫМ СПИСКОМ ПРОГРАММ (`data\programs.json`) и агентом/витриной:
- `prog_list`   — что есть у дома, по группам (человек / Creo / ИИ / устаревшее) + живой статус;
- `prog_run`    — запустить ДВИЖОК в фоне (только у тех, где это разрешено) через `dev\prog_runner.py`,
                  который пишет «запущено в фоне» и «завершено …» в ОБЩИЙ ЖУРНАЛ РАБОТ (`core.job`);
- `prog_state`  — работает ли и что в его журнале;
- `bases_list`  — базы дома: размер, когда обновлялась, свои таблицы или чужие (правило: чужое — только чтение).

Окна (`.bat` с настройками) не подменяем — показываем путь: человек запускает их сам.
"""

# ─── ОБЕРТКА (устарела): готовится на удаление ────────────────────────────────
# Этот блок дублирует API-слой программы. Управление — через api_call (см. api_tools.py):
#   api_call(program="<id>", cmd="<команда>", params={...})
# Список команд: api_schema("<id>"). Регламент: repo\CORE\SKILL_api.md.
# ──────────────────────────────────────────────────────────────────────────────

import json, subprocess, sys, datetime
from pathlib import Path
import core
from core import log

AGENT = core.BASE / "agent"
PROGJSON = AGENT / "data" / "programs.json"
LOG_ROOT = Path(r"D:\AI\tmp\log")
JOBS_TAIL = 25


def _load():
    try:
        return json.loads(PROGJSON.read_text(encoding="utf-8"))
    except Exception as e:
        return {"groups": [], "programs": [], "error": "не читается %s: %s" % (PROGJSON, e)}


def _pid_alive(pid):
    try:
        out = subprocess.run(["tasklist", "/FI", "PID eq %d" % int(pid)],
                             capture_output=True, text=True, timeout=15, creationflags=0x08000000)
        return str(int(pid)) in (out.stdout or "")
    except Exception:
        return False


def _running(p):
    """Живой признак программы: замок с PID (если он у неё есть)."""
    lk = p.get("lock")
    if not lk:
        return 0
    f = AGENT / lk
    try:
        txt = f.read_text(encoding="utf-8", errors="ignore")
        pid = int("".join(ch for ch in txt.strip().split()[0] if ch.isdigit()) or 0)
    except Exception:
        return 0
    return pid if (pid and _pid_alive(pid)) else 0


def _logfile(p):
    return LOG_ROOT / p["id"] / "run_last.txt"


def prog_list(group="", as_json=False, **kw):
    """Что есть у дома: по группам, с состоянием. group — human/creo/ai/legacy."""
    d = _load()
    groups = d.get("groups") or []
    progs = d.get("programs") or []
    if group:
        progs = [p for p in progs if p.get("group") == group]
    if as_json:
        out = []
        for p in progs:
            q = dict(p)
            q["pid"] = _running(p)
            q["logfile"] = str(_logfile(p))
            out.append(q)
        return {"groups": groups, "programs": out, "updated": d.get("updated")}
    lines = ["ПРОГРАММЫ ДОМА (всего %d; список: %s)" % (len(progs), PROGJSON)]
    for g in groups:
        if group and g["id"] != group:
            continue
        rows = [p for p in progs if p.get("group") == g["id"]]
        if not rows:
            continue
        lines.append("\n%s %s — %s" % (g.get("icon", ""), g["title"], g.get("note", "")))
        for p in rows:
            pid = _running(p)
            mark = "🟢 работает (PID %d)" % pid if pid else "⚪ готова"
            lines.append("  %s [%s] %s" % (mark, p.get("klass", "—"), p["title"]))
            lines.append("      движок: %s" % p.get("engine", "—"))
            if p.get("window"):
                lines.append("      окно: %s\\%s" % (p.get("cwd") or ".", p["window"]))
            lines.append("      журнал: %s" % (p.get("logs") or "не пишет"))
            lines.append("      паспорт: %s" % (p.get("readme") or "—"))
            lines.append("      состояние: %s" % p.get("status", "—"))
    if d.get("error"):
        lines.append("ОШИБКА СПИСКА: %s" % d["error"])
    # Волна 2: программы с контрактом `tool.json` помечаются — источник правды о них
    # теперь контракт, а не ручная строка в programs.json.
    try:
        import tool_contract as TC
        have = {pid: c for pid, (c, p, err) in TC.all_contracts(AGENT).items()}
    except Exception as e:
        have = {}
        lines.append("контракты не прочитаны (%s) — работаем по programs.json" % e)
    if have:
        lines.append("\nКОНТРАКТЫ tool.json: %d программ описывают себя сами: %s"
                     % (len(have), ", ".join(sorted(have))))
        for pid, c in sorted(have.items()):
            lines.append("  %-16s %s" % (pid, TC.card(c)))
    return "\n".join(lines)


def prog_state(prog_id="", tail=20, **kw):
    """Работает ли программа сейчас и что в её журнале запуска."""
    d = _load()
    p = next((x for x in (d.get("programs") or []) if x["id"] == prog_id), None)
    if not p:
        ids = ", ".join(x["id"] for x in (d.get("programs") or []))
        return "нет программы %r. Есть: %s" % (prog_id, ids)
    pid = _running(p)
    out = ["%s: %s" % (p["title"], "РАБОТАЕТ (PID %d)" % pid if pid else "не запущена")]
    lf = _logfile(p)
    if lf.exists():
        txt = lf.read_text(encoding="utf-8", errors="replace").splitlines()[-int(tail or 20):]
        out.append("последний запуск (%s):" % lf)
        out += ["  " + x for x in txt]
    else:
        out.append("своего файла запуска нет (%s)" % lf)
    return "\n".join(out)


def prog_contract(prog_id="", as_json=False, **kw):
    """Контракт программы из `tool.json`: что умеет, настройки, переносимость.

    Пусто — список всех программ с контрактом. Читает файл, а не код программы."""
    try:
        import tool_contract as TC
    except Exception as e:
        return "читатель контрактов недоступен: %s" % e
    if not prog_id:
        cs = TC.all_contracts(AGENT)
        if not cs:
            return ("Контрактов tool.json в доме нет ни у одной программы. "
                    "Формат: спеки волны 2; образец: config_audit\\tool.json")
        lines = ["КОНТРАКТЫ ДОМА (%d):" % len(cs)]
        for pid, (c, p, err) in sorted(cs.items()):
            lines.append("  %-16s %s%s" % (pid, TC.card(c), "  ⚠ %s" % err if err else ""))
        return "\n".join(lines)
    d = TC.find_dir(prog_id)
    c, err = TC.load_dir(d)
    if c is None:
        return "у программы %r нет контракта (%s). Формат: спеки волны 2." % (prog_id, err)
    if as_json:
        return c
    lines = ["КОНТРАКТ %s — %s" % (prog_id, TC.card(c))]
    if err:
        lines.append("⚠ %s" % err)
    for k in ("title", "class", "kind", "group", "needs_creo", "engine", "gui", "readme",
              "settings", "approval"):
        if c.get(k) not in (None, ""):
            lines.append("  %-12s %s" % (k, c[k]))
    if c.get("inputs"):
        lines.append("  входы:")
        for i in c["inputs"]:
            lines.append("    %-12s %-8s %s" % (i.get("name"), i.get("type", ""),
                                              i.get("desc", "")))
    if c.get("deps"):
        lines.append("  зависимости (класть рядом при переносе): %s" % ", ".join(c["deps"]))
    if c.get("ui"):
        lines.append("  каркас окна: %s.py" % c["ui"])
    return "\n".join(lines)


def prog_run(prog_id="", args="", **kw):
    """Запустить движок программы в фоне. Обёртка пишет в ОБЩИЙ ЖУРНАЛ РАБОТ (core.job)."""
    d = _load()
    p = next((x for x in (d.get("programs") or []) if x["id"] == prog_id), None)
    if not p:
        ids = ", ".join(x["id"] for x in (d.get("programs") or []))
        return "нет программы %r. Есть: %s" % (prog_id, ids)
    if p.get("group") == "legacy":
        return "«%s» — устаревшее, запуск из агента запрещён (см. _legacy\\README.md)" % p["title"]
    run = p.get("run")
    if not run:
        return ("у «%s» нет разрешённого запуска из агента: это делает человек своим окном %s\\%s"
                % (p["title"], p.get("cwd") or ".", p.get("window") or "—"))
    pid_now = _running(p)
    if pid_now:
        return "«%s» уже работает (PID %d) — смотри prog_state id=%s" % (p["title"], pid_now, p["id"])
    base = None
    try:
        import tool_contract as TC
        base = TC.find_dir(p["id"])
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("prog_run: реестр: %s\n" % e)
    if base is None or not Path(base).is_dir():
        base = AGENT if (p.get("cwd") in (".", "", None)) else (AGENT / p["cwd"])
    cwd = str(base)
    # ПРАВКА 05.10.2026 (живая находка в журнале работ): у `navigator` команда
    # «python -u navigator.py find {}» — с пустым аргументом `{}` исчезал, и движок печатал
    # справку и выходил с кодом 2. То есть кнопка «Запустить» ЗАВЕДОМО приводила к ошибке.
    # ПРАВИЛЬНО: если команда требует аргумент, а его нет — честно сказать и НЕ запускать,
    # вместо того чтобы порождать заведомо падающий прогон в журнале работ.
    needs_arg = any("{}" in x for x in run)
    if needs_arg and not str(args or "").strip():
        return ("«%s» требует аргумент — запускать нечего. Пример: %s <имя>."
                " Витрина: укажи аргумент в поле запуска."
                % (p["title"], " ".join(x.replace("{}", "<аргумент>") for x in run)))
    cmd = [x.replace("{}", args or "") for x in run]
    cmd = [x for x in cmd if x != ""]
    extra = [a for a in str(args or "").split() if a]
    if extra and not any("{}" in x for x in run):
        cmd += extra
    lf = _logfile(p)
    wrapper = [sys.executable, str(AGENT / "dev" / "prog_runner.py"), p["id"], cwd, str(lf)] + cmd
    try:
        pr = subprocess.Popen(wrapper, cwd=str(AGENT), creationflags=0x08000000)
    except Exception as e:
        return "не удалось запустить «%s»: %s" % (p["title"], e)
    return ("«%s» запущена в фоне (PID %d). Смотреть: prog_state prog_id=%s; файл запуска: %s"
            % (p["title"], pr.pid, p["id"], lf))


EXPORT_ROOT = Path(r"D:\AI\tmp\log\export")


def _contract_dir(prog_id):
    """Папка программы по id контракта или по имени папки (SSOT — tool_contract)."""
    pid = str(prog_id or "").strip()
    if not pid:
        return None
    try:
        import tool_contract as TC
        d = TC.find_dir(pid)
        if d is not None and (Path(d) / "tool.json").exists():
            return Path(d)
        for cid, (_, path, _e) in TC.all_contracts(AGENT).items():
            if cid == pid:
                return path.parent
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("prog_tools._contract_dir: реестр: %s\n" % e)
    return None


def prog_export(prog_id="", out="", **kw):
    """Собрать программу для ПЕРЕНОСА: папка + настройки + README + deps + манифест.

    Копирует файлы программы (без `__pycache__`), затем модули из `deps`, лежащие в корне
    агента, и пишет `manifest.json` (что, откуда, когда, python). Существующую папку
    выгрузки НЕ перезаписывает — просит указать другой `out` (§4.6).
    """
    import shutil
    d = _contract_dir(prog_id)
    if not d:
        return "программы %r нет (ни папки, ни контракта)" % prog_id
    dst = Path(out) if str(out or "").strip() else (EXPORT_ROOT / d.name)
    if dst.exists():
        return "папка выгрузки уже есть: %s — укажи другой out или убери её" % dst
    try:
        import tool_contract as TC
        c, _err = TC.load_dir(d)
    except Exception:
        c = None
    copied, deps_copied, missing = [], [], []
    dst.mkdir(parents=True, exist_ok=True)
    for p in d.rglob("*"):
        if p.is_dir() or "__pycache__" in p.parts:
            continue
        rel = p.relative_to(d)
        (dst / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, dst / rel)
        copied.append(str(rel))
    for dep in ((c or {}).get("deps") or []):
        name = str(dep).split(".")[0].strip()
        src = AGENT / (name + ".py")
        if src.exists():
            shutil.copy2(src, dst / src.name)
            deps_copied.append(src.name)
        elif (AGENT / name).is_dir():
            shutil.copytree(AGENT / name, dst / name,
                            ignore=shutil.ignore_patterns("__pycache__"), dirs_exist_ok=True)
            deps_copied.append(name + "/")
        else:
            missing.append(str(dep))
    man = {"id": (c or {}).get("id") or d.name, "title": (c or {}).get("title"),
           "exported": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
           "source": str(d), "deps": deps_copied, "deps_missing": missing,
           "files": len(copied), "python": sys.version.split()[0]}
    (dst / "manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=1),
                                       encoding="utf-8")
    log("prog_export: %s -> %s (файлов %d)" % (man["id"], dst, len(copied)))
    lines = ["ВЫГРУЗКА %s → %s" % (man["id"], dst),
             "  файлов программы: %d" % len(copied),
             "  deps скопированы: %s" % (", ".join(deps_copied) or "нет"),
             "  manifest.json записан"]
    if missing:
        lines.append("  ВНИМАНИЕ, нет рядом: %s" % ", ".join(missing))
    return "\n".join(lines)


def prog_verify(prog_id="", path="", **kw):
    """Проверка переноса: контракт читается, файлы на месте, deps в комплекте.

    `path` — готовый комплект (как после prog_export): deps ищутся внутри него.
    Без `path` — проверяется живая папка программы (deps ищутся рядом с агентом).
    """
    try:
        import tool_contract as TC
    except Exception as e:
        return "читатель контрактов недоступен: %s" % e
    if str(path or "").strip():
        d, root = Path(path), Path(path)
    else:
        d, root = _contract_dir(prog_id), AGENT
    if not d or not d.is_dir():
        return "папки нет: %s" % (d or prog_id)
    errs, warns = TC.problems(d, deps_root=root)
    lines = ["ПРОВЕРКА ПЕРЕНОСА: %s" % d]
    if not errs and not warns:
        lines.append("  ✅ контракт, файлы и deps на месте")
    for e in errs:
        lines.append("  ❌ " + e)
    for w in warns:
        lines.append("  ⚠️ " + w)
    return "\n".join(lines)


def bases_list(as_json=False, **kw):
    """Базы дома: размер, когда обновлялась, свои таблицы или чужие."""
    items = [
        ("agent.sqlite", AGENT / "data" / "agent.sqlite", "своя",
         "память, знания (FTS5), пользователи, факты"),
        ("harvest.db", AGENT / "data" / "harvest.db", "своя",
         "индекс дома: models_raw, pairs, bom, facts_parser"),
        ("index.sqlite (Continue)", Path(r"D:\AI\continue\index\index.sqlite"),
         "ЧУЖАЯ — только чтение", "индекс редактора Continue (не наш)"),
        ("agent_20260821 (бэкап)", Path(r"D:\AI\repo\backup_db\agent_20260821_074452.sqlite"),
         "бэкап", "копия базы агента до чистки памяти"),
    ]
    rows = []
    for name, path, kind, what in items:
        if not path.exists():
            rows.append({"name": name, "path": str(path), "kind": kind, "what": what,
                         "mb": 0, "mtime": "нет файла", "tables": "-"})
            continue
        st = path.stat()
        try:
            import sqlite3
            c = sqlite3.connect("file:%s?mode=ro" % path.as_posix(), uri=True, timeout=5)
            nt = c.execute("SELECT count(*) FROM sqlite_master WHERE type='table'").fetchone()[0]
            c.close()
        except Exception as e:
            nt = "ошибка чтения: %s" % str(e)[:40]
        rows.append({"name": name, "path": str(path), "kind": kind, "what": what,
                     "mb": round(st.st_size / 1048576, 1),
                     "mtime": datetime.datetime.fromtimestamp(st.st_mtime).strftime("%d.%m.%Y %H:%M"),
                     "tables": nt})
    if as_json:
        return rows
    out = ["БАЗЫ ДОМА (чужое не трогаем; обновление — отдельной командой):"]
    for r in rows:
        out.append("• %s — %s МБ, таблиц: %s, обновлена %s (%s)"
                   % (r["name"], r["mb"], r["tables"], r["mtime"], r["kind"]))
        out.append("    %s" % r["path"])
        out.append("    внутри: %s" % r["what"])
    out.append("\nОБНОВИТЬ: индекс дома — prog_run prog_id=harvest; индекс знаний — index_run; "
               "PLM - plm_item; состав - plm_tree; входимость - plm_where. Журнал работ - jobs_show.")
    return "\n".join(out)


def jobs_show(tail=JOBS_TAIL, **kw):
    """Общий журнал работ дома: «запущено в фоне» … «завершено …»."""
    return core.jobs_tail(int(tail or JOBS_TAIL))


TOOLS = [
    {"name": "prog_list", "desc": "Программы дома по группам: движок, окно, журнал, состояние",
     "params": {"group": "human/creo/ai/legacy", "as_json": "для витрины"}, "fn": prog_list},
    {"name": "prog_contract", "desc": "Контракт программы из tool.json: что умеет, входы, настройки, зависимости (пусто = список всех)",
     "params": {"prog_id": "имя программы или пусто", "as_json": "для витрины"}, "fn": prog_contract,
     "kind": "read", "group": "справочник"},
    {"name": "prog_export", "desc": "Собрать программу для переноса: папка + настройки + README + deps + манифест",
     "params": {"prog_id": "имя программы", "out": "папка выгрузки (пусто = D:\\AI\\tmp\\log\\export\\<id>)"},
     "fn": prog_export, "kind": "act", "group": "справочник", "approval": True},
    {"name": "prog_verify", "desc": "Проверка переноса: контракт, файлы, deps (живая папка или комплект)",
     "params": {"prog_id": "имя программы", "path": "папка комплекта (пусто = живая)"},
     "fn": prog_verify, "kind": "read", "group": "справочник"},
    {"name": "prog_run", "desc": "Запустить движок программы В ФОНЕ (докладывает в общий журнал)",
     "params": {"prog_id": "имя программы", "args": "аргументы"}, "approval": True, "fn": prog_run},
    {"name": "prog_state", "desc": "Работает ли программа и что в её журнале запуска",
     "params": {"prog_id": "имя программы", "tail": "строк"}, "fn": prog_state},
    {"name": "bases_list", "desc": "Базы дома: размер, свежесть, свои/чужие таблицы",
     "params": {"as_json": "для витрины"}, "fn": bases_list},
    {"name": "jobs_show", "desc": "Общий журнал работ дома (запущено/завершено)",
     "params": {"tail": "строк"}, "fn": jobs_show},
]

# ОБЕРТКА: помечаем инструменты как устаревшие (замена — api_call).
for _t in TOOLS:
    _t.setdefault("deprecated", True)
    _t.setdefault("note", "обёртка; заменяется на api_call (api_tools.py)")

