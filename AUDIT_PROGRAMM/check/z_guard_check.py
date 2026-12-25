#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""z_guard_check.py — страж записи на Z:\\ и UNC (боевые зоны) в коде дома.

.py — через ast: в ОДНОЙ функции одновременно пишущая операция (open w/a/x/+, write_text/bytes,
shutil.copy/move/rmtree, os.remove/replace/unlink/makedirs...) и упоминание `Z:\\`, UNC (`\\\\host\\share`)
или `update_target` -> нарушение. .ps1/.bat — построчно (Copy-Item/Out-File/Set-Content/robocopy/...).
Исключение: owner-only утилиты (`doctor.py` при наличии `--yes`) пропускаются.

CLI: python z_guard_check.py [<target_path>]
Коды возврата: 0 — чисто; 1 — найдена запись в Z:/UNC без защиты; 2 — нечего проверять/ошибка.
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import re
import sys
from pathlib import Path

from _paths import CHECK_DIR

SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", "backup",
             "_trash_clean", "_trash_dup", "venv", ".venv", "node_modules"}
ZISH = re.compile(r"Z:[\\/]|(?<![A-Za-z0-9_:])\\\\[A-Za-z0-9_.-]+[\\/]|update_target")
OS_FUNCS = {"remove", "unlink", "replace", "rename", "makedirs", "mkdir"}
SHUTIL_FUNCS = {"copy", "copy2", "copytree", "copyfile", "move", "rmtree"}
PATH_WRITE = {"write_text", "write_bytes"}
PS_CMD = re.compile(r"(?i)(Copy-Item|Move-Item|Out-File|Set-Content|Add-Content|robocopy|"
                    r"Remove-Item|New-Item|>\s*\S)")


def _wkind(call: ast.Call):
    """Вид записи строго: builtin open(w/a/x/+), Path.write_text/bytes, os.*, shutil.*.
    Методы строк/списков (str.replace и т.п.) записью НЕ считаются."""
    f = call.func
    if isinstance(f, ast.Name) and f.id == "open":
        mode = None
        if len(call.args) >= 2 and isinstance(call.args[1], ast.Constant) and isinstance(call.args[1].value, str):
            mode = call.args[1].value
        for kw in call.keywords:
            if kw.arg == "mode" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                mode = kw.value.value
        if mode and any(ch in mode for ch in "wax+"):
            return "open"
        return None
    if isinstance(f, ast.Attribute):
        attr = f.attr
        if attr in PATH_WRITE:          # Path.write_text / write_bytes
            return attr
        base = f.value
        if isinstance(base, ast.Name) and base.id == "os" and attr in OS_FUNCS:
            return "os." + attr
        if isinstance(base, ast.Name) and base.id == "shutil" and attr in SHUTIL_FUNCS:
            return "shutil." + attr
    return None


def _docstring_ids(tree):
    ids = set()
    for n in ast.walk(tree):
        if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            body = getattr(n, "body", None)
            if (body and isinstance(body[0], ast.Expr)
                    and isinstance(body[0].value, ast.Constant)
                    and isinstance(body[0].value.value, str)):
                ids.add(id(body[0].value))
    return ids


def _walk_scope(root):
    """Узлы области без спуска во вложенные def/class (корень включается)."""
    stack = [root]
    while stack:
        n = stack.pop()
        if n is not root and isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        yield n
        stack.extend(ast.iter_child_nodes(n))


def _expr_has_z(expr, znames, doc_ids):
    for n in ast.walk(expr):
        if (isinstance(n, ast.Constant) and isinstance(n.value, str)
                and id(n) not in doc_ids and ZISH.search(n.value)):
            return True
        if isinstance(n, ast.Name) and (n.id in znames or n.id == "update_target"):
            return True
    return False


