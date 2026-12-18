import json
import re
import socket
import ssl
import struct
import subprocess
import sys
import time
from pathlib import Path
import tkinter as tk

TOOL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOL))
import fennotkvn_win as f
import fennotkvn_gui as g

OUT = []


def rec(scen, name, ok, ev=""):
    OUT.append("S%d | %s | %s | %s" % (scen, name, "PASS" if ok else "FAIL", ev))


# S1: portability - no hard D:/AI paths in code, bat via %~dp0, py via __file__
bad = []
for p in sorted(x for x in TOOL.glob("*.py") if not x.name.startswith("pre_")) + sorted(TOOL.glob("*.bat")):
    t = p.read_text(encoding="utf-8", errors="replace")
    if re.search(r"D:[/\\]AI", t):
        bad.append(p.name)
rec(1, "no hard D:/AI paths in code", not bad, "clean" if not bad else "hits: " + ",".join(bad))
b_ok = all(re.search(r"%~(dp0|f0)", p.read_text(encoding="utf-8", errors="replace")) for p in sorted(TOOL.glob("*.bat")))
p_ok = all("__file__" in p.read_text(encoding="utf-8", errors="replace") or "import fennotkvn_win" in p.read_text(encoding="utf-8", errors="replace") for p in sorted(TOOL.glob("*.py")))
rec(1, "bat via %~dp0/%~f0, py via __file__", b_ok and p_ok, "bat=%s py=%s" % (b_ok, p_ok))

# S7: brand design artifacts - ico present, runtime present, warmup 2.8s, iconbitmap and Pillow guard in gui
ico = TOOL / "fennotkvn.ico"
ico_ok = ico.is_file() and ico.stat().st_size > 2000
sizes = []
try:
    from PIL import Image
    im = Image.open(ico)
    sizes = sorted(set(im.info.get("sizes", [])))
except ImportError:
    sizes = []
rec(7, "fennotkvn.ico present with sizes 256/64/32/16", ico_ok and set(sizes) == {(256, 256), (64, 64), (32, 32), (16, 16)}, "sizes=%s" % sizes)
rec(7, "runtime dir present with pythonw.exe", (TOOL / "runtime").is_dir() and (TOOL / "runtime" / "pythonw.exe").is_file(), "runtime=%s" % (TOOL / "runtime").is_dir())
win_src = (TOOL / "fennotkvn_win.py").read_text(encoding="utf-8", errors="replace")
rec(7, "windivert warmup is 2.8s", "else 2.8" in win_src, "anchor line ok")
gui_src = (TOOL / "fennotkvn_gui.py").read_text(encoding="utf-8", errors="replace")
rec(7, "gui binds iconbitmap and guards Pillow import", "iconbitmap" in gui_src and "ImportError" in gui_src, "iconbitmap=%s guard=%s" % ("iconbitmap" in gui_src, "ImportError" in gui_src))
rec(7, "start bat prefers runtime pythonw (main launcher start_FENnotKVN.bat)", "%~dp0runtime\\pythonw.exe" in (TOOL / "start_FENnotKVN.bat").read_text(encoding="utf-8", errors="replace"), "bat ok")

root = tk.Tk()
root.withdraw()
app = g.App(root)


def drain():
    lines = []
    while not app.queue.empty():
        lines.append(app.queue.get_nowait())
    return lines


# S0: precheck - no external engine may run before the test (WinDivert handle is single-owner)
ext_hits = []
for img in ("ciadpi.exe", "winws.exe", "winws2.exe"):
    out0 = subprocess.run(["tasklist", "/FI", "IMAGENAME eq " + img], capture_output=True, text=True, creationflags=f.CREATE).stdout
    if img in out0:
        ext_hits.append(img)
rec(0, "no external engine before test", not ext_hits, "clean" if not ext_hits else "EXTERNAL ENGINE RUNNING: " + ",".join(ext_hits))
if ext_hits:
    print("\n".join(OUT))
    sys.exit(1)

# S2: live W01, autotest must soft-stop running engine before probing
if not f.is_admin():
    rec(2, "admin available for W01", False, "not admin - scenario skipped")
else:
    app.var.set("W01")
    app.start()
    pid1 = app.proc.pid
    rec(2, "engine W01 started (PID %d)" % pid1, app.proc.poll() is None, "running")
    drain()
    app.autotest()
    log2 = drain()
    rec(2, "old engine soft-stopped before test", any("stopping engine" in x for x in log2), "; ".join(x for x in log2 if "stopping engine" in x))
    w01line = next((x for x in log2 if "autotest W01" in x), "")
    rec(2, "W01 OK on youtube+i.ytimg", "OK" in w01line, w01line)
    pid2 = app.proc.pid if app.proc is not None else None
    rec(2, "engine restarted on winner, new PID", pid2 is not None and app.proc.poll() is None and pid2 != pid1, "pid %d -> %s" % (pid1, pid2))
    rec(2, "config active_profile stays W01 after autotest", json.loads(f.CONFIG.read_text(encoding="utf-8")).get("active_profile") == "W01", "")
    rec(2, "proxy plate shows ВЫКЛ during transparent W01", "ВЫКЛ" in app.lbl_proxy.cget("text"), app.lbl_proxy.cget("text"))
    app.stop_engine()

