#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""type_complexity_check.py — типы (mypy) + критическая сложность (radon) для AUDIT_PROGRAMM.

Гейт `type_complexity` в run_all_gates.py (--full, legacy + baseline).
Graceful skip: если mypy/radon не установлены (чужой ПК) — RC 0 + «SKIP».
Коды возврата (стандарт дома): 0 — чисто/пропуск; 1 — есть находки; 2 — ошибка вызова.
Ничего не правит: только читает цели (check\\ и index\\).

Примечание: `--explicit-package-bases` обязателен — в index\\ есть одноимённые модули
(`gui.py` в navigator\\ и skills_index\\), без него mypy падает с duplicate module.
"""
from __future__ import annotations

import json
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
TARGETS = (str(CHECK_DIR), str(AUDIT_DIR / "index"))
MYPY_ARGS = ("--ignore-missing-imports", "--disable-error-code=var-annotated",
             "--explicit-package-bases", "--check-untyped-defs")
RADON_RANK = "F"


def _probe(module: str) -> bool:
    try:
        p = subprocess.run([sys.executable, "-m", module, "--version"],
                           capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return p.returncode == 0


def _rel(p: str) -> str:
    """Путь radon -> TOOLS-относительный (как у ruff/vulture: стабилен между машинами)."""
    try:
        return Path(p).resolve().relative_to(TOOLS_DIR).as_posix()
    except (ValueError, OSError):
        return Path(p).as_posix()


def _mypy_findings() -> tuple[int, list[str]]:
    try:
        m = subprocess.run([sys.executable, "-m", "mypy", *MYPY_ARGS, *TARGETS],
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=600, cwd=str(TOOLS_DIR))
    except (OSError, subprocess.TimeoutExpired) as exc:
        print("mypy: не запустился (%s)" % exc, file=sys.stderr)
        return 2, []
    if m.returncode not in (0, 1):
        sys.stderr.write((m.stderr or "").strip() + "\n")
        return 2, []
    lines = [ln for ln in ((m.stdout or "") + (m.stderr or "")).splitlines()
             if ": error: " in ln]
    for ln in lines:
        print(ln)
    return 0, lines


def _radon_findings() -> tuple[int, list[str]]:
    try:
        r = subprocess.run([sys.executable, "-m", "radon", "cc", "-j", "-n", RADON_RANK, *TARGETS],
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=300, cwd=str(TOOLS_DIR))
    except (OSError, subprocess.TimeoutExpired) as exc:
        print("radon: не запустился (%s)" % exc, file=sys.stderr)
        return 2, []
    if r.returncode != 0:
        sys.stderr.write((r.stderr or "").strip() + "\n")
        return 2, []
    try:
        data = json.loads(r.stdout or "{}")
    except json.JSONDecodeError as exc:
        print("radon: JSON не разобран (%s)" % exc, file=sys.stderr)
        return 2, []
    lines = []
    for fname, blocks in data.items():
        for b in blocks or []:
            if str(b.get("rank") or "") != RADON_RANK:
                continue
            lines.append("%s:%s: radon F %s (CC %s)"
                         % (_rel(fname), b.get("lineno", 0), b.get("name", "?"),
                            b.get("complexity", "?")))
    for ln in lines:
        print(ln)
    return 0, lines


def main() -> int:
    missing = [m for m in ("mypy", "radon") if not _probe(m)]
    if missing:
        print("SKIP: %s не установлен(ы) — graceful skip (pip install %s)"
              % (", ".join(missing), " ".join(missing)))
        return 0

    rc_m, mypy_lines = _mypy_findings()
    if rc_m == 2:
        return 2
    rc_r, radon_lines = _radon_findings()
    if rc_r == 2:
        return 2

    print("MYPY: ошибок %d (var-annotated отключён)" % len(mypy_lines))
    print("RADON: функций ранга %s — %d" % (RADON_RANK, len(radon_lines)))
    if mypy_lines or radon_lines:
        print("TYPE_COMPLEXITY: ЕСТЬ НАХОДКИ")
        return 1
    print("TYPE_COMPLEXITY: ЧИСТО")
    return 0


if __name__ == "__main__":
    _t0 = time.time()
    _rc = main()
    print("TIME type_complexity_check %.2fs" % (time.time() - _t0), file=sys.stderr)
    raise SystemExit(_rc)
