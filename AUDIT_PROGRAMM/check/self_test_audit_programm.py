#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""self_test_audit_programm.py — единый тест-раннер чекеров AUDIT_PROGRAMM (mutation-тесты).

В изолированной песочнице (URN_DIR/selftest_audit) гоняет позитивные (чистый макет -> ожидаемый RC)
и негативные (сломанный макет -> RC1/RC2) сценарии по ключевым чекерам дома. Для skills/culture/bridge
(нет произвольного target) — «smoke» на реальном доме (ожидается RC0).

CLI: python self_test_audit_programm.py
Коды возврата: 0 — все тесты PASS; 1 — есть FAIL; 2 — не удалось создать песочницу.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

from _paths import CHECK_DIR, URN_DIR

SANDBOX = URN_DIR / "selftest_audit"

GOOD = textwrap.dedent('''\
    def log(m):
        pass

    def f():
        try:
            x = 1
        except Exception as e:
            log(e)
        return x
    ''')

SILENT = textwrap.dedent('''\
    def f():
        try:
            x = 1
        except Exception:
            pass
        return 0
    ''')

ZWRITE = textwrap.dedent('''\
    def save():
        open(r"Z:\\PTC\\x.txt", "w").write("x")
    ''')

RUF_OK = "def f():\n    return 1\n"
RUF_BAD = "def f():\n    return undefined_name\n"


def _write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def build_sandbox():
    if SANDBOX.exists():
        shutil.rmtree(SANDBOX, ignore_errors=True)
    SANDBOX.mkdir(parents=True, exist_ok=True)
    _write(SANDBOX / "silent_clean" / "good.py", GOOD)
    _write(SANDBOX / "silent_bad" / "bad.py", SILENT)
    _write(SANDBOX / "z_clean" / "zc.py", "def g():\n    return open(r'D:/tmp/x.txt', 'w')\n")
    _write(SANDBOX / "z_bad" / "zb.py", ZWRITE)
    _write(SANDBOX / "ruff_clean.py", RUF_OK)
    _write(SANDBOX / "ruff_bad.py", RUF_BAD)
    _write(SANDBOX / "pkg_ok" / "a.py", "X = 1\n")
    _write(SANDBOX / "pkg_ok" / "b.py", "from a import X\n")
    _write(SANDBOX / "pkg_bad_attr" / "a.py", "X = 1\n")
    _write(SANDBOX / "pkg_bad_attr" / "b.py", "from a import Nope\n")
    _write(SANDBOX / "pkg_cycle" / "a.py", "import b\n")
    _write(SANDBOX / "pkg_cycle" / "b.py", "import a\n")
    _write(SANDBOX / "pkg_orphan" / "solo.py", "ONLY = 1\n")
    (SANDBOX / "gates_empty").mkdir(parents=True, exist_ok=True)


def run(argv):
    proc = subprocess.run([sys.executable, "-X", "utf8", *argv],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    return proc.returncode


def main() -> int:
    try:
        build_sandbox()
    except OSError as e:
        print("не удалось создать песочницу: %s" % e, file=sys.stderr)
        return 2

    C = CHECK_DIR
    AST = C.parent / "index" / "ast_code_map.py"
    sb = SANDBOX
    missing = sb / "no_such_path"

    cases = [
        # (имя, путь_чекера, argv, ожидаемый_rc)
        ("silent clean",  C / "silent_home_log_check.py", [str(sb / "silent_clean")], 0),
        ("silent bad",    C / "silent_home_log_check.py", [str(sb / "silent_bad")], 1),
        ("z_guard clean", C / "z_guard_check.py", [str(sb / "z_clean")], 0),
        ("z_guard bad",   C / "z_guard_check.py", [str(sb / "z_bad")], 1),
        ("ast skeleton ok", AST, ["--skeleton", str(sb / "ruff_clean.py")], 0),
        ("ast skeleton missing", AST, ["--skeleton", str(missing)], 2),
        ("ast graph ok",  AST, ["--graph", str(sb / "silent_clean")], 0),
        ("ast pkg ok", AST, ["--pkg-check", str(sb / "pkg_ok")], 0),
        ("ast pkg missing attr", AST, ["--pkg-check", str(sb / "pkg_bad_attr")], 1),
        ("ast pkg cycle", AST, ["--pkg-check", str(sb / "pkg_cycle")], 1),
        ("ast pkg orphan info", AST, ["--pkg-check", str(sb / "pkg_orphan")], 0),
        ("ast pkg orphan strict", AST, ["--pkg-check", str(sb / "pkg_orphan"), "--strict"], 1),
        ("ast pkg missing path", AST, ["--pkg-check", str(sb / "no_such_path")], 2),
        ("gates canary ok", C / "run_all_gates.py", ["--canary-only"], 0),
        ("gates canary broken", C / "run_all_gates.py",
         ["--canary-only", "--canary-dir", str(sb / "gates_empty")], 1),
        ("ruff clean",    C / "ruff_check.py", [str(sb / "ruff_clean.py")], 0),
        ("ruff bad",      C / "ruff_check.py", [str(sb / "ruff_bad.py")], 1),
        ("portable missing", C / "portable_check.py", [str(missing)], 2),
        ("skills smoke",  C / "skills_check.py", [], 0),
        ("culture smoke", C / "culture_check.py", [], 0),
        ("bridge smoke",  C / "bridge_check.py", [], 0),
    ]

    rows = []
    fail = 0
    for name, chk, args, exp in cases:
        if not Path(chk).exists():
            rows.append((name, exp, "MISSING", False))
            fail += 1
            continue
        got = run([str(chk), *args])
        ok = (got == exp)
        if not ok:
            fail += 1
        rows.append((name, exp, got, ok))

    print("%-24s %-8s %-6s %s" % ("ТЕСТ", "ОЖИД.", "ПОЛУЧ.", "ИТОГ"))
    print("-" * 52)
    for name, exp, got, ok in rows:
        print("%-24s %-8s %-6s %s" % (name, exp, got, "PASS" if ok else "FAIL"))
    print("-" * 52)
    print("ИТОГО: %d/%d PASS" % (len(rows) - fail, len(rows)))
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