# S3: smart switch - simulated FAIL of winws group, chain winws-first -> last-resort C02
orig_attempt = f.attempt
f.attempt = lambda p, wait=1, **kw: (False, 0.1) if p["engine"] in ("winws", "winws2") else (True, 0.1)
app.var.set("W01")
app.autotest()
after = json.loads(f.CONFIG.read_text(encoding="utf-8"))
rec(3, "winws FAIL -> last-resort ciadpi C02 saved as active_profile", after.get("active_profile") == "C02", "config: " + json.dumps({k: after[k] for k in after if k != "note" and k != "log_path"}, ensure_ascii=False))
rec(3, "GUI selection switched to winner", app.var.get() == "C02", app.var.get())
after["active_profile"] = "W01"
f.save_config(after)
f.attempt = orig_attempt
rec(3, "config restored to W01", json.loads(f.CONFIG.read_text(encoding="utf-8")).get("active_profile") == "W01", "")

# S5: admin priority - winws group first, C02 only as last-resort ciadpi
profiles5 = json.loads((TOOL / "strategies.json").read_text(encoding="utf-8"))["profiles"]
order5 = f.build_order(profiles5, {"active_profile": "W01", "fallback_profile": "C02"}, True)
win5 = [p["id"] for p in order5 if p["engine"] in ("winws", "winws2")]
ciad5 = [p["id"] for p in order5 if p["engine"] == "ciadpi"]
win5u = list(dict.fromkeys(win5))
rec(5, "admin order starts with winws W01 (priority 1), W02 last in sorted winws group (priority 99), active W01 re-added after group", order5[0]["id"] == "W01" and order5[0]["engine"] == "winws" and order5[0]["priority"] == 1 and win5u[-1] == "W02" and order5[len(win5u)] is order5[0], "first4: " + ",".join(p["id"] for p in order5[:4]) + " | winws: " + ",".join(win5))
rec(5, "winws group before ciadpi, first ciadpi is last-resort C02", ciad5[0] == "C02" and all(i in win5 for i in [p["id"] for p in order5][:len(win5)]), "winws: " + ",".join(win5) + " | ciadpi: " + ",".join(ciad5))
t01_5 = next((p for p in profiles5 if p["id"] == "T01"), None)
rec(5, "T01 engine sing-box priority 5, placed after winws group in admin order", t01_5 is not None and t01_5["engine"] == "sing-box" and t01_5["priority"] == 5 and t01_5 in order5 and order5.index(t01_5) >= len(win5), "pos=%d of %d" % (order5.index(t01_5) if t01_5 else -1, len(order5)))

# S6: GUI selection C02 with admin - autotest must still find winws W01 first
f.attempt = lambda p, wait=1, **kw: (p["engine"] in ("winws", "winws2"), 0.1)
app.var.set("C02")
app.autotest()
after6 = json.loads(f.CONFIG.read_text(encoding="utf-8"))
rec(6, "select C02 + admin -> autotest winner W01 (winws group, priority 1)", after6.get("active_profile") == "W01" and app.var.get() == "W01", "config: " + str(after6.get("active_profile")) + " | var: " + app.var.get())
f.attempt = orig_attempt

# S8: E2E video stream - live W02, HEAD https://redirector.googlevideo.com via same mechanism as existing tests
# (SOCKS5 CONNECT, full drain, TLS CERT_NONE, timeout 5 s; direct TLS fallback for transparent winws). Marker E2E_GOOGLEVIDEO_20261204
def e2e_get():
    try:
        s = socket.create_connection(("127.0.0.1", f.SOCKS_PORT), timeout=5)
        s.settimeout(5)
        s.sendall(b"\x05\x01\x00")
        if s.recv(2) != b"\x05\x00":
            s.close()
            return "", "socks5 handshake fail"
        h = f.REDIR_HOST.encode()
        s.sendall(b"\x05\x01\x00\x03" + bytes([len(h)]) + h + struct.pack(">H", 443))
        rep = s.recv(4)
        if rep[1] != 0:
            s.close()
            return "", "socks5 CONNECT code " + str(rep[1])
        if rep[3] == 3:
            n = s.recv(1)[0]
            s.recv(n + 2)
        else:
            s.recv(6)
        via = "socks5"
    except Exception as e:
        via = "direct"
        try:
            s = socket.create_connection((f.REDIR_HOST, 443), timeout=5)
            s.settimeout(5)
        except Exception as e2:
            return "", via + " no socks5 listener, direct failed: " + repr(e2)
    try:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        t = ctx.wrap_socket(s, server_hostname=f.REDIR_HOST)
        t.settimeout(5)
    except Exception as e:
        s.close()
        return "", via + " reset/timeout (handshake): " + repr(e)
    try:
        t.sendall(("HEAD / HTTP/1.1\r\nHost: " + f.REDIR_HOST + "\r\nConnection: close\r\n\r\n").encode())
        data = b""
        deadline = time.time() + 5
        while time.time() < deadline:
            chunk = t.recv(4096)
            if not chunk:
                break
            data += chunk
            if b"\r\n\r\n" in data:
                break
        t.close()
        parts = data.split(b" ")
        code = parts[1] if len(parts) > 1 else b""
        return code, via + " code " + code.decode() if code else via + " no HTTP answer"
    except Exception as e:
        t.close()
        return "", via + " reset/timeout: " + repr(e)


