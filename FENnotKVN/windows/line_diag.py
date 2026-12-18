# line_diag.py — FENnotKVN v2.0 line diagnostic (FEN_V2_LINE_DIAG_20261218)
# Non-destructive, offline-safe, parallel (~3-4s). No system proxy changes.
# Returns per-service mechanism: ok / dns_filter / sni_drop / sni_rst / ip_block / waf / no_route.
import json
import socket
import ssl
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

MODULE_DIR = Path(__file__).resolve().parent

UNVER = ssl._create_unverified_context()
DNS_TIMEOUT = 2.5
CONNECT_TIMEOUT = 3.0
TLS_TIMEOUT = 3.5
UDP_TIMEOUT = 1.5

SERVICES = [
    ("youtube.com", "video"),
    ("googlevideo.com", "video"),
    ("twitch.tv", "video"),
    ("instagram.com", "social"),
    ("x.com", "social"),
    ("discord.com", "social"),
    ("web.telegram.org", "social"),
    ("chatgpt.com", "ai"),
    ("gemini.google.com", "ai"),
    ("github.com", "ai"),
]
CDN = ["cloudflare.com", "www.fastly.com", "gcore.com", "www.akamai.com"]
DOH = ["https://dns.google/dns-query", "https://cloudflare-dns.com/dns-query"]


def _dns_packet(name):
    q = b"\xab\xcd\x01\x00\x00\x01\x00\x00\x00\x00\x00\x00"
    for part in name.split("."):
        q += bytes([len(part)]) + part.encode()
    return q + b"\x00\x00\x01\x00\x01"


def sys_resolve(name):
    try:
        infos = socket.getaddrinfo(name, 443, proto=socket.IPPROTO_TCP)
        ips = []
        for i in infos:
            ip = i[4][0]
            if ip not in ips:
                ips.append(ip)
        return ips, None
    except Exception as e:
        return [], type(e).__name__


def doh_json(name, rtype="A"):
    for ip in ("1.1.1.1", "9.9.9.9"):
        try:
            url = "https://%s/dns-query?name=%s&type=%s" % (ip, name, rtype)
            req = urllib.request.Request(url, headers={"accept": "application/dns-json"})
            with urllib.request.urlopen(req, timeout=DNS_TIMEOUT, context=UNVER) as r:
                return json.loads(r.read().decode("utf-8", "ignore"))
        except Exception:
            continue
    return {}


def _doh_ok(url):
    try:
        req = urllib.request.Request(url, data=_dns_packet("example.com"), method="POST",
                                     headers={"content-type": "application/dns-message",
                                              "accept": "application/dns-message"})
        with urllib.request.urlopen(req, timeout=DNS_TIMEOUT, context=UNVER) as r:
            data = r.read()
        return ((data[6] << 8) | data[7]) > 0
    except Exception:
        return False


def _tls(name, ip):
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    try:
        with socket.create_connection((ip, 443), timeout=CONNECT_TIMEOUT) as raw:
            with ctx.wrap_socket(raw, server_hostname=name) as ss:
                return "OK", ss.version()
    except socket.timeout:
        return "TIMEOUT", ""
    except ConnectionResetError:
        return "RST", ""
    except ssl.SSLError as e:
        m = str(e).lower()
        return ("RST" if ("eof" in m or "reset" in m) else "SSLERR"), ""
    except OSError as e:
        return "ERR:" + type(e).__name__, ""


def _http(name, ip):
    try:
        s = socket.create_connection((ip, 443), timeout=CONNECT_TIMEOUT)
        ss = UNVER.wrap_socket(s, server_hostname=name)
        ss.sendall(b"GET / HTTP/1.1\r\nHost: " + name.encode() +
                   b"\r\nUser-Agent: Mozilla/5.0\r\nConnection: close\r\n\r\n")
        line = ss.recv(256).split(b"\r\n", 1)[0].decode("latin1")
        ss.close()
        parts = line.split(" ")
        return parts[1] if len(parts) > 1 else "?"
    except Exception:
        return "-"


def _udp(ip, port, payload):
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(UDP_TIMEOUT)
        s.connect((ip, port))
        s.send(payload)
        try:
            s.recv(1200)
            return "REPLY"
        except socket.timeout:
            return "TIMEOUT"
        except ConnectionResetError:
            return "ICMP_RESET"
        finally:
            s.close()
    except Exception as e:
        return "ERR:" + type(e).__name__


def _ipv6_ok():
    try:
        s = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
        s.settimeout(CONNECT_TIMEOUT)
        s.connect(("2606:4700:4700::1111", 443, 0, 0))
        s.close()
        return True
    except Exception:
        return False


