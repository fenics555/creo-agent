#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""arch_layers_check.py — обёртка над import-linter (чистота слоёв Hexagonal, Эталон V3 §1).

Гейт `arch_layers` в run_all_gates.py (--full, legacy). Конфиг — `.importlinter`
в корне AUDIT_PROGRAMM: контракт engine_purity — ядро plm_reader.engine не импортирует
адаптеры/gui/web. Дом — не pip-пакет: root_package выбран по факту (plm_reader —
единственной import-пакет с engine.py; agent — не пакет, нет __init__.py).
Если import-linter не установлен на чужом ПК — graceful skip (RC 0 + «SKIP»).
Коды возврата (стандарт дома): 0 — чисто/пропуск; 1 — контракт нарушен; 2 — ошибка вызова.
Ничего в доме не правит: только читает цель.
"""
from __future__ import annotations

import argparse
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from _paths import CHECK_DIR, TOOLS_DIR, fix_stdio

fix_stdio()                                        # UTF-8 stdout/stderr (единый дом, без silent except)

AUDIT_DIR = CHECK_DIR.parent
CONFIG = AUDIT_DIR / ".importlinter"
CONTRACT_ID = "engine_purity"
VIOL_RX = re.compile(r"^\s*-\s+(\S+) -> (\S+)(?:\s+\(l\.(\d+)\))?")


def _module_path(mod: str) -> str:
    """Модуль graph -> домашний путь находки (plm_reader.engine -> plm_reader/engine.py)."""
    return mod.replace(".", "/") + ".py"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Обёртка import-linter для AUDIT_PROGRAMM (READ-ONLY)")
    ap.add_argument("config", nargs="?", default=str(CONFIG),
                    help="Конфиг контрактов (по умолчанию AUDIT_PROGRAMM\\.importlinter)")
    args = ap.parse_args(argv)

    if importlib.util.find_spec("importlinter") is None:
        print("SKIP: import-linter не установлен (pip install import-linter) — graceful skip")
        return 0
    exe = shutil.which("lint-imports")
    if not exe:
        print("SKIP: console-script lint-imports не найден на PATH — graceful skip")
        return 0

    cfg = Path(args.config).resolve()
    if not cfg.exists():
        print(f"НЕТ конфига: {cfg}", file=sys.stderr)
        return 2

    env = os.environ.copy()
    env["PYTHONPATH"] = str(TOOLS_DIR)           # корень дома: plm_reader резолвится от tools
    env["PYTHONUTF8"] = "1"
    try:                                         # cwd=TOOLS: root_package резолвится по факту дома
        proc = subprocess.run([exe, "--no-logo", "--no-cache", str(cfg)], capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=120,
                              cwd=str(TOOLS_DIR), env=env)
    except FileNotFoundError:
        print(f"не удалось запустить {exe}", file=sys.stderr)
        return 2
    except subprocess.TimeoutExpired:
        print("import-linter: ТАЙМАУТ 120 с", file=sys.stderr)
        return 2

    out = (proc.stdout or "") + (proc.stderr or "")
    if out.strip():
        print(out.rstrip())

    if proc.returncode == 0:
        print(f"IMPORT-LINTER: ЧИСТО (контракт {CONTRACT_ID} KEPT)")
        return 0
    if proc.returncode == 1:
        # находки — в формате дома (.py:<строка>), иначе baseline их не видит
        viol: list[re.Match[str]] = []
        for ln in out.splitlines():
            s = ln.strip()
            if not s:
                continue
            m = VIOL_RX.match(s)
            if m:
                viol.append(m)
        for m in viol:
            line_no = m.group(3) or "0"
            print(f"{_module_path(m.group(1))}:{line_no}:0: [import_linter] {m.group(1)} -> {m.group(2)}")
        print(f"IMPORT-LINTER: КОНТРАКТ НАРУШЕН ({len(viol)} связей) ({cfg.name})")
        return 1
    print(f"IMPORT-LINTER: ошибка запуска rc={proc.returncode}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    _t0 = time.time()
    _rc = main()
    print("TIME arch_layers_check %.2fs" % (time.time() - _t0), file=sys.stderr)
    raise SystemExit(_rc)