def socks_get(host):
    try:
        s = socket.create_connection(("127.0.0.1", f.SOCKS_PORT), timeout=5)
        s.settimeout(5)
        s.sendall(b"\x05\x01\x00")
        if s.recv(2) != b"\x05\x00":
            s.close()
            return "", "socks5 handshake fail"
        h = host.encode()
        s.sendall(b"\x05\x01\x00\x03" + bytes([len(h)]) + h + struct.pack(">H", 443))
        rep = s.recv(4)
        if rep[1] != 0:
            s.close()
            return "", "socks5 CONNECT code " + str(rep[1])
        if rep[3] == 3:
            n = s.recv(1)[0]
            s.recv(n + 2)
        else:
            s.recv(6)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        t = ctx.wrap_socket(s, server_hostname=host)
        t.settimeout(5)
        t.sendall(("HEAD / HTTP/1.1\r\nHost: " + host + "\r\nConnection: close\r\n\r\n").encode())
        data = b""
        deadline = time.time() + 5
        while time.time() < deadline:
            chunk = t.recv(4096)
            if not chunk:
                break
            data += chunk
            if b"\r\n\r\n" in data:
                break
        t.close()
        parts = data.split(b" ")
        code = parts[1] if len(parts) > 1 else b""
        return code, "socks5 " + host + " code " + code.decode() if code else "socks5 " + host + " no HTTP answer"
    except Exception as e:
        return "", "socks5 " + host + " error: " + repr(e)


# S8: T01 universal generator - offline dry checks (wgcf registration removed). Marker T01_UNIVERSAL_20261204
import tempfile
import warp_gen as w8

CONF8 = """[Interface]
PrivateKey = 1111111111111111111111111111111111111111111111111111111111111111
Address = 172.16.0.2/32

[Peer]
PublicKey = AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=
Endpoint = 188.114.99.3:2483
AllowedIPs = 0.0.0.0/0, ::/0
"""
LINK8 = "vless://6c4d3a2e-1111-2222-3333-444455556666@1.2.3.4.example.com:443?type=tcp&security=reality&sni=www.example.com&pbk=AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA%3D&sid=deadbeef&fingerprint=chrome#test-node"
SB8 = TOOL / "bin" / "sing-box.exe"
PBK8 = "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="

rec(8, "T01_UNIVERSAL_20261204 warp_gen.py present + WARP autoreg via v0a2483",
    "T01_UNIVERSAL_20261204" in (TOOL / "warp_gen.py").read_text(encoding="utf-8", errors="replace") and "v0a2483" in (TOOL / "warp_gen.py").read_text(encoding="utf-8", errors="replace"),
    "marker+reg")
p_conf = w8.parse_wg_conf(CONF8)
rec(8, "T01 parse .conf [Interface]/[Peer]",
    bool(p_conf["private_key"]) and p_conf["peer_public_key"] == PBK8 and p_conf["endpoint"]["host"] == "188.114.99.3" and p_conf["endpoint"]["port"] == 2483,
    "ep=%s:%s peer=%s" % (p_conf["endpoint"]["host"], p_conf["endpoint"]["port"], p_conf["peer_public_key"]))
p_link = w8.parse_link(LINK8)
rec(8, "T01 parse vless:// with reality params pbk/sid/sni",
    p_link["kind"] == "vless" and p_link["security"] == "reality" and p_link["pbk"] == PBK8 and p_link["sid"] == "deadbeef" and p_link["sni"] == "www.example.com",
    "uuid=%s host=%s port=%s" % (p_link["uuid"][:8], p_link["host"], p_link["port"]))
cfg_conf = w8.build_singbox(p_conf, True, False)
ep0 = (cfg_conf.get("endpoints") or [{}])[0]
rec(8, "T01 build from .conf: sing-box 1.14 wireguard endpoint tag warp",
    ep0.get("type") == "wireguard" and ep0.get("tag") == "warp" and ep0.get("private_key") == "ERERERERERERERERERERERERERERERERERERERERERE=" and (ep0.get("peers") or [{}])[0].get("public_key") == PBK8,
    "hex key normalized to base64: %s" % ep0.get("private_key"))
rec(8, "T01 bypass_ru: route.rules bypass on True, final warp",
    bool((cfg_conf.get("route") or {}).get("rules")) and all(r.get("action") == "bypass" for r in cfg_conf["route"]["rules"]) and cfg_conf["route"]["final"] == "warp",
    "rules=%d final=%s" % (len(cfg_conf["route"]["rules"]), cfg_conf["route"]["final"]))
cfg_link = w8.build_singbox(p_link, True)
out0 = (cfg_link.get("outbounds") or [{}])[0]
rec(8, "T01 build from vless://: outbound vless with tls.reality (pbk)",
    out0.get("type") == "vless" and out0.get("tag") == "warp" and (out0.get("tls") or {}).get("reality", {}).get("public_key") == PBK8,
    "type=%s reality_pk=%s" % (out0.get("type"), (out0.get("tls") or {}).get("reality", {}).get("public_key")))

