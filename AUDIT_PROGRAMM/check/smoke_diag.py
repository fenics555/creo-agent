# -*- coding: utf-8 -*-
"""smoke_diag.py — smoke Волны 2: журнал/фильтры/отчёт/срок хранения.

--log-dir DIR — песочница: все записи журнала (home_log) и отчёт diag_report идут
ТОЛЬКО в этот каталог; боевой ROOT/HOME/retention не трогается, set_keep_days меняет
только песочницу. Без флага — поведение прежнее (боевой журнал).
"""
import argparse
import json
from _paths import AGENT_DIR
import os
import subprocess
import sys
from pathlib import Path

HERE = AGENT_DIR
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import plm_bridge as _BR  # noqa: E402  (V242: пути PLM Reader — один хозяин)
os.environ.setdefault("PLM_DATA_DIR", str(_BR.DB_DIR))
os.environ.setdefault("PLM_DB", str(_BR.DB_PATH))

import home_log as H  # noqa: E402
import diag_report as D  # noqa: E402

ap = argparse.ArgumentParser(description="smoke журнала/фильтров/отчёта/срока хранения")
ap.add_argument("--log-dir", help="песочный каталог журнала: писать только сюда (боевой не трогать)")
args = ap.parse_args()
LOG_DIR = Path(args.log_dir) if args.log_dir else None

if LOG_DIR:
    # изоляция до первой записи: пути/retention только в песочнице (боевые настройки не меняются)
    H.ROOT = LOG_DIR
    H.HOME = LOG_DIR / "home"
    H.RETENTION_FILE = LOG_DIR / "retention.json"
    H.HOME.mkdir(parents=True, exist_ok=True)
    D.REPORTS = LOG_DIR / "reports"
    D.LOCK = LOG_DIR / "diag_report.lock"

problems = []


def check(name, cond, detail=""):
    print("%-24s %s %s" % (name, "OK" if cond else "FAIL", detail))
    if not cond:
        problems.append(name)


rid = H.new_run_id("smoke-diag")
H.emit("SYS", "INFO", "smoke_diag", "ok", "smoke", run_id=rid)
H.emit("PLM", "ERROR", "smoke_diag", "boom", "timeout test", run_id=rid)
H.emit("LLM", "WARN", "smoke_diag", "warn", "retry test", run_id=rid)
H.emit("SYS", "INFO", "smoke_diag", "secret", "http://x?api_key=secret123&token=abc", run_id=rid)
H.emit("SYS", "INFO", "smoke_diag", "secret2",
       "Authorization: Bearer topsecret123 password=hunter2 secret=s3cr3t key=key123", run_id=rid)
for i in range(60):
    H.emit("SYS" if i % 2 else "LLM", "INFO", "smoke_diag", "bulk", "row %d" % i, run_id=rid)
H._flush()
rows = H.tail(100, run_id=rid)
check("run_id filter", len(rows) == 65, str(len(rows)))
check("layer filter", len(H.tail(5, layer="PLM", run_id=rid)) == 1)
check("err_kind", H.tail(5, err_kind="NET_TIMEOUT", run_id=rid)[0]["err_kind"] == "NET_TIMEOUT")
txt = json.dumps(H.tail(200, run_id=rid), ensure_ascii=False)
check("secret mask", "secret123" not in txt and "token=abc" not in txt and "***" in txt)
check("secret mask v2", all(x not in txt for x in ("topsecret123", "hunter2", "s3cr3t", "key123"))
      and "***" in txt)
flush_argv = [sys.executable, "-X", "utf8"]
if LOG_DIR:
    # дочерний процесс настраиваем на песочницу до emit — иначе он пишет в боевой журнал
    iso = ("import home_log as hl; hl.ROOT = hl.Path(%r); hl.HOME = hl.Path(%r); "
           "hl.RETENTION_FILE = hl.Path(%r); raise SystemExit(hl.main())"
           % (str(LOG_DIR), str(LOG_DIR / "home"), str(LOG_DIR / "retention.json")))
    flush_argv += ["-c", iso]
else:
    flush_argv += ["-m", "home_log"]
r = subprocess.run(flush_argv + ["--emit", "SYS", "INFO", "smoke_diag", "exit", "--msg",
                                 "exit flush"], cwd=str(HERE), capture_output=True, text=True, timeout=30)
rid2 = (r.stdout or "").split("run_id=")[-1].strip()
H._flush()
check("exit flush", bool(rid2) and len(H.tail(10, run_id=rid2)) == 1, rid2)
H.set_keep_days(5)
check("keep_days", H.stats().get("days") == 5, str(H.stats().get("days")))
r = D.run_report(True)
check("diag_report", bool(r.get("ok")) and r.get("overall") in ("OK", "WARN", "ERROR"))
check("report_md", bool(r.get("report_md")) and Path(r["report_md"]).is_file())
if problems:
    print("SMOKE FAIL", problems)
    raise SystemExit(1)
print("SMOKE OK")
