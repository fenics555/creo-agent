# V1 — FENnotKVN windows (SKILL_tool_template.md)
import json
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

TOOL = Path(__file__).resolve().parent
LOG = Path("D:/AI/log/FENnotKVN/FENnotKVN.log")
CTRL_URL = "https://www.google.com"
BIN = TOOL / "bin"
EXE = {"ciadpi": BIN / "ciadpi.exe", "winws2": BIN / "winws2.exe"}


def log(line):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(datetime.now().strftime("%Y-%m-%d %H:%M:%S") + " " + line + "\n")


def reachable(timeout=10):
    try:
        req = urllib.request.Request(CTRL_URL, headers={"User-Agent": "fennotkvn"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status == 200
    except Exception:
        return False


def attempt(profile, wait=8):
    t0 = time.time()
    exe = EXE.get(profile["engine"])
    if exe is None or not exe.exists():
        return None, time.time() - t0
    proc = subprocess.Popen([str(exe)] + profile["args"])
    time.sleep(wait)
    ok = reachable()
    proc.terminate()
    return ok, time.time() - t0


def main():
    t0 = time.time()
    profiles = json.loads((TOOL / "strategies.json").read_text(encoding="utf-8"))["profiles"]
    if reachable():
        log("OK control reachable, profiles: 0, time: " + format(time.time() - t0, ".1f") + "s")
        return 0
    for p in sorted(profiles, key=lambda x: x["priority"]):
        ok, dt = attempt(p)
        res = "absent" if ok is None else ("OK" if ok else "FAIL")
        log(p["id"] + " " + p["engine"] + " " + p["mode"] + " " + res + " time: " + format(dt, ".1f") + "s")
        if ok:
            log("selected " + p["id"] + ", total: " + format(time.time() - t0, ".1f") + "s")
            return 0
    log("NEED_ENGINE_UPDATE")
    return 1


if __name__ == "__main__":
    sys.exit(main())
