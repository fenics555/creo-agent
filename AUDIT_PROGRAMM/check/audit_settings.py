# -*- coding: utf-8 -*-
r"""audit_settings.py (Cline, 04.10.2026) — ЧЕСТНЫЙ аудит настроек агента.

Зачем он, если есть dead_settings.py: тот ищет настройку по ИМЕНИ в тексте файлов, а это
обманывает трижды.
  1) чтение через СБОРКУ имени (settings.model_for(role) -> "model_" + role) не видно вовсе;
  2) настройка, упомянутая в комментарии, выглядит живой;
  3) настройка, которую ПРОЧИТАЛИ и СРАЗУ ВЫБРОСИЛИ, выглядит живой.

Этот инструмент разбирает код через ast и для каждой настройки даёт:
  - где читается: файл:строка + имя функции;
  - читается ли в исполняемом пути агента или только в GUI/витрине;
  - не выбрасывается ли значение сразу после чтения;
  - кто ПИШЕТ настройку (set_val / авто-регистрация из config.json).

Запуск: cmd /c "python -X utf8 dev\audit_settings.py > out 2>&1"
Проверяемый контур: settings-поток Агента v16 (ast по коду дома, tool_contract.read_settings).
Изоляция: только чтение; ничего не писала.
"""
import ast
from _paths import AGENT_DIR, TMP_LOG_DIR
import json
import sys

try:      # консоль Windows (cp1251/cp866) роняет вывод с эмодзи — урок краха 24.09.2026
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception as e:
    print("WARN: stdout reconfigure: %s" % e, file=sys.stderr)
AGENT = AGENT_DIR
sys.path.insert(0, str(AGENT))
import settings as S  # noqa: E402

SKIP_DIRS = {"__pycache__", "data", "_legacy", "_disabled", "node_modules", ".git", "settings"}
SKIP_FILES = {"settings.py", "dead_settings.py", "audit_settings.py",
              "check_settings_types.py"}
GUI_HINT = ("gui", "panel", "wiz", "_win", "ui_", "harvest_gui", "purge_gui")


def is_gui(rel):
    low = str(rel).replace("\\", "/").lower()
    return any(h in low for h in GUI_HINT)


