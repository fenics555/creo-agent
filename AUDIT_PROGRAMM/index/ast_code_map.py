#!/usr/bin/env python3
"""
ast_code_map.py — универсальный AST-картограф и анализатор связей Python-кода (READ-ONLY).

Режимы работы:
  1. --skeleton <path>                 : AST-скелет классов, функций, сигнатур и строк.
  2. --graph <root> [--target <name>]  : Граф вызовов (Callers / Callees), импортов и I/O.
  3. --diff-check <repo> [--base REF]  : Реверс-чек PR: поиск изменённых сигнатур и их Callers.
  4. --pkg-check <dir> [--strict]      : Импорты пакета: `from X import Y` (есть ли имя Y),
                                         циклы импортов (DFS), модули-сироты (без __main__ и входящих).
  5. --dead-vars <dir|file> [--strict] : Поток данных: мёртвые записи (dead store) и застрявшие
                                         old_*/new_* (new посчитан, но наружу ушло old).

Ограничения статики: SQL в f-строке/конкатенации не детектится (только ast.Constant);
open(mode_var) помечается open(UNKNOWN); ast.unparse требует Python 3.9+ (иначе unparse_safe отдаёт <expr>).
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "check"))
from _paths import classify_path, AI_ROOT, TOOLS_DIR, REPO_DIR, fix_stdio  # noqa: E402 — зоны и корни дома

SKIP_DIRS = {
    ".git", "__pycache__", ".venv", "venv", "env", "node_modules",
    ".pytest_cache", ".mypy_cache", "backup", "_trash_clean", "_trash_dup"
}

IO_WRITE_FUNCS = {"write_text", "write_bytes", "dump", "to_csv", "to_excel", "to_json"}
IO_READ_FUNCS = {"read_text", "read_bytes", "load", "loads", "read_csv", "read_excel"}
SQL_RE = re.compile(r"\b(SELECT|INSERT|UPDATE|DELETE|CREATE\s+TABLE|ALTER\s+TABLE)\b", re.IGNORECASE)


@dataclass
class FuncInfo:
    name: str
    qualname: str
    file: str
    start_line: int
    end_line: int
    signature: str
    decorators: list[str] = field(default_factory=list)
    is_async: bool = False
    calls: list[str] = field(default_factory=list)
    dynamic_calls: list[str] = field(default_factory=list)
    io_ops: list[str] = field(default_factory=list)


def iter_py_files(target: Path) -> list[Path]:
    if target.is_file():
        return [target] if target.suffix.lower() == ".py" else []
    result: list[Path] = []
    for root, dirs, files in os.walk(target):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
        for fname in sorted(files):
            if fname.endswith(".py"):
                result.append(Path(root) / fname)
    return result


def unparse_safe(node: ast.AST | None) -> str:
    if node is None:
        return ""
    try:
        return ast.unparse(node)
    except Exception:
        return "<expr>"


def format_signature(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    args = node.args
    parts: list[str] = []

    all_pos = list(args.posonlyargs) + list(args.args)
    defaults_offset = len(all_pos) - len(args.defaults)
    for idx, arg in enumerate(all_pos):
        s = arg.arg
        if arg.annotation:
            s += f": {unparse_safe(arg.annotation)}"
        if idx >= defaults_offset:
            d_val = unparse_safe(args.defaults[idx - defaults_offset])
            s += f"={d_val}"
        parts.append(s)
        if idx + 1 == len(args.posonlyargs) and args.posonlyargs:
            parts.append("/")

    if args.vararg:
        s = f"*{args.vararg.arg}"
        if args.vararg.annotation:
            s += f": {unparse_safe(args.vararg.annotation)}"
        parts.append(s)
    elif args.kwonlyargs:
        parts.append("*")

    for idx, arg in enumerate(args.kwonlyargs):
        s = arg.arg
        if arg.annotation:
            s += f": {unparse_safe(arg.annotation)}"
        if idx < len(args.kw_defaults) and args.kw_defaults[idx] is not None:
            s += f"={unparse_safe(args.kw_defaults[idx])}"
        parts.append(s)

    if args.kwarg:
        s = f"**{args.kwarg.arg}"
        if args.kwarg.annotation:
            s += f": {unparse_safe(args.kwarg.annotation)}"
        parts.append(s)

    ret = f" -> {unparse_safe(node.returns)}" if node.returns else ""
    return f"({', '.join(parts)}){ret}"


class FileAnalyzer(ast.NodeVisitor):
    def __init__(self, rel_path: str) -> None:
        self.rel_path = rel_path
        self.imports: list[str] = []
        self.functions: list[FuncInfo] = []
        self.name_refs: list[tuple[str, FuncInfo]] = []
        self._scope_stack: list[str] = []
        self._current_fn: FuncInfo | None = None

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            self.imports.append(alias.name)
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        mod = "." * node.level + (node.module or "")
        names = ", ".join(a.name for a in node.names)
        self.imports.append(f"{mod}: {names}")
        self.generic_visit(node)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self._scope_stack.append(node.name)
        self.generic_visit(node)
        self._scope_stack.pop()

    def _handle_func(self, node: ast.FunctionDef | ast.AsyncFunctionDef, is_async: bool) -> None:
        qual = ".".join([*self._scope_stack, node.name]) if self._scope_stack else node.name
        info = FuncInfo(
            name=node.name,
            qualname=qual,
            file=self.rel_path,
            start_line=node.lineno,
            end_line=getattr(node, "end_lineno", node.lineno),
            signature=format_signature(node),
            decorators=[f"@{unparse_safe(d)}" for d in node.decorator_list],
            is_async=is_async,
        )
        prev_fn = self._current_fn
        self._current_fn = info
        self._scope_stack.append(node.name)
        self.generic_visit(node)
        self._scope_stack.pop()
        self._current_fn = prev_fn
        self.functions.append(info)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._handle_func(node, is_async=False)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._handle_func(node, is_async=True)

    def visit_Name(self, node: ast.Name) -> None:
        if self._current_fn is not None and isinstance(node.ctx, ast.Load):
            self.name_refs.append((node.id, self._current_fn))
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        if self._current_fn is not None:
            callee = unparse_safe(node.func)
            short_name = callee.split(".")[-1]
            if short_name in {"getattr", "import_module", "__import__", "eval", "exec"}:
                self._current_fn.dynamic_calls.append(f"{callee}@{node.lineno}")
            else:
                self._current_fn.calls.append(callee)

            if short_name == "open":
                mode = None
                if len(node.args) >= 2 and isinstance(node.args[1], ast.Constant):
                    mode = str(node.args[1].value)
                for kw in node.keywords:
                    if kw.arg == "mode" and isinstance(kw.value, ast.Constant):
                        mode = str(kw.value.value)
                if mode is None:
                    op = "UNKNOWN"
                else:
                    op = "WRITE" if any(c in mode for c in ("w", "a", "x", "+")) else "READ"
                self._current_fn.io_ops.append(f"open({op})@{node.lineno}")
            elif short_name in IO_WRITE_FUNCS:
                self._current_fn.io_ops.append(f"{short_name}(WRITE)@{node.lineno}")
            elif short_name in IO_READ_FUNCS:
                self._current_fn.io_ops.append(f"{short_name}(READ)@{node.lineno}")
            elif short_name in {"execute", "executemany"} and node.args:
                if isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                    m = SQL_RE.search(node.args[0].value)
                    if m:
                        self._current_fn.io_ops.append(f"SQL:{m.group(1).upper()}@{node.lineno}")
        self.generic_visit(node)


def analyze_source(source: str, rel_path: str) -> tuple[FileAnalyzer | None, str | None]:
    try:
        tree = ast.parse(source, filename=rel_path)
    except SyntaxError as exc:
        return None, f"SyntaxError at line {exc.lineno}: {exc.msg}"
    analyzer = FileAnalyzer(rel_path)
    analyzer.visit(tree)
    return analyzer, None


def analyze_path(target: Path, base_root: Path) -> dict[str, Any]:
    files = iter_py_files(target)
    all_funcs: list[FuncInfo] = []
    analyzers: list[FileAnalyzer] = []
    imports_map: dict[str, list[str]] = {}
    errors: list[dict[str, str]] = []

    for fpath in files:
        rel = str(fpath.relative_to(base_root)) if fpath != base_root else fpath.name
        try:
            src = fpath.read_text(encoding="utf-8-sig")
        except Exception as exc:
            errors.append({"file": rel, "error": str(exc)})
            continue
        analyzer, err = analyze_source(src, rel)
        if err or analyzer is None:
            errors.append({"file": rel, "error": err or "parse error"})
            continue
        imports_map[rel] = analyzer.imports
        all_funcs.extend(analyzer.functions)
        analyzers.append(analyzer)

    callers_index: dict[str, list[str]] = {}
    for fn in all_funcs:
        for call in set(fn.calls):
            short = call.split(".")[-1]
            callers_index.setdefault(short, []).append(f"{fn.file}:{fn.start_line} ({fn.qualname})")
    # согласованно с --pkg-check: Name-ссылка в Load (колбэк в map/Thread/списки) — тоже использование
    for analyzer in analyzers:
        for ref, fn in analyzer.name_refs:
            entry = f"{fn.file}:{fn.start_line} ({fn.qualname})"
            lst = callers_index.setdefault(ref, [])
            if entry not in lst:
                lst.append(entry)

    return {
        "root": str(base_root),
        "files_scanned": len(files),
        "functions": all_funcs,
        "imports": imports_map,
        "callers_index": callers_index,
        "errors": errors,
    }


def run_git(repo: Path, args: list[str]) -> tuple[int, str, str]:
    proc = subprocess.run(
        ["git", *args],
        cwd=str(repo),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return proc.returncode, proc.stdout, proc.stderr


def diff_check(repo: Path, base_ref: str | None) -> dict[str, Any]:
    diff_args = ["diff", "--name-status"]
    if base_ref:
        diff_args.append(f"{base_ref}...HEAD")   # three-dot: merge-base (как в PR)
    else:
        diff_args.append("HEAD")                 # staged+unstaged vs HEAD (не только рабочее дерево)
    rc, out, err = run_git(repo, diff_args)
    if rc != 0:
        return {"ok": False, "error": err.strip() or "git diff failed"}

    changed_py: list[tuple[str, str, str]] = []   # (status, old_rel, new_rel)
    for line in out.splitlines():
        parts = line.strip().split("\t")
        if len(parts) < 2:
            continue
        status = parts[0]
        if status.startswith("R") and len(parts) >= 3:
            old_rel, new_rel = parts[1], parts[2]
        else:
            old_rel = new_rel = parts[-1]
        if not new_rel.endswith(".py"):
            continue
        changed_py.append((status, old_rel, new_rel))

    project_data = analyze_path(repo, repo)
    callers_index = project_data["callers_index"]

    def _norm(p: str) -> str:
        return p.replace("\\", "/")

    changed_set = {_norm(n) for _, _, n in changed_py} | {_norm(o) for _, o, _ in changed_py}
    sig_changes: list[dict[str, Any]] = []
    deleted_with_callers: list[dict[str, Any]] = []
    old_rev = base_ref or "HEAD"

    for status, old_rel, new_rel in changed_py:
        rc_old, old_src_txt, _ = run_git(repo, ["show", f"{old_rev}:{_norm(old_rel)}"])
        old_sigs: dict[str, FuncInfo] = {}
        if rc_old == 0:
            old_an, _ = analyze_source(old_src_txt, old_rel)
            old_sigs = {f.qualname: f for f in (old_an.functions if old_an else [])}

        if status.startswith("D"):
            for qname, old_fn in old_sigs.items():
                callers = callers_index.get(old_fn.name, [])
                if callers:
                    deleted_with_callers.append({
                        "file": old_rel, "function": qname,
                        "callers_count": len(callers), "callers": callers,
                    })
            continue

        new_path = repo / new_rel
        if not new_path.exists():
            continue
        new_src = new_path.read_text(encoding="utf-8-sig")
        new_an, _ = analyze_source(new_src, new_rel)
        new_sigs = {f.qualname: f for f in (new_an.functions if new_an else [])}

        for qname, new_fn in new_sigs.items():
            old_fn = old_sigs.get(qname)
            if old_fn and old_fn.signature != new_fn.signature:
                callers = callers_index.get(new_fn.name, [])
                callers_in_diff = [c for c in callers if _norm(c.split(":")[0]) in changed_set]
                sig_changes.append({
                    "file": new_rel,
                    "function": qname,
                    "line": new_fn.start_line,
                    "old_signature": old_fn.signature,
                    "new_signature": new_fn.signature,
                    "callers_count": len(callers),
                    "callers_in_diff": callers_in_diff,
                    "callers_changed": bool(callers_in_diff),
                    "severity": "OK" if (callers_in_diff or not callers) else "CRITICAL",
                    "callers": callers,
                })

    return {
        "ok": True,
        "repo": str(repo),
        "changed_py_files": [new for _, _, new in changed_py],
        "signature_changes": sig_changes,
        "deleted_with_callers": deleted_with_callers,
    }


MD_REF_RE = re.compile(
    r"(SKILL_[A-Za-z0-9_.\-]+\.md|CULTURE_files\.md|AGENT_MAP\.md|AGENT_WORK_MAP\.md)"
)
MD_SKIP_DIRS = {"ИЗУЧЕНО", "archive"}


def md_graph(root: Path, target: str = "") -> dict[str, Any]:
    """Граф ссылок по Markdown: References / Referenced by / Orphans (SKILL_*.md без входящих ссылок)."""
    root = root.resolve()
    md_files: list[Path] = []
    for dirpath, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".") and d not in MD_SKIP_DIRS]
        for fname in sorted(files):
            if fname.endswith(".md"):
                md_files.append(Path(dirpath) / fname)

    nodes = {p.name: str(p.relative_to(root)) for p in md_files}
    references: dict[str, list[str]] = {}
    referenced_by: dict[str, set[str]] = {}
    for p in md_files:
        rel = str(p.relative_to(root))
        try:
            txt = p.read_text(encoding="utf-8-sig", errors="replace")
        except Exception:
            continue
        refs = sorted({r for r in MD_REF_RE.findall(txt) if r != p.name})
        if refs:
            references[rel] = refs
        for r in refs:
            referenced_by.setdefault(r, set()).add(rel)

    orphans = sorted(nodes[n] for n in nodes if n.startswith("SKILL_") and n not in referenced_by)
    filt = target.strip().lower()
    if filt:
        orphans = [o for o in orphans if filt in o.lower()]
    items = [
        {"file": rel, "references": refs}
        for rel, refs in sorted(references.items())
        if not filt or filt in rel.lower()
    ]
    return {
        "root": str(root),
        "md_files": len(md_files),
        "orphans": orphans,
        "referenced_by": {k: sorted(v) for k, v in sorted(referenced_by.items())},
        "items": items,
    }


def _pkg_module_key(rel: Path) -> tuple[str, bool]:
    parts = list(rel.parts)
    if parts and parts[-1] == "__init__.py":
        return (".".join(parts[:-1]) or "__root__", True)
    parts[-1] = parts[-1][:-3]
    return (".".join(parts), False)


def _pkg_top_names(tree: ast.Module) -> set[str]:
    names: set[str] = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    names.add(t.id)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.add(node.target.id)
    for node in _pkg_module_imports(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                names.add(a.asname or a.name.split(".")[0])
        else:
            for a in node.names:
                if a.name != "*":
                    names.add(a.asname or a.name)
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets):
            if isinstance(node.value, (ast.List, ast.Tuple)):
                names.update(e.value for e in node.value.elts
                             if isinstance(e, ast.Constant) and isinstance(e.value, str))
    return names


def _pkg_has_main_guard(tree: ast.Module) -> bool:
    for node in tree.body:
        if not isinstance(node, ast.If) or not isinstance(node.test, ast.Compare):
            continue
        left, cmps = node.test.left, node.test.comparators
        if (isinstance(left, ast.Name) and left.id == "__name__" and cmps
                and isinstance(cmps[0], ast.Constant) and cmps[0].value == "__main__"):
            return True
    return False


def _pkg_resolve(base: str, level: int, module: str) -> str:
    if not level:
        return module
    parts = base.split(".")
    if parts == ["__root__"]:
        parts = []
    for _ in range(level - 1):
        if parts:
            parts.pop()
    if module:
        parts.extend(module.split("."))
    return ".".join(parts)


def _pkg_module_imports(tree: ast.Module):
    """Импорты УРОВНЯ МОДУЛЯ (внутри функций/классов — ленивые, цикл не создают)."""
    stack: list[ast.AST] = list(tree.body)
    while stack:
        node = stack.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            yield node
        elif isinstance(node, (ast.If, ast.Try, ast.With, ast.For, ast.While)):
            stack.extend(node.body)
            stack.extend(getattr(node, "orelse", []) or [])
            for handler in getattr(node, "handlers", []) or []:
                stack.extend(handler.body)
            stack.extend(getattr(node, "finalbody", []) or [])


def _pkg_dead_funcs(mods: dict) -> list[dict]:
    """Публичные функции верхнего уровня (def foo, не `_foo`, не в `__all__`) без использований.

    Использованием считается вызов (Call) или Name-ссылка в Load (колбэк, список, Thread);
    присваивания (Store) — нет.
    """
    called: set[str] = set()
    referenced: set[str] = set()
    for info in mods.values():
        for node in ast.walk(info["tree"]):
            if isinstance(node, ast.Call):
                f = node.func
                if isinstance(f, ast.Name):
                    called.add(f.id)
                elif isinstance(f, ast.Attribute):
                    called.add(f.attr)
            elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                referenced.add(node.id)
    dead: list[dict] = []
    for info in mods.values():
        tree = info["tree"]
        exported: set[str] = set()
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(
                    isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets):
                if isinstance(node.value, (ast.List, ast.Tuple)):
                    exported |= {e.value for e in node.value.elts
                                 if isinstance(e, ast.Constant) and isinstance(e.value, str)}
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                nm = node.name
                if nm.startswith("_") or nm in exported or nm in called or nm in referenced:
                    continue
                dead.append({"file": info["file"], "line": node.lineno, "name": nm})
    return dead


_REPO_SKILLS = None


def _repo_skill_names():
    global _REPO_SKILLS
    if _REPO_SKILLS is None:
        try:
            _REPO_SKILLS = ({p.name for p in REPO_DIR.rglob("SKILL_*.md")}
                            if REPO_DIR.is_dir() else set())
        except OSError:
            _REPO_SKILLS = set()
    return _REPO_SKILLS


def _string_consts(tree):
    """Строковые ast.Constant без docstring'ов."""
    doc = set()
    for n in ast.walk(tree):
        if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            body = getattr(n, "body", None)
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
                    and isinstance(body[0].value.value, str):
                doc.add(id(body[0].value))
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in doc:
            yield n


