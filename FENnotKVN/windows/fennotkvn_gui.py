import json
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
from datetime import datetime

import fennotkvn_win as f


def now():
    return datetime.now().strftime("%H:%M:%S")


GREEN = "#2e7d32"
RED = "#c62828"
GRAY = "#616161"
WHITE = "white"


class App:
    def __init__(self, root):
        self.root = root
        root.title("FENnotKVN — управление")
        self.profiles = json.loads((f.TOOL / "strategies.json").read_text(encoding="utf-8"))["profiles"]
        self.queue = queue.Queue()
        self.proc = None
        self.backup = None
        ids = [p["id"] for p in self.profiles]
        top = tk.Frame(root)
        top.pack(fill="x", padx=8, pady=4)
        tk.Label(top, text="Профиль:").pack(side="left")
        preselect = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] in ids else "C02"
        self.var = tk.StringVar(value=preselect)
        tk.OptionMenu(top, self.var, *ids).pack(side="left")
        self.btn_start = tk.Button(top, text="СТАРТ", command=self.start)
        self.btn_stop = tk.Button(top, text="СТОП", command=self.stop_engine)
        self.btn_start.pack(side="left", padx=4)
        self.btn_stop.pack(side="left", padx=4)
        tk.Button(top, text="СТОП ВСЁ (Сброс сети)", command=self.stop_all).pack(side="left", padx=4)
        tk.Button(top, text="Автотест", command=self.autotest).pack(side="left", padx=4)
        ind = tk.Frame(root)
        ind.pack(fill="x", padx=8)
        self.lbl_engine = tk.Label(ind, text="Движок: —", bg=GRAY, fg=WHITE)
        self.lbl_proxy = tk.Label(ind, text="Системный прокси: ВЫКЛ", bg=GRAY, fg=WHITE)
        self.lbl_fw = tk.Label(ind, text="Блок QUIC: ВЫКЛ", bg=GRAY, fg=WHITE)
        self.lbl_test = tk.Label(ind, text="Тест сети: —", bg=GRAY, fg=WHITE)
        for lbl in (self.lbl_engine, self.lbl_proxy, self.lbl_fw, self.lbl_test):
            lbl.pack(side="left", padx=8, pady=4)
        self.started = False
        self.log = tk.Text(root, height=18)
        self.log.pack(fill="both", expand=True, padx=8, pady=4)
        tk.Button(root, text="Копировать лог", command=self.copy_log).pack(padx=8, pady=4)
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.write("gui started, admin=" + str(f.is_admin()))
        self.update_buttons(False)
        root.after(300, self.drain)

    def write(self, line):
        f.log(line)
        self.queue.put(now() + " " + line)

    def drain(self):
        try:
            while True:
                self.log.insert("end", self.queue.get_nowait() + "\n")
                self.log.see("end")
        except queue.Empty:
            pass
        self.update_indicators()
        self.root.after(300, self.drain)

    def paint(self, lbl, text, state):
        lbl.config(text=text, bg={"on": GREEN, "err": RED}.get(state, GRAY), fg=WHITE)

    def update_buttons(self, running):
        self.btn_start.config(state="disabled" if running else "normal")
        self.btn_stop.config(state="normal" if running else "disabled")

    def update_indicators(self):
        running = self.proc is not None and self.proc.poll() is None
        if running:
            self.paint(self.lbl_engine, "Движок: PID " + str(self.proc.pid), "on")
        elif self.started:
            code = self.proc.returncode
            if self.user_stopped:
                self.paint(self.lbl_engine, "Движок: —", "off")
            elif self.retries < 1:
                if self.crash_t is None:
                    self.crash_t = time.time()
                elif time.time() - self.crash_t >= 2:
                    self.retries += 1
                    self.write("crash exit " + str(code) + " — retry 1/1")
                    self.launch(self.cur_profile)
                else:
                    self.paint(self.lbl_engine, "Движок: crash, retry in 2 s", "err")
            else:
                self.paint(self.lbl_engine, "Движок: Упал (exit " + str(code) + ")", "err")
                if not self.rolled_back:
                    self.rolled_back = True
                    self.write("repeated crash — rollback proxy/firewall")
                    self.rollback()
        else:
            self.paint(self.lbl_engine, "Движок: —", "off")
        enable, _ = f.get_proxy()
        pac = f.get_autoconfig()
        self.paint(self.lbl_proxy, "Системный прокси: " + ("ВКЛ PAC" if enable and pac else ("ВКЛ" if enable else "ВЫКЛ")), "on" if enable else "off")
        rule = subprocess.run(["netsh", "advfirewall", "firewall", "show", "rule", "name=" + f.FW_RULE], capture_output=True, creationflags=f.CREATE).returncode == 0
        self.paint(self.lbl_fw, "Блок QUIC: " + ("ВКЛ" if rule else "ВЫКЛ"), "on" if rule else "off")
        self.update_buttons(running)

    def stream(self, proc):
        for line in proc.stdout:
            self.queue.put(now() + " " + line.rstrip())
        code = proc.poll()
        self.queue.put(now() + " engine exited code " + str(code) + " (0x" + format((code if code is not None else 0) & 0xFFFFFFFF, "X") + ")")

    def launch(self, p):
        self.crash_t = None
        exe = f.EXE[p["engine"]]
        args = [str(exe)] + p["args"]
        if p["engine"] == "ciadpi":
            args += ["-p", str(f.SOCKS_PORT)]
        self.proc = subprocess.Popen(args, cwd=str(f.TOOL), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", creationflags=f.CREATE)
        threading.Thread(target=self.stream, args=(self.proc,), daemon=True).start()
        self.write("start profile " + p["id"] + " PID " + str(self.proc.pid))

    def start(self):
        p = next(x for x in self.profiles if x["id"] == self.var.get())
        if self.proc and self.proc.poll() is None:
            self.stop_engine()
        self.cur_profile = p
        self.retries = 0
        self.user_stopped = False
        self.rolled_back = False
        self.launch(p)
        self.started = True
        self.update_buttons(True)
        f.SETTINGS.mkdir(parents=True, exist_ok=True)
        self.backup = f.load_backup()
        if self.backup is None:
            enable, server = f.get_proxy()
            self.backup = {"proxy_enable": enable, "proxy_server": server, "auto_config_url": f.get_autoconfig(), "saved_at": datetime.now().isoformat()}
            f.BACKUP.write_text(json.dumps(self.backup, ensure_ascii=False), encoding="utf-8")
            self.write("proxy backup saved: " + json.dumps(self.backup, ensure_ascii=False))
        if f.is_admin():
            f.fw_add()
        else:
            self.write("not-admin, firewall QUIC rule skipped")
        if p["engine"] == "ciadpi":
            f.start_pac_server(f.SOCKS_PORT)
            f.set_proxy_pac()
            self.write("system proxy ON via PAC (SOCKS5), browsers connect transparently")
        else:
            f.restore_proxy(self.backup)
            f.set_proxy(0, "")
            f.set_autoconfig("")
            self.write("transparent engine, PAC proxy forced OFF")
            self.paint(self.lbl_proxy, "Системный прокси: ВЫКЛ", "off")

    def autotest(self):
        was_running = self.proc is not None and self.proc.poll() is None
        if was_running:
            self.write("autotest: stopping engine before probing profiles")
            self.stop_engine()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.write("autotest: engine did not exit in 5 s, WinDivert handle may stay busy")
        chain = f.build_order(self.profiles, f.load_config(), f.is_admin(), self.var.get())
        if f.is_admin():
            chain = [p for p in chain if p is not None and p.get("engine") in ("winws", "winws2")] + [p for p in chain if p is not None and p.get("engine") not in ("winws", "winws2")]
        winner = None
        for p in chain:
            if p is None or (p.get("mode") == "admin" and not f.is_admin()):
                continue
            ok, dt = f.attempt(p)
            self.write("autotest " + p["id"] + " youtube+i.ytimg " + ("OK" if ok else "FAIL") + " " + format(dt, ".1f") + "s")
            if ok:
                winner = p
                break
        self.paint(self.lbl_test, "Тест сети: " + ("OK" if winner else "FAIL"), "on" if winner else "err")
        if winner:
            cfg = f.load_config()
            cfg["active_profile"] = winner["id"]
            f.save_config(cfg)
            self.var.set(winner["id"])
            self.write("smart switch: winner " + winner["id"] + " saved as active_profile")
            if was_running:
                self.write("smart switch: restarting engine on winner")
                self.start()

    def stop_engine(self):
        if self.proc and self.proc.poll() is None:
            self.user_stopped = True
            self.proc.terminate()
            self.write("engine PID " + str(self.proc.pid) + " stopped")
            self.update_buttons(False)
        self.retries = 0
        self.rolled_back = False
        self.cur_profile = None
        self.crash_t = None

    def rollback(self):
        self.stop_engine()
        if self.backup is not None:
            f.restore_proxy(self.backup)
        if f.is_admin():
            f.fw_del()

    def stop_all(self):
        self.write("STOP_ALL_NET: full cleanup")
        r = subprocess.run(["cmd", "/c", str(f.TOOL / "STOP_ALL_NET.bat")], capture_output=True, text=True, creationflags=f.CREATE)
        for line in (r.stdout + r.stderr).splitlines():
            self.write(line)
        self.backup = None

    def copy_log(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(self.log.get("1.0", "end-1c"))
        self.write("log copied to clipboard")

    def on_close(self):
        self.write("window closing, guaranteed rollback")
        self.rollback()
        self.root.destroy()


if __name__ == "__main__":
    import atexit
    root = tk.Tk()
    app = App(root)
    atexit.register(app.rollback)
    try:
        root.mainloop()
    except Exception as e:
        app.write("mainloop error: " + str(e))
        app.rollback()