tmp8 = tempfile.TemporaryDirectory()
pc8 = Path(tmp8.name) / "conf.json"
pl8 = Path(tmp8.name) / "vless.json"
pc8.write_text(json.dumps(cfg_conf), encoding="utf-8")
pl8.write_text(json.dumps(cfg_link), encoding="utf-8")
r8c = subprocess.run([str(SB8), "check", "-c", str(pc8)], capture_output=True, text=True, creationflags=f.CREATE)
r8l = subprocess.run([str(SB8), "check", "-c", str(pl8)], capture_output=True, text=True, creationflags=f.CREATE)
rec(8, "T01 dry sing-box check on .conf build (rc 0)", r8c.returncode == 0, "rc=%d %s" % (r8c.returncode, (r8c.stderr or "").strip()[:100]))
rec(8, "T01 dry sing-box check on vless build (rc 0)", r8l.returncode == 0, "rc=%d %s" % (r8l.returncode, (r8l.stderr or "").strip()[:100]))
orig8 = w8.FREE_SOURCES_FILE
empty8 = Path(tmp8.name) / "empty_sources.json"
empty8.write_text("[]", encoding="utf-8")
w8.FREE_SOURCES_FILE = empty8
res8 = w8.fetch_free_tunnel_node()
w8.FREE_SOURCES_FILE = orig8
rec(8, "T01 fetch_free_tunnel_node offline-safe (empty temp sources -> None)", res8 is None, "patched FREE_SOURCES_FILE to temp empty file, no network")
src8 = json.loads(w8.SETTINGS.joinpath("free_node_sources.json").read_text(encoding="utf-8"))
src8_repos = ("0xRadikal/Free-v2ray-Configs", "Au1rxx/free-vpn-subscriptions", "barry-far/V2ray-Config")
rec(8, "T01 sources file: verified repos present, all https (offline, no network)",
    len(src8) >= 3 and all(u.startswith("https://") for u in src8) and all(any(r in u for u in src8) for r in src8_repos),
    "n=%d | %s" % (len(src8), " ; ".join(src8)))
rec(8, "T01 dns remote DoH with detour warp + strategy ipv4_only",
    (cfg_link.get("dns") or {}).get("strategy") == "ipv4_only" and any(s.get("detour") == "warp" for s in (cfg_link.get("dns") or {}).get("servers", [])),
    "strategy=%s" % (cfg_link.get("dns") or {}).get("strategy"))
try:
    w8.validate_outbound_type("bogus")
    guard8 = False
except ValueError:
    guard8 = True
rec(8, "T01 outbound type guard: vless/trojan ok, raises on unknown type",
    w8.validate_outbound_type("vless") == "vless" and w8.validate_outbound_type("trojan") == "trojan" and guard8,
    "guard_raises=%s" % guard8)

proc8 = subprocess.Popen([str(SB8), "run", "-c", str(pl8)], creationflags=f.CREATE)
time.sleep(3)
tl8 = subprocess.run(["tasklist", "/FI", "IMAGENAME eq sing-box.exe"], capture_output=True, text=True, creationflags=f.CREATE).stdout
rec(8, "T01 dry start sing-box.exe on vless build", proc8.poll() is None and "sing-box.exe" in tl8, "poll=%s tasklist=%s" % (proc8.poll() is None, "sing-box.exe" in tl8))
proc8.terminate()
try:
    proc8.wait(timeout=6)
except Exception:
    pass
tl8b = subprocess.run(["tasklist", "/FI", "IMAGENAME eq sing-box.exe"], capture_output=True, text=True, creationflags=f.CREATE).stdout
rec(8, "T01 dry stop sing-box.exe: exited, tasklist clean", proc8.poll() is not None and "sing-box.exe" not in tl8b, "poll=%s clean=%s" % (proc8.poll() is not None, "sing-box.exe" not in tl8b))
tmp8.cleanup()

# S4: clean stop - no engine processes, firewall rule removed, proxy registry clean
app.rollback()
tl = []
hits = []
for img in ("ciadpi.exe", "winws.exe", "winws2.exe", "sing-box.exe"):
    out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq " + img], capture_output=True, text=True, creationflags=f.CREATE).stdout
    tl.append(out)
    if img in out:
        hits.append(img)
rec(4, "no engine processes left", not hits, "hits: " + ",".join(hits) if hits else "tasklist clean")
fw = subprocess.run(["netsh", "advfirewall", "firewall", "show", "rule", "name=" + f.FW_RULE], capture_output=True, creationflags=f.CREATE).returncode
rec(4, "firewall rule removed", fw != 0, "show rule rc=%d" % fw)
enable, server = f.get_proxy()
pac = f.get_autoconfig()
rec(4, "proxy registry clean", enable == 0 and server == "" and pac == "", "enable=%d server=%r pac=%r" % (enable, server, pac))

import json as j9
import warp_gen as w9
prof9 = j9.loads((TOOL / "strategies.json").read_text(encoding="utf-8"))
w02_9 = [p for p in prof9["profiles"] if p["id"] == "W02"][0]["args"]
b_default = f.load_config().get("bypass_ru", True)
rec(9, "BYPASS default True when key absent", b_default is True, "config key absent, default True")
kept9 = f.filter_args_for_bypass(w02_9, True)
stripped9 = f.filter_args_for_bypass(w02_9, False)
rec(9, "BYPASS helper: hostlist kept on True, stripped on False",
    any(a.startswith("--hostlist") for a in kept9) and not any(a.startswith("--hostlist") for a in stripped9),
    "kept=%d stripped=%d" % (sum(a.startswith("--hostlist") for a in kept9), sum(a.startswith("--hostlist") for a in stripped9)))
