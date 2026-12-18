#!/usr/bin/env python3
# warp_gen.py - universal T01 generator for sing-box 1.14 (wgcf registration removed: server 400).
# Sources: WireGuard .conf ([Interface]/[Peer]), links vless:// / trojan:// (Reality/TLS),
#          mock profile for offline S8, auto-pick free node from settings/free_node_sources.json
#          (direct or via local SOCKS5 :1080 when C03 is running). No URLs are hardcoded by guess.
# Output files:
#   settings/warp_profile.json - universal profile (kind: wireguard|vless|trojan), created
#   settings/warp_config.json  - sing-box: mixed inbound :1080 + outbound by kind,
#                                route.rules direct for .ru/.su + private nets when bypass_ru
# Usage: python warp_gen.py [--force] [file.conf or vless://... or trojan://...] [--proxy host:port]

import base64
import json
import random
import secrets
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
SETTINGS = BASE / "settings"
FREE_SOURCES_FILE = SETTINGS / "free_node_sources.json"

def b64(data):
    return base64.b64encode(data).decode("ascii")


def now_iso():
    return datetime.now(timezone.utc).isoformat()


T01_MARKER = "T01_UNIVERSAL_20261204"
# FEN_V2_MULTIPROTO_20261218 — sing-box 1.14 outbound kinds; xray handled separately (build_xray)
OUTBOUND_TYPE_GUARD_20261204 = ("wireguard", "vless", "trojan", "shadowsocks", "anytls", "hysteria2", "tuic")
XRAY_TRANSPORTS = ("xhttp", "splithttp", "ws", "grpc", "h2", "httpupgrade")


def validate_outbound_type(kind):
    # OUTBOUND_TYPE_GUARD_20261204 - guard against sing-box 'unknown outbound type:'
    if kind not in OUTBOUND_TYPE_GUARD_20261204:
        raise ValueError("unknown outbound type: %s" % kind)
    return kind
CREATE = getattr(subprocess, "CREATE_NO_WINDOW", 0)
IG_CHECK_URL = "https://www.instagram.com/"
IG_LIVE_CODES = {200, 301, 302}
IG_CHECK_PORT = 1082
IG_CHECK_TIMEOUT = 12
MAX_CANDIDATES = 25
COLLECT_CAP = 5000
TCP_WORKERS = 64


def parse_wg_conf(text):
    profile = {
        "kind": "wireguard",
        "private_key": "",
        "peer_public_key": "",
        "local_address": [],
        "allowed_ips": ["0.0.0.0/0", "::/0"],
        "endpoint": {"host": "", "port": 51820},
        "created": now_iso(),
    }
    section = ""
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("["):
            section = line.strip("[]").lower()
            continue
        key, _, value = line.partition("=")
        key = key.strip().lower()
        value = value.strip()
        if section == "interface" and key == "privatekey":
            profile["private_key"] = value
        elif section == "interface" and key == "address":
            profile["local_address"] = [a.strip() for a in value.split(",") if a.strip()]
        elif section == "peer" and key == "publickey":
            profile["peer_public_key"] = value
        elif section == "peer" and key == "endpoint":
            host, _, port = value.rpartition(":")
            profile["endpoint"] = {"host": host, "port": int(port) if port.isdigit() else 51820}
        elif section == "peer" and key == "allowedips":
            profile["allowed_ips"] = [a.strip() for a in value.split(",") if a.strip()]
    if not profile["private_key"] or not profile["peer_public_key"]:
        raise ValueError("conf: missing PrivateKey/PublicKey")
    return profile


def _query_params(head):
    query = head.partition("?")[2]
    params = {}
    for part in query.split("&"):
        if "=" in part:
            key, _, value = part.partition("=")
            params[key] = urllib.parse.unquote(value)
    return params