def _classify(r):
    if r["tcp"] == "TIMEOUT" or r["tcp"].startswith("ERR"):
        return "ip_block"
    if r["dns"] in ("SYS_FAIL_DOH_OK", "STUB"):
        return "dns_filter"
    if r["tls"] == "RST":
        return "sni_rst"
    if r["tls"] == "TIMEOUT":
        return "sni_drop"
    if str(r["http"]).startswith("4"):
        return "waf"
    if r["tls"] == "OK":
        return "ok"
    return "no_route"


def _probe_service(item):
    name, grp = item
    r = {"name": name, "group": grp}
    sips, serr = sys_resolve(name)
    d = doh_json(name)
    dips = [a.get("data") for a in d.get("Answer", []) if a.get("type") == 1]
    r["sys_ips"] = sips[:2]
    r["doh_ips"] = dips[:2]
    if sips and any(x in ("0.0.0.0", "127.0.0.1") for x in sips):
        r["dns"] = "STUB"
    elif not sips and dips:
        r["dns"] = "SYS_FAIL_DOH_OK"
    elif not sips and not dips:
        r["dns"] = "NOT_RESOLVED"
    else:
        r["dns"] = "OK"
    ip = sips[0] if sips else (dips[0] if dips else None)
    r["ip"] = ip
    if not ip:
        r.update({"tcp": "NOIP", "tls": "-", "http": "-"})
        r["mechanism"] = "no_route"
        return r
    try:
        s = socket.create_connection((ip, 443), timeout=CONNECT_TIMEOUT)
        s.close()
        r["tcp"] = "OK"
    except socket.timeout:
        r["tcp"] = "TIMEOUT"
    except OSError as e:
        r["tcp"] = "ERR:" + type(e).__name__
    if r["tcp"] == "OK":
        r["tls"], r["tls_ver"] = _tls(name, ip)
        r["http"] = _http(name, ip) if r["tls"] == "OK" else "-"
    else:
        r["tls"], r["http"] = "-", "-"
    r["mechanism"] = _classify(r)
    return r


def _cdn_probe(name):
    ip = None
    sips, _ = sys_resolve(name)
    if sips:
        ip = sips[0]
    if not ip:
        return {"name": name, "tls": "NOIP"}
    tls, ver = _tls(name, ip)
    return {"name": name, "ip": ip, "tls": tls, "ver": ver}


def run_probe(timeout=None):
    # timeout kept for API symmetry; per-op timeouts bound the run (~3-4s)
    out = {"services": [], "cdn": [], "doh": {}, "udp": {}, "ipv6": False, "ech": "unknown"}
    try:
        with ThreadPoolExecutor(max_workers=8) as ex:
            futs = [ex.submit(_probe_service, s) for s in SERVICES]
            out["services"] = [f.result() for f in futs]
        with ThreadPoolExecutor(max_workers=4) as ex:
            out["cdn"] = list(ex.map(_cdn_probe, CDN))
        with ThreadPoolExecutor(max_workers=2) as ex:
            out["doh"] = dict(zip([u.split("/")[2] for u in DOH], list(ex.map(_doh_ok, DOH))))
        out["udp"] = {
            "udp53": _udp("1.1.1.1", 53, _dns_packet("example.com")),
            "udp443": _udp("1.1.1.1", 443, b"\x00" * 600),
        }
        out["ipv6"] = _ipv6_ok()
        ech = doh_json("crypto.cloudflare.com", "HTTPS")
        out["ech"] = "ech" if "ech" in json.dumps(ech) else "no_ech"
    except Exception as e:
        out["error"] = type(e).__name__
    out["best_mode"] = best_mode(out)
    return out


def best_mode(res):
    mech = [s.get("mechanism") for s in res.get("services", [])]
    if res.get("udp", {}).get("udp53") == "REPLY" and res.get("udp", {}).get("udp443") == "TIMEOUT":
        # QUIC filtered: never recommend QUIC transports
        pass
    if any(m in ("ip_block", "dns_filter") for m in mech):
        return "T01"
    if any(m in ("sni_drop", "sni_rst") for m in mech):
        return "W02_LUA"
    if any(m == "waf" for m in mech):
        return "T02"
    return "W01"


def summary(res):
    n = len(res.get("services", []))
    cnt = {}
    for s in res.get("services", []):
        cnt[s.get("mechanism")] = cnt.get(s.get("mechanism"), 0) + 1
    return "services=%d %s best=%s ipv6=%s doh=%s udp53=%s udp443=%s ech=%s" % (
        n, cnt, res.get("best_mode"), res.get("ipv6"), res.get("doh"),
        res.get("udp", {}).get("udp53"), res.get("udp", {}).get("udp443"), res.get("ech"))
