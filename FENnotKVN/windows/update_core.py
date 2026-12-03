# V1 — FENnotKVN update_core: проверка релизов GitHub, бэкап pre_ перед записью
import json
import shutil
import sys
import time
import urllib.request
import zipfile
from datetime import datetime
from pathlib import Path

TOOL = Path(__file__).resolve().parent
LOG_LOCAL = TOOL / "data" / "log"
CFG = TOOL / "settings" / "config.json"


def log(line):
    try:
        lp = json.loads(CFG.read_text(encoding="utf-8")).get("log_path", "")
        path = Path(lp) if lp else LOG_LOCAL / "FENnotKVN.log"
        path.parent.mkdir(parents=True, exist_ok=True)
    except Exception:
        path = LOG_LOCAL / "FENnotKVN.log"
        LOG_LOCAL.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(datetime.now().strftime("%Y-%m-%d %H:%M:%S") + " " + line + "\n")


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "fennotkvn-updater"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode("utf-8"))


def ensure_ciadpi():
    bin_dir = TOOL / "bin"
    target = bin_dir / "ciadpi.exe"
    if target.exists():
        return
    try:
        rel = fetch("https://api.github.com/repos/hufrea/byedpi/releases/latest")
    except Exception as e:
        log("CIADPI FAIL api: " + str(e))
        return
    asset = None
    for a in rel.get("assets", []):
        name = a.get("name", "")
        if name.endswith(".zip") and "x86_64-w64" in name:
            asset = a
            break
    if asset is None:
        log("CIADPI FAIL asset: НЕТ ДАННЫХ mingw32 zip в latest release")
        return
    bin_dir.mkdir(parents=True, exist_ok=True)
    tmp = bin_dir / asset["name"]
    try:
        with urllib.request.urlopen(asset["browser_download_url"], timeout=25) as r:
            tmp.write_bytes(r.read())
    except Exception as e:
        log("CIADPI FAIL download: " + str(e))
        return
    with zipfile.ZipFile(tmp) as z:
        for n in z.namelist():
            if n.lower().endswith("ciadpi.exe"):
                with z.open(n) as src, open(target, "wb") as dst:
                    dst.write(src.read())
                break
    if target.exists():
        log("CIADPI OK " + asset["name"] + " -> bin/ciadpi.exe, size: " + str(target.stat().st_size))
    else:
        log("CIADPI FAIL extract: ciadpi.exe не найден в архиве")


def main():
    t0 = time.time()
    ensure_ciadpi()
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
