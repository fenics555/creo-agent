#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""program_smoke.py — smoke всех программ класса Р: `python <engine> --help` (READ-ONLY).

Для каждого `tool.json` с `class == "Р"` (и `.py`-движком) запускает
`python -X utf8 <engine> --help` с `timeout=10 с` в каталоге программы.
Провал: RC вне (0, 1, 2) или `Traceback` в выводе. `.bat`-движки пропускаются.
CLI: python program_smoke.py [--root DIR] [--timeout 10] [--json]
RC: 0 — все ок; 1 — есть провалы; 2 — программ класса Р не найдено.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from _paths import TOOLS_DIR, URN_DIR

try:      # cp1251-консоль не должна ронять вывод с эмодзи
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:                                # noqa: BLE001, S110
    pass

CREATE = getattr(subprocess, "CREATE_NO_WINDOW", 0)
SKIP = ("__pycache__", "_legacy", "_disabled", "_trash", "node_modules", ".venv", "archive")


def _iter_manifests(root):
    for tj in sorted(Path(root).rglob("tool.json")):
        if any(p in SKIP or p.lower().startswith("backup") for p in tj.parts):
            continue
        try:
            m = json.loads(tj.read_text(encoding="utf-8-sig"))
        except Exception as e:                   # noqa: BLE001
            print("WARN: program_smoke: skip %s: %s" % (tj, e), file=sys.stderr)
            continue
        if isinstance(m, dict) and str(m.get("class") or "").upper() in ("Р", "P", "R"):
            yield tj.parent, m


def _is_log_artifact(p, prog_dir):
    """Лог-артефакт движка: относительный путь */log/run_*.txt (или log/run_*.txt) либо *.log."""
    try:
        rel = p.relative_to(prog_dir).as_posix()
    except ValueError:
        return False
    return fnmatch.fnmatch(rel, "log/run_*.txt") or fnmatch.fnmatch(rel, "*/log/run_*.txt") \
        or rel.endswith(".log")


def _clean_new_in_prog(prog_dir, before_files, before_dirs):
    """Убрать только лог-артефакты, созданные движком за `--help` (прочие новые файлы — легитимны).

    Пустые каталоги удаляются снизу вверх и только если это родители созданных артефактов.
    Предсуществующие файлы/каталоги не трогаются.
    """
    try:
        now = list(prog_dir.rglob("*"))
    except OSError:
        return
    made_dirs = {p for p in now if p.is_dir() and p not in before_dirs}
    artifact_parents = set()
    for p in now:
        if p.is_file() and p not in before_files and _is_log_artifact(p, prog_dir):
            try:
                p.unlink()
            except OSError:
                pass
            artifact_parents.update(d for d in p.parents if d in made_dirs)
    for d in sorted(artifact_parents, key=lambda x: len(x.parts), reverse=True):
        try:
            if not any(d.iterdir()):
                d.rmdir()
        except OSError:
            pass


def run_one(prog_dir, man, timeout, tmp_base, idx):
    pid = str(man.get("id") or prog_dir.name)
    eng = str(man.get("engine") or "")
    if not eng:
        return pid, "FAIL", "нет engine в tool.json"
    ep = (prog_dir / eng).resolve()
    if ep.suffix.lower() != ".py":
        return pid, "SKIP", "engine не .py (%s)" % eng
    if not ep.is_file():
        return pid, "FAIL", "движок не найден: %s" % eng
    cwd = tmp_base / ("%02d_%s" % (idx, "".join(ch if ch.isalnum() else "_" for ch in pid)))
    cwd.mkdir(parents=True, exist_ok=True)
    try:
        before = set(prog_dir.rglob("*"))
        before_f = {p for p in before if p.is_file()}
        before_d = {p for p in before if p.is_dir()}
    except OSError:
        before_f, before_d = set(), set()
    try:
        p = subprocess.run([sys.executable, "-X", "utf8", str(ep), "--help"],
                           cwd=str(cwd), capture_output=True, text=True,
                           encoding="utf-8", errors="replace",
                           creationflags=CREATE, timeout=timeout)
    except subprocess.TimeoutExpired:
        return pid, "FAIL", "таймаут %d с (--help повис)" % timeout
    except OSError as e:
        return pid, "FAIL", "не запускается: %s" % e
    finally:
        _clean_new_in_prog(prog_dir, before_f, before_d)
        shutil.rmtree(cwd, ignore_errors=True)
    out = (p.stdout or "") + "\n" + (p.stderr or "")
    if "Traceback (most recent call last)" in out:
        return pid, "FAIL", "Traceback при --help (rc=%d)" % p.returncode
    if p.returncode not in (0, 1, 2):
        return pid, "FAIL", "rc=%d вне 0/1/2" % p.returncode
    return pid, "OK", "rc=%d" % p.returncode


def main(argv=None):
    ap = argparse.ArgumentParser(description="smoke --help всех программ класса Р")
    ap.add_argument("--root", type=Path, default=TOOLS_DIR)
    ap.add_argument("--timeout", type=int, default=10)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    rows = []
    tmp_base = URN_DIR / "prog_smoke_tmp"
    run_root = tmp_base / ("%d_%d" % (os.getpid(), int(time.time())))
    run_root.mkdir(parents=True, exist_ok=True)
    try:
        for idx, (d, m) in enumerate(_iter_manifests(args.root)):
            rows.append((d, *run_one(d, m, args.timeout, run_root, idx)))
    finally:
        shutil.rmtree(run_root, ignore_errors=True)
        try:                                    # не оставлять пустую urn-папку (culture_check)
            if tmp_base.is_dir() and not any(tmp_base.iterdir()):
                tmp_base.rmdir()
        except OSError:
            pass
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
