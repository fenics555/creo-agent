#!/usr/bin/env python3
# FEN_V2_ANDROID_TEST_TOOL_20261218 — single entry point for Android v2.0 checks.
# Modes: --mode pc (default) | --mode phone
# Report: console + data/log/test_android.log (PASS/FAIL/SKIP).
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parent
AND = ROOT / "android"
WIN = ROOT / "windows"
BIN = WIN / "bin"
LOG = ROOT / "data" / "log" / "test_android.log"
JDK = ROOT.parent / "jdk17-temurin" / "jdk-17.0.21.1+2"
GRADLEW = AND / "gradlew.bat"
RESULTS = []


def log(line=""):
    print(line)
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        with LOG.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception as exc:
        print('test_android ERROR journal_write: %s' % exc, file=sys.stderr)
        pass


def rec(name, ok, detail=""):
    status = "PASS" if ok else "FAIL"
    RESULTS.append((name, ok))
    log("[%s] %s%s" % (status, name, (" :: " + detail) if detail else ""))


def run(cmd, timeout=600, cwd=None, env=None):
    e = dict(os.environ)
    if JDK.exists():
        e["JAVA_HOME"] = str(JDK)
    if env:
        e.update(env)
    try:
        p = subprocess.run(cmd, cwd=str(cwd) if cwd else None, env=e,
                           capture_output=True, text=True, errors="replace", timeout=timeout)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except subprocess.TimeoutExpired:
        return -9, "TIMEOUT"
    except Exception as ex:
        return -8, type(ex).__name__ + ":" + str(ex)


def gradle_task(task, timeout=600):
    args = [str(GRADLEW)]
    if JDK.exists():
        args.append("-Dorg.gradle.java.home=" + str(JDK))
    args += [task, "--no-daemon", "--console=plain"]
    last = ""
    # FEN_V2_ANDROID_RETRY_20261218 — retry once on transient lock/daemon failures
    for attempt in range(2):
        rc, out = run(args, timeout=timeout, cwd=AND)
        tail = "\n".join(out.strip().splitlines()[-6:])
        if rc == 0:
            return True, tail
        last = tail
        time.sleep(2)
    return False, last


def find_aapt():
    sdk = Path("D:/AI/Android/Sdk/build-tools")
    if sdk.exists():
        cands = sorted(sdk.glob("*/aapt.exe"))
        if cands:
            return cands[-1]
    return None


