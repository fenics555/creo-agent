# V1 — FENnotKVN windows (SKILL_tool_template.md)
import atexit
import ctypes
import json
import secrets
import socket
import ssl
import struct
import subprocess
import sys
import time
import urllib.request
import threading
import winreg
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

TOOL = Path(__file__).resolve().parent
CREATE = getattr(subprocess, "CREATE_NO_WINDOW", 0)
LOG_LOCAL = TOOL / "data" / "log"
CTRL_HOST = "youtube.com"
CTRL_HOST2 = "i.ytimg.com"
REDIR_HOST = "redirector.googlevideo.com"
SOCKS_PORT = 1080
PROXY_OVERRIDE = "<local>;localhost;127.*;10.*;172.16.*;192.168.*"  # T01_DIRECT_PROXY_20261204
BIN = TOOL / "bin"
EXE = {"ciadpi": BIN / "ciadpi.exe", "winws": BIN / "winws.exe", "winws2": BIN / "winws2.exe", "sing-box": BIN / "sing-box.exe", "xray": BIN / "xray.exe"}
# FEN_V2_XRAY_20261218 — engines exposing a local SOCKS/mixed inbound on SOCKS_PORT
SOCKS_ENGINES = ("ciadpi", "sing-box", "xray")


def log(line):
    try:
        lp = json.loads(CONFIG.read_text(encoding="utf-8")).get("log_path", "")
        path = Path(lp) if lp else LOG_LOCAL / "FENnotKVN.log"
        path.parent.mkdir(parents=True, exist_ok=True)
    except Exception:
        path = LOG_LOCAL / "FENnotKVN.log"
        LOG_LOCAL.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(datetime.now().strftime("%Y-%m-%d %H:%M:%S") + " " + line + "\n")


def direct_probe(timeout=5, host=CTRL_HOST):
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    req = urllib.request.Request("https://" + host, headers={"User-Agent": "fennotkvn"})
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
            return r.status in (200, 301, 302, 404)
    except urllib.error.HTTPError as e:
        return e.code in (200, 301, 302, 404)
    except Exception:
        return False


def socks5_probe(timeout=5, port=SOCKS_PORT, probe_host=CTRL_HOST):
    try:
        s = socket.create_connection(("127.0.0.1", port), timeout=timeout)
        s.settimeout(timeout)
        s.sendall(b"\x05\x01\x00")
        if s.recv(2) != b"\x05\x00":
            s.close()
            return False
        host = probe_host.encode()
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
        t = ctx.wrap_socket(s, server_hostname=probe_host)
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


WARMUP_S = 2.8  # прогрев прозрачного DPI-движка (winws/winws2); единый источник для GUI


def attempt(profile, wait=5, retries=2, gap=0.5):
    t0 = time.time()
    if profile.get("engine") == "hybrid":
        # HYBRID_AUTO_20261205 — AUTO тестируется как W01 (DPI-контур)
        try:
            profs = json.loads((TOOL / "strategies.json").read_text(encoding="utf-8"))["profiles"]
            w01 = next((x for x in profs if x["id"] == "W01"), None)
        except Exception:
            w01 = None
        if w01 is None:
            return None, time.time() - t0
        profile = w01
    exe = EXE.get(profile["engine"])
    if exe is None or not exe.exists():
        return None, time.time() - t0
    if profile["engine"] == "sing-box" and not ensure_warp():
        return None, time.time() - t0
    proc = subprocess.Popen([str(exe)] + engine_args(profile), cwd=str(TOOL), creationflags=CREATE)
    try:
        warmup = wait if profile["engine"] == "ciadpi" else 2.8
        n = 1 if profile["engine"] == "ciadpi" else retries
        time.sleep(warmup)
        ok = False
        for i in range(n):
            if profile["engine"] in SOCKS_ENGINES:
                ok = socks5_probe() and socks5_probe(probe_host=CTRL_HOST2) and socks5_probe(probe_host=REDIR_HOST)
            else:
                ok = direct_probe() and direct_probe(host=CTRL_HOST2) and direct_probe(host=REDIR_HOST)
            if ok or i + 1 >= n:
                break
            time.sleep(gap)
    finally:
        stop_proc(proc)
    return ok, time.time() - t0