def func_of(tree):
    """Карта: номер строки -> имя функции/класса (для отчёта «где читается»)."""
    out = {}

    def walk(node, ctx):
        for ch in ast.iter_child_nodes(node):
            # ВНИМАНИЕ: iter_child_nodes отдаёт и узлы Store/Del — у них НЕТ lineno,
            # обращение к нему роняет весь аудит ( AttributeError: 'Store' object ).
            ln = getattr(ch, "lineno", None)
            name = ctx
            if isinstance(ch, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                name = ch.name
            if ln is not None:
                out[ln] = name or ctx
            walk(ch, name)
    walk(tree, "")
    return out


SETTINGS_FNS = ("get", "get_for", "set_val", "set", "model_for")


def settings_scope(tree):
    """Алиасы модуля settings, имена из `from settings import` и ленивые хелперы.

    ЖИВАЯ НАХОДКА (правка 25.12.2026): раньше любой `obj.get("lit")` / `obj.set("lit")`
    любого объекта и bare `get("lit")` считались доступом к настройкам — dict.get по
    чужим словарям (secrets.json в users.py, request body в routes) давал ложные чтения.
    Теперь считаются только вызовы на алиасах settings (`import settings as S`,
    `import settings as _st` — в т.ч. внутри функций), имена, импортированные из settings
    (`from settings import get as settings_get`), и хелперы вида `def _settings(): return settings`
    (scanner.py:276). Файл без импорта settings — не трогает settings."""
    aliases = set()
    names = {}
    helpers = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if (a.name or "").split(".")[0] == "settings":
                    aliases.add(a.asname or "settings")
        elif isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "settings":
            for a in node.names:
                if a.name in SETTINGS_FNS:
                    names[a.asname or a.name] = a.name
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.body:
            last = node.body[-1]
            if isinstance(last, ast.Return) and isinstance(last.value, ast.Name) \
                    and last.value.id in aliases \
                    and all(isinstance(st, (ast.Import, ast.ImportFrom, ast.Return, ast.Expr)) for st in node.body):
                helpers.add(node.name)
    return aliases, names, helpers


def scan_file(py):
    """Возвращает (reads, writes, dynamic) по одному файлу. reads: key -> [сведения]."""
    rel = py.relative_to(AGENT)
    try:
        tree = ast.parse(py.read_text(encoding="utf-8", errors="replace"))
    except Exception as e:
        return {}, [], ["%s: РАЗБОР НЕ УДАЛСЯ: %s" % (rel, str(e)[:60])]
    aliases, names, helpers = settings_scope(tree)
    if not aliases and not names and not helpers:
        return {}, [], []
    parents = {}
    for node in ast.walk(tree):
        for ch in ast.iter_child_nodes(node):
            parents[ch] = node
    fmap = func_of(tree)
    reads, writes, dynamic = {}, [], []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        fn = node.func
        if isinstance(fn, ast.Attribute):
            base = fn.value
            if isinstance(base, ast.Name) and base.id in aliases:
                kind = fn.attr
            elif isinstance(base, ast.Call) and isinstance(base.func, ast.Name) and base.func.id in helpers:
                kind = fn.attr            # ленивый хелпер `_settings().get("key")`
            else:
                continue
        elif isinstance(fn, ast.Name) and fn.id in names:
            kind = names[fn.id]
        else:
            continue
        if kind in ("set_val", "set"):
            if node.args and isinstance(node.args[0], ast.Constant) \
                    and isinstance(node.args[0].value, str):
                writes.append((node.args[0].value, "%s:%d" % (rel, node.lineno)))
            else:
                dynamic.append("%s:%d %s(имя не литералом)" % (rel, node.lineno, kind))
            continue
        if kind == "model_for":
            dynamic.append("%s:%d model_for(role) -> ключ собирается как model_+role" % (rel, node.lineno))
            continue
        if kind not in ("get", "get_for"):
            continue
        if not node.args or not isinstance(node.args[0], ast.Constant) \
                or not isinstance(node.args[0].value, str):
            if node.args:
                dynamic.append("%s:%d get(<не литерал>)" % (rel, node.lineno))
            continue
        key = node.args[0].value
        par = parents.get(node)
        thrown = isinstance(par, ast.Expr)          # прочитали и сразу выбросили
        if isinstance(par, ast.Assign) and len(par.targets) == 1 \
                and isinstance(par.targets[0], ast.Name):
            var = par.targets[0].id
            if not any(isinstance(n, ast.Name) and n.id == var and isinstance(n.ctx, ast.Load)
                       for n in ast.walk(tree)):
                thrown = True                       # прочитали в переменную и не использовали
        reads.setdefault(key, []).append({
            "where": "%s:%d" % (rel, node.lineno),
            "func": fmap.get(node.lineno) or "модуль",
            "gui": is_gui(rel),
            "thrown": thrown,
        })
    return reads, writes, dynamic


def main(only_dead=False):
    all_reads, all_writes, dynamics = {}, {}, []
    for py in sorted(AGENT.rglob("*.py")):
        rel = py.relative_to(AGENT)
        if any(p in SKIP_DIRS for p in rel.parts) or py.name in SKIP_FILES:
            continue
        r, w, d = scan_file(py)
        for k, v in r.items():
            all_reads.setdefault(k, []).extend(v)
        for k, v in w:
            all_writes.setdefault(k, []).append(v)
        dynamics.extend(d)

    rows = []
    for space, key, name, typ, defl, desc, ui in S.REGISTRY:
        sites = all_reads.get(key, [])
        live = [s for s in sites if not s["gui"] and not s["thrown"]]
        gui_only = [s for s in sites if s["gui"]]
        thrown = [s for s in sites if s["thrown"]]
        if not sites:
            verdict, lvl = "МЁРТВАЯ: никто не читает", "C"
        elif live:
            verdict, lvl = "ЖИВАЯ: %d мест исполнения" % len(live), "A"
        elif gui_only:
            verdict, lvl = "ТОЛЬКО GUI: в ответе агента не участвует", "B"
        else:
            verdict, lvl = "ЧИТАЕТСЯ И ВЫБРАСЫВАЕТСЯ", "D"
        rows.append({"key": key, "space": space, "name": name, "type": typ,
                     "verdict": verdict, "level": lvl,
                     "live": len(live), "gui": len(gui_only), "thrown": len(thrown),
                     "where": [s["where"] for s in sites][:4],
                     "writers": all_writes.get(key, [])[:3]})

    order = {"C": 0, "D": 1, "B": 2, "A": 3}
    # ДИНАМИЧЕСКИЕ ключи — их не видно поиском по имени, и без поправки аудит врёт:
    #   model_<role>  читается через settings.model_for(role)  -> settings.py:165
    #   PERSONAL_KEYS (ui_layout, chat_mode) читается через get_for -> settings.py:174
    model_roles = ("index", "chat", "fast", "creo", "spec", "trail", "web", "audit")
    personal = list(getattr(S, "PERSONAL_KEYS", []))
    for r in rows:
        k = r["key"]
        if k.startswith("model_") and k.split("_", 1)[1] in model_roles:
            r["level"] = "A*"
            r["verdict"] = "ЖИВАЯ: читается через model_for(role) — ключ собирается в коде"
            r["where"] = ["settings.py:165 model_for"] + r["where"]
        elif k in personal:
            r["level"] = "A*"
            r["verdict"] = "ЖИВАЯ: ПЕРСОНАЛЬНАЯ (get_for по логину), не из config.json"
            r["where"] = ["settings.py:174 get_for"] + r["where"]
    if only_dead:
        dead = [r for r in rows if r["level"] == "C"]
        print("МЁРТВЫХ НАСТРОЕК: %d из %d" % (len(dead), len(rows)))
        for r in dead:
            print("   %-24s [%s] %-22s %s" % (r["key"], r["type"], r["space"], r["name"]))
        return 2 if not rows else (1 if dead else 0)
    try:
        live_cfg = S._raw() or {}
    except Exception as e:                                  # noqa: BLE001
        live_cfg = {}
        dynamics.append("config.json: не прочитан (%s)" % e)
    reg_keys = {e[1] for e in S.REGISTRY}
    live_keys = set(live_cfg)
    for r in rows:
        r["in_file"] = r["key"] in live_keys
    ref_extra = sorted(live_keys - reg_keys)
    not_in_file = sorted(r["key"] for r in rows if not r["in_file"]
                         and r["key"] not in set(getattr(S, "PERSONAL_KEYS", [])))
    rows.sort(key=lambda r: (order.get(r["level"], 0), r["space"], r["key"]))
    print("=" * 100)
    print("АУДИТ НАСТРОЕК: %d всего; A (работает) = %d, B (только GUI) = %d, "
          "C (мёртвая) = %d, D (читается и выбрасывается) = %d"
          % (len(rows), sum(1 for r in rows if r["level"] == "A"),
             sum(1 for r in rows if r["level"] == "B"),
             sum(1 for r in rows if r["level"] == "C"),
             sum(1 for r in rows if r["level"] == "D")))
    print("=" * 100)
    cur = None
    for r in rows:
        if r["space"] != cur:
            cur = r["space"]
            print("\n--- %s ---" % cur)
        print("  [%s] %-22s %-8s %s" % (r["level"], r["key"], r["type"], r["verdict"]))
        if r["where"]:
            print("        читается: %s" % ", ".join(r["where"]))
        if r["writers"]:
            print("        пишется:  %s" % ", ".join(r["writers"]))
    print("\nДИНАМИЧЕСКИЕ КЛЮЧИ (поиском по имени не видны):")
    for d in sorted(set(dynamics))[:20]:
        print("   %s" % d)
    print("\nСВЕРКА С config.json: нет в файле = %d, вне реестра = %d"
          % (len(not_in_file), len(ref_extra)))
    for k in not_in_file[:15]:
        print("   НЕТ В ФАЙЛЕ: %s" % k)
    for k in ref_extra[:15]:
        print("   ВНЕ РЕЕСТРА: %s" % k)
    # ПРАВКА 04.10.2026 (слово владельца «делай», нарушение культуры №1): файл уходил в
    # `log\reports`, где по закону дома лежат только `REPORT_<задача>_<исполнитель>_<дата>.md`
    # (проверка `dev\culture_check.py`). Машиночитаемый json — в папку инструмента `log\dev\`.
    out = TMP_LOG_DIR / "dev" / "settings_audit_cline.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"rows": rows, "dynamic": sorted(set(dynamics)),
                               "config_extra": ref_extra, "not_in_file": not_in_file},
                              ensure_ascii=False, indent=1), encoding="utf-8")
    print("\nJSON отчёта: %s" % out)
    return 2 if not rows else 0


if __name__ == "__main__":
    sys.exit(main())