def parse_vless_url(url):
    body = url.split("://", 1)[1]
    head, _, name = body.partition("#")
    userinfo, _, hostport = head.partition("?")[0].rpartition("@")
    if not userinfo:
        userinfo, _, hostport = head.partition("?")[0].partition(":")
    params = _query_params(head)
    host, _, port = hostport.rpartition(":")
    if not userinfo or not host:
        raise ValueError("vless: missing uuid/host")
    return {
        "kind": "vless",
        "uuid": userinfo,
        "host": host,
        "port": int(port) if port.isdigit() else 443,
        "type": params.get("type", "tcp"),
        "security": params.get("security", "tls"),
        "sni": params.get("sni", ""),
        "pbk": params.get("pbk", ""),
        "sid": params.get("sid", ""),
        "flow": params.get("flow", ""),
        "fingerprint": params.get("fp", params.get("fingerprint", "")),
        "transport": ("xhttp" if params.get("type") in ("xhttp", "splithttp") else params.get("type", "tcp")),
        "path": params.get("path", ""),
        "host_header": params.get("host", ""),
        "name": name or "auto-node",
        "created": now_iso(),
    }


def parse_trojan_url(url):
    body = url.split("://", 1)[1]
    head, _, name = body.partition("#")
    password, _, hostport = head.partition("?")[0].partition("@")
    params = _query_params(head)
    host, _, port = hostport.rpartition(":")
    if not password or not host:
        raise ValueError("trojan: missing password/host")
    return {
        "kind": "trojan",
        "password": password,
        "host": host,
        "port": int(port) if port.isdigit() else 443,
        "type": params.get("type", "tcp"),
        "security": params.get("security", "tls"),
        "sni": params.get("sni", ""),
        "fingerprint": params.get("fp", params.get("fingerprint", "")),
        "transport": ("xhttp" if params.get("type") in ("xhttp", "splithttp") else params.get("type", "tcp")),
        "path": params.get("path", ""),
        "host_header": params.get("host", ""),
        "name": name or "auto-node",
        "created": now_iso(),
    }


def parse_anytls_url(url):
    # FEN_V2_ANYTLS_20261218 — anytls://password@host:port/?sni=&fp=
    body = url.split("://", 1)[1]
    head, _, name = body.partition("#")
    password, _, hostport = head.partition("?")[0].partition("@")
    params = _query_params(head)
    host, _, port = hostport.rpartition(":")
    if not password or not host:
        raise ValueError("anytls: missing password/host")
    return {
        "kind": "anytls",
        "password": password,
        "host": host,
        "port": int(port) if port.isdigit() else 443,
        "sni": params.get("sni", ""),
        "fingerprint": params.get("fp", params.get("fingerprint", "")),
        "name": name or "anytls-node",
        "created": now_iso(),
    }


def parse_hy2_url(url):
    # FEN_V2_HY2_20261218 — hysteria2://auth@host:port/?sni=&insecure=1&obfs=salamander&obfs-password=
    body = url.split("://", 1)[1]
    head, _, name = body.partition("#")
    auth, _, hostport = head.partition("?")[0].partition("@")
    params = _query_params(head)
    host, _, port = hostport.rpartition(":")
    if not auth or not host:
        raise ValueError("hysteria2: missing auth/host")
    return {
        "kind": "hysteria2",
        "password": auth,
        "host": host,
        "port": int(port) if port.isdigit() else 443,
        "sni": params.get("sni", ""),
        "insecure": params.get("insecure", "") in ("1", "true", "True"),
        "obfs": params.get("obfs", ""),
        "obfs_password": params.get("obfs-password", params.get("obfs_password", "")),
        "up_mbps": int(params.get("upmbps", params.get("up_mbps", 0)) or 0),
        "down_mbps": int(params.get("downmbps", params.get("down_mbps", 0)) or 0),
        "name": name or "hy2-node",
        "created": now_iso(),
    }


def parse_tuic_url(url):
    # FEN_V2_TUIC_20261218 — tuic://uuid:password@host:port/?sni=&congestion_control=bbr
    body = url.split("://", 1)[1]
    head, _, name = body.partition("#")
    userinfo, _, hostport = head.partition("?")[0].rpartition("@")
    params = _query_params(head)
    uuid, _, password = userinfo.partition(":")
    host, _, port = hostport.rpartition(":")
    if not uuid or not host:
        raise ValueError("tuic: missing uuid/host")
    return {
        "kind": "tuic",
        "uuid": uuid,
        "password": password,
        "host": host,
        "port": int(port) if port.isdigit() else 443,
        "sni": params.get("sni", ""),
        "congestion": params.get("congestion_control", params.get("congestion", "bbr")),
        "name": name or "tuic-node",
        "created": now_iso(),
    }