SETTINGS = TOOL / "settings"
CONFIG = SETTINGS / "config.json"
BACKUP = SETTINGS / "proxy_backup.json"
REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"
FW_RULE = "FENnotKVN_Block_QUIC"
PAC_PORT = 1081
PAC_URL = "http://127.0.0.1:1081/proxy.pac"


def load_config():
    try:
        cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    except Exception:
        cfg = {}
    cfg.setdefault("active_profile", "AUTO")
    return cfg


def save_config(cfg):
    SETTINGS.mkdir(parents=True, exist_ok=True)
    CONFIG.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
    log("config saved, active_profile " + str(cfg.get("active_profile", "")))


AUTOSTART_TASK = "FENnotKVN_AutoStart"


def autostart_installed():
    r = subprocess.run(["schtasks", "/Query", "/TN", AUTOSTART_TASK], capture_output=True, creationflags=CREATE)
    return r.returncode == 0


def set_autostart(enable):
    if enable:
        target = TOOL / "start_FENnotKVN.bat"
        cmd = '"' + str(target) + '"'
        r = subprocess.run(["schtasks", "/Create", "/TN", AUTOSTART_TASK, "/SC", "ONLOGON", "/RL", "HIGHEST", "/TR", cmd, "/F"],
                           capture_output=True, text=True, creationflags=CREATE)
    else:
        r = subprocess.run(["schtasks", "/Delete", "/TN", AUTOSTART_TASK, "/F"],
                           capture_output=True, text=True, creationflags=CREATE)
    log("autostart set=" + str(enable) + " rc=" + str(r.returncode))
    return r.returncode == 0


def filter_args_for_bypass(profile_args, bypass_ru):
    if bypass_ru:
        return list(profile_args)
    return [a for a in profile_args if not str(a).startswith("--hostlist")]


def engine_args(profile):
    args = list(profile["args"])
    if profile["engine"] in ("winws", "winws2"):
        args = filter_args_for_bypass(args, load_config().get("bypass_ru", True))
    return args


def stop_proc(proc, timeout=5):
    try:
        proc.terminate()
    except Exception as e:
        log("stop terminate failed pid " + str(proc.pid) + ": " + str(e))
        return None
    try:
        rc = proc.wait(timeout=timeout)
    except Exception:
        log("stop engine pid " + str(proc.pid) + " not exited within " + str(timeout) + "s")
        return None
    log("stop engine pid " + str(proc.pid) + " exit code " + str(rc))
    return rc


def load_backup():
    try:
        return json.loads(BACKUP.read_text(encoding="utf-8"))
    except Exception:
        return None


def ensure_warp():
    cfg_path = SETTINGS / "warp_config.json"
    if cfg_path.exists():
        return True
    try:
        import warp_gen
        prof_path = SETTINGS / "warp_profile.json"
        profile = None
        if prof_path.exists():
            profile = json.loads(prof_path.read_text(encoding="utf-8"))
            if profile.get("source") == "mock":
                profile = None
        if profile is None:
            profile = warp_gen.fetch_free_tunnel_node()
            if profile is not None:
                log("warp profile via auto-picked free node " + str(profile.get("source", "")))
                warp_gen.save_json(prof_path, profile)
        if profile is None:
            log("warp: no live node found; T01 unavailable (import key via GUI)")
            return False
        warp_gen.save_json(cfg_path, warp_gen.build_singbox(profile))
        log("warp config ensured via warp_gen (universal T01)")
        return True
    except Exception as e:
        log("warp gen failed: " + str(e))
        return False


def get_proxy():
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_PATH) as k:
        try:
            enable = winreg.QueryValueEx(k, "ProxyEnable")[0]
        except FileNotFoundError:
            enable = 0
        try:
            server = winreg.QueryValueEx(k, "ProxyServer")[0]
        except FileNotFoundError:
            server = ""
    return enable, server


def notify():
    wininet = ctypes.windll.wininet
    wininet.InternetSetOptionW(0, 37, 0, 0)
    wininet.InternetSetOptionW(0, 39, 0, 0)


def set_proxy(enable, server):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_PATH, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, "ProxyEnable", 0, winreg.REG_DWORD, int(enable))
        winreg.SetValueEx(k, "ProxyServer", 0, winreg.REG_SZ, str(server))
    notify()


def get_autoconfig():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_PATH) as k:
            return winreg.QueryValueEx(k, "AutoConfigURL")[0]
    except (FileNotFoundError, OSError):
        return ""