fake9 = {"private_key": "x", "peer_public_key": "y", "endpoint": {"host": "188.114.99.3", "port": 2483}, "interface": {"ipv4": "", "ipv6": ""}}
cfg9 = w9.build_singbox(fake9, True, False)
rules9 = (cfg9.get("route") or {}).get("rules") or []
rec(9, "BYPASS route.rules present on True (action bypass in sing-box 1.14)", bool(rules9) and all(r.get("action") == "bypass" for r in rules9), "rules=%d" % len(rules9))
cfg9b = w9.build_singbox(fake9, False, False)
rules9b = (cfg9b.get("route") or {}).get("rules") or []
rec(9, "BYPASS no rules on False (all traffic via WARP)", not rules9b and (cfg9b.get("route") or {}).get("final") == "warp", "final=%s rules=%d" % ((cfg9b.get("route") or {}).get("final"), len(rules9b)))
gui9 = (TOOL / "fennotkvn_gui.py").read_text(encoding="utf-8", errors="replace")
rec(9, "GUI toggle BYPASS_TOGGLE_20261204 + Checkbutton", "BYPASS_TOGGLE_20261204" in gui9 and "Checkbutton" in gui9, "marker=%s check=%s" % ("BYPASS_TOGGLE_20261204" in gui9, "Checkbutton" in gui9))

# S10: GUI start via runtime python.exe from foreign cwd must not hit ModuleNotFoundError. Marker S10_ForeignCwd_20261204
cwd10 = Path("D:/AI/tmp")
cwd10.mkdir(parents=True, exist_ok=True)
proc10 = subprocess.Popen([str(TOOL / "runtime" / "python.exe"), str(TOOL / "fennotkvn_gui.py")], cwd=str(cwd10), stderr=subprocess.PIPE, creationflags=f.CREATE)
time.sleep(2)
alive10 = proc10.poll() is None
rec(10, "S10_ForeignCwd_20261204 process alive 2 s from foreign cwd (PID %d)" % proc10.pid, alive10, "poll=%s" % proc10.poll())
proc10.terminate()
try:
    proc10.wait(timeout=5)
except Exception:
    pass
err10 = proc10.stderr.read().decode(errors="replace")
rec(10, "S10_ForeignCwd_20261204 no ModuleNotFoundError in stderr", "ModuleNotFoundError" not in err10, err10.strip()[:200] or "clean")
pth10 = (TOOL / "runtime" / "python314._pth").read_text(encoding="utf-8", errors="replace").splitlines()
rec(10, "S10_ForeignCwd_20261204 python314._pth has line '..'", ".." in pth10, "pth lines: " + ",".join(pth10))
rec(10, "S10_ForeignCwd_20261204 gui sys.path.insert line present", "sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))" in gui_src, "anchor line ok")

# S11: GUI combobox unfiltered ids, T01 present, priorities, config, warp_gen ping2s. Marker S11_COMBOBOX_NOFILTER_20261204
rec(11, "S11_COMBOBOX_NOFILTER_20261204 gui marker + unfiltered ids listcomp (no engine filter)", "T01_START_AUTOFETCH_20261204" in gui_src and 'ids = [p["id"] for p in self.profiles]' in gui_src, "marker=%s idsline=%s" % ("T01_START_AUTOFETCH_20261204" in gui_src, 'ids = [p["id"] for p in self.profiles]' in gui_src))
rec(11, "T01 present in combobox ids", "T01" in [p["id"] for p in app.profiles], "ids: " + ",".join(p["id"] for p in app.profiles))
prio11 = {p["id"]: p["priority"] for p in app.profiles}
rec(11, "strategies.json W01 priority 1, W02 priority 99", prio11.get("W01") == 1 and prio11.get("W02") == 99, "W01=%s W02=%s" % (prio11.get("W01"), prio11.get("W02")))
rec(11, "config.json active_profile W01", f.load_config().get("active_profile") == "W01", "")
warp_src11 = (TOOL / "warp_gen.py").read_text(encoding="utf-8", errors="replace")
rec(11, "warp_gen T01_PING2S_20261204 and socket.create_connection timeout=2", "T01_PING2S_20261204" in warp_src11 and 'socket.create_connection((profile["host"], profile["port"]), timeout=2)' in warp_src11, "marker=%s pingline=%s" % ("T01_PING2S_20261204" in warp_src11, 'socket.create_connection((profile["host"], profile["port"]), timeout=2)' in warp_src11))

# S12: T01 direct system proxy + clean rollback (offline dry, fake winreg). Marker S12_T01_PROXY_20261204
class FakeCtx12:
    def __enter__(self):
        return "k"
    def __exit__(self, *a):
        return False

class FakeWinreg12:
    HKEY_CURRENT_USER = 1
    KEY_SET_VALUE = 2
    REG_DWORD = 4
    REG_SZ = 1
    def OpenKey(self, *a, **kw):
        return FakeCtx12()
    def SetValueEx(self, k, name, t, typ, val):
        CALLS12.append((name, val))
    def QueryValueEx(self, k, name):
        return ("",)
    def DeleteValue(self, k, name):
        CALLS12.append(("DEL", name))