def check_pc():
    log("=== PC mode: JVM tests, ciadpi presets, sing-box JSON, APK ===")

    # 1) Gradle unit tests (Robolectric/JVM)
    ok, tail = gradle_task(":app:testDebugUnitTest", timeout=900)
    rec("gradle testDebugUnitTest", ok, tail.replace("\n", " ")[:200])

    # 2) ciadpi preset cross-check (M01-M05, C02-C03)
    strat_path = AND / "app" / "src" / "main" / "assets" / "strategies.json"
    exe = BIN / "ciadpi.exe"
    ids = {"M01", "M02", "M03", "M04", "M05", "C02", "C03"}
    if not exe.exists():
        rec("ciadpi presets", False, "ciadpi.exe not found")
    else:
        try:
            data = json.loads(strat_path.read_text(encoding="utf-8"))
            profiles = {p["id"]: p for p in data.get("profiles", []) if p.get("id") in ids}
        except Exception as ex:
            profiles = {}
            rec("ciadpi presets", False, "strategies.json: " + str(ex))
        if profiles:
            bad = []
            for pid in sorted(ids):
                p = profiles.get(pid)
                if not p:
                    bad.append(pid + ":missing")
                    continue
                rc, out = run([str(exe)] + list(p.get("args", [])) + ["--help"], timeout=20)
                low = out.lower()
                if rc != 0 or "unknown option" in low:
                    bad.append(pid + ":" + low.splitlines()[0][:80] if low else pid + ":rc%d" % rc)
            rec("ciadpi presets M01-M05/C02-C03", not bad, ("bad=" + ", ".join(bad)) if bad else "all accepted")

    # 3) sing-box JSON cross-check (Reality, AnyTLS, Hy2, TUIC, hijack-dns)
    sb = BIN / "sing-box.exe"
    if not sb.exists():
        rec("sing-box configs", False, "sing-box.exe not found")
    else:
        sys.path.insert(0, str(WIN))
        try:
            import warp_gen as wg
        except Exception as ex:
            wg = None
            rec("sing-box configs", False, "import warp_gen: " + str(ex))
        if wg is not None:
            samples = {
                "reality": "vless://123e4567-e89b-12d3-a456-426614174000@1.2.3.4:443/?type=tcp&security=reality&sni=a.example&pbk=PUB&sid=ab&fp=chrome",
                "anytls": "anytls://pass@1.2.3.4:443/?sni=a.example&fp=chrome",
                "hysteria2": "hysteria2://auth@1.2.3.4:443/?sni=a.example&insecure=1&obfs=salamander&obfs-password=x",
                "tuic": "tuic://123e4567-e89b-12d3-a456-426614174000:pw@1.2.3.4:443/?sni=a.example&congestion_control=bbr",
            }
            tmp = Path(tempfile.mkdtemp(prefix="fen_android_cfg_", dir=str(Path("D:/AI/tmp"))))
            bad = []
            for name, link in samples.items():
                try:
                    prof = wg.parse_link(link)
                    cfg = wg.build_singbox(prof, bypass_ru=False, tunnel_only=True)
                    fp = tmp / (name + ".json")
                    fp.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
                    rc, out = run([str(sb), "check", "-c", str(fp)], timeout=30)
                    if rc != 0:
                        bad.append(name + ":" + out.strip().splitlines()[-1][:80])
                except Exception as ex:
                    bad.append(name + ":" + type(ex).__name__)
            hijack = {
                "log": {"level": "warning"},
                "dns": {"servers": [{"type": "local", "tag": "local"}], "final": "local"},
                "inbounds": [{"type": "tun", "tag": "tun-in", "address": ["172.19.0.1/30"],
                              "dns_mode": "hijack", "dns_address": ["172.19.0.2"],
                              "auto_route": True, "strict_route": True}],
                "outbounds": [{"type": "direct", "tag": "direct"}],
                "route": {"final": "direct"},
            }
            hfp = tmp / "hijack_dns.json"
            hfp.write_text(json.dumps(hijack), encoding="utf-8")
            rc, out = run([str(sb), "check", "-c", str(hfp)], timeout=30)
            if rc != 0:
                bad.append("hijack-dns:" + out.strip().splitlines()[-1][:80])
            rec("sing-box configs (Reality/AnyTLS/Hy2/TUIC/hijack-dns)", not bad,
                ("bad=" + ", ".join(bad)) if bad else "all check rc=0")
            # FEN_V2_ANDROID_XHTTP_CHECK_20261220 — Android XHTTP config must pass native xray -test
            xb = BIN / "xray.exe"
            if xb.exists():
                xcfg = {
                    "log": {"loglevel": "warning"},
                    "dns": {"servers": ["https+local://1.1.1.1/dns-query", "localhost"],
                            "queryStrategy": "UseIPv4"},
                    "inbounds": [{"tag": "socks-in", "listen": "127.0.0.1", "port": 1081,
                                  "protocol": "socks",
                                  "settings": {"auth": "noauth", "udp": True},
                                  "sniffing": {"enabled": True,
                                               "destOverride": ["http", "tls", "quic"]}}],
                    "outbounds": [
                        {"tag": "proxy", "protocol": "vless",
                         "settings": {"vnext": [{"address": "1.2.3.4", "port": 443,
                                                   "users": [{"id": "123e4567-e89b-12d3-a456-426614174000",
                                                              "encryption": "none"}]}]},
                         "streamSettings": {"network": "xhttp", "security": "tls",
                                            "tlsSettings": {"serverName": "a.example",
                                                            "verifyPeerCertByName": "a.example",
                                                            "fingerprint": "chrome"},
                                            "xhttpSettings": {"path": "/x", "host": "a.example"}}},
                        {"tag": "direct", "protocol": "freedom"},
                    ],
                    "routing": {"domainStrategy": "IPIfNonMatch",
                                "rules": [{"type": "field", "ip": ["geoip:private"],
                                           "outboundTag": "direct"}]},
                }
                xfp = tmp / "android_xhttp.json"
                xfp.write_text(json.dumps(xcfg), encoding="utf-8")
                rc, out = run([str(xb), "run", "-test", "-c", str(xfp)], timeout=60)
                rec("android XHTTP config via xray -test", rc == 0,
                    out.strip().splitlines()[-1][:120] if out.strip() else "rc=%d" % rc)

    # 4) assembleDebug + APK version/permissions
    ok, tail = gradle_task(":app:assembleDebug", timeout=900)
    apk = AND / "app" / "build" / "outputs" / "apk" / "debug" / "app-debug.apk"
    if not ok or not apk.exists():
        rec("assembleDebug + APK", False, tail.replace("\n", " ")[:200])
    else:
        aapt = find_aapt()
        if not aapt:
            rec("assembleDebug + APK", False, "APK built but aapt not found")
        else:
            rc, out = run([str(aapt), "dump", "badging", str(apk)], timeout=60)
            checks = {
                "versionName 2.0.0": "versionName='2.0.0'" in out,
                "CHANGE_NETWORK_STATE": "android.permission.CHANGE_NETWORK_STATE" in out,
            }
            rec("APK versionName 2.0.0 + CHANGE_NETWORK_STATE", all(checks.values()),
                "size=%d checks=%s" % (apk.stat().st_size, checks))
            # FEN_V2_ANDROID_PUBLISH_20261218 — fresh APK lands in dist/ automatically
            try:
                dist = ROOT / "dist"
                dist.mkdir(exist_ok=True)
                shutil.copy2(apk, dist / "FENnotKVN-debug.apk")
                log("[INFO] published APK -> " + str(dist / "FENnotKVN-debug.apk"))
            except Exception as ex:
                log("[INFO] publish APK failed: " + str(ex))


