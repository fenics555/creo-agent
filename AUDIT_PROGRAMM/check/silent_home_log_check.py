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
from pathlib import Path

from _paths import CHECK_DIR, classify_path, ZONES

LOG_NAMES = {"emit", "log", "_warn", "_err", "warning", "error", "print", "exception", "critical"}
SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", "backup",
             "_trash_clean", "_trash_dup", "venv", ".venv", "node_modules"}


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


def iter_py(target: Path):
    if target.is_file():
        if target.suffix.lower() == ".py":
            yield target
        return
    for dp, dns, fns in os.walk(target):
        dns[:] = [d for d in dns if d not in SKIP_DIRS and not d.startswith(".")]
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
    for p in files:
        for h in check_file(p):
            findings.append({"file": str(p), "line": h["line"], "except": h["type"],
                             "severity": h["severity"], "zone": classify_path(p)})
    zones = {z: sum(1 for r in findings if r["zone"] == z) for z in ZONES}
    czones = {z: sum(1 for r in findings if r["zone"] == z and r["severity"] == "CRITICAL")
              for z in ZONES}
    if a.json:
        out = json.dumps({"target": str(target), "files": len(files),
                          "zones": zones, "critical": czones, "findings": findings},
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
    raise SystemExit(main())
