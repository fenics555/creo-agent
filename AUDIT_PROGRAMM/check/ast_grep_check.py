#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ast_grep_check.py — обёртка над ast-grep (правило write_without_apply, Батч 2, B2).

Гейт `ast_grep` в run_all_gates.py (--full, legacy). Правило ловит api_call(...) /
prog_bridge_call(...) write-команд без "apply": true (канон дома, Эталон V3 §5).
Если ast-grep-cli не установлен на чужом ПК — graceful skip (RC 0 + «SKIP»).
Коды возврата (стандарт дома): 0 — чисто/пропуск; 1 — есть находки; 2 — ошибка вызова.
Ничего в доме не правит: только читает цель.
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from _paths import CHECK_DIR, TOOLS_DIR, fix_stdio

fix_stdio()                                        # UTF-8 stdout/stderr (единый дом, без silent except)

AUDIT_DIR = CHECK_DIR.parent
RULE_FILE = AUDIT_DIR / "ast_grep" / "rules" / "write_without_apply.yml"
FIND_RX = re.compile(r"^(\S+\.py):(\d+):(\d+): warning\[write-without-apply\]")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Обёртка ast-grep для AUDIT_PROGRAMM (READ-ONLY)")
    ap.add_argument("path", nargs="?", default=str(TOOLS_DIR),
                    help="Целевой путь (по умолчанию D:\\AI\\tools)")
    ap.add_argument("--rule", default=str(RULE_FILE), help="YAML-правило ast-grep")
    args = ap.parse_args(argv)

    exe = shutil.which("ast-grep")
    if not exe:
        print("SKIP: ast-grep не установлен (pip install ast-grep-cli) — graceful skip")
        return 0
    rule = Path(args.rule).resolve()
    if not rule.exists():
        print(f"НЕТ правила: {rule}", file=sys.stderr)
        return 2
    target = Path(args.path).resolve()
    if not target.exists():
        print(f"НЕТ цели: {target}", file=sys.stderr)
        return 2

    cmd = [exe, "scan", "--rule", str(rule), str(target),
           "--report-style", "short", "--color", "never"]
    try:                                         # cwd=TOOLS: пути находок стабильны (как у ruff)
        proc = subprocess.run(cmd, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=120,
                              cwd=str(TOOLS_DIR))
    except FileNotFoundError:
        print(f"не удалось запустить {exe}", file=sys.stderr)
        return 2
    except subprocess.TimeoutExpired:
        print("ast-grep: ТАЙМАУТ 120 с", file=sys.stderr)
        return 2

    out = (proc.stdout or "") + (proc.stderr or "")
    if out.strip():
        print(out.rstrip())

    if proc.returncode != 0:
        print(f"AST-GREP: ошибка запуска rc={proc.returncode}", file=sys.stderr)
        return 2

    findings = [ln.strip() for ln in out.splitlines() if FIND_RX.search(ln.strip())]
    if findings:
        print(f"AST-GREP: ЕСТЬ НАХОДКИ ({len(findings)}) ({target})")
        return 1
    print(f"AST-GREP: ЧИСТО ({target})")
    return 0


if __name__ == "__main__":
    _t0 = time.time()
    _rc = main()
    print("TIME ast_grep_check %.2fs" % (time.time() - _t0), file=sys.stderr)
    raise SystemExit(_rc)