def set_autoconfig(value):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_PATH, 0, winreg.KEY_SET_VALUE) as k:
        if value:
            winreg.SetValueEx(k, "AutoConfigURL", 0, winreg.REG_SZ, str(value))
        else:
            try:
                winreg.DeleteValue(k, "AutoConfigURL")
            except OSError:
                pass
    notify()


def set_proxy_pac():
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_PATH, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, "ProxyEnable", 0, winreg.REG_DWORD, 1)
        try:
            winreg.DeleteValue(k, "ProxyServer")
        except OSError:
            pass
        winreg.SetValueEx(k, "AutoConfigURL", 0, winreg.REG_SZ, PAC_URL)
    notify()


def start_pac_server(port=SOCKS_PORT):
    body = ('function FindProxyForURL(url, host) { return "SOCKS5 127.0.0.1:' + str(port) + '"; }').encode()
    class PacHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/proxy.pac":
                self.send_response(200)
                self.send_header("Content-Type", "application/x-ns-proxy-autoconfig")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            else:
                self.send_response(404)
                self.end_headers()
        def log_message(self, fmt, *args):
            pass
    try:
        srv = HTTPServer(("127.0.0.1", PAC_PORT), PacHandler)
    except OSError as e:
        log("pac server failed: " + str(e))
        return None
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    log("pac server on 127.0.0.1:" + str(PAC_PORT))
    return srv


def start_t01_pac_server(port=SOCKS_PORT):
    # HYBRID_AUTO_20261205 — PAC: в SOCKS5 только домены класса T01, остальное DIRECT
    try:
        import warp_gen
        doms = warp_gen.load_t01_domains()
    except Exception:
        doms = []
    arr = ",".join('"' + d + '"' for d in doms)
    body = ('var T=[' + arr + '];'
            'function FindProxyForURL(url,host){'
            'for(var i=0;i<T.length;i++){if(dnsDomainIs(host,T[i]))return "SOCKS5 127.0.0.1:' + str(port) + '";}'
            'return "DIRECT";}').encode()

    class T01PacHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/proxy.pac":
                self.send_response(200)
                self.send_header("Content-Type", "application/x-ns-proxy-autoconfig")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            else:
                self.send_response(404)
                self.end_headers()

        def log_message(self, fmt, *args):
            pass
    try:
        srv = HTTPServer(("127.0.0.1", PAC_PORT), T01PacHandler)
    except OSError as e:
        log("t01 pac server failed: " + str(e))
        return None
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    log("t01 pac server on 127.0.0.1:" + str(PAC_PORT) + " domains=" + str(len(doms)))
    return srv


def start_hybrid(port=SOCKS_PORT):
    # HYBRID_AUTO_20261205 — AUTO: W01 всегда; sing-box tunnel_only при наличии ключа T01.
    # Возвращает (w01_proc, sb_proc|None).
    profiles = json.loads((TOOL / "strategies.json").read_text(encoding="utf-8"))["profiles"]
    w01 = next((p for p in profiles if p["id"] == "W01"), None)
    w01_proc = None
    if w01 and EXE["winws"].exists():
        w01_proc = subprocess.Popen([str(EXE["winws"])] + engine_args(w01), cwd=str(TOOL), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", creationflags=CREATE)
        log("hybrid: W01 DPI pid " + str(w01_proc.pid))
    sb_proc = None
    try:
        import warp_gen
        if warp_gen.has_real_node() and ensure_warp():
            sb_proc = subprocess.Popen([str(EXE["sing-box"]), "run", "-c", str(SETTINGS / "warp_config.json")], cwd=str(TOOL), creationflags=CREATE)
            log("hybrid: sing-box tunnel pid " + str(sb_proc.pid))
            start_t01_pac_server(port)
            set_proxy_pac()
        else:
            log("hybrid: no T01 key - W01 only")
    except Exception as e:
        log("hybrid: tunnel part failed: " + str(e))
    return w01_proc, sb_proc


def get_override():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_PATH) as k:
            return winreg.QueryValueEx(k, "ProxyOverride")[0]
    except (FileNotFoundError, OSError):
        return ""


def set_override(value):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_PATH, 0, winreg.KEY_SET_VALUE) as k:
        if value:
            winreg.SetValueEx(k, "ProxyOverride", 0, winreg.REG_SZ, str(value))
        else:
            try:
                winreg.DeleteValue(k, "ProxyOverride")
            except OSError:
                pass
    notify()


