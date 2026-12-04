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
CREATE = getattr(subprocess, "CREATE_NO_WINDOW", 0)
IG_CHECK_URL = "https://www.instagram.com/"
IG_LIVE_CODES = {200, 301, 302}
IG_CHECK_PORT = 1082
IG_CHECK_TIMEOUT = 12
MAX_CANDIDATES = 8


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
        "fingerprint": params.get("fingerprint", ""),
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
        "name": name or "auto-node",
        "created": now_iso(),
    }


def parse_link(url):
    if url.startswith("vless://"):
        return parse_vless_url(url)
    if url.startswith("trojan://"):
        return parse_trojan_url(url)
    raise ValueError("link: vless:// or trojan:// expected")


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


def download_text(url, timeout):
    req = urllib.request.Request(url, headers={"User-Agent": "FENnotKVN/1.6"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", "replace")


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


def fetch_free_tunnel_node(proxy=None, timeout=15, max_candidates=MAX_CANDIDATES):
    try:
        sources = json.loads(FREE_SOURCES_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        sources = []
    if not sources:
        return None
    orig_socket = socket.socket
    checked = 0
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
            for line in text.splitlines():
                line = line.strip()
                if line.startswith("vless://") or line.startswith("trojan://"):
                    try:
                        profile = parse_link(line)
                    except ValueError:
                        continue
                    profile["source"] = url
                    # T01_PING2S_20261204 — TCP-ping live candidate before save, offline-safe
                    try:
                        with socket.create_connection((profile["host"], profile["port"]), timeout=2):
                            pass
                    except Exception:
                        continue
                    checked += 1
                    if checked > max_candidates:
                        return None
                    if instagram_alive(profile, plain_socket=orig_socket):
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


def build_singbox(profile, bypass_ru=None):
    if bypass_ru is None:
        bypass_ru = load_bypass_ru()
    kind = profile.get("kind", "wireguard")
    route = {"final": "warp"}
    if bypass_ru:
        route["rules"] = [
            {"action": "bypass", "domain_suffix": RU_DOMAIN_SUFFIXES},
            {"action": "bypass", "ip_is_private": True},
        ]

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
        return config

    outbound = {
        "type": kind,
        "tag": "warp",
        "server": profile.get("host", ""),
        "server_port": profile.get("port", 443),
        "tls": {"enabled": True, "server_name": profile.get("sni") or profile.get("host", "")},
    }
    if profile.get("fingerprint"):
        outbound["tls"]["utls"] = {"enabled": True, "fingerprint": profile["fingerprint"]}
    if kind == "vless":
        outbound["uuid"] = profile.get("uuid", "")
        if profile.get("flow"):
            outbound["flow"] = profile["flow"]
        if profile.get("security") == "reality":
            outbound["tls"]["reality"] = {
                "public_key": profile.get("pbk", ""),
                "short_id": profile.get("sid", ""),
            }
    elif kind == "trojan":
        outbound["password"] = profile.get("password", "")
    return {
        "log": {"level": "warning"},
        "inbounds": [
            {"type": "mixed", "listen": "127.0.0.1", "listen_port": 1080}
        ],
        "route": route,
        "outbounds": [outbound],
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
            print("no sources saved: settings/free_node_sources.json empty, using mock profile")
            profile = mock_profile()
    save_json(prof_path, profile)
    save_json(SETTINGS / "warp_config.json", build_singbox(profile))
    print("saved:", prof_path.name)
    print("saved:", "warp_config.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