def _live_ref_issues(mods: dict) -> list[dict]:
    """Живые ссылки на узлы дома: строки `AUDIT_PROGRAMM/`, `tools/`, `repo/` или
    `SKILL_*.md` (без шаблонов `<...>`/`*`) обязаны существовать на диске (advisory WARN)."""
    out: list[dict] = []
    bases = (("AUDIT_PROGRAMM/", TOOLS_DIR), ("tools/", AI_ROOT), ("repo/", AI_ROOT))
    for info in mods.values():
        for node in _string_consts(info["tree"]):
            s = node.value.strip()
            if not s or "\n" in s or any(ch in s for ch in "<>*{}%"):
                continue
            norm = s.replace("\\", "/")
            target = None
            for pref, base in bases:
                if norm.startswith(pref):
                    target = base / norm
                    break
            if target is not None:
                if not target.exists():
                    out.append({"file": info["file"], "line": node.lineno,
                                "literal": s, "why": "нет цели на диске"})
                continue
            if norm.startswith("SKILL_") and norm.endswith(".md") and "/" not in norm:
                if norm not in _repo_skill_names():
                    out.append({"file": info["file"], "line": node.lineno,
                                "literal": s, "why": "SKILL не найден в repo"})
    return out


def analyze_package(root: Path) -> dict[str, Any]:
    """--pkg-check: атрибуты `from X import Y`, циклы импортов, модули-сироты (READ-ONLY)."""
    files = iter_py_files(root)
    mods: dict[str, dict[str, Any]] = {}
    errors: list[dict[str, str]] = []
    for fpath in files:
        rel = fpath.relative_to(root)
        key, is_init = _pkg_module_key(rel)
        try:
            tree = ast.parse(fpath.read_text(encoding="utf-8-sig"), filename=str(rel))
        except Exception as exc:                     # noqa: BLE001 — ошибки собираем в отчёт
            errors.append({"file": str(rel), "error": str(exc)})
            continue
        mods[key] = {"file": str(rel), "tree": tree, "names": _pkg_top_names(tree),
                     "main": _pkg_has_main_guard(tree), "init": is_init,
                     "zone": classify_path(fpath), "deps": {}}
    missing: list[dict[str, Any]] = []
    for key, info in mods.items():
        for node in _pkg_module_imports(info["tree"]):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name in mods:
                        info["deps"][alias.name] = node.lineno
            elif isinstance(node, ast.ImportFrom):
                tgt = _pkg_resolve(key, node.level, node.module or "")
                if tgt not in mods:
                    continue
                info["deps"][tgt] = node.lineno
                for alias in node.names:
                    if alias.name == "*":
                        continue
                    if alias.name in mods[tgt]["names"] or (tgt + "." + alias.name) in mods:
                        continue
                    if "__getattr__" in mods[tgt]["names"]:
                        continue
                    missing.append({"file": info["file"], "line": node.lineno,
                                    "module": tgt, "name": alias.name,
                                    "zone": info["zone"]})
    cycles: list[list[str]] = []
    seen_cycles: set[tuple[str, ...]] = set()
    state: dict[str, int] = {k: 0 for k in mods}
    stack: list[str] = []

    def dfs(node: str) -> None:
        state[node] = 1
        stack.append(node)
        for dep in mods[node]["deps"]:
            if state.get(dep, 0) == 0:
                dfs(dep)
            elif state.get(dep) == 1 and dep in stack:
                cyc = stack[stack.index(dep):] + [dep]
                marker = tuple(sorted(set(cyc)))
                if marker not in seen_cycles:
                    seen_cycles.add(marker)
                    cycles.append(cyc)
        stack.pop()
        state[node] = 2

    for k in sorted(mods):
        if state[k] == 0:
            dfs(k)
    incoming: dict[str, int] = {k: 0 for k in mods}
    for info in mods.values():
        for dep in info["deps"]:
            incoming[dep] += 1
    orphans = sorted(info["file"] for k, info in mods.items()
                     if not info["init"] and k != "__root__" and not info["main"]
                     and incoming[k] == 0)
    znames = ("prod", "tests", "archive", "dev", "vendor", "temp")
    oset = set(orphans)
    zones = {
        "missing": {z: sum(1 for m in missing if m.get("zone") == z) for z in znames},
        "orphans": {z: sum(1 for info in mods.values() if info["file"] in oset
                           and info["zone"] == z)
                    for z in znames},
    }
    return {"root": str(root), "files_scanned": len(files),
            "modules": sorted(mods), "missing_attrs": missing,
            "cycles": cycles, "orphans": orphans, "zones": zones, "errors": errors,
            "dead_funcs": _pkg_dead_funcs(mods), "live_refs": _live_ref_issues(mods)}