CALLS12 = []
orig_winreg12 = f.winreg
orig_notify12 = f.notify
f.winreg = FakeWinreg12()
f.notify = lambda: None
f.set_proxy_direct(1080)
ok12 = ("ProxyEnable", 1) in CALLS12 and ("ProxyServer", "127.0.0.1:1080") in CALLS12 and ("ProxyOverride", "<local>;localhost;127.*;10.*;172.16.*;192.168.*") in CALLS12
rec(12, "S12_T01_PROXY_20261204 set_proxy_direct: ProxyEnable=1, ProxyServer=127.0.0.1:1080, ProxyOverride", ok12, "calls=%d" % len(CALLS12))
CALLS12.clear()
f.set_override("X")
rec(12, "set_override writes ProxyOverride value", ("ProxyOverride", "X") in CALLS12, str(CALLS12))
f.winreg = orig_winreg12
f.notify = orig_notify12
CALLS12.clear()
orig_sp12, orig_sa12, orig_so12 = f.set_proxy, f.set_autoconfig, f.set_override
f.set_proxy = lambda e, s: CALLS12.append(("proxy", e, s))
f.set_autoconfig = lambda v: CALLS12.append(("ac", v))
f.set_override = lambda v: CALLS12.append(("ov", v))
f.restore_proxy({"proxy_enable": 1, "proxy_server": "old", "proxy_override": "oldov", "auto_config_url": ""})
rec(12, "restore_proxy rolls back proxy_override from backup", ("ov", "oldov") in CALLS12, str(CALLS12))
f.set_proxy, f.set_autoconfig, f.set_override = orig_sp12, orig_sa12, orig_so12
stop12 = (TOOL / "STOP_ALL_NET.bat").read_text(encoding="utf-8", errors="replace")
rec(12, "STOP_ALL_NET.bat T01_PROXY_ROLLBACK_20261204 restores from proxy_backup.json incl. ProxyOverride", "T01_PROXY_ROLLBACK_20261204" in stop12 and "ProxyOverride" in stop12 and "proxy_backup.json" in stop12, "ok" if "T01_PROXY_ROLLBACK_20261204" in stop12 else "marker missing")

# S13: start_FENnotKVN.bat main launcher + start_kvn.bat wrapper. Marker S13_STARTBAT_20261204
b13 = TOOL / "start_FENnotKVN.bat"
t13 = b13.read_text(encoding="utf-8", errors="replace") if b13.is_file() else ""
ok13 = b13.is_file() and "T01_STARTBAT_20261204" in t13 and "RunAs" in t13 and "runtime\\pythonw.exe" in t13
rec(13, "S13_STARTBAT_20261204 start_FENnotKVN.bat exists with UAC + runtime pythonw", ok13, "exists=%s" % b13.is_file())
w13 = (TOOL / "start_kvn.bat").read_text(encoding="utf-8", errors="replace")
rec(13, "start_kvn.bat is wrapper: call %~dp0start_FENnotKVN.bat %*", 'call "%~dp0start_FENnotKVN.bat" %*' in w13, "ok" if 'call "%~dp0start_FENnotKVN.bat" %*' in w13 else "not wrapper")

# S14: Stage2 offline checks - file lines + source anchors. Marker TESTS_20261204_STAGE2
def src14(p):
    return p.read_text(encoding="utf-8", errors="replace")

hosts14 = ("x.com", "twitter.com", "twimg.com", "pbs.twimg.com", "abs.twimg.com", "t.co")
lines14 = [l.strip() for l in src14(TOOL / "files" / "list-youtube.txt").splitlines() if l.strip()]
bad14 = [h for h in hosts14 if lines14.count(h) != 1]
rec(14, "TESTS_20261204_STAGE2 list-youtube.txt exactly 1 line per twitter host", not bad14, "bad: " + ",".join(bad14) if bad14 else "lines=%d ok" % len(lines14))
g14 = src14(TOOL / "fennotkvn_gui.py")
w14 = src14(TOOL / "warp_gen.py")
rec(14, "gui states IDLE/BUSY/ACTIVE present", 'self.state = "IDLE"' in g14 and '"BUSY"' in g14 and '"ACTIVE"' in g14, "states ok")
rec(14, "gui literal after(90) BUSY fade and after(110) ACTIVE rotate", "after(90, self.animate)" in g14 and "after(110, self.animate)" in g14, "literals ok")
guard14 = re.search(r'if name == "IDLE":\s*\n\s*self\.f_idx = 0', g14) and re.search(r'def next_frame\(self\):\s*\n\s*if self\.state == "IDLE":\s*\n\s*return', g14)
rec(14, "guard IDLE frame 0 fixed in set_state, next_frame does not move", bool(guard14), "anchors ok" if guard14 else "guard missing")
rec(14, "gui color #4ADE80 ACTIVE and #94A3B8 for step 'Выключено'", '"#4ADE80" if self.planet.state == "ACTIVE"' in g14 and '"#94A3B8" if self.step_text == "Выключено"' in g14, "colors ok")
rec(14, "gui marker ANIM_STATES_20261204", "ANIM_STATES_20261204" in g14, "marker ok")
rec(14, "gui BUSY fade (_build_fade/self.fade) + ACTIVE text РЕЖИМ:", "_build_fade" in g14 and "self.fade" in g14 and "РЕЖИМ: " in g14, "fade ok")
rec(14, "warp_gen WARP autoreg v0a2483 marker WARP_REG_20261205", "v0a2483" in w14 and "WARP_REG_20261205" in w14 and "def register_warp(" in w14, "warp reg ok")
i_reality14 = w14.find("reality = [p for p in candidates if is_reality_candidate(p)]")
i_shuffle14 = w14.find("random.shuffle(rest)")
i_queue14 = w14.find("(reality + rest)")
rec(14, "warp_gen reality queue prioritized before random.shuffle, MAX_CANDIDATES = 25", i_reality14 != -1 and i_reality14 < i_shuffle14 and i_queue14 > i_shuffle14 and "MAX_CANDIDATES = 25" in w14, "pos reality=%d shuffle=%d queue=%d" % (i_reality14, i_shuffle14, i_queue14))
rec(14, "warp_gen progress=None param in fetch_free_tunnel_node", bool(re.search(r'def fetch_free_tunnel_node\([^\n]*progress=None', w14)), "param ok")
i_prog14 = w14.find("progress(idx, total, short_addr(profile))")
i_probe14 = w14.find("if instagram_alive(profile")
rec(14, "warp_gen progress call before IG probe", i_prog14 != -1 and i_probe14 != -1 and i_prog14 < i_probe14, "pos progress=%d probe=%d" % (i_prog14, i_probe14))
rec(14, "warp_gen marker T01_REALITY_PRIORITY_20261204", "T01_REALITY_PRIORITY_20261204" in w14, "marker ok")
t01_auto14 = re.search(r'def t01_auto\(self\):.*?(?=\n    def |\Z)', g14, re.S)
rec(14, "gui t01_auto passes progress= to fetch_free_tunnel_node + marker T01_PROGRESS_CALLBACK_20261204", bool(t01_auto14) and "T01_PROGRESS_CALLBACK_20261204" in g14 and "fetch_free_tunnel_node(proxy=proxy, progress=progress)" in t01_auto14.group(0), "block ok" if t01_auto14 else "t01_auto missing")