def _write_dests(call):
    """Пути-назначения пишущего вызова (Z ищем именно в них, не в данных)."""
    kind = _wkind(call)
    if not kind:
        return []
    f = call.func
    if kind == "open":
        return [call.args[0]] if call.args else []
    if kind in ("write_text", "write_bytes"):
        return [f.value]
    if kind.startswith("os."):
        if f.attr in ("remove", "unlink", "rmdir", "mkdir", "makedirs"):
            return [call.args[0]] if call.args else []
        return [call.args[-1]] if call.args else []          # replace/rename: dst последний
    if kind.startswith("shutil."):
        if f.attr == "rmtree":
            return [call.args[0]] if call.args else []
        return [call.args[-1]] if call.args else []          # copy/move: dst последний
    return []


def _scan_func(node, doc_ids=frozenset()) -> bool:
    """Пишущий вызов в области, чей путь-назначение Z-ish (с учётом локальных Z-переменных)."""
    nodes = list(_walk_scope(node))
    znames = set()
    for n in nodes:
        if isinstance(n, ast.Assign):
            tgts, val = n.targets, n.value
        elif isinstance(n, ast.AnnAssign) and n.value is not None:
            tgts, val = [n.target], n.value
        else:
            continue
        if _expr_has_z(val, znames, doc_ids):
            for t in tgts:
                if isinstance(t, ast.Name):
                    znames.add(t.id)
    for n in nodes:
        if isinstance(n, ast.Call) and _wkind(n):
            for dst in _write_dests(n):
                if _expr_has_z(dst, znames, doc_ids):
                    return True
    return False


def _has_yes_literal(tree) -> bool:
    """Есть ли в AST строковый литерал ровно "--yes" (не в комментарии/docstring-имени)."""
    return any(isinstance(n, ast.Constant) and n.value == "--yes" for n in ast.walk(tree))


def check_py(p: Path):
    try:
        src = p.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return []
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return []
    if p.name == "doctor.py" and _has_yes_literal(tree):
        return []  # owner-only утилита с защитой --yes (проверено по AST-литералу)
    doc_ids = _docstring_ids(tree)
    hits = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if _scan_func(node, doc_ids):
                hits.append({"line": node.lineno, "name": getattr(node, "name", "?")})
        elif isinstance(node, ast.Module):
            if _scan_func(node, doc_ids):
                hits.append({"line": 1, "name": "<module>"})
    return hits


def check_text(p: Path):
    try:
        lines = p.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    except OSError:
        return []
    if p.name == "doctor.py" and any("--yes" in ln for ln in lines):
        return []
    hits = []
    for i, ln in enumerate(lines, 1):
        if PS_CMD.search(ln) and ZISH.search(ln):
            hits.append({"line": i, "name": ln.strip()[:70]})
    return hits


def iter_files(target: Path):
    if target.is_file():
        if target.suffix.lower() in (".py", ".ps1", ".bat", ".cmd"):
            yield target
        return
    for dp, dns, fns in os.walk(target):
        dns[:] = [d for d in dns if d not in SKIP_DIRS and not d.startswith(".")]
        for fn in sorted(fns):
            if fn.lower().endswith((".py", ".ps1", ".bat", ".cmd")):
                yield Path(dp) / fn


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Страж записи на Z:/UNC (READ-ONLY)")
    ap.add_argument("target", nargs="?", default=str(CHECK_DIR))
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    target = Path(a.target).resolve()
    if not target.exists():
        print("нет цели: %s" % target, file=sys.stderr)
        return 2
    files = list(iter_files(target))
    if not files:
        print("нет .py/.ps1/.bat для проверки", file=sys.stderr)
        return 2
    findings = []
    for p in files:
        hits = check_py(p) if p.suffix.lower() == ".py" else check_text(p)
        for h in hits:
            findings.append({"file": str(p), "line": h["line"], "where": h["name"]})
    if a.json:
        print(json.dumps({"target": str(target), "files": len(files), "findings": findings},
                         ensure_ascii=False, indent=2))
    else:
        for r in findings:
            print("%s:%d: запись в Z:/UNC рядом с %s" % (r["file"], r["line"], r["where"]))
        print("Z_GUARD: %d находок в %d файлах" % (len(findings), len(files)))
    return 0 if not findings else 1


if __name__ == "__main__":
    raise SystemExit(main())
