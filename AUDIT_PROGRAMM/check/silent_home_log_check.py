#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""silent_home_log_check.py — AST-детектор тихих глотаний исключений (мимо home_log).

Ищет `except`, где НЕТ логирования (emit/log/_warn/_err/warning/error/print/exception/critical),
НЕТ `raise`, а тело — только `pass` / `return` / `return {}` / `return None`. Такие блоки молча
теряют ошибки/данные/настройки, не доходя до общего журнала дома.

CLI: python silent_home_log_check.py [<target_path>] [--json]
Коды возврата: 0 — чисто; 1 — найдены тихие глотания; 2 — нечего проверять/ошибка.
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import sys
import time
from pathlib import Path

from _paths import CHECK_DIR, classify_path, ZONES, LOG_NAMES, AGENT_DIR

SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", "backup",
             "_trash_clean", "_trash_dup", "venv", ".venv", "node_modules"}
# Z-5 (26.12.2026): "_disabled"/"TEST" — пропуск адресный, только для зоны tools\agent
# (Z-3A: архивы не правятся по §4.9, TEST — фикстуры, не долг). В других подпроектах
# эти папки сканируются на общих основаниях, зону определяет classify_path.
AGENT_ONLY_SKIP = {"_disabled", "TEST"}


def _call_name(call: ast.Call) -> str:
    f = call.func
    if isinstance(f, ast.Name):
        return f.id
    if isinstance(f, ast.Attribute):
        return f.attr
    return ""


def _has_log(node: ast.AST) -> bool:
    return any(isinstance(n, ast.Call) and _call_name(n) in LOG_NAMES for n in ast.walk(node))


def _has_raise(node: ast.AST) -> bool:
    return any(isinstance(n, ast.Raise) for n in ast.walk(node))


def _only_simple(node: ast.ExceptHandler) -> bool:
    body = node.body
    if not body:
        return False
    for st in body:
        if isinstance(st, ast.Pass):
            continue
        if isinstance(st, ast.Return):
            v = st.value
            if v is None:
                continue
            if isinstance(v, ast.Constant) and v.value is None:
                continue
            if isinstance(v, ast.Dict) and not v.keys:
                continue
            return False
        return False
    return True


def _type_name(t) -> str:
    if t is None:
        return "bare"
    try:
        return ast.unparse(t)
    except (ValueError, TypeError, AttributeError):
        return "?"


def _in_agent_zone(dp: Path) -> bool:
    """True, если путь лежит под D:\\AI\\tools\\agent (AGENT_DIR из _paths)."""
    p = Path(dp).resolve().parts
    a = AGENT_DIR.parts
    return len(p) >= len(a) and p[:len(a)] == a


def _skip_dir(dp: Path, d: str) -> bool:
    if d in SKIP_DIRS or d.startswith("."):
        return True
    if d in AGENT_ONLY_SKIP:
        return _in_agent_zone(dp)
    return False


def iter_py(target: Path):
    if target.is_file():
        if target.suffix.lower() == ".py":
            yield target
        return
    for dp, dns, fns in os.walk(target):
        dns[:] = [d for d in dns if not _skip_dir(Path(dp), d)]
        for fn in sorted(fns):
            if fn.endswith(".py"):
                yield Path(dp) / fn


def _is_critical(handler, parents):
    """CRITICAL, если в try были БД/запись/atexit: теряется хвост данных/лога."""
    node = parents.get(handler)
    while node is not None and not isinstance(node, ast.Try):
        node = parents.get(node)
    if node is None:
        return False
    for n in ast.walk(node):
        if not isinstance(n, ast.Call):
            continue
        name = _call_name(n)
        if name in ("execute", "executemany", "commit", "write", "writelines"):
            return True
        if name == "open":
            mode_node = n.args[1] if len(n.args) >= 2 else None
            for kw in n.keywords:
                if kw.arg == "mode":
                    mode_node = kw.value
            if isinstance(mode_node, ast.Constant) and isinstance(mode_node.value, str):
                if any(ch in mode_node.value for ch in ("w", "a", "x", "+")):
                    return True
        if name == "register" and isinstance(n.func, ast.Attribute) \
                and isinstance(n.func.value, ast.Name) and n.func.value.id == "atexit":
            return True
    return False


def _is_meta_guard(handler, parents):
    """Лог не может сообщить о собственном сбое. Если обработчик защищает
    неудачную попытку логирования ВНУТРИ тела другого except (try с вызовом
    лога/печати), тихого глотания нет — внешний обработчик уже пытался сообщить."""
    node = parents.get(handler)
    if not isinstance(node, ast.Try):
        return False
    tried_log = any(isinstance(n, ast.Call) and (_call_name(n) in LOG_NAMES
                      or _is_sys_stream(n.func)
                      or (isinstance(n.func, ast.Attribute) and _is_sys_stream(n.func.value)))
                    for n in ast.walk(node))
    if not tried_log:
        return False
    anc = parents.get(node)
    while anc is not None:
        if isinstance(anc, ast.ExceptHandler):
            return True
        anc = parents.get(anc)
    return False


PYTHONW_IO_SUFFIX = ("_gui.py", "_http.py", "_api.py")


def _is_sys_stream(node, names=("stderr", "stdout")):
    return (isinstance(node, ast.Attribute) and node.attr in names
            and isinstance(node.value, ast.Name) and node.value.id == "sys")


