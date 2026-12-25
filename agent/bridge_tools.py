# -*- coding: utf-8 -*-
"""bridge_tools.py — управление API-мостами подпрограмм напрямую через Агента.

Позволяет поднять headless API-поток любой программы (prog_host.py), остановить его,
увидеть матрицу мостов (CLI/GUI/API/контракт) и вызвать команду с автостартом.
Транспорт — штатный api\\in|out программы, без скриншотов и ручных скриптов.
"""
import ctypes
import json
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
AI = HERE.parent.parent
sys.path.insert(0, str(HERE))
import tool_contract
HOST = HERE / "prog_host.py"
STATE_DIR = HERE / "data" / "bridge_hosts"
LOG_DIR = AI / "log" / "bridge"
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _home(level, event, msg="", **fields):
    try:
        import home_log as h
        h.emit("BRIDGE", level, "bridge_tools", event, msg, **fields)
    except ImportError:
        pass
    except Exception:
        pass


def _pid_alive(pid):
    try:
        pid = int(pid)
    except Exception:
        return False
    if pid <= 0:
        return False
    h = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
    if not h:
        return False
    try:
        code = ctypes.c_ulong()
        if not ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(code)):
            return False
        return code.value == 259
    finally:
        ctypes.windll.kernel32.CloseHandle(h)


def _programs():
    try:
        reg = json.loads((HERE / "data" / "programs.json").read_text(encoding="utf-8"))
        return reg.get("programs") or []
    except Exception:
        return []


def _entry(pid):
    return next((x for x in _programs() if x.get("id") == pid), None)


def _adapter(pid):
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


def _state_file(pid):
    return STATE_DIR / (pid + ".json")


def _read_state(pid):
    p = _state_file(pid)
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None
    if not _pid_alive(d.get("pid")):
        try:
            p.unlink()
        except OSError:
            pass
        return None
    return d


def prog_api_start(program="", **kw):
    """Поднять API-поток программы без окна (headless-хост) и вернуть PID."""
    pid = (program or "").strip()
    if not pid:
        return "укажите program (id программы)"
    ent = _entry(pid)
    if not ent:
        return "неизвестная программа «%s»" % pid
    st = _read_state(pid)
    if st:
        return "API-мост %s уже жив (PID %s, %s)" % (pid, st.get("pid"), st.get("adapter"))
    ap = _adapter(pid)
    if not ap:
        return "у %s нет *_api_adapter.py — API-команды недоступны; используйте CLI/GUI" % pid
    oldpid = ent.get("pid")
    if oldpid and _pid_alive(oldpid):
        return "программа %s уже работает (PID %s): API-поток живёт в её окне" % (pid, oldpid)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    logp = LOG_DIR / ("%s_api.log" % pid)
    fh = open(logp, "ab")
    try:
        proc = subprocess.Popen([sys.executable, "-X", "utf8", str(HOST), pid],
                                cwd=str(HERE), stdout=fh, stderr=subprocess.STDOUT,
                                creationflags=CREATE_NO_WINDOW)
    finally:
        fh.close()
    for _ in range(40):
        time.sleep(0.1)
        st = _read_state(pid)
        if st:
            _home("ACTION", "api_start", "%s pid=%s" % (pid, st.get("pid")))
            return "API-мост %s запущен (PID %s, %s, лог %s)" % (pid, st.get("pid"), st.get("adapter"), logp)
        if proc.poll() is not None:
            break
    tail = ""
    try:
        tail = logp.read_text(encoding="utf-8", errors="replace")[-400:]
    except Exception:
        pass
    return "API-мост %s не поднялся (код %s). Лог: %s\n%s" % (pid, proc.poll(), logp, tail)


