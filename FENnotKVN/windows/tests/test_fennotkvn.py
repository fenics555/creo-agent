import json
import re
import subprocess
import sys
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
for p in sorted(TOOL.glob("*.py")) + sorted(TOOL.glob("*.bat")):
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
rec(7, "start bat prefers runtime pythonw", "%~dp0runtime\\pythonw.exe" in (TOOL / "start_kvn.bat").read_text(encoding="utf-8", errors="replace"), "bat ok")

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
rec(5, "admin order starts with winws W02 (priority 1), W01 second", order5[0]["id"] == "W02" and order5[0]["engine"] == "winws" and order5[1]["id"] == "W01", "first4: " + ",".join(p["id"] for p in order5[:4]))
rec(5, "winws group before ciadpi, first ciadpi is last-resort C02", ciad5[0] == "C02" and all(i in win5 for i in [p["id"] for p in order5][:len(win5)]), "winws: " + ",".join(win5) + " | ciadpi: " + ",".join(ciad5))

# S6: GUI selection C02 with admin - autotest must still find winws W01 first
f.attempt = lambda p, wait=1, **kw: (p["engine"] in ("winws", "winws2"), 0.1)
app.var.set("C02")
app.autotest()
after6 = json.loads(f.CONFIG.read_text(encoding="utf-8"))
rec(6, "select C02 + admin -> autotest winner W02 (priority 1)", after6.get("active_profile") == "W02" and app.var.get() == "W02", "config: " + str(after6.get("active_profile")) + " | var: " + app.var.get())
f.attempt = orig_attempt

# S4: clean stop - no engine processes, firewall rule removed, proxy registry clean
app.rollback()
tl = []
hits = []
for img in ("ciadpi.exe", "winws.exe", "winws2.exe"):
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

print("\n".join(OUT))
root.destroy()