def set_proxy_direct(port=SOCKS_PORT):
    # T01_DIRECT_PROXY_20261204: direct system proxy via sing-box mixed inbound
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_PATH, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, "ProxyEnable", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(k, "ProxyServer", 0, winreg.REG_SZ, "127.0.0.1:" + str(port))
        winreg.SetValueEx(k, "ProxyOverride", 0, winreg.REG_SZ, PROXY_OVERRIDE)
    notify()


def restore_proxy(backup):
    set_proxy(backup.get("proxy_enable", 0), backup.get("proxy_server", ""))
    set_autoconfig(backup.get("auto_config_url", ""))
    set_override(backup.get("proxy_override", ""))
    log("proxy restored from backup (incl. override)")


def fw_add():
    r = subprocess.run(["netsh", "advfirewall", "firewall", "add", "rule", "name=" + FW_RULE, "dir=out", "protocol=UDP", "remoteport=443", "action=block"], capture_output=True, text=True, creationflags=CREATE)
    log("fw add " + r.stdout.strip())


def fw_del():
    r = subprocess.run(["netsh", "advfirewall", "firewall", "delete", "rule", "name=" + FW_RULE], capture_output=True, text=True, creationflags=CREATE)
    log("fw del " + r.stdout.strip())


def launch(profile, port):
    if profile is None:
        log("launch: no profile given")
        return None
    exe = EXE.get(profile["engine"])
    if exe is None or not exe.exists():
        log("launch: engine binary missing for profile " + str(profile.get("id", "")))
        return None
    args = [str(exe)] + engine_args(profile)
    if profile["engine"] == "ciadpi":
        args += ["-p", str(port)]
    if profile["engine"] == "winws2":
        # FEN_V2_WINWS2_20261218 — lua-desync needs files/lua/*.lua; skip gracefully if absent
        for a in profile["args"]:
            s = str(a)
            if s.startswith("--lua-init=@"):
                lp = TOOL / s.split("=", 1)[1].lstrip("@")
                if not lp.exists():
                    log("launch winws2 failed: lua scripts absent " + str(lp) + " (W02_LUA experimental)")
                    return None
    if profile["engine"] == "xray":
        # FEN_V2_XRAY_20261218 — native xray config generated by warp_gen.build_xray
        cfg = SETTINGS / "xray_config.json"
        if not cfg.exists():
            try:
                import warp_gen
                prof = json.loads((SETTINGS / "warp_profile.json").read_text(encoding="utf-8"))
                if warp_gen.wants_xray(prof):
                    warp_gen.save_json(cfg, warp_gen.build_xray(prof))
            except Exception as e:
                log("launch xray failed: config missing and generate failed " + str(e))
                return None
        if not cfg.exists():
            log("launch xray failed: settings/xray_config.json absent (import vless type=xhttp)")
            return None
    if profile["engine"] == "sing-box":
        # T02_TUNNEL_20261207 — у T02 свой готовый конфиг; T01 (warp_config.json) авто-генерим через ensure_warp
        cfg = None
        a = engine_args(profile)
        if "-c" in a:
            i = a.index("-c")
            if i + 1 < len(a):
                cfg = TOOL / a[i + 1]
        if cfg is None or cfg.name == "warp_config.json":
            if not ensure_warp():
                log("launch sing-box failed: settings/warp_config.json absent and ensure_warp failed, profile " + str(profile.get("id", "")))
                return None
        elif not cfg.exists():
            log("launch sing-box failed: config missing " + str(cfg) + ", profile " + str(profile.get("id", "")))
            return None
    return subprocess.Popen(args, cwd=str(TOOL), creationflags=CREATE)


def arg_profile():
    if "--profile" in sys.argv:
        i = sys.argv.index("--profile")
        if i + 1 < len(sys.argv):
            return sys.argv[i + 1]
    for a in sys.argv[1:]:
        if not a.startswith("--"):
            return a
    return None


def build_order(profiles, cfg, admin, req=None):
    by_id = {p["id"]: p for p in profiles}
    order = ([by_id.get(req)] if req else [])
    if admin:
        order += [p for p in sorted(profiles, key=lambda x: x["priority"]) if p["engine"] in ("winws", "winws2")]
    order += [by_id.get(cfg.get("active_profile", "W01")), by_id.get(cfg.get("fallback_profile", "C02"))]
    order += [p for p in sorted(profiles, key=lambda x: x["priority"]) if p not in order]
    return order