def _io_scope(node, parents):
    cur = parents.get(node)
    while cur is not None and not isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Module)):
        cur = parents.get(cur)
    return cur


def _has_stream_guard(scope):
    if scope is None:
        return False
    for n in ast.walk(scope):
        if isinstance(n, ast.If):
            for sub in ast.walk(n.test):
                if _is_sys_stream(sub):
                    return True
                if (isinstance(sub, ast.Call) and isinstance(sub.func, ast.Name)
                        and sub.func.id == "hasattr" and len(sub.args) >= 2):
                    a1 = sub.args[1]
                    if isinstance(a1, ast.Constant) and a1.value in ("stderr", "stdout"):
                        return True
    return False


def check_pythonw_io(p: Path):
    """Инвариант: `sys.stderr/stdout.write` в *_gui/*_http/*_api без guard (pythonw)."""
    if not p.name.lower().endswith(PYTHONW_IO_SUFFIX):
        return []
    try:
        src = p.read_text(encoding="utf-8-sig", errors="replace")
        tree = ast.parse(src, filename=str(p))
    except (OSError, SyntaxError):
        return []
    parents = {}
    for node in ast.walk(tree):
        for ch in ast.iter_child_nodes(node):
            parents[ch] = node
    hits = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        f = node.func
        if not (isinstance(f, ast.Attribute) and f.attr == "write" and _is_sys_stream(f.value)):
            continue
        stream = f.value.attr
        if _has_stream_guard(_io_scope(node, parents)):
            continue
        hits.append({"line": node.lineno, "stream": stream, "expr": "sys.%s.write" % stream})
    return hits


def check_file(p: Path):
    try:
        src = p.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return []
    try:
        tree = ast.parse(src, filename=str(p))
    except SyntaxError:
        return []
    hits = []
    parents = {}
    for node in ast.walk(tree):
        for ch in ast.iter_child_nodes(node):
            parents[ch] = node
    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler):
            if _has_raise(node) or _has_log(node):
                continue
            if _is_meta_guard(node, parents):
                continue
            if _only_simple(node):
                hits.append({"line": node.lineno, "type": _type_name(node.type),
                             "severity": "CRITICAL" if _is_critical(node, parents) else "MINOR"})
    return hits


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="AST-детектор тихих глотаний (мимо home_log)")
    ap.add_argument("target", nargs="?", default=str(CHECK_DIR))
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--out", metavar="PATH", help="записать отчёт в файл (UTF-8 без BOM)")
    a = ap.parse_args(argv)
    target = Path(a.target).resolve()
    if not target.exists():
        print("нет цели: %s" % target, file=sys.stderr)
        return 2
    files = list(iter_py(target))
    if not files:
        print("нет .py для проверки", file=sys.stderr)
        return 2
    findings = []
    pyio = []
    for p in files:
        for h in check_file(p):
            findings.append({"file": str(p), "line": h["line"], "except": h["type"],
                             "severity": h["severity"], "zone": classify_path(p)})
        for h in check_pythonw_io(p):
            pyio.append({"file": str(p), "line": h["line"], "zone": classify_path(p),
                         "expr": h["expr"], "stream": h["stream"]})
    zones = {z: sum(1 for r in findings if r["zone"] == z) for z in ZONES}
    czones = {z: sum(1 for r in findings if r["zone"] == z and r["severity"] == "CRITICAL")
              for z in ZONES}
    if a.json:
        out = json.dumps({"target": str(target), "files": len(files),
                          "zones": zones, "critical": czones, "findings": findings,
                          "pythonw_io": pyio},
                         ensure_ascii=False, indent=2)
    else:
        lines = ["%s:%d: [%s] [%s] except %s — только pass/return без лога/raise"
                 % (r["file"], r["line"], r["severity"], r["zone"], r["except"]) for r in findings]
        crit = sum(1 for r in findings if r["severity"] == "CRITICAL")
        lines.append("SILENT_HOME_LOG: %d находок в %d файлах (CRITICAL=%d)"
                     % (len(findings), len(files), crit))
        lines.append("ЗОНЫ: " + " ".join("%s=%d" % (z, zones[z]) for z in ZONES))
        if zones.get("archive"):
            lines.append("ARCHIVE: %d находок — резервные копии/устаревшее, не долг"
                         % zones["archive"])
        lines.append("CRITICAL: prod=%d, tests=%d (понижено), archive=%d, dev=%d"
                     % (czones["prod"], czones["tests"], czones["archive"], czones["dev"]))
        if pyio:
            lines.append("PYTHONW_IO: %d предупреждений (advisory WARN, baseline не меняется)"
                         % len(pyio))
            for r in pyio:
                lines.append("  [WARN] [PYTHONW_IO] [%s] %s (line %d): %s без guard %s"
                             % (r["zone"], r["file"], r["line"], r["expr"], r["stream"]))
        out = "\n".join(lines)
    if a.out:
        outp = Path(a.out)
        outp.parent.mkdir(parents=True, exist_ok=True)
        outp.write_text(out + "\n", encoding="utf-8")
        print("SILENT_HOME_LOG: записано в %s (%d находок)" % (a.out, len(findings)))
    else:
        print(out)
    return 0 if not findings else 1


if __name__ == "__main__":
    _t0 = time.time()
    _rc = main()
    print("TIME silent_home_log_check %.2fs" % (time.time() - _t0), file=sys.stderr)
    raise SystemExit(_rc)
