#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""program_smoke.py — smoke всех программ класса Р: `python <engine> --help` (READ-ONLY).

Для каждого `tool.json` с `class == "Р"` (и `.py`-движком) запускает
`python -X utf8 <engine> --help` с `timeout=5 с` в каталоге программы.
Провал: RC вне (0, 1, 2) или `Traceback` в выводе. `.bat`-движки пропускаются.
CLI: python program_smoke.py [--root DIR] [--timeout 5] [--json]
RC: 0 — все ок; 1 — есть провалы; 2 — программ класса Р не найдено.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from _paths import TOOLS_DIR

try:      # cp1251-консоль не должна ронять вывод с эмодзи
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:                                # noqa: BLE001, S110
    pass

CREATE = getattr(subprocess, "CREATE_NO_WINDOW", 0)
SKIP = ("__pycache__", "_legacy", "_disabled", "_trash", "node_modules", ".venv")


def _iter_manifests(root):
    for tj in sorted(Path(root).rglob("tool.json")):
        if any(p in SKIP or p.lower().startswith("backup") for p in tj.parts):
            continue
        try:
            m = json.loads(tj.read_text(encoding="utf-8-sig"))
        except Exception:                        # noqa: BLE001
            continue
        if isinstance(m, dict) and str(m.get("class") or "").upper() in ("Р", "P", "R"):
            yield tj.parent, m


def run_one(prog_dir, man, timeout):
    pid = str(man.get("id") or prog_dir.name)
    eng = str(man.get("engine") or "")
    if not eng:
        return pid, "FAIL", "нет engine в tool.json"
    ep = (prog_dir / eng).resolve()
    if ep.suffix.lower() != ".py":
        return pid, "SKIP", "engine не .py (%s)" % eng
    if not ep.is_file():
        return pid, "FAIL", "движок не найден: %s" % eng
    try:
        p = subprocess.run([sys.executable, "-X", "utf8", str(ep), "--help"],
                           cwd=str(prog_dir), capture_output=True, text=True,
                           encoding="utf-8", errors="replace",
                           creationflags=CREATE, timeout=timeout)
    except subprocess.TimeoutExpired:
        return pid, "FAIL", "таймаут %d с (--help повис)" % timeout
    except OSError as e:
        return pid, "FAIL", "не запускается: %s" % e
    out = (p.stdout or "") + "\n" + (p.stderr or "")
    if "Traceback (most recent call last)" in out:
        return pid, "FAIL", "Traceback при --help (rc=%d)" % p.returncode
    if p.returncode not in (0, 1, 2):
        return pid, "FAIL", "rc=%d вне 0/1/2" % p.returncode
    return pid, "OK", "rc=%d" % p.returncode


def main(argv=None):
    ap = argparse.ArgumentParser(description="smoke --help всех программ класса Р")
    ap.add_argument("--root", type=Path, default=TOOLS_DIR)
    ap.add_argument("--timeout", type=int, default=5)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    rows = []
    for d, m in _iter_manifests(args.root):
        rows.append((d, *run_one(d, m, args.timeout)))
    if not rows:
        print("program_smoke: программ класса Р не найдено (%s)" % args.root)
        return 2
    fails = [r for r in rows if r[2] == "FAIL"]
    if args.json:
        print(json.dumps({"root": str(args.root), "total": len(rows), "fails": len(fails),
                          "rows": [{"id": r[1], "status": r[2], "detail": r[3]} for r in rows]},
                         ensure_ascii=False, indent=1))
    else:
        for _d, pid, st, det in rows:
            mark = "✅" if st == "OK" else ("⏭" if st == "SKIP" else "❌")
            print("%s %-24s %-4s %s" % (mark, pid, st, det))
        print("ИТОГ: программ=%d, FAIL=%d, SKIP=%d"
              % (len(rows), len(fails), sum(1 for r in rows if r[2] == "SKIP")))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