def parse_link(url):
    u = url.strip()
    if u.startswith("vless://"):
        return parse_vless_url(u)
    if u.startswith("trojan://"):
        return parse_trojan_url(u)
    if u.startswith("anytls://"):
        return parse_anytls_url(u)
    if u.startswith("hysteria2://") or u.startswith("hy2://"):
        return parse_hy2_url(u)
    if u.startswith("tuic://"):
        return parse_tuic_url(u)
    raise ValueError("link: vless:// / trojan:// / anytls:// / hy2:// / tuic:// expected")


def mock_profile():
    return {
        "kind": "wireguard",
        "private_key": secrets.token_bytes(32).hex(),
        "peer_public_key": b64(secrets.token_bytes(32)),
        "local_address": ["172.16.0.2/32", "fd02:db0c:20d0:719a:7aa8:1a40:c2a5:3093/128"],
        "allowed_ips": ["0.0.0.0/0", "::/0"],
        "endpoint": {"host": "127.0.0.1", "port": 51820},
        "source": "mock",
        "created": now_iso(),
    }


WARP_REG_ENDPOINT = "v0a2483"
WARP_REG_API = "api.cloudflareclient.com"
WARP_REG_MARKER = "WARP_REG_20261205"


def _port_open(host, port, timeout=0.4):
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def register_warp(timeout=25, engine_port=1080):
    # WARP_REG_20261205 — авторегистрация Cloudflare WARP через /v0a2483/reg.
    # SNI api.cloudflareclient.com режется DPI, поэтому запрос идёт через локальный SOCKS5 ciadpi (C03),
    # который поднимается сам при необходимости и глушится после.
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
    from cryptography.hazmat.primitives import serialization as _ser
    priv = X25519PrivateKey.generate()
    priv_b64 = base64.b64encode(priv.private_bytes(_ser.Encoding.Raw, _ser.PrivateFormat.Raw, _ser.NoEncryption())).decode()
    key_b64 = base64.b64encode(priv.public_key().public_bytes(_ser.Encoding.Raw, _ser.PublicFormat.Raw)).decode()
    body = {"key": key_b64, "install_id": "", "fcm_token": "", "tos": "2021-09-14T00:00:00.000+00:00",
            "model": "PC", "serial_number": "", "locale": "en_US"}
    data = json.dumps(body).encode()
    orig = socket.socket
    engine = None
    try:
        if not _port_open("127.0.0.1", engine_port):
            exe = BASE / "bin" / "ciadpi.exe"
            if exe.exists():
                engine = subprocess.Popen([str(exe), "-b", "16384", "--split", "2", "--disorder", "1", "--tlsrec", "1+s", "-p", str(engine_port)],
                                          cwd=str(BASE), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=CREATE)
                for _ in range(40):
                    if _port_open("127.0.0.1", engine_port):
                        break
                    time.sleep(0.25)
        import socks
        socks.setdefaultproxy(socks.PROXY_TYPE_SOCKS5, "127.0.0.1", engine_port)
        socket.socket = socks.socksocket
        url = "https://%s/%s/reg" % (WARP_REG_API, WARP_REG_ENDPOINT)
        req = urllib.request.Request(url, data=data, method="POST", headers={
            "Content-Type": "application/json; charset=UTF-8", "User-Agent": "okhttp/3.12.1",
            "CF-Client-Version": "a-6.30-2158", "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            reg = json.loads(resp.read().decode("utf-8", "ignore"))
    finally:
        socket.socket = orig
        if engine is not None:
            engine.terminate()
            try:
                engine.wait(timeout=5)
            except Exception:
                engine.kill()
    c = reg.get("config") or {}
    peers = c.get("peers") or []
    if not peers:
        raise ValueError("warp reg: no peers in response")
    peer = peers[0]
    addr = (c.get("interface") or {}).get("addresses") or {}
    local = []
    if addr.get("v4"):
        local.append(addr["v4"] if "/" in addr["v4"] else addr["v4"] + "/32")
    if addr.get("v6"):
        local.append(addr["v6"] if "/" in addr["v6"] else addr["v6"] + "/128")
    ep = peer.get("endpoint") or {}
    hp = ep.get("host", "")
    h, _, p = hp.rpartition(":")
    return {
        "kind": "wireguard",
        "private_key": priv_b64,
        "peer_public_key": peer.get("public_key", ""),
        "local_address": local or ["172.16.0.2/32"],
        "allowed_ips": ["0.0.0.0/0", "::/0"],
        "endpoint": {"host": h or hp, "port": int(p) if p.isdigit() else 2408},
        "source": "warp",
        "created": now_iso(),
    }


def download_text(url, timeout):
    req = urllib.request.Request(url, headers={"User-Agent": "FENnotKVN/1.6"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", "replace")


def decode_source_text(text):
    # T01_B64_SOURCE_20261204 - Au1rxx publishes a base64 subscription (v2ray-base64.txt)
    if "vless://" in text or "trojan://" in text:
        return text
    try:
        compact = "".join(text.split())
        decoded = base64.b64decode(compact + "=" * (-len(compact) % 4)).decode("utf-8", "replace")
        if "vless://" in decoded or "trojan://" in decoded:
            return decoded
    except Exception:
        pass
    return text


def instagram_alive(profile, timeout=IG_CHECK_TIMEOUT, plain_socket=None):
    # T01_IGCHECK_20261204 - real HTTP/TLS answer via launched sing-box test instance, stopped after
    exe = BASE / "bin" / "sing-box.exe"
    if not exe.exists():
        return False
    plain = plain_socket or socket.socket
    patched = socket.socket
    cfg = build_singbox(profile)
    try:
        cfg["inbounds"][0]["listen_port"] = IG_CHECK_PORT
    except (KeyError, IndexError, TypeError):
        return False
    tmp = SETTINGS / "ig_check_config.json"
    save_json(tmp, cfg)
    code = None
    proc = None
    try:
        socket.socket = plain
        proc = subprocess.Popen([str(exe), "run", "-c", str(tmp)], creationflags=CREATE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(10):
            try:
                with plain(("127.0.0.1", IG_CHECK_PORT), timeout=2):
                    break
            except Exception:
                time.sleep(0.5)
        else:
            return False
        proxy_url = "http://127.0.0.1:" + str(IG_CHECK_PORT)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy_url, "https": proxy_url}))
        try:
            resp = opener.open(IG_CHECK_URL, timeout=timeout)
            code = getattr(resp, "status", None) or resp.getcode()
        except urllib.error.HTTPError as e:
            code = e.code
    except Exception:
        return False
    finally:
        socket.socket = patched
        if proc is not None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except Exception:
                pass
    return code in IG_LIVE_CODES


def probe_instagram_rtt(profile, timeout=IG_CHECK_TIMEOUT, port=IG_CHECK_PORT):
    # T01_KEY_RTT_20261205 — быстрый замер отклика https://www.instagram.com/ через временный sing-box
    exe = BASE / "bin" / "sing-box.exe"
    if not exe.exists():
        return False, None
    cfg = build_singbox(profile)
    try:
        cfg["inbounds"][0]["listen_port"] = port
    except (KeyError, IndexError, TypeError):
        return False, None
    tmp = SETTINGS / "ig_check_config.json"
    save_json(tmp, cfg)
    proc = None
    code = None
    ms = None
    try:
        proc = subprocess.Popen([str(exe), "run", "-c", str(tmp)], creationflags=CREATE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(12):
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=2):
                    break
            except Exception:
                time.sleep(0.4)
        else:
            return False, None
        proxy_url = "http://127.0.0.1:" + str(port)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy_url, "https": proxy_url}))
        t0 = time.time()
        try:
            resp = opener.open(IG_CHECK_URL, timeout=timeout)
            code = getattr(resp, "status", None) or resp.getcode()
        except urllib.error.HTTPError as e:
            code = e.code
        ms = int((time.time() - t0) * 1000)
    except Exception:
        return False, None
    finally:
        if proc is not None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except Exception:
                pass
    return code in IG_LIVE_CODES, ms