# S15: удобства (05.12) - tunnel_only, RTT, tray, autostart. Marker UX_20261205
w15 = src14(TOOL / "warp_gen.py")
g15 = src14(TOOL / "fennotkvn_gui.py")
win15 = src14(TOOL / "fennotkvn_win.py")
rec(15, "warp_gen tunnel_only route markers", "TUNNEL_ONLY_IP_BLOCKED_20261205" in w15 and "def load_t01_domains(" in w15 and "def load_tunnel_only(" in w15, "tunnel_only ok")
rec(15, "warp_gen probe_instagram_rtt marker T01_KEY_RTT_20261205", "T01_KEY_RTT_20261205" in w15 and "def probe_instagram_rtt(" in w15, "rtt ok")
rec(15, "gui tunnel checkbox + tray(pystray) + autostart", "tunnel_only_ip_blocked" in g15 and "def setup_tray(" in g15 and "pystray" in g15 and "def toggle_autostart(" in g15 and "Проверить ключ T01" in g15, "ux ok")
rec(15, "win autostart schtasks helpers", "def set_autostart(" in win15 and "FENnotKVN_AutoStart" in win15 and "def autostart_installed(" in win15, "autostart ok")
p15 = {"kind": "vless", "host": "1.2.3.4", "port": 443, "uuid": "u", "security": "tls", "sni": "a.com"}
c15 = w8.build_singbox(p15, bypass_ru=True, tunnel_only=True)
rec(15, "build_singbox tunnel_only: final direct + T01 domains -> warp", c15["route"]["final"] == "direct" and any(r.get("outbound") == "warp" for r in c15["route"].get("rules", [])), "route ok")
c15b = w8.build_singbox(p15, bypass_ru=True, tunnel_only=False)
rec(15, "build_singbox full-tunnel: final warp", c15b["route"]["final"] == "warp", "route full ok")

# S16: гибридный AUTO + постоянная шпаргалка. Marker HYBRID_AUTO_20261205
strat16 = json.loads((TOOL / "strategies.json").read_text(encoding="utf-8"))
auto16 = next((p for p in strat16["profiles"] if p.get("id") == "AUTO"), None)
rec(16, "strategies.json AUTO hybrid profile priority 0", bool(auto16) and auto16.get("engine") == "hybrid" and auto16.get("priority") == 0, "auto=%s" % (auto16 and auto16.get("engine")))
win16 = src14(TOOL / "fennotkvn_win.py")
rec(16, "config default active_profile AUTO (load_config setdefault)", '"active_profile", "AUTO"' in win16, "default ok")
rec(16, "win hybrid start_hybrid + t01 PAC + attempt hybrid", "def start_hybrid(" in win16 and "def start_t01_pac_server(" in win16 and 'profile.get("engine") == "hybrid"' in win16, "hybrid ok")
g16 = src14(TOOL / "fennotkvn_gui.py")
rec(16, "gui permanent legend card + AUTO start", "legend_lbl" in g16 and "AUTO (Гибрид)" in g16 and "def _start_auto(" in g16, "legend ok")

