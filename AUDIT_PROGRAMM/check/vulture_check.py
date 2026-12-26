#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""vulture_check.py — обёртка над vulture (мёртвый код: переменные/импорты/атрибуты).

Гейт `vulture` в run_all_gates.py (--full, legacy). Если vulture не установлен
на чужом ПК — graceful skip (RC 0 + «SKIP»), прогон не валится.
Коды возврата (стандарт дома): 0 — чисто/пропуск; 1 — есть находки; 2 — ошибка вызова.
Ничего не правит: только читает цель.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

from _paths import CHECK_DIR

try:                                             # cp1251-консоль не должна ронять вывод
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:                                # noqa: BLE001, S110
    pass

AUDIT_DIR = CHECK_DIR.parent
TOOLS_DIR = AUDIT_DIR.parent
MIN_CONFIDENCE = 80
EXCLUDES = ("*/data/backup/*,*/TEST/*,*/tests/*,*/_disabled/*,*/backup/*,*/work/*,"
            "*/__pycache__/*,*/_trash_*/*,*/ruff/*")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Обёртка vulture для AUDIT_PROGRAMM (READ-ONLY)")
    ap.add_argument("path", nargs="?", default=str(AUDIT_DIR),
                    help="Целевой путь (по умолчанию AUDIT_PROGRAMM)")
    ap.add_argument("--min-confidence", type=int, default=MIN_CONFIDENCE,
                    help="Порог уверенности vulture (80/90)")
    args = ap.parse_args(argv)

    try:
        probe = subprocess.run([sys.executable, "-m", "vulture", "--version"],
                               capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as exc:
        print("SKIP: vulture недоступен (%s) — graceful skip" % exc)
        return 0
    if probe.returncode != 0:
        print("SKIP: vulture не установлен — graceful skip (pip install vulture)")
        return 0

    target = Path(args.path).resolve()
    if not target.exists():
        print(f"НЕТ цели: {target}", file=sys.stderr)
        return 2

    cmd = [sys.executable, "-m", "vulture", str(target),
           "--min-confidence", str(args.min_confidence), "--exclude", EXCLUDES]
    try:                                         # cwd=TOOLS: пути находок стабильны (как у ruff)
        proc = subprocess.run(cmd, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=300,
                              cwd=str(TOOLS_DIR))
    except (OSError, subprocess.TimeoutExpired) as exc:
        print("vulture: не запустился (%s)" % exc, file=sys.stderr)
        return 2

    out = (proc.stdout or "") + (proc.stderr or "")
    if out.strip():
        print(out.rstrip())

    if proc.returncode == 0:
        print(f"VULTURE: ЧИСТО ({target})")
        return 0
    if proc.returncode == 3:                     # 3 — найдены мёртвые объекты
        print(f"VULTURE: ЕСТЬ НАХОДКИ ({target})")
        return 1
    print("VULTURE: ошибка запуска rc=%d" % proc.returncode, file=sys.stderr)
    return 2


if __name__ == "__main__":
    _t0 = time.time()
    _rc = main()
    print("TIME vulture_check %.2fs" % (time.time() - _t0), file=sys.stderr)
    raise SystemExit(_rc)