def short_addr(profile):
    host = profile.get("host") or (profile.get("endpoint") or {}).get("host", "")
    port = profile.get("port") or (profile.get("endpoint") or {}).get("port", 0)
    return f"{host}:{port}"


def is_reality_candidate(profile):
    return profile.get("kind") == "vless" and profile.get("security") == "reality"


def has_real_node():
    # T01_REALNODE_GUARD_20261204 - a mock profile must not block re-fetch
    p = SETTINGS / "warp_profile.json"
    try:
        return json.loads(p.read_text(encoding="utf-8")).get("source") != "mock"
    except (OSError, ValueError):
        return False


def _tcp_alive(profile, timeout=2):
    # T01_PING2S_20261204 + T01_TCP_PREFILTER_20261204 - fast parallel TCP-ping prefilter
    try:
        with socket.create_connection((profile["host"], profile["port"]), timeout=2):
            return True
    except Exception:
        return False


def _tcp_prefilter(candidates, workers=TCP_WORKERS):
    import concurrent.futures as cf
    alive = []
    if not candidates:
        return alive
    with cf.ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(_tcp_alive, c): c for c in candidates}
        for f in cf.as_completed(futs):
            try:
                if f.result():
                    alive.append(futs[f])
            except Exception:
                pass
    return alive


def fetch_free_tunnel_node(proxy=None, timeout=15, max_candidates=MAX_CANDIDATES, progress=None):
    try:
        sources = json.loads(FREE_SOURCES_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        sources = []
    if not sources:
        return None
    orig_socket = socket.socket
    candidates = []
    try:
        if proxy:
            import socks
            phost, _, pport = proxy.partition(":")
            socks.setdefaultproxy(socks.PROXY_TYPE_SOCKS5, phost, int(pport))
            socket.socket = socks.socksocket
        for url in sources:
            try:
                text = download_text(url, timeout)
            except Exception:
                if proxy:
                    continue
                # T01_C03FALLBACK_20261204 - list download via local SOCKS5 :1080 when C03 is running
                try:
                    import socks
                    socks.setdefaultproxy(socks.PROXY_TYPE_SOCKS5, "127.0.0.1", 1080)
                    socket.socket = socks.socksocket
                    text = download_text(url, timeout)
                except Exception:
                    continue
            text = decode_source_text(text)
            for line in text.splitlines():
                line = line.strip()
                if line.startswith("vless://") or line.startswith("trojan://"):
                    try:
                        profile = parse_link(line)
                    except ValueError:
                        continue
                    profile["source"] = url
                    candidates.append(profile)
                    if len(candidates) >= COLLECT_CAP:
                        break
            if len(candidates) >= COLLECT_CAP:
                break
        # T01_REALITY_PRIORITY_20261204 — security=reality first, rest shuffled, queue <= max_candidates;
        # progress(номер, всего, short-адрес) перед каждой живой IG-пробе, при успехе — победившим адресом
        reality = [p for p in candidates if is_reality_candidate(p)]
        rest = [p for p in candidates if not is_reality_candidate(p)]
        random.shuffle(rest)
        reality = _tcp_prefilter(reality)
        if len(reality) < max_candidates:
            rest = _tcp_prefilter(rest)
        queue = (reality + rest)[:max_candidates]
        total = len(queue)
        for idx, profile in enumerate(queue, 1):
            if idx > max_candidates:
                return None
            if progress is not None:
                try:
                    progress(idx, total, short_addr(profile))
                except Exception:
                    pass
            if instagram_alive(profile, plain_socket=orig_socket):
                if progress is not None:
                    try:
                        progress(idx, total, short_addr(profile))
                    except Exception:
                        pass
                save_json(SETTINGS / "warp_profile.json", profile)
                return profile
        return None
    finally:
        socket.socket = orig_socket


RU_DOMAIN_SUFFIXES = [
    ".ru", ".рф", ".su", "yandex.ru", "vk.com", "gosuslugi.ru",
    "sberbank.ru", "tbank.ru", "ozon.ru", "wildberries.ru",
]


def load_bypass_ru():
    cfg_path = SETTINGS / "config.json"
    try:
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return True
    return bool(cfg.get("bypass_ru", True))


def load_tunnel_only():
    cfg_path = SETTINGS / "config.json"
    try:
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return True
    return bool(cfg.get("tunnel_only_ip_blocked", True))


def load_t01_domains():
    # TUNNEL_ONLY_IP_BLOCKED_20261205 — домены сервисов класса T01 (только T01) из probes_top.json
    try:
        data = json.loads((BASE / "files" / "probes_top.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    out = []
    for cat in ("social", "messengers"):
        for svc in data.get(cat, []):
            if svc.get("supported_modes", []) == ["T01"]:
                out += [d for d in svc.get("domains", []) if d]
    return out


def build_dns():
    # REMOTE_DOH_DNS_20261204 - remote DoH through the tunnel outbound; RU/local suffixes -> local resolver
    return {
        "servers": [
            {"type": "https", "tag": "remote", "server": "1.1.1.1", "detour": "warp"},
            {"type": "local", "tag": "local"},
        ],
        "rules": [{"domain_suffix": RU_DOMAIN_SUFFIXES, "server": "local"}],
        "final": "remote",
        "strategy": "ipv4_only",
    }


def build_singbox(profile, bypass_ru=None, tunnel_only=None, dns_resolver="local"):
    if bypass_ru is None:
        bypass_ru = load_bypass_ru()
    if tunnel_only is None:
        tunnel_only = load_tunnel_only()
    kind = validate_outbound_type(profile.get("kind", "wireguard"))
    # DNS_NOLEAK_20261207 — default_domain_resolver: "remote" (DoH через туннель) убирает DNS-утечку
    # (T02 передаёт "remote"; у T01/AUTO остаётся "local" как раньше)
    route = {"final": "warp", "default_domain_resolver": {"server": dns_resolver}}
    rules = []
    if tunnel_only:
        # TUNNEL_ONLY_IP_BLOCKED_20261205 — в туннель только домены класса T01; остальное напрямую
        rules.append({"domain_suffix": load_t01_domains(), "outbound": "warp"})
        route["final"] = "direct"
    if bypass_ru:
        rules.append({"action": "bypass", "domain_suffix": RU_DOMAIN_SUFFIXES})
        rules.append({"action": "bypass", "ip_is_private": True})
    if rules:
        route["rules"] = rules

    def key_b64(key):
        if len(key) == 64 and all(c in "0123456789abcdefABCDEF" for c in key):
            return b64(bytes.fromhex(key))
        return key

    if kind == "wireguard":
        address = list(profile.get("local_address") or [])
        iface = profile.get("interface") or {}
        if not address and iface:
            if iface.get("ipv4"):
                address.append(iface["ipv4"] + "/32")
            if iface.get("ipv6"):
                address.append(iface["ipv6"] + "/128")
        if not address:
            address = ["172.16.0.2/32", "fd02:db0c:20d0:719a:7aa8:1a40:c2a5:3093/128"]
        endpoint = profile.get("endpoint") or {}
        config = {
            "log": {"level": "warning"},
            "inbounds": [
                {"type": "mixed", "listen": "127.0.0.1", "listen_port": 1080}
            ],
            "dns": build_dns(),
            "endpoints": [
                {
                    "type": "wireguard",
                    "tag": "warp",
                    "mtu": 1280,
                    "address": address,
                    "private_key": key_b64(profile.get("private_key", "")),
                    "peers": [
                        {
                            "address": endpoint.get("host", ""),
                            "port": endpoint.get("port", 51820),
                            "public_key": key_b64(profile.get("peer_public_key", "")),
                            "allowed_ips": profile.get("allowed_ips", ["0.0.0.0/0", "::/0"]),
                        }
                    ],
                }
            ],
            "route": route,
        }
        if tunnel_only:
            config["outbounds"] = [{"type": "direct", "tag": "direct"}]
        return config

    outbound = {
        "type": kind,
        "tag": "warp",
        "server": profile.get("host", ""),
        "server_port": profile.get("port", 443),
    }
    tls = {"enabled": True, "server_name": profile.get("sni") or profile.get("host", "")}
    if profile.get("fingerprint"):
        tls["utls"] = {"enabled": True, "fingerprint": profile["fingerprint"]}
    if kind == "vless":
        outbound["uuid"] = profile.get("uuid", "")
        outbound["tls"] = tls
        if profile.get("flow"):
            outbound["flow"] = profile["flow"]
        if profile.get("security") == "reality":
            tls["reality"] = {
                "public_key": profile.get("pbk", ""),
                "short_id": profile.get("sid", ""),
            }
    elif kind == "trojan":
        outbound["password"] = profile.get("password", "")
        outbound["tls"] = tls
    elif kind == "anytls":
        # FEN_V2_ANYTLS_20261218 — sing-box anytls outbound (password + TLS)
        outbound["password"] = profile.get("password", "")
        outbound["tls"] = tls
    elif kind == "hysteria2":
        # FEN_V2_HY2_20261218 — QUIC transport (works only where UDP/QUIC is open)
        outbound["password"] = profile.get("password", "")
        if profile.get("obfs"):
            outbound["obfs"] = {"type": profile.get("obfs"), "password": profile.get("obfs_password", "")}
        if profile.get("up_mbps"):
            outbound["up_mbps"] = profile["up_mbps"]
        if profile.get("down_mbps"):
            outbound["down_mbps"] = profile["down_mbps"]
        tls["alpn"] = ["h3"]
        tls["insecure"] = bool(profile.get("insecure"))
        outbound["tls"] = tls
    elif kind == "tuic":
        # FEN_V2_TUIC_20261218 — QUIC transport (works only where UDP/QUIC is open)
        outbound["uuid"] = profile.get("uuid", "")
        outbound["password"] = profile.get("password", "")
        outbound["congestion_control"] = profile.get("congestion") or "bbr"
        tls["alpn"] = ["h3"]
        outbound["tls"] = tls
    else:
        outbound["tls"] = tls
    outs = [outbound]
    if tunnel_only:
        outs.append({"type": "direct", "tag": "direct"})
    return {
        "log": {"level": "warning"},
        "inbounds": [
            {"type": "mixed", "listen": "127.0.0.1", "listen_port": 1080}
        ],
        "dns": build_dns(),
        "route": route,
        "outbounds": outs,
    }


def xray_transport(profile):
    # FEN_V2_XRAY_20261218 — effective transport name for xray-core
    t = (profile.get("transport") or profile.get("type") or "tcp").lower()
    if t in ("xhttp", "splithttp"):
        return "xhttp"
    return t


def wants_xray(profile):
    # XHTTP/SplitHTTP/WS/gRPC -> xray-core (sing-box 1.14 has no splithttp); Reality/TCP -> sing-box
    if profile.get("kind") not in ("vless", "trojan"):
        return False
    return xray_transport(profile) in XRAY_TRANSPORTS


def build_xray(profile, bypass_ru=None, tunnel_only=None):
    # FEN_V2_XRAY_20261218 — native xray-core config: socks inbound :1080 + vless/trojan outbound
    if bypass_ru is None:
        bypass_ru = load_bypass_ru()
    if tunnel_only is None:
        tunnel_only = load_tunnel_only()
    host = profile.get("host", "")
    port = int(profile.get("port", 443))
    net = xray_transport(profile)
    host_header = profile.get("host_header") or profile.get("sni") or host
    path = profile.get("path") or "/"
    inbound = {
        "listen": "127.0.0.1", "port": 1080, "protocol": "socks",
        "settings": {"auth": "noauth", "udp": True},
        "sniffing": {"enabled": True, "destOverride": ["http", "tls", "quic"]},
    }
    stream = {"network": net, "security": "tls",
              "tlsSettings": {"serverName": profile.get("sni") or host,
                              "allowInsecure": bool(profile.get("insecure"))}}
    if profile.get("fingerprint"):
        stream["tlsSettings"]["fingerprint"] = profile["fingerprint"]
    if net == "xhttp":
        stream["xhttpSettings"] = {"path": path, "host": host_header}
    elif net == "ws":
        stream["wsSettings"] = {"path": path, "headers": {"Host": host_header}}
    elif net == "grpc":
        stream["grpcSettings"] = {"serviceName": path.strip("/")}
    if profile.get("security") == "reality":
        stream["security"] = "reality"
        stream.pop("tlsSettings", None)
        stream["realitySettings"] = {
            "serverName": profile.get("sni") or host,
            "publicKey": profile.get("pbk", ""),
            "shortId": profile.get("sid", ""),
            "fingerprint": profile.get("fingerprint") or "chrome",
        }
    elif profile.get("security") == "none":
        stream["security"] = "none"
        stream.pop("tlsSettings", None)
    if profile.get("kind") == "vless":
        user = {"id": profile.get("uuid", ""), "encryption": "none"}
        if profile.get("flow"):
            user["flow"] = profile["flow"]
        outbound = {"tag": "warp", "protocol": "vless",
                    "settings": {"vnext": [{"address": host, "port": port, "users": [user]}]},
                    "streamSettings": stream}
    else:
        outbound = {"tag": "warp", "protocol": "trojan",
                    "settings": {"servers": [{"address": host, "port": port,
                                              "password": profile.get("password", "")}]},
                    "streamSettings": stream}
    direct = {"tag": "direct", "protocol": "freedom"}
    outbounds = [direct, outbound] if tunnel_only else [outbound, direct]
    rules = []
    if tunnel_only:
        rules.append({"type": "field", "domain": load_t01_domains(), "outboundTag": "warp"})
    if bypass_ru:
        dom = ["domain:" + (d[1:] if d.startswith(".") else d) for d in RU_DOMAIN_SUFFIXES]
        rules.append({"type": "field", "domain": dom, "outboundTag": "direct"})
        rules.append({"type": "field", "ip": ["geoip:private"], "outboundTag": "direct"})
    return {
        "log": {"loglevel": "warning"},
        "dns": {"servers": ["https+local://1.1.1.1/dns-query", "localhost"], "queryStrategy": "UseIPv4"},
        "inbounds": [inbound],
        "outbounds": outbounds,
        "routing": {"domainStrategy": "IPIfNonMatch", "rules": rules},
    }


def save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def resolve_input(argv):
    rest, skip = [], False
    for arg in argv:
        if skip:
            skip = False
            continue
        if arg == "--proxy":
            skip = True
            continue
        if arg == "--force":
            continue
        rest.append(arg)
    return rest


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    force = "--force" in argv
    prof_path = SETTINGS / "warp_profile.json"
    proxy = None
    if "--proxy" in argv:
        i = argv.index("--proxy")
        if i + 1 < len(argv):
            proxy = argv[i + 1]
    rest = resolve_input(argv)
    profile = None
    if rest:
        src = Path(rest[0])
        if src.exists():
            profile = parse_wg_conf(src.read_text(encoding="utf-8", errors="replace"))
        else:
            try:
                profile = parse_link(rest[0])
            except ValueError as e:
                print("input error:", e, "| usage: warp_gen.py [file.conf or vless://... or trojan://...]")
                return 1
    elif prof_path.exists() and not force:
        print("warp_profile.json already exists, use --force or pass .conf/link")
        return 1
    if profile is None:
        profile = fetch_free_tunnel_node(proxy)
        if profile is None:
            print("no live node found; nothing saved (add a key via GUI)")
            return 2
    save_json(prof_path, profile)
    # FEN_V2_XRAY_20261218 — XHTTP/WS/gRPC -> native xray config; else sing-box
    if wants_xray(profile):
        save_json(SETTINGS / "xray_profile.json", profile)
        save_json(SETTINGS / "xray_config.json", build_xray(profile))
        print("saved:", prof_path.name)
        print("saved:", "xray_config.json")
    else:
        save_json(SETTINGS / "warp_config.json", build_singbox(profile))
        print("saved:", prof_path.name)
        print("saved:", "warp_config.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