# S17: v2.0 multi-protocol (Xray XHTTP, anytls/hy2/tuic, winws2, line_diag). Marker FEN_V2_20261218
import tempfile as _tf17
import os as _os17
strat17 = json.loads((TOOL / "strategies.json").read_text(encoding="utf-8"))
ids17 = {p["id"]: p for p in strat17["profiles"]}
rec(17, "FEN_V2 strategies: X01 xray engine priority 2", (ids17.get("X01") or {}).get("engine") == "xray" and (ids17.get("X01") or {}).get("priority") == 2, "x01=%s" % (ids17.get("X01") or {}).get("engine"))
w02l = ids17.get("W02_LUA") or {}
rec(17, "FEN_V2 strategies: W02_LUA winws2 lua-desync + hostlist-auto", w02l.get("engine") == "winws2" and any("--lua-desync" in str(a) for a in w02l.get("args", [])) and any("--hostlist-auto" in str(a) for a in w02l.get("args", [])), "args=%d" % len(w02l.get("args", [])))
lua17 = [TOOL / "files" / "lua" / n for n in ("zapret-lib.lua", "zapret-antidpi.lua")]
rec(17, "FEN_V2 winws2 lua scripts present", all(p.is_file() and p.stat().st_size > 1000 for p in lua17), "lua=%s" % [p.name for p in lua17])
w17 = w8
u17 = {
    "anytls": "anytls://pass@1.2.3.4:443/?sni=a.example&fp=chrome",
    "hy2": "hysteria2://auth@1.2.3.4:443/?sni=a.example&insecure=1",
    "tuic": "tuic://123e4567-e89b-12d3-a456-426614174000:pw@1.2.3.4:443/?sni=a.example",
    "xhttp": "vless://123e4567-e89b-12d3-a456-426614174000@1.2.3.4:443/?type=xhttp&security=tls&sni=a.example&path=/x",
}
parsed17 = {k: w17.parse_link(v) for k, v in u17.items()}
rec(17, "FEN_V2 parse anytls/hy2/tuic", [parsed17[k]["kind"] for k in ("anytls", "hy2", "tuic")] == ["anytls", "hysteria2", "tuic"], "kinds=%s" % [parsed17[k]["kind"] for k in ("anytls", "hy2", "tuic")])
rec(17, "FEN_V2 parse vless type=xhttp -> transport xhttp + wants_xray", parsed17["xhttp"].get("transport") == "xhttp" and w17.wants_xray(parsed17["xhttp"]), "transport=%s" % parsed17["xhttp"].get("transport"))
tmp17 = _tf17.mkdtemp(prefix="fenv2test_")


def _sbcheck17(name, cfg):
    fp = _os17.path.join(tmp17, name + ".json")
    json.dump(cfg, open(fp, "w", encoding="utf-8"), ensure_ascii=False)
    p = subprocess.run([str(TOOL / "bin" / "sing-box.exe"), "check", "-c", fp], capture_output=True, text=True, errors="replace", creationflags=f.CREATE)
    return p.returncode


rc17 = (_sbcheck17("anytls", w17.build_singbox(parsed17["anytls"], bypass_ru=True, tunnel_only=True)),
        _sbcheck17("hy2", w17.build_singbox(parsed17["hy2"], bypass_ru=True, tunnel_only=True)),
        _sbcheck17("tuic", w17.build_singbox(parsed17["tuic"], bypass_ru=True, tunnel_only=True)))
rec(17, "FEN_V2 sing-box check anytls/hy2/tuic rc=0", rc17 == (0, 0, 0), "rc=%s" % (rc17,))
xr17 = w17.build_xray(parsed17["xhttp"], bypass_ru=True, tunnel_only=True)
xfp17 = _os17.path.join(tmp17, "xhttp.json")
json.dump(xr17, open(xfp17, "w", encoding="utf-8"), ensure_ascii=False)
xr_exe17 = TOOL / "bin" / "xray.exe"
rec(17, "FEN_V2 xray.exe present", xr_exe17.is_file() and xr_exe17.stat().st_size > 1000000, "size=%d" % (xr_exe17.stat().st_size if xr_exe17.is_file() else 0))
xp17 = subprocess.run([str(xr_exe17), "run", "-test", "-c", xfp17], capture_output=True, text=True, errors="replace", creationflags=f.CREATE)
rec(17, "FEN_V2 xray check xhttp config rc=0", xp17.returncode == 0, ((xp17.stdout + xp17.stderr).strip().splitlines()[-1] if (xp17.stdout + xp17.stderr).strip() else "rc=%d" % xp17.returncode))
rec(17, "FEN_V2 xray route: tunnel_only direct default + T01->warp", xr17["outbounds"][0]["tag"] == "direct" and any(r.get("outboundTag") == "warp" for r in xr17["routing"]["rules"]), "route ok")
import line_diag as ld17
m17a = ld17.best_mode({"services": [{"mechanism": "ip_block"}], "udp": {}})
m17b = ld17.best_mode({"services": [{"mechanism": "sni_drop"}], "udp": {}})
m17c = ld17.best_mode({"services": [{"mechanism": "ok"}], "udp": {}})
rec(17, "FEN_V2 line_diag best_mode ip_block->T01 sni->W02_LUA ok->W01", m17a == "T01" and m17b == "W02_LUA" and m17c == "W01", "%s/%s/%s" % (m17a, m17b, m17c))
g17 = src14(TOOL / "fennotkvn_gui.py")
rec(17, "FEN_V2 gui line diag button + apply best + import", "Тест линии" in g17 and "Применить лучший режим" in g17 and "import line_diag" in g17, "gui ok")
pt17 = json.loads((TOOL / "files" / "probes_top.json").read_text(encoding="utf-8"))
gv17 = next((s for s in pt17.get("social", []) if s.get("name") == "googlevideo.com"), {})
rec(17, "FEN_V2 googlevideo moved out of tunnel-only T01", gv17.get("supported_modes") != ["T01"] and "W01" in gv17.get("supported_modes", []), "modes=%s" % gv17.get("supported_modes"))

print("\n".join(OUT))
root.destroy()
