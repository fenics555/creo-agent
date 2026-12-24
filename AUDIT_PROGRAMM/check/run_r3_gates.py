# -*- coding: utf-8 -*-
r"""run_r3_gates.py — гейт-раннер регрессии R3 (без инлайн `python -c`).

Назначение: последовательно гоняет checks.py, dev\ui_check.py, dev\ui_probe.py,
собирает отчёт по кодам возврата.
Проверяемый контур: гейт R3 — движок проверок checks.py + витрина (ui_check, ui_probe).
Команда запуска: python dev\run_r3_gates.py
Изоляция: отчёт — в урну D:\AI\tmp\log\urn\cline\ (сохраняется как evidence); тестовый temp —
PROBA\agent8767\testtmp (самочистимый, старт+финиш); боевые пути не писались.
Близнец run_r2_gates.py — отличается только таймаутом.
"""
import subprocess
from _paths import AGENT_DIR, PROBA_DIR, URN_DIR, TMP_LOG_DIR, AI_ROOT, PLM_DIR, ensure_agent_on_path
import sys
from pathlib import Path

# Нога 17: консоль cp1251 падает на ✅ — stdout в UTF-8 с заменой (правило §4.4).
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import os

ENV = {**os.environ, "PYTHONIOENCODING": "utf-8"}

ROOT = AGENT_DIR
OUT = URN_DIR / "cline" / "run_r3_gates_report.md"
OUT.parent.mkdir(parents=True, exist_ok=True)
TMP = PROBA_DIR / "agent8767" / "testtmp"
TMP.mkdir(parents=True, exist_ok=True)
for f in TMP.iterdir():
    if f.is_file():
        f.unlink()

cmds = [
    ("checks.py", ROOT),
    ("dev/ui_check.py", ROOT),
    ("dev/ui_probe.py", ROOT),
]

lines = [
    "# R3 gate report",
    "",
    "Runner: `dev\\run_r3_gates.py` (нога 17, 08.12.2026)",
    "",
    "| test | rc | output |",
    "|---|---:|---|",
]

for name, cwd in cmds:
    proc = subprocess.run(
        ["python", str(name)],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
        env=ENV,
     creationflags=0x08000000)
    out = (proc.stdout or "") + ("\nSTDERR\n" + proc.stderr if proc.stderr else "")
    out = out.strip().replace("|", "/").replace("\n", "<br>")
    lines.append("| %s | %d | %s |" % (name, proc.returncode, out))

OUT.write_text("\n".join(lines), encoding="utf-8")
print("report: %s" % OUT)
for line in lines:
    print(line)
# Нога 17: отчёт остаётся в урне как evidence; testtmp — файловая самоочистка в конце.
if TMP.exists():
    for f in TMP.iterdir():
        if f.is_file():
            f.unlink()
sys.exit(1 if any(int(l.split("|")[2].strip()) for l in lines[6:]) else 0)