def run():
    t0 = time.time()
    cfg = load_config()
    port = int(cfg.get("port", SOCKS_PORT))
    profiles = json.loads((TOOL / "strategies.json").read_text(encoding="utf-8"))["profiles"]
    by_id = {p["id"]: p for p in profiles}
    req = arg_profile()
    if req:
        log("RUN requested profile " + req)
        if req not in by_id:
            log("RUN profile " + req + " not found in strategies.json")
            return 1
    bypass = cfg.get("bypass_ru", True)
    log("RUN bypass_ru " + str(bypass) + " (default True, config.json not rewritten)")
    admin = is_admin()
    order = build_order(profiles, cfg, admin, req)
    proc = chosen = None
    for p in order:
        if p is None or (p["mode"] == "admin" and not admin):
            continue
        proc = launch(p, port)
        if proc is None:
            continue
        if p["engine"] in SOCKS_ENGINES:
            ok = socks5_probe(timeout=8, port=port) and socks5_probe(timeout=8, port=port, probe_host=CTRL_HOST2)
        else:
            ok = direct_probe(timeout=8) and direct_probe(timeout=8, host=CTRL_HOST2)
        log("RUN " + p["id"] + " " + ("OK" if ok else "FAIL"))
        if ok:
            chosen = p
            break
        proc.terminate()
    if chosen is None:
        log("RUN no profile responded")
        return 1
    if admin:
        fw_add()
        atexit.register(fw_del)
        log("RUN firewall rule " + FW_RULE + " added (out UDP 443 block)")
    else:
        log("RUN not-admin, firewall QUIC rule skipped")
    if not cfg.get("auto_proxy", True):
        log("RUN auto_proxy off, serving only on " + str(port))
        try:
            proc.wait()
        except KeyboardInterrupt:
            pass
        finally:
            proc.terminate()
        return 0
    SETTINGS.mkdir(parents=True, exist_ok=True)
    backup = load_backup()
    if backup is None:
        enable, server = get_proxy()
        backup = {"proxy_enable": enable, "proxy_server": server, "proxy_override": get_override(), "auto_config_url": get_autoconfig(), "saved_at": datetime.now().isoformat()}
        BACKUP.write_text(json.dumps(backup, ensure_ascii=False), encoding="utf-8")
    log("RUN proxy backup: " + json.dumps(backup, ensure_ascii=False))
    atexit.register(restore_proxy, backup)
    atexit.register(lambda: proc.terminate())
    if chosen["engine"] in ("sing-box", "xray"):
        set_proxy_direct(port)
        log("RUN proxy ON direct 127.0.0.1:" + str(port) + " for " + chosen["id"] + " (T01_DIRECT_PROXY_20261204)")
    elif chosen["engine"] == "ciadpi":
        start_pac_server(port)
        set_proxy_pac()
        log("RUN proxy ON via PAC, profile " + chosen["id"] + ", socks port " + str(port))
    else:
        restore_proxy(backup)
        set_proxy(0, "")
        set_autoconfig("")
        set_override("")
        log("RUN transparent engine " + chosen["id"] + ", PAC proxy forced OFF")
    try:
        proc.wait()
    except KeyboardInterrupt:
        log("run interrupted")
    finally:
        rc = stop_proc(proc)
        if chosen and chosen["engine"] == "sing-box":
            log("RUN sing-box terminated cleanly, exit code " + str(rc) + " (socks5-only config, no TUN routes)")
    return 0


def proxy_off():
    backup = load_backup()
    fw_del()
    restore_proxy(backup if backup is not None else {"proxy_enable": 0, "proxy_server": ""})
    subprocess.run(["taskkill", "/F", "/IM", "ciadpi.exe"], capture_output=True, creationflags=CREATE)
    subprocess.run(["taskkill", "/F", "/IM", "sing-box.exe"], capture_output=True, creationflags=CREATE)
    log("proxy-off emergency done")
    return 0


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
    if "--run" in sys.argv:
        sys.exit(run())
    if "--proxy-off" in sys.argv:
        sys.exit(proxy_off())
    sys.exit(main())