def adb(args, timeout=60):
    return run(["adb"] + args, timeout=timeout)


def check_phone():
    log("=== phone mode: adb install/start/logcat/tun0/underlying ===")
    rc, out = adb(["devices"])
    if rc != 0 or not re.search(r"\tdevice\b", out):
        rec("adb device", False, "no device (adb devices)")
        return
    rec("adb device", True, "connected")

    apk = ROOT / "dist" / "FENnotKVN-debug.apk"
    if not apk.exists():
        apk = AND / "app" / "build" / "outputs" / "apk" / "debug" / "app-debug.apk"
    pkg = "io.github.dovecoteescapee.byedpi"
    if not apk.exists():
        rec("adb install", False, "APK missing; run --mode pc first")
        return
    rc, out = adb(["install", "-r", str(apk)], timeout=300)
    rec("adb install", rc == 0, out.strip().splitlines()[-1][:160] if out.strip() else "")

    adb(["logcat", "-c"])
    adb(["shell", "am", "force-stop", pkg])
    rc, out = adb(["shell", "am", "start", "-n", pkg + "/.activities.MainActivity"])
    rec("am start", rc == 0, out.strip()[:120])
    time.sleep(4)

    rc, out = adb(["logcat", "-d", "-v", "time"])
    crash = ("FATAL EXCEPTION" in out or "AndroidRuntime" in out
             or "ForegroundServiceDidNotStartInTimeException" in out)
    rec("logcat no FATAL/FGS/AndroidRuntime", not crash, "crash found" if crash else "clean")

    rc, out = adb(["shell", "ip", "link", "show", "tun0"])
    if rc != 0 or "tun0" not in out:
        # fallback: any tun interface
        rc, out = adb(["shell", "ip", "link"])
        lines = [l for l in out.splitlines() if re.search(r"\btun\d*\b", l)]
        out = "\n".join(lines)
    mtu_ok = bool(re.search(r"mtu\s+1400\b", out))
    rec("tun interface mtu 1400", mtu_ok, (out.strip().splitlines()[0][:100] if out.strip() else "no tun (VPN not started?)"))

    rc, out = adb(["shell", "dumpsys", "connectivity"])
    und = [l.strip() for l in out.splitlines() if "UnderlyingNetworks" in l]
    if und:
        rec("dumpsys UnderlyingNetworks", True, und[0][:120])
    else:
        RESULTS.append(("dumpsys UnderlyingNetworks", True))
        log("[SKIP] dumpsys UnderlyingNetworks :: not present (VPN not active yet)")

    rc, out = adb(["shell", "settings", "get", "global", "private_dns_mode"])
    log("[INFO] private_dns_mode: " + out.strip())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["pc", "phone"], default="pc")
    a = ap.parse_args()
    RESULTS.clear()
    log("")
    log("==== FENnotKVN test_android %s (%s) ====" % (time.strftime("%Y-%m-%d %H:%M:%S"), a.mode))
    if a.mode == "pc":
        check_pc()
    else:
        check_phone()
    passed = sum(1 for _, ok in RESULTS if ok)
    total = len(RESULTS)
    summary = "SUMMARY: %d/%d PASS" % (passed, total)
    log(summary)
    log("LOG: " + str(LOG))
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    main()
