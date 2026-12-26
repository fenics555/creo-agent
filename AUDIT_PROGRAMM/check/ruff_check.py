#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ruff_check.py — лёгкая обёртка над portable ruff.exe (AUDIT_PROGRAMM\\ruff).

Прогон: python ruff_check.py [<целевой путь>]
По умолчанию проверяет D:\\AI\\tools\\AUDIT_PROGRAMM\\check.
Коды возврата (стандарт дома): 0 — чисто (PASS); 1 — есть нарушения (FAIL); 2 — нечего проверять / ошибка.
Ничего в доме не правит: только читает цель.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

from _paths import CHECK_DIR

try:                                             # cp1251-консоль не должна ронять вывод (↓ и пр.)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:                                # noqa: BLE001, S110
    pass

AUDIT_DIR = CHECK_DIR.parent
TOOLS_DIR = AUDIT_DIR.parent          # cwd ruff: пути находок стабильны (TOOLS-относительные)
RUFF_DIR = AUDIT_DIR / "ruff"
RUFF_EXE = RUFF_DIR / "ruff.exe"
RUFF_CFG = RUFF_DIR / "ruff.toml"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Обёртка ruff check для AUDIT_PROGRAMM (READ-ONLY)")
    ap.add_argument("path", nargs="?", default=str(CHECK_DIR), help="Целевой путь (по умолчанию AUDIT_PROGRAMM\\check)")
    ap.add_argument("--select", default="", help="Правила ruff (замещает набор ruff.toml; напр. F841,ARG001)")
    ap.add_argument("--exclude", action="append", default=[],
                    help="ДОП. исключения к exclude из ruff.toml (можно повторять)")
    args = ap.parse_args(argv)

    if not RUFF_EXE.exists():
        print(f"НЕТ ruff.exe: {RUFF_EXE} (скачать portable-релиз)", file=sys.stderr)
        return 2
    if not RUFF_CFG.exists():
        print(f"НЕТ конфига: {RUFF_CFG}", file=sys.stderr)
        return 2

    target = Path(args.path).resolve()
    if not target.exists():
        print(f"НЕТ цели: {target}", file=sys.stderr)
        return 2

    cmd = [str(RUFF_EXE), "check", "--config", str(RUFF_CFG),
           "--output-format", "concise"]
    for ex in args.exclude:
        cmd += ["--extend-exclude", ex]
    if args.select.strip():
        cmd += ["--select", args.select.strip()]
    cmd.append(str(target))
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=120,
                              cwd=str(TOOLS_DIR))
    except FileNotFoundError:
        print(f"не удалось запустить {RUFF_EXE}", file=sys.stderr)
        return 2
    except subprocess.TimeoutExpired:
        print("ruff: ТАЙМАУТ 120 с", file=sys.stderr)
        return 2

    out = (proc.stdout or "") + (proc.stderr or "")
    if out.strip():
        print(out.rstrip())

    if proc.returncode == 0:
        print(f"RUFF: ЧИСТО ({target})")
        return 0
    if proc.returncode == 1:
        print(f"RUFF: ЕСТЬ НАРУШЕНИЯ ({target})")
        return 1
    print(f"RUFF: ошибка запуска rc={proc.returncode}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    _t0 = time.time()
    _rc = main()
    print("TIME ruff_check %.2fs" % (time.time() - _t0), file=sys.stderr)
    raise SystemExit(_rc)
