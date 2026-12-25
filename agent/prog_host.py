# -*- coding: utf-8 -*-
"""prog_host.py — единый headless-хост API-моста любой подпрограммы дома.

Запуск: python -X utf8 prog_host.py <program_id>
Хост находит <program>_api_adapter.py (или ближайший *_api_adapter.py), вызывает
build_api().start() и держит поток. Команды идут через api\\in|out программы,
ответы — в api\\out; ничего не пишет в чужие файлы.
"""
import importlib.util
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import tool_contract

try:
    import home_log as _home_log
    _home_log.install_hooks()
except Exception:
    pass


def _adapter_path(pid):
    d = tool_contract.find_dir(pid)
    if d is None or not Path(d).is_dir():
        return None
    c, _err = tool_contract.load_dir(d)
    decl = str((c or {}).get("api_adapter") or "").strip()
    if decl:
        p = tool_contract.resolve(decl, Path(d))
        if p.is_file():
            return p
    want = Path(d) / (str(pid) + "_api_adapter.py")
    if want.is_file():
        return want
    cands = sorted(p for p in Path(d).glob("*_api_adapter.py")
                   if not p.name.startswith(("pre_", "backup")))
    return cands[0] if cands else None


def _status_path(pid):
    p = HERE / "data" / "bridge_hosts"
    p.mkdir(parents=True, exist_ok=True)
    return p / (pid + ".json")


def main():
    if len(sys.argv) < 2:
        print("prog_host: нужен id программы")
        return 2
    pid = sys.argv[1].strip()
    ap = _adapter_path(pid)
    if not ap:
        print("prog_host: у %s нет *_api_adapter.py" % pid)
        return 2
    sys.path.insert(0, str(ap.parent))
    spec = importlib.util.spec_from_file_location("bridge_adapter_" + pid, ap)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if not hasattr(mod, "build_api"):
        print("prog_host: в %s нет build_api()" % ap.name)
        return 2
    api = mod.build_api()
    api.start()
    sp = _status_path(pid)
    tmp = sp.with_suffix(".tmp")
    tmp.write_text(json.dumps({"program": pid, "pid": os.getpid(), "adapter": ap.name,
                               "started": time.strftime("%Y-%m-%d %H:%M:%S")},
                              ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(str(tmp), str(sp))
    print("prog_host: %s API запущен, pid=%s, adapter=%s" % (pid, os.getpid(), ap.name))
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass
    finally:
        try:
            api.stop()
        except Exception:
            pass
        try:
            sp.unlink()
        except OSError:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