def prog_api_stop(program="", **kw):
    """Остановить headless API-поток программы (окно программы не трогается)."""
    pid = (program or "").strip()
    st = _read_state(pid)
    if not st:
        return "API-мост %s не запущен" % pid
    p = int(st.get("pid"))
    subprocess.run(["taskkill", "/PID", str(p), "/F"], creationflags=CREATE_NO_WINDOW,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(20):
        if not _pid_alive(p):
            break
        time.sleep(0.1)
    try:
        _state_file(pid).unlink()
    except OSError:
        pass
    _home("ACTION", "api_stop", "%s pid=%s" % (pid, p))
    return "API-мост %s остановлен (PID %s)" % (pid, p)


def prog_api_state(program="", **kw):
    """Состояние моста одной программы: адаптер, PID, окно, CLI."""
    pid = (program or "").strip()
    ent = _entry(pid)
    if not ent:
        return "неизвестная программа «%s»" % pid
    ap = _adapter(pid)
    st = _read_state(pid)
    win = ent.get("pid")
    d = tool_contract.find_dir(pid)
    c, _err = tool_contract.load_dir(d)
    c = c if isinstance(c, dict) else {}
    gui_bat = c.get("gui_bat") or ent.get("gui_bat") or "нет"
    lines = ["ПРОГРАММА: %s (%s)" % (pid, ent.get("title") or ""),
             "  API-адаптер: %s" % (ap.name if ap else "нет"),
             "  API-мост: %s" % (("жив PID %s" % st.get("pid")) if st else "не запущен"),
             "  окно программы: %s" % (("PID %s" % win) if win and _pid_alive(win) else "не запущено"),
             "  GUI-бат: %s" % gui_bat,
             "  движок/CLI: %s" % (ent.get("engine") or "—")]
    return "\n".join(lines)


def prog_bridge_matrix(**kw):
    """Матрица ЧЕТЫРЁХ МОСТОВ (Закон №7) по всем программам: CLI, API, HTTP, UI + живой мост."""
    rows = ["%-22s %-4s %-4s %-4s %-4s %-5s %-4s %s" % (
        "программа", "tool", "cmd", "CLI", "API", "HTTP", "UI", "мост")]
    n_cli = n_api = n_http = n_ui = n_bridge = 0
    progs = _programs()
    for e in progs:
        pid = e.get("id") or ""
        d = tool_contract.find_dir(pid)
        has_tool = (d / "tool.json").is_file()
        cmds = 0
        c, _err = tool_contract.load_dir(d)
        c = c if isinstance(c, dict) else {}
        cmds = len(c.get("commands") or [])
        eng = c.get("engine")
        cli = bool(eng and (d / eng).is_file())
        api = bool(_adapter(pid))
        http = bool(list(d.glob("*_http.py")))
        ui = bool(c.get("gui") or c.get("gui_bat") or e.get("gui") or e.get("gui_bat"))
        st = _read_state(pid)
        n_cli += cli
        n_api += api
        n_http += http
        n_ui += ui
        n_bridge += bool(st)
        rows.append("%-22s %-4s %-4d %-4s %-4s %-5s %-4s %s" % (
            pid[:22], "да" if has_tool else "—", cmds,
            "да" if cli else "—", "да" if api else "—", "да" if http else "—",
            "да" if ui else "—", ("жив PID %s" % st.get("pid")) if st else "—"))
    rows.append("ИТОГО: программ %d · CLI %d · API %d · HTTP %d · UI %d · активных мостов %d"
                % (len(progs), n_cli, n_api, n_http, n_ui, n_bridge))
    return "\n".join(rows)


def prog_bridge_call(program="", cmd="", params=None, timeout=120, start=1, **kw):
    """Вызвать API-команду программы; при start=1 сама поднимает API-мост."""
    pid = (program or "").strip()
    if not pid or not cmd:
        return "нужны program и cmd"
    if str(start) not in ("0", "false", "False"):
        if not _read_state(pid):
            ent = _entry(pid)
            if ent and ent.get("pid") and _pid_alive(ent.get("pid")):
                pass
            else:
                started = prog_api_start(program=pid)
                if started.startswith("API-мост"):
                    pass
    if isinstance(params, str):
        try:
            params = json.loads(params) if params.strip() else {}
        except Exception:
            return "params должен быть JSON-объектом"
    params = params or {}
    if not isinstance(params, dict):
        return "params должен быть словарём"
    import api_tools
    _home("ACTION", "bridge_call", "%s %s" % (pid, cmd))
    return api_tools.api_call(program=pid, cmd=cmd, params=params,
                              timeout=int(timeout or 120))


TOOLS = [
    {"name": "prog_api_start", "desc": "Поднять API-мост программы без окна (headless-хост, api\\in|out)",
     "params": {"program": "id программы"}, "fn": prog_api_start, "kind": "act", "group": "мосты",
     "source": "bridge_tools"},
    {"name": "prog_api_stop", "desc": "Остановить headless API-мост программы (окно не трогает)",
     "params": {"program": "id программы"}, "fn": prog_api_stop, "kind": "act", "group": "мосты",
     "source": "bridge_tools"},
    {"name": "prog_api_state", "desc": "Состояние моста программы: адаптер, PID, окно, CLI",
     "params": {"program": "id программы"}, "fn": prog_api_state, "kind": "read", "group": "мосты",
     "source": "bridge_tools"},
    {"name": "prog_bridge_matrix", "desc": "Матрица мостов всех программ: tool.json, commands, API, GUI, живые мосты",
     "params": {}, "fn": prog_bridge_matrix, "kind": "read", "group": "мосты",
     "source": "bridge_tools"},
    {"name": "prog_bridge_call", "desc": "Вызвать API-команду программы с автостартом моста (без GUI)",
     "params": {"program": "id программы", "cmd": "команда", "params": "JSON-объект параметров",
                "timeout": "секунды (120)", "start": "1 = поднять мост автоматически"},
     "fn": prog_bridge_call, "kind": "act", "group": "мосты", "source": "bridge_tools"},
]
