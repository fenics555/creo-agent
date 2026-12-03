# V1 — FENnotKVN update_core: проверка релизов GitHub, бэкап pre_ перед записью
import json
import shutil
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

TOOL = Path(__file__).resolve().parent
LOG = Path("D:/AI/log/FENnotKVN/FENnotKVN.log")


def log(line):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(datetime.now().strftime("%Y-%m-%d %H:%M:%S") + " " + line + "\n")


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "fennotkvn-updater"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode("utf-8"))


def main():
    t0 = time.time()
    vpath = TOOL / "versions.json"
    data = json.loads(vpath.read_text(encoding="utf-8"))
    bdir = TOOL / data.get("backup_dir", "data/backup")
    changed = 0
    for repo, info in data["repos"].items():
        try:
            rel = fetch(info["releases_url"])
        except Exception as e:
            log("UPDATE FAIL " + repo + ": " + str(e))
            continue
        tag = rel.get("tag_name")
        if tag and tag != info.get("last_seen"):
            changed += 1
            bdir.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            shutil.copy2(vpath, bdir / ("pre_" + stamp + "_versions.json"))
            log("UPDATE " + repo + ": " + str(info.get("last_seen")) + " -> " + tag)
            info["last_seen"] = tag
        info["last_check"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    vpath.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    log("update_core done, changed: " + str(changed) + ", time: " + format(time.time() - t0, ".1f") + "s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
