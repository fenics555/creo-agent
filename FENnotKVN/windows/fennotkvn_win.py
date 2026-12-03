# V1 — FENnotKVN windows (SKILL_tool_template.md)
import ctypes
import json
import socket
import ssl
import struct
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

TOOL = Path(__file__).resolve().parent
LOG = Path("D:/AI/log/FENnotKVN/FENnotKVN.log")
CTRL_HOST = "youtube.com"
SOCKS_PORT = 1080
BIN = TOOL / "bin"
EXE = {"ciadpi": BIN / "ciadpi.exe", "winws": BIN / "winws.exe", "winws2": BIN / "winws2.exe"}


def log(line):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(datetime.now().strftime("%Y-%m-%d %H:%M:%S") + " " + line + "\n")


def direct_probe(timeout=5):
    try:
        req = urllib.request.Request("https://" + CTRL_HOST, headers={"User-Agent": "fennotkvn"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status == 200
    except Exception:
        return False


def socks5_probe(timeout=5):
    try:
        s = socket.create_connection(("127.0.0.1", SOCKS_PORT), timeout=timeout)
        s.settimeout(timeout)
        s.sendall(b"\x05\x01\x00")
        if s.recv(2) != b"\x05\x00":
            s.close()
            return False
        host = CTRL_HOST.encode()
        s.sendall(b"\x05\x01\x00\x03" + bytes([len(host)]) + host + struct.pack(">H", 443))
        rep = s.recv(4)
        if rep[1] != 0:
            s.close()
            return False
        if rep[3] == 3:
            n = s.recv(1)[0]
            s.recv(n + 2)
        else:
            s.recv(6)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        t = ctx.wrap_socket(s, server_hostname=CTRL_HOST)
        t.sendall(("GET / HTTP/1.1\r\nHost: " + CTRL_HOST + "\r\nConnection: close\r\n\r\n").encode())
        t.settimeout(timeout)
        data = b""
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                chunk = t.recv(4096)
            except Exception:
                break
            if not chunk:
                break
            data += chunk
            if b"HTTP/1." in data:
                parts = data.split(b" ")
                t.close()
                return len(parts) > 1 and parts[1] in (b"200", b"301", b"302")
        t.close()
        return False
    except Exception:
        return False


def is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def attempt(profile, wait=1):
    t0 = time.time()
    exe = EXE.get(profile["engine"])
    if exe is None or not exe.exists():
        return None, time.time() - t0
    proc = subprocess.Popen([str(exe)] + profile["args"])
    try:
        time.sleep(wait)
        ok = socks5_probe() if profile["engine"] == "ciadpi" else direct_probe()
    finally:
        proc.terminate()
    return ok, time.time() - t0


def main():
    t0 = time.time()
    profiles = json.loads((TOOL / "strategies.json").read_text(encoding="utf-8"))["profiles"]
    admin = is_admin()
    base = direct_probe()
    log("base direct " + ("OK" if base else "FAIL") + " admin=" + str(admin))
    if base and "--all" not in sys.argv:
        log("selected direct, total: " + format(time.time() - t0, ".1f") + "s")
        return 0
    worked = []
    for p in sorted(profiles, key=lambda x: x["priority"]):
        if p["mode"] == "admin" and not admin:
            log(p["id"] + " " + p["engine"] + " SKIP not-admin")
            continue
        ok, dt = attempt(p)
        res = "absent" if ok is None else ("OK" if ok else "FAIL")
        log(p["id"] + " " + p["engine"] + " " + p["mode"] + " " + res + " time: " + format(dt, ".1f") + "s")
        if ok:
            worked.append(p["id"])
    if worked:
        log("selected " + worked[0] + ", total: " + format(time.time() - t0, ".1f") + "s")
        return 0
    log("NEED_ENGINE_UPDATE")
    return 1


if __name__ == "__main__":
    sys.exit(main())