# ---------- dead-vars: поток данных внутри функции (--dead-vars) ----------
# Фильтры согласованы с разведкой 25.12.2026 (см. plan §dead-vars):
# цели цикла/with/except/comprehension, распаковка, AugAssign, первый store параметра,
# defensive-init (WEAK), ветвление и loop-init исключаются; чтение в RHS/на той же
# строке (col_offset) снимает «мёртвость».
DV_SKIP_PARTS = {"_disabled", "backup", "__pycache__", "test", "tests", "work", "fixtures"}
DV_COMPOUNDS = tuple(c for c in (ast.If, ast.For, ast.AsyncFor, ast.While, ast.Try,
                                 ast.With, ast.AsyncWith,
                                 getattr(ast, "Match", ast.Pass)) if isinstance(c, type))
DV_SENTINEL_CALLS = {"set", "dict", "list", "tuple", "frozenset"}
DV_DYNAMIC = {"exec", "eval", "globals", "locals", "vars", "__import__"}


def _dv_skip(rel: Path) -> bool:
    if any(part.lower() in DV_SKIP_PARTS for part in rel.parts[:-1]):
        return True
    name = rel.name.lower()
    return name.startswith("test_") or name == "conftest.py"


def _dv_walk(node: ast.AST, path: list[ast.AST]):
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
        return
    yield node, path
    for child in ast.iter_child_nodes(node):
        yield from _dv_walk(child, path + [node])


def _dv_sentinel(value: ast.AST | None) -> bool:
    if value is None:
        return True
    if isinstance(value, ast.Constant):
        return value.value in (None, False, 0, "", b"")
    if isinstance(value, (ast.List, ast.Tuple, ast.Dict, ast.Set)):
        return not getattr(value, "elts", None) and not getattr(value, "keys", None)
    if isinstance(value, ast.Call):
        f = value.func
        name = f.id if isinstance(f, ast.Name) else (f.attr if isinstance(f, ast.Attribute) else "")
        return name in DV_SENTINEL_CALLS and not value.args
    return False


def _dv_store_meta(name_node: ast.Name, path: list[ast.AST], params: set[str]) -> dict[str, Any]:
    meta: dict[str, Any] = {"kind": "assign", "value": None, "compounds": 0,
                            "nearest": None, "deps": set()}
    for anc in reversed(path):
        if isinstance(anc, (ast.For, ast.AsyncFor)):
            if any(t is name_node for t in ast.walk(anc.target)):
                meta["kind"] = "loopvar"
                break
        if isinstance(anc, (ast.With, ast.AsyncWith)):
            for item in anc.items:
                if item.optional_vars is not None and any(
                        t is name_node for t in ast.walk(item.optional_vars)):
                    meta["kind"] = "withvar"
                    return meta
        if isinstance(anc, ast.ExceptHandler) and anc.name == name_node.id:
            meta["kind"] = "exc"
            break
        if isinstance(anc, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            meta["kind"] = "comp"
            break
        if isinstance(anc, ast.AugAssign) and any(t is name_node for t in ast.walk(anc.target)):
            meta["kind"] = "aug"
            break
        if isinstance(anc, ast.Assign):
            if isinstance(anc.targets[0], (ast.Tuple, ast.List)):
                meta["kind"] = "unpack"
            meta["value"] = anc.value
            break
        if isinstance(anc, ast.AnnAssign):
            meta["value"] = anc.value
            break
    if meta["kind"] == "assign" and name_node.id in params:
        meta["kind"] = "arg"
    meta["nearest"] = None
    for anc in reversed(path):
        if isinstance(anc, DV_COMPOUNDS):
            meta["compounds"] += 1
            if meta["nearest"] is None:
                meta["nearest"] = id(anc)
    meta["deps"] = set()
    if meta["value"] is not None:
        meta["deps"] = {n.id for n in ast.walk(meta["value"])
                        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
    return meta


def _dv_params(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> set[str]:
    a = fn.args
    names = {x.arg for x in list(a.posonlyargs) + list(a.args) + a.kwonlyargs}
    if a.vararg:
        names.add(a.vararg.arg)
    if a.kwarg:
        names.add(a.kwarg.arg)
    return names


def _dv_load_feeds(node: ast.Name, path: list[ast.AST]) -> bool:
    """Load стоит в RHS присваивания (питает другое вычисление) — ещё не сток.

    Сток = любое иное чтение (return/raise/yield, аргумент Call, вызов метода на
    объекте, мутация obj.attr/arr[i], условие, итерация) — консервативно и без
    привязки к именам: так значение реально используется.
    """
    for anc in reversed(path):
        if isinstance(anc, ast.Call):          # аргумент/callee вызова = потребление значения
            return False
        if isinstance(anc, ast.AugAssign):
            return any(sub is node for sub in ast.walk(anc.value))
        if isinstance(anc, (ast.Assign, ast.AnnAssign)):
            tgts = anc.targets if isinstance(anc, ast.Assign) else [anc.target]
            if any(isinstance(t, (ast.Attribute, ast.Subscript)) for t in tgts):
                return False                   # мутация obj.attr / arr[i] = сток
            return anc.value is not None and any(sub is node for sub in ast.walk(anc.value))
        if isinstance(anc, ast.stmt):
            return False
    return False


def _dv_has_dynamic(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    for stmt in fn.body:
        for node, _path in _dv_walk(stmt, [fn]):
            if isinstance(node, ast.Call):
                f = node.func
                name = f.id if isinstance(f, ast.Name) else (f.attr if isinstance(f, ast.Attribute) else "")
                if name in DV_DYNAMIC:
                    return True
    return False


def _dv_nested_loads(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> set[str]:
    """Имена, читаемые во вложенных def/lambda (замыкания): их значение живое."""
    names: set[str] = set()

    def scan(node: ast.AST) -> None:
        for sub in ast.iter_child_nodes(node):
            if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef,
                                ast.Lambda, ast.ClassDef)):
                for inner in ast.walk(sub):
                    if isinstance(inner, ast.Name) and isinstance(inner.ctx, ast.Load):
                        names.add(inner.id)
                continue
            scan(sub)

    for stmt in fn.body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef,
                             ast.Lambda, ast.ClassDef)):
            for inner in ast.walk(stmt):
                if isinstance(inner, ast.Name) and isinstance(inner.ctx, ast.Load):
                    names.add(inner.id)
        else:
            scan(stmt)
    return names


def _dv_analyze_function(fn: ast.FunctionDef | ast.AsyncFunctionDef,
                         rel: str) -> tuple[list[dict], list[dict], list[dict]]:
    params = _dv_params(fn)
    if _dv_has_dynamic(fn):                    # exec/eval/globals: статический поток недостоверен
        return [], [], []
    events: dict[str, list[tuple[str, int, int, dict]]] = {}
    for stmt in fn.body:
        for node, path in _dv_walk(stmt, [fn]):
            if not isinstance(node, ast.Name):
                continue
            if isinstance(node.ctx, ast.Store):
                events.setdefault(node.id, []).append(
                    ("S", node.lineno, node.col_offset, _dv_store_meta(node, path, params)))
            elif isinstance(node.ctx, ast.Load):
                events.setdefault(node.id, []).append(
                    ("L", node.lineno, node.col_offset,
                     {"sink": not _dv_load_feeds(node, path)}))
    dead: list[dict] = []
    chains: list[dict] = []
    bypassed: list[dict] = []
    loads = {n: [(ln, cl) for k, ln, cl, _ in s if k == "L"] for n, s in events.items()}
    first_arg = set()                          # параметр: только ПЕРВЫЙ store = нормализация аргумента
    for n, seq in events.items():
        stores_n = sorted((ln, cl) for k, ln, cl, _m in seq if k == "S")
        for k, ln, cl, m in seq:
            if k == "S" and m["kind"] == "arg" and stores_n and (ln, cl) == stores_n[0]:
                first_arg.add((n, ln, cl))
    for name, seq in events.items():
        seq.sort(key=lambda t: (t[1], t[2], 0 if t[0] == "S" else 1))
        for i, (kind, line, col, meta) in enumerate(seq[:-1]):
            if kind != "S":
                continue
            nxt, nline, _ncol, nmeta = seq[i + 1]
            if nxt != "S":
                continue
            if meta["kind"] in ("loopvar", "withvar", "exc", "comp", "unpack", "aug"):
                continue
            if meta["kind"] == "arg" and (name, line, col) in first_arg:
                continue
            if name.startswith("_"):
                continue                       # dummy-имя (_unused), не отчёт
            if meta["compounds"]:
                continue                       # ранний store в ветви: if/try/while
            if nmeta["kind"] in ("aug", "loopvar", "withvar", "exc", "comp", "unpack"):
                continue
            if nmeta["compounds"]:
                continue                       # перезапись глубже: loop-init/defensive
            if any((line < ln < nline) or (ln == nline and cl > col) for ln, cl in loads[name]):
                continue                       # чтение в RHS перезаписи / цепочка на строке
            if _dv_sentinel(meta["value"]):
                continue                       # WEAK: x = None; x = f()
            dead.append({"file": rel, "line": line, "func": fn.name, "name": name,
                         "overwrite_line": nline,
                         "pure": not isinstance(meta["value"], ast.Call)})
    # --- универсальный граф Def->Use (без привязки к именам) ---
    local_names = {n for n, s in events.items() if any(k == "S" for k, _l, _c, _m in s)}
    assigns: list[dict] = []
    for name, seq in events.items():
        for kind, line, col, meta in seq:
            if kind != "S":
                continue
            if meta["kind"] == "arg":
                if (name, line, col) in first_arg:
                    continue               # первое присваивание параметру — нормализация аргумента
            elif meta["kind"] != "assign":
                continue
            assigns.append({
                "name": name, "line": line, "col": col,
                "deps": meta["deps"] & local_names - {name},
                "inputs": meta["deps"] & (local_names | params) - {name},
                "value": meta["value"], "compounds": meta["compounds"],
                "nearest": meta["nearest"], "pure": not isinstance(meta["value"], ast.Call),
            })
    live_names = {n for n, s in events.items()
                  if any(k == "L" and m.get("sink") for k, _l, _c, m in s)}
    closure = _dv_nested_loads(fn)
    live_names |= closure
    edges: list[tuple[int, int, str, set[str]]] = []
    for n, seq in events.items():
        for kind, ln, cl, meta in seq:
            if kind == "S" and meta["kind"] != "arg":
                deps = meta["deps"] & set(events) - {n}
                if deps:
                    edges.append((ln, cl, n, deps))
    changed = True
    while changed:                             # значение живо, если питает живое вычисление
        changed = False
        for _ln, _cl, target, deps in edges:
            if target in live_names and not deps <= live_names:
                live_names |= deps
                changed = True

    def _def_live(d: dict) -> bool:
        pos = (d["line"], d["col"])
        if any(k == "L" and m.get("sink") and (ln, cl) > pos
               for k, ln, cl, m in events.get(d["name"], [])):
            return True
        return any(d["name"] in deps and target in live_names and (ln, cl) > pos
                   for ln, cl, target, deps in edges)

    for d in assigns:
        d["sink"] = _def_live(d)

    def _candidate(d: dict) -> bool:
        pos = (d["line"], d["col"])
        feeds_someone = any(k == "L" and (ln, cl) > pos
                            for k, ln, cl, _m in events.get(d["name"], []))
        return (bool(d["deps"]) and feeds_someone and not d["sink"]
                and d["compounds"] == 0 and d["name"] not in params
                and d["name"] not in closure and not d["name"].startswith("_"))

    for d in assigns:                          # Dead Chain: расчёт есть, до стока не дошёл
        if _candidate(d):
            chains.append({"file": rel, "line": d["line"], "func": fn.name,
                           "name": d["name"], "deps": sorted(d["deps"]),
                           "pure": d["pure"]})
    for late in assigns:                       # Bypassed: поздний расчёт не использован,
        if late["compounds"] or not late["pure"] or not late["inputs"]:
            continue                           # а наружу ушло раннее значение из тех же входов
        if late["name"] in closure or late["name"].startswith("_"):
            continue
        if any(k[0] == "L" and (k[1], k[2]) > (late["line"], late["col"])
               for k in events.get(late["name"], [])):
            continue
        for early in assigns:
            if early is late or early["compounds"] or early["nearest"] != late["nearest"]:
                continue
            if (early["line"], early["col"]) >= (late["line"], late["col"]):
                continue
            if not (late["inputs"] & (early["inputs"] | {early["name"]})):
                continue
            if not early["sink"]:
                continue                       # раннее тоже мертво — это Dead Chain
            bypassed.append({"file": rel, "func": fn.name, "late": late["name"],
                             "late_line": late["line"], "early": early["name"],
                             "early_line": early["line"]})
            break
    return dead, chains, bypassed


def analyze_dead_vars(root: Path) -> dict[str, Any]:
    base = root.parent if root.is_file() else root
    files = [p for p in iter_py_files(root) if not _dv_skip(p.relative_to(base))]
    dead: list[dict] = []
    chains: list[dict] = []
    bypassed: list[dict] = []
    errors: list[dict] = []
    for path in files:
        rel = str(path.relative_to(base)).replace("\\", "/")
        try:
            tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"), filename=rel)
        except (OSError, SyntaxError) as exc:
            errors.append({"file": rel, "error": str(exc)})
            continue
        for fn in ast.walk(tree):
            if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                d, c, b = _dv_analyze_function(fn, rel)
                dead.extend(d)
                chains.extend(c)
                bypassed.extend(b)
    return {"root": str(root), "files_scanned": len(files), "dead_stores": dead,
            "dead_chains": chains, "bypassed": bypassed, "errors": errors}


def main() -> int:
    fix_stdio()
    parser = argparse.ArgumentParser(description="AST-картограф и анализатор связей Python (READ-ONLY)")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--skeleton", type=Path, help="Путь к файлу или папке для снятия AST-скелета")
    mode.add_argument("--graph", type=Path, help="Корень проекта для построения графа Callers/Callees")
    mode.add_argument("--diff-check", type=Path, help="Корень git-репозитория для реверс-чека сигнатур")
    mode.add_argument("--md-graph", type=Path, help="Корень репозитория .md: References / Referenced by / Orphans")
    mode.add_argument("--pkg-check", type=Path, help="Пакет: from X import Y (атрибуты), циклы импортов, модули-сироты")
    mode.add_argument("--dead-vars", type=Path, help="Поток данных: dead store и застрявшие old_*/new_*")
    parser.add_argument("--strict", action="store_true",
                        help="--pkg-check/--dead-vars: находки считаются дефектом (RC1)")
    parser.add_argument("--dead-func", action="store_true",
                        help="Публичные top-level функции без вызовов (advisory; с --pkg-check/--graph)")
    parser.add_argument("--target", type=str, default="", help="Фильтр по имени файла или функции в --graph")
    parser.add_argument("--base", type=str, default="", help="Базовый коммит/ветка для --diff-check")
    parser.add_argument("--json", action="store_true", help="Вывод в формате JSON")
    parser.add_argument("--out", type=Path, default=None, help="Сохранить результат в файл")
    args = parser.parse_args()

    if args.skeleton:
        target = args.skeleton.resolve()
        if not target.exists():
            print(f"ERROR: path not found: {target}", file=sys.stderr)
            return 2
        base = target.parent if target.is_file() else target
        data = analyze_path(target, base)
        payload = {
            "files_scanned": data["files_scanned"],
            "functions": [asdict(f) for f in data["functions"]],
            "errors": data["errors"],
        }
        if args.json:
            text_out = json.dumps(payload, ensure_ascii=False, indent=2)
        else:
            lines = [f"# AST SKELETON: {target} (files={data['files_scanned']}, funcs={len(data['functions'])})"]
            cur_file = ""
            for fn in data["functions"]:
                if fn.file != cur_file:
                    cur_file = fn.file
                    lines.append(f"\n## {cur_file}")
                prefix = "async def" if fn.is_async else "def"
                decs = f" [{' '.join(fn.decorators)}]" if fn.decorators else ""
                lines.append(f"- L{fn.start_line}..{fn.end_line}: {prefix} {fn.qualname}{fn.signature}{decs}")
            text_out = "\n".join(lines)

    elif args.graph:
        root = args.graph.resolve()
        if not root.exists():
            print(f"ERROR: root not found: {root}", file=sys.stderr)
            return 2
        data = analyze_path(root, root)
        filt = args.target.strip().lower()
        funcs = [
            f for f in data["functions"]
            if not filt or filt in f.file.lower() or filt in f.qualname.lower()
        ]
        graph_items = []
        for fn in funcs:
            callers = data["callers_index"].get(fn.name, [])
            graph_items.append({
                "file": fn.file,
                "line": fn.start_line,
                "qualname": fn.qualname,
                "signature": fn.signature,
                "imports": data["imports"].get(fn.file, []),
                "callers_known": callers,
                "callees_known": sorted(set(fn.calls)),
                "dynamic_unknown": fn.dynamic_calls,
                "io_ops": fn.io_ops,
            })
        deadn = []
        if args.dead_func:
            for fn in data["functions"]:
                if "." in fn.qualname or fn.name.startswith("_"):
                    continue
                if not data["callers_index"].get(fn.name):
                    deadn.append((fn.file, fn.start_line, fn.name))
        if args.json:
            text_out = json.dumps({"root": str(root), "items": graph_items,
                                   "dead_funcs": [{"file": f, "line": l, "name": n}
                                                  for f, l, n in deadn],
                                   "errors": data["errors"]}, ensure_ascii=False, indent=2)
        else:
            lines = [f"# AST GRAPH: {root} (matched={len(graph_items)})"]
            for it in graph_items:
                lines.append(f"\n### [KNOWN] {it['file']}:{it['line']} {it['qualname']}{it['signature']}")
                if it.get("imports"):
                    lines.append(f"  - Imports: {', '.join(it['imports'][:15])}")
                lines.append(f"  - Callers ({len(it['callers_known'])}, [ПРИБЛИЗИТЕЛЬНО] по короткому имени): {', '.join(it['callers_known']) or 'none'}")
                lines.append(f"  - Callees: {', '.join(it['callees_known'][:15]) or 'none'}")
                if it["io_ops"]:
                    lines.append(f"  - I/O & SQL: {', '.join(it['io_ops'])}")
                if it["dynamic_unknown"]:
                    lines.append(f"  - [UNKNOWN] Dynamic: {', '.join(it['dynamic_unknown'])}")
            if args.dead_func:
                lines.append(f"\n## Публичные функции без вызовов (dead-func, advisory) ({len(deadn)})")
                for f_, l_, n_ in deadn:
                    lines.append(f"- {f_}:{l_}: {n_}()")
            text_out = "\n".join(lines)

    elif args.pkg_check:
        root = args.pkg_check.resolve()
        if not root.exists():
            print(f"ERROR: path not found: {root}", file=sys.stderr)
            return 2
        res = analyze_package(root)
        strict_bad = bool(res["orphans"]) if args.strict else False
        if res["files_scanned"] == 0:
            rc = 2
        elif res["missing_attrs"] or res["cycles"] or strict_bad:
            rc = 1
        else:
            rc = 0
        if args.json:
            text_out = json.dumps({**res, "strict": bool(args.strict), "rc": rc},
                                  ensure_ascii=False, indent=2)
        else:
            lines = [f"# PKG CHECK: {root} (files={res['files_scanned']}, modules={len(res['modules'])})"]
            lines.append(f"\n## Нет такого имени в импорте ({len(res['missing_attrs'])})")
            for m in res["missing_attrs"]:
                lines.append(f"- {m['file']}:{m['line']}: from {m['module']} import {m['name']} — имени нет")
            lines.append(f"\n## Циклы импортов ({len(res['cycles'])})")
            for c in res["cycles"]:
                lines.append("- " + " -> ".join(c))
            lines.append(f"\n## Модули-сироты ({len(res['orphans'])})" +
                         (" [strict]" if args.strict else " (info, в RC не входят)"))
            for o in res["orphans"]:
                lines.append(f"- {o}")
            if args.dead_func:
                df = res["dead_funcs"]
                lines.append(f"\n## Публичные функции без вызовов (dead-func, advisory) ({len(df)})")
                for d in df:
                    lines.append(f"- {d['file']}:{d['line']}: {d['name']}()")
            lr = res.get("live_refs") or []
            lines.append(f"\n## WARN: живые ссылки на узлы дома не найдены (advisory) ({len(lr)})")
            for r in lr:
                lines.append(f"- WARN {r['file']}:{r['line']}: {r['literal']} — {r['why']}")
            z = res["zones"]
            lines.append("\n## ЗОНЫ")
            lines.append("- нет-имена: " + " ".join("%s=%d" % (k, v) for k, v in z["missing"].items()))
            lines.append("- сироты: " + " ".join("%s=%d" % (k, v) for k, v in z["orphans"].items()))
            if res["errors"]:
                lines.append(f"\n## Ошибки разбора ({len(res['errors'])})")
                for e in res["errors"]:
                    lines.append(f"- {e['file']}: {e['error']}")
            text_out = "\n".join(lines)
        if args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(text_out + "\n", encoding="utf-8")
        print(text_out)
        return rc

    elif args.dead_vars:
        root = args.dead_vars.resolve()
        if not root.exists():
            print(f"ERROR: path not found: {root}", file=sys.stderr)
            return 2
        res = analyze_dead_vars(root)
        bad = res["dead_stores"] or res["dead_chains"] or res["bypassed"]
        rc = 2 if res["files_scanned"] == 0 else (1 if (args.strict and bad) else 0)
        if args.json:
            text_out = json.dumps({**res, "strict": bool(args.strict), "rc": rc},
                                  ensure_ascii=False, indent=2)
        else:
            lines = [f"# DEAD VARS: {root} (files={res['files_scanned']}, "
                     f"dead={len(res['dead_stores'])}, chains={len(res['dead_chains'])}, "
                     f"bypassed={len(res['bypassed'])})"]
            lines.append(f"\n## Мёртвые записи (dominated overwrite) ({len(res['dead_stores'])})"
                         + (" [strict]" if args.strict else " (info, в RC не входят)"))
            for d in res["dead_stores"]:
                kind = "pure" if d["pure"] else "redundant-compute"
                lines.append(f"- {d['file']}:{d['line']}: DEAD {d['func']}() {d['name']}"
                             f" -> перезапись в {d['overwrite_line']} [{kind}]")
            lines.append(f"\n## Тупиковые цепочки (dead chain) ({len(res['dead_chains'])})")
            for c in res["dead_chains"]:
                src = ", ".join(c["deps"]) or "?"
                lines.append(f"- {c['file']}:{c['line']}: DEADCHAIN {c['func']}() "
                             f"{c['name']} <- [{src}] не доходит до стока")
            lines.append(f"\n## Обход свежего расчёта (bypassed) ({len(res['bypassed'])})")
            for b in res["bypassed"]:
                lines.append(f"- {b['file']}:{b['late_line']}: BYPASSED {b['func']}() "
                             f"{b['late']} посчитан позже {b['early']} "
                             f"({b['early_line']}) и не использован, наружу ушло {b['early']}")
            if res["errors"]:
                lines.append(f"\n## Ошибки разбора ({len(res['errors'])})")
                for e in res["errors"]:
                    lines.append(f"- {e['file']}: {e['error']}")
            text_out = "\n".join(lines)
        if args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(text_out + "\n", encoding="utf-8")
        print(text_out)
        return rc

    elif args.md_graph:
        root = args.md_graph.resolve()
        if not root.exists():
            print(f"ERROR: root not found: {root}", file=sys.stderr)
            return 2
        data = md_graph(root, args.target)
        if args.json:
            text_out = json.dumps(data, ensure_ascii=False, indent=2)
        else:
            lines = [f"# MD GRAPH: {root} (md_files={data['md_files']}, orphans={len(data['orphans'])})"]
            lines.append(f"\n## Orphans ({len(data['orphans'])})")
            for o in data["orphans"]:
                lines.append(f"- {o}")
            lines.append(f"\n## References ({len(data['items'])})")
            for it in data["items"]:
                lines.append(f"\n- {it['file']}")
                for r in it["references"]:
                    lines.append(f"    -> {r}")
            text_out = "\n".join(lines)

    else:
        repo = args.diff_check.resolve()
        if not repo.exists():
            print(f"ERROR: repo not found: {repo}", file=sys.stderr)
            return 2
        res = diff_check(repo, args.base or None)
        if args.json:
            text_out = json.dumps(res, ensure_ascii=False, indent=2)
        else:
            if not res.get("ok"):
                print(f"ERROR: {res.get('error')}", file=sys.stderr)
                return 2
            lines = [f"# AST DIFF-CHECK: {repo} (changed_py={len(res['changed_py_files'])})"]
            if not res["signature_changes"] and not res.get("deleted_with_callers"):
                lines.append("Сигнатуры изменённых функций не менялись.")
            for sc in res["signature_changes"]:
                sev = sc.get("severity", "?")
                verdict = "CRITICAL: смена сигнатуры, Callers не обновлены" if sev == "CRITICAL" else "OK: Callers обновлены/нет"
                lines.append(
                    f"\n- [{sev}] {sc['file']}:{sc['line']} {sc['function']} — {verdict}\n"
                    f"  Было:  {sc['old_signature']}\n"
                    f"  Стало: {sc['new_signature']}\n"
                    f"  Callers ({sc['callers_count']}), в diff: {len(sc.get('callers_in_diff', []))} — {', '.join(sc['callers']) or 'none'}"
                )
            for dd in res.get("deleted_with_callers", []):
                lines.append(
                    f"\n- [CRITICAL] УДАЛЕНА {dd['file']} {dd['function']} — живые Callers ({dd['callers_count']}): {', '.join(dd['callers'])}"
                )
            text_out = "\n".join(lines)

    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text_out + "\n", encoding="utf-8")
    print(text_out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
