import ctypes
import json
import math
import os
import queue
import random
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import simpledialog
from datetime import datetime
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fennotkvn_win as f
import warp_gen as wg
import line_diag

try:
    from PIL import Image, ImageDraw, ImageFilter, ImageTk
except ImportError:
    Image = ImageDraw = ImageFilter = ImageTk = None


def now():
    return datetime.now().strftime("%H:%M:%S")


GREEN = "#2e7d32"
RED = "#c62828"
GRAY = "#616161"
WHITE = "white"
BG_HEX = "#050D1E"
TXT = "#FFFBEB"
ACCENT = "#D97706"
GOLD = "#FDE68A"
FADE = ["#0B1933", "#273C63", "#5A739E", "#9FB3D4", "#E2E8F0", "#FFFBEB"]
BG_RGB = (5, 13, 30)


# BYPASS_TOGGLE_20261204 — переключатель «Обход РФ и локальной сети» (bypass_ru)
def apply_bypass(value, settings_dir=None):
    value = bool(value)
    settings = f.SETTINGS if settings_dir is None else Path(settings_dir)
    cfg_path = settings / "config.json"
    try:
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    except Exception:
        cfg = {}
    cfg["bypass_ru"] = value
    if settings_dir is None:
        f.save_config(cfg)
    else:
        settings.mkdir(parents=True, exist_ok=True)
        cfg_path.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
    prof_path = settings / "warp_profile.json"
    if not prof_path.exists():
        return "нужна регистрация WARP"
    profile = json.loads(prof_path.read_text(encoding="utf-8"))
    wg.save_json(settings / "warp_config.json", wg.build_singbox(profile, value))
    return "warp_config.json regenerated"


def rot_pt(cx, cy, x, y, deg):
    rad = math.radians(deg)
    return cx + x * math.cos(rad) - y * math.sin(rad), cy + x * math.sin(rad) + y * math.cos(rad)


class LivingPlanetGalaxy:
    def __init__(self, root, size=240, n_frames=180):
        self.size, self.n_frames = size, n_frames
        self.s = size * 2 if Image is not None else size
        self.cx = self.cy = self.s // 2
        self.r_planet = int(self.s * 0.145)
        self.orbits = [(self.s * 0.42, self.s * 0.135, -24, 1), (self.s * 0.40, self.s * 0.15, 30, -1), (self.s * 0.34, self.s * 0.18, 78, 2)]
        rng = random.Random(99)
        self.sparks = [(rx + rng.uniform(-0.025, 0.025) * self.s, ry + rng.uniform(-0.012, 0.012) * self.s, tilt, rng.uniform(0, 6.283), rng.uniform(1.0, 2.2), rng.randint(90, 220)) for rx, ry, tilt, _ in self.orbits for _ in range(34)]
        # ANIM_STATES_20261204 — машинка состояний планеты: IDLE / BUSY / ACTIVE
        self.state = "IDLE"
        self.f_idx = 0
        self.fade = None
        if Image is not None:
            self.planet_tex = self._build_planet_texture()
            self.planet_mask, self.planet_shade, self.planet_rim = self._build_planet_lighting()
            self.back_orbits, self.front_orbits = self._build_split_orbits()
            self.frames = [self._render_one(i) for i in range(n_frames)]
            self.fade = self._build_fade()
            self.widget = tk.Label(root, bg=BG_HEX, image=self.frames[0], cursor="hand2")
        else:
            self.frames = None
            self.widget = tk.Canvas(root, width=size, height=size, bg=BG_HEX, highlightthickness=0, cursor="hand2")
            self._draw(0)

    def _build_planet_texture(self):
        d = self.r_planet * 2
        tex = Image.new("RGBA", (d * 2, d), (15, 38, 82, 255))
        dt = ImageDraw.Draw(tex)
        bands = [(0.08, 0.14, (28, 78, 145, 220)), (0.24, 0.12, (217, 145, 45, 175)), (0.40, 0.16, (56, 135, 195, 210)), (0.58, 0.11, (245, 185, 75, 185)), (0.72, 0.15, (24, 68, 130, 220))]
        for yk, hk, col in bands:
            y0, y1 = int(d * yk), int(d * (yk + hk))
            dt.rectangle([0, y0, d * 2, y1], fill=col)
        rng = random.Random(12)
        for _ in range(45):
            wx, wy = rng.randint(0, d * 2), rng.randint(int(d * 0.1), int(d * 0.9))
            rw, rh = rng.randint(int(d * 0.18), int(d * 0.42)), rng.randint(4, 12)
            col = (254, 240, 195, 135) if rng.random() > 0.45 else (96, 165, 250, 140)
            for shift in (-d * 2, 0, d * 2):
                dt.ellipse([wx + shift - rw, wy - rh, wx + shift + rw, wy + rh], fill=col)
        return tex.filter(ImageFilter.GaussianBlur(radius=3))
    def _build_planet_lighting(self):
        d = self.r_planet * 2
        mask = Image.new("L", (d, d), 0)
        ImageDraw.Draw(mask).ellipse([0, 0, d - 1, d - 1], fill=255)
        shade = Image.new("RGBA", (d, d), (0, 0, 0, 0))
        px = shade.load()
        for y in range(d):
            for x in range(d):
                nx, ny = (x - self.r_planet) / self.r_planet, (y - self.r_planet) / self.r_planet
                r2 = nx * nx + ny * ny
                if r2 <= 1.0:
                    nz = math.sqrt(max(0.0, 1.0 - r2))
                    # PLANET_NIGHTSIDE_20261207 — обратная сторона Земли = ЧЁРНАЯ ночная сторона (как в реальности)
                    light = 0.20 + 0.80 * max(0.0, min(1.0, (1.0 - 0.58 * nx - 0.50 * ny + 0.72 * nz) * 0.5))
                    dark_alpha = int(205 * ((1.0 - light) ** 1.25))
                    px[x, y] = (2, 4, 12, dark_alpha)
        rim = Image.new("RGBA", (self.s, self.s), (0, 0, 0, 0))
        dr = ImageDraw.Draw(rim)
        r_out = self.r_planet + 3
        dr.ellipse([self.cx - r_out, self.cy - r_out, self.cx + r_out, self.cy + r_out], outline=(125, 211, 252, 175), width=4)
        dr.arc([self.cx - r_out, self.cy - r_out, self.cx + r_out, self.cy + r_out], start=170, end=295, fill=(254, 243, 199, 235), width=5)
        return mask, shade, rim.filter(ImageFilter.GaussianBlur(radius=2.5))
    def _build_split_orbits(self):
        bg_glow, bg_core = Image.new("RGBA", (self.s, self.s), (0, 0, 0, 0)), Image.new("RGBA", (self.s, self.s), (0, 0, 0, 0))
        fg_glow, fg_core = Image.new("RGBA", (self.s, self.s), (0, 0, 0, 0)), Image.new("RGBA", (self.s, self.s), (0, 0, 0, 0))
        dbg, dbc, dfg, dfc = ImageDraw.Draw(bg_glow), ImageDraw.Draw(bg_core), ImageDraw.Draw(fg_glow), ImageDraw.Draw(fg_core)
        for rx, ry, tilt, _ in self.orbits:
            for off, ag, ac, w in [(-3, 75, 105, 2), (0, 155, 225, 3), (3, 80, 115, 2)]:
                for i in range(180):
                    t0, t1 = 6.283185 * i / 180, 6.283185 * (i + 1) / 180
                    tm = 0.5 * (t0 + t1)
                    p0 = rot_pt(self.cx, self.cy, (rx + off) * math.cos(t0), (ry + off * 0.5) * math.sin(t0), tilt)
                    p1 = rot_pt(self.cx, self.cy, (rx + off) * math.cos(t1), (ry + off * 0.5) * math.sin(t1), tilt)
                    is_front = math.sin(tm) > 0
                    (dfg if is_front else dbg).line([p0, p1], fill=(245, 168, 42, ag), width=w + 4)
                    (dfc if is_front else dbc).line([p0, p1], fill=(255, 246, 214, ac), width=max(1, w - 1))
        for rx, ry, tilt, ang, sz, al in self.sparks:
            px, py = rot_pt(self.cx, self.cy, rx * math.cos(ang), ry * math.sin(ang), tilt)
            (dfc if math.sin(ang) > 0 else dbc).ellipse([px - sz, py - sz, px + sz, py + sz], fill=(255, 234, 175, al))
        back = Image.alpha_composite(bg_glow.filter(ImageFilter.GaussianBlur(radius=8)), bg_core)
        front = Image.alpha_composite(fg_glow.filter(ImageFilter.GaussianBlur(radius=8)), fg_core)
        return back, front
    def _render_one_pil(self, idx):
        tc = (idx / self.n_frames) * 6.283185
        d = self.r_planet * 2
        frame = Image.new("RGBA", (self.s, self.s), (*BG_RGB, 255))
        neb = Image.new("RGBA", (self.s, self.s), (0, 0, 0, 0))
        rn = int(self.s * 0.38)
        ImageDraw.Draw(neb).ellipse([self.cx - rn, self.cy - rn, self.cx + rn, self.cy + rn], fill=(25, 55, 115, 75))
        frame = Image.alpha_composite(frame, neb.filter(ImageFilter.GaussianBlur(radius=22)))
        frame = Image.alpha_composite(frame, self.back_orbits)
        dyn_back, dyn_front = Image.new("RGBA", (self.s, self.s), (0, 0, 0, 0)), Image.new("RGBA", (self.s, self.s), (0, 0, 0, 0))
        ddb, ddf = ImageDraw.Draw(dyn_back), ImageDraw.Draw(dyn_front)
        for oi, (rx, ry, tilt, mult) in enumerate(self.orbits):
            head, dir_s = mult * tc + oi * 1.4, (1 if mult > 0 else -1)
            for ki in range(24, -1, -1):
                ang = head - dir_s * (ki * 0.036)
                px, py = rot_pt(self.cx, self.cy, rx * math.cos(ang), ry * math.sin(ang), tilt)
                k = 1.0 - (ki / 25.0)
                rad = (2.0 + 5.2 * (k ** 1.5)) if ki > 0 else 6.5
                col = (255, int(198 + 57 * k), int(105 + 150 * k), int(245 * (k ** 1.3)))
                (ddf if math.sin(ang) > 0 else ddb).ellipse([px - rad, py - rad, px + rad, py + rad], fill=col)
        frame = Image.alpha_composite(frame, dyn_back.filter(ImageFilter.GaussianBlur(radius=3)))
        frame = Image.alpha_composite(frame, dyn_back)
        shift_x = int((idx / self.n_frames) * d * 2) % (d * 2)
        crop = self.planet_tex.crop((shift_x, 0, shift_x + d, d))
        planet_sphere = Image.alpha_composite(crop, self.planet_shade)
        frame.paste(planet_sphere, (self.cx - self.r_planet, self.cy - self.r_planet), self.planet_mask)
        frame = Image.alpha_composite(frame, self.planet_rim)
        frame = Image.alpha_composite(frame, self.front_orbits)
        frame = Image.alpha_composite(frame, dyn_front.filter(ImageFilter.GaussianBlur(radius=3)))
        frame = Image.alpha_composite(frame, dyn_front)
        return frame.resize((self.size, self.size), Image.LANCZOS)

    def _render_one(self, idx):
        return ImageTk.PhotoImage(self._render_one_pil(idx))

    def _build_fade(self):
        # BUSY_FADE_20261205 — плавное появление/исчезновение: затемнение кадра 0 к фону
        base = self._render_one_pil(0)
        bg = Image.new("RGBA", base.size, (*BG_RGB, 255))
        levels = [0.0, 0.12, 0.25, 0.4, 0.55, 0.7, 0.85, 1.0]
        out = []
        for a in levels + levels[-2::-1]:
            out.append(ImageTk.PhotoImage(Image.blend(bg, base, a)))
        return out

    def set_state(self, name):
        # ANIM_STATES_20261204 — IDLE: кадр 0 без сдвига; BUSY/ACTIVE: шаг по интервалу
        # STATE_NO_RESET_20261205 — повторный вызов ТОГО ЖЕ состояния НЕ обнуляет кадр:
        # drain→update_indicators зовёт set_state каждые 300 мс и раньше сбрасывал анимацию
        # (здесь и было «дёрганье»/обрыв цикла). Сброс кадра — только при смене состояния.
        if name == self.state:
            return
        self.state = name
        if name == "IDLE":
            self.f_idx = 0
            if self.frames is not None:
                self.widget.config(image=self.frames[0])
            else:
                self._draw(0)
        elif name == "BUSY":
            self.f_idx = 0
            if self.fade:
                self.widget.config(image=self.fade[0])
        else:
            self.f_idx = 0

    def next_frame(self):
        if self.state == "IDLE":
            return
        if self.state == "BUSY" and self.fade:
            self.f_idx = (self.f_idx + 1) % len(self.fade)
            self.widget.config(image=self.fade[self.f_idx])
            return
        self.f_idx = (self.f_idx + 1) % self.n_frames
        if self.frames is not None:
            self.widget.config(image=self.frames[self.f_idx])
        else:
            self._draw(self.f_idx)

    def _draw(self, idx):
        c = self.widget
        c.delete("all")
        for rx, ry, tilt, _ in self.orbits:
            pts = []
            for i in range(120):
                t = 6.283185 * i / 120
                x, y = rot_pt(self.cx, self.cy, rx * math.cos(t), ry * math.sin(t), tilt)
                pts.extend((x, y))
            c.create_polygon(pts, outline="#3E5F92", fill="")
        for rx, ry, tilt, ang, sz, al in self.sparks:
            px, py = rot_pt(self.cx, self.cy, rx * math.cos(ang), ry * math.sin(ang), tilt)
            d = max(1.0, sz)
            c.create_oval(px - d, py - d, px + d, py + d, fill="#EAD1A8", outline="")
        r = self.r_planet
        c.create_oval(self.cx - r, self.cy - r, self.cx + r, self.cy + r, fill="#16396E", outline="#7DD3FC", width=3)
        tc = (idx / self.n_frames) * 6.283185
        for oi, (rx, ry, tilt, mult) in enumerate(self.orbits):
            ang = mult * tc + oi * 1.4
            px, py = rot_pt(self.cx, self.cy, rx * math.cos(ang), ry * math.sin(ang), tilt)
            c.create_oval(px - 4, py - 4, px + 4, py + 4, fill="#FFF6D6", outline="")


class App:
    def __init__(self, root):
        self.root = root
        root.title("FENnotKVN v2.0.0 — управление")
        try:
            root.iconbitmap(str(Path(__file__).parent / "fennotkvn.ico"))
        except Exception:
            pass
        root.configure(bg=BG_HEX)
        self.profiles = json.loads((f.TOOL / "strategies.json").read_text(encoding="utf-8"))["profiles"]
        self.queue = queue.Queue()
        self.proc = None
        self.backup = None
        ids = [p["id"] for p in self.profiles]
        preselect = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] in ids else ("W01" if "W01" in ids else ids[0])
        self.var = tk.StringVar(value=preselect)
        tk.Label(root, text="FENnotKVN", bg=BG_HEX, fg=TXT, font=("Segoe UI", 18, "bold")).pack(pady=(12, 0))
        self.planet = LivingPlanetGalaxy(root, size=240, n_frames=180)
        self.planet.widget.pack(pady=4)
        self.planet.widget.bind("<Button-1>", lambda e: self.toggle_planet())
        self.step_lbl = tk.Label(root, text="Выключено", bg=BG_HEX, fg="#94A3B8", font=("Segoe UI", 11))
        self.step_lbl.pack(pady=(6, 10))
        legend_card = tk.Frame(root, bg="#0B1933")
        legend_card.pack(fill="x", padx=12, pady=(0, 6))
        self.legend_lbl = tk.Label(legend_card, text="AUTO (Гибрид) — YouTube, X, Discord + Instagram/FB (по ключу T01)\nW01 / W02_LUA (DPI) — YouTube, X, Discord, googlevideo без сервера (winws2 lua)\nT01 (Туннель) — Instagram, Facebook и зарубежный трафик по ключу\nX01 (Xray) — VLESS XHTTP/WS/gRPC через CDN (по ссылке type=xhttp)", bg="#0B1933", fg="#CBD5E1", font=("Segoe UI", 9), justify="left", padx=10, pady=8)
        self.legend_lbl.pack()
        tip_card = tk.Frame(root, bg="#0B1933")
        tip_card.pack(fill="x", padx=12, pady=(0, 8))
        self.tip_lbl = tk.Label(tip_card, text="", bg="#0B1933", fg="#CBD5E1", font=("Segoe UI", 10), wraplength=430, justify="left", padx=10, pady=8)
        self.tip_lbl.pack()
        self._update_tip()
        bypass_card = tk.Frame(root, bg="#0B1933")
        bypass_card.pack(fill="x", padx=12, pady=(0, 8))
        self.bypass_var = tk.BooleanVar(value=bool(f.load_config().get("bypass_ru", True)))
        self.chk_bypass = tk.Checkbutton(bypass_card, text="Обход РФ и локальной сети: ВКЛ / ВЫКЛ", variable=self.bypass_var, command=self.toggle_bypass, bg="#0B1933", fg="#CBD5E1", activebackground="#0B1933", activeforeground="#CBD5E1", selectcolor="#081326", font=("Segoe UI", 10), cursor="hand2", padx=10, pady=8)
        self.chk_bypass.pack(side="left")
        self.bypass_lbl = tk.Label(bypass_card, text=self.bypass_caption(), bg="#0B1933", fg="#CBD5E1", font=("Segoe UI", 10), wraplength=430, justify="left", padx=10, pady=8)
        self.bypass_lbl.pack(side="left")
        opt_card = tk.Frame(root, bg="#0B1933")
        opt_card.pack(fill="x", padx=12, pady=(0, 8))
        self.tunnel_var = tk.BooleanVar(value=bool(f.load_config().get("tunnel_only_ip_blocked", True)))
        self.chk_tunnel = tk.Checkbutton(opt_card, text="В туннель T01: только Instagram/FB (экономия трафика)", variable=self.tunnel_var, command=self.toggle_tunnel_only, bg="#0B1933", fg="#CBD5E1", activebackground="#0B1933", activeforeground="#CBD5E1", selectcolor="#081326", font=("Segoe UI", 9), cursor="hand2")
        self.chk_tunnel.pack(side="left")
        self.autostart_var = tk.BooleanVar(value=bool(f.autostart_installed()))
        self.chk_autostart = tk.Checkbutton(opt_card, text="Автозапуск при входе", variable=self.autostart_var, command=self.toggle_autostart, bg="#0B1933", fg="#CBD5E1", activebackground="#0B1933", activeforeground="#CBD5E1", selectcolor="#081326", font=("Segoe UI", 9), cursor="hand2")
        self.chk_autostart.pack(side="left")
        self.tray_var = tk.BooleanVar(value=False)
        self.chk_tray = tk.Checkbutton(opt_card, text="Сворачивать в трей", variable=self.tray_var, command=self.toggle_tray, bg="#0B1933", fg="#CBD5E1", activebackground="#0B1933", activeforeground="#CBD5E1", selectcolor="#081326", font=("Segoe UI", 9), cursor="hand2")
        self.chk_tray.pack(side="left")
        ctr = tk.Frame(root, bg=BG_HEX)
        ctr.pack(pady=(0, 8))
        self.btn_start = tk.Button(ctr, text="СТАРТ", command=self.start, bg=ACCENT, fg=TXT, font=("Segoe UI", 10, "bold"), relief="flat", padx=22, pady=6, cursor="hand2")
        self.btn_stop = tk.Button(ctr, text="СТОП", command=self.stop_engine, bg="#1E293B", fg=TXT, font=("Segoe UI", 10, "bold"), relief="flat", padx=22, pady=6, cursor="hand2")
        self.btn_start.pack(side="left", padx=6)
        self.btn_stop.pack(side="left", padx=6)
        panel = tk.Frame(root, bg=BG_HEX)
        panel.pack(fill="x", padx=8, pady=(4, 2))
        tk.Label(panel, text="Профиль:", bg=BG_HEX, fg=TXT).pack(side="left")
        tk.OptionMenu(panel, self.var, *ids).pack(side="left", padx=4)
        tk.Button(panel, text="Автотест", command=self.autotest).pack(side="left", padx=4)
        self.btn_debug = tk.Button(panel, text="Лог / Отладка", command=self.toggle_debug)
        self.btn_debug.pack(side="left", padx=4)
        self.btn_stop_all = tk.Button(panel, text="СТОП ВСЁ (Сброс сети)", command=self.stop_all)
        self.btn_copy = tk.Button(panel, text="Копировать лог", command=self.copy_log)
        self.btn_t01 = tk.Button(panel, text="Ключ / Ссылка T01", command=self.t01_import)
        self.btn_t01.pack(side="left", padx=4)
        self.btn_t01_auto = tk.Button(panel, text="Автоподбор узла T01", command=self.t01_auto)
        self.btn_t01_auto.pack(side="left", padx=4)
        self.btn_t01_warp = tk.Button(panel, text="Сгенерировать WARP", command=self.t01_warp)
        self.btn_t01_warp.pack(side="left", padx=4)
        self.btn_t01_check = tk.Button(panel, text="Проверить ключ T01", command=self.t01_check)
        self.btn_t01_check.pack(side="left", padx=4)
        # T02_TUNNEL_20261207 — отдельный туннель T02 (свой узел/конфиг), T01 не трогает; отдельной строкой, чтобы не переполнять ряд
        t02row = tk.Frame(root, bg=BG_HEX)
        t02row.pack(pady=(0, 6))
        self.btn_t02 = tk.Button(t02row, text="Ключ / Ссылка T02", command=self.t02_import)
        self.btn_t02.pack(side="left", padx=4)
        self.btn_t02_auto = tk.Button(t02row, text="Автоподбор узла T02", command=self.t02_auto)
        self.btn_t02_auto.pack(side="left", padx=4)
        self.lbl_t02 = tk.Label(t02row, text="(T02 — отдельный туннель, напр. для Gemini/OpenRouter; T01 не трогает)", bg=BG_HEX, fg="#94A3B8", font=("Segoe UI", 8))
        self.lbl_t02.pack(side="left", padx=6)
        # FEN_V2_LINE_DIAG_20261218 — отдельная строка (SKILL_fennotkvn_grabli §9: не переполнять ряд)
        diagrow = tk.Frame(root, bg=BG_HEX)
        diagrow.pack(pady=(0, 6))
        self.btn_diag = tk.Button(diagrow, text="Тест линии", command=self.line_diag_click)
        self.btn_diag.pack(side="left", padx=4)
        self.btn_apply_best = tk.Button(diagrow, text="Применить лучший режим под эту сеть", command=self.apply_best_mode)
        self.btn_apply_best.pack(side="left", padx=4)
        self.lbl_diag = tk.Label(diagrow, text="(проверка DNS/DoH, SNI drop/RST, QUIC, IPv6, CDN)", bg=BG_HEX, fg="#94A3B8", font=("Segoe UI", 8))
        self.lbl_diag.pack(side="left", padx=6)
        self._last_diag = None
        ind = tk.Frame(root, bg=BG_HEX)
        self.ind_frame = ind
        self.lbl_engine = tk.Label(ind, text="Движок: —", bg=GRAY, fg=WHITE)
        self.lbl_proxy = tk.Label(ind, text="Системный прокси: ВЫКЛ", bg=GRAY, fg=WHITE)
        self.lbl_fw = tk.Label(ind, text="Блок QUIC: ВЫКЛ", bg=GRAY, fg=WHITE)
        self.lbl_test = tk.Label(ind, text="Тест сети: —", bg=GRAY, fg=WHITE)
        for lbl in (self.lbl_engine, self.lbl_proxy, self.lbl_fw, self.lbl_test):
            lbl.pack(side="left", padx=8, pady=4)
        self.log = tk.Text(root, height=12, bg="#081326", fg="#CBD5E1")
        self.started = False
        self.debug_open = False
        self._closing = False
        self.step_text = "Выключено"
        self.step_tick = 0
        self.step_final = False
        # ANIM_STATES_20261204 — busy-флаг: идёт работа (set_step не-final)
        self.busy = False
        # FW_POLL_BG_20261205 — статус firewall-правила опрашивается в фоне (не блокирует UI)
        self._fw_rule_on = False
        threading.Thread(target=self._poll_fw_rule, daemon=True).start()
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.write("gui started, admin=" + str(f.is_admin()))
        self.update_buttons(False)
        self.animate()
        self.root.after(48, self.tick_step)
        self.root.after(300, self.drain)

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

    def _poll_fw_rule(self):
        # FW_POLL_BG_20261205 — netsh в фоне; UI читает self._fw_rule_on без блокировки
        while not self._closing:
            try:
                r = subprocess.run(["netsh", "advfirewall", "firewall", "show", "rule", "name=" + f.FW_RULE], capture_output=True, creationflags=f.CREATE)
                self._fw_rule_on = r.returncode == 0
            except Exception:
                pass
            time.sleep(3)

    def toggle_planet(self):
        if self.proc is not None and self.proc.poll() is None:
            self.stop_engine()
        else:
            self.start()

    def bypass_caption(self):
        return "РФ и локальные сети — напрямую" if self.bypass_var.get() else "весь трафик через WARP"

    def toggle_bypass(self):
        msg = apply_bypass(self.bypass_var.get())
        self.bypass_lbl.config(text=self.bypass_caption())
        self.write("bypass_ru=" + str(self.bypass_var.get()) + " saved: " + msg)

    def toggle_tunnel_only(self):
        cfg = f.load_config()
        cfg["tunnel_only_ip_blocked"] = bool(self.tunnel_var.get())
        f.save_config(cfg)
        self.write("tunnel_only_ip_blocked=" + str(self.tunnel_var.get()))

    def toggle_autostart(self):
        ok = f.set_autostart(bool(self.autostart_var.get()))
        self.write("autostart=" + str(self.autostart_var.get()) + " ok=" + str(ok))

    def toggle_tray(self):
        if self.tray_var.get():
            self.setup_tray()
        else:
            self.remove_tray()

    def _tray_image(self):
        from PIL import Image, ImageDraw
        img = Image.new("RGBA", (64, 64), (5, 13, 30, 255))
        d = ImageDraw.Draw(img)
        d.ellipse([14, 14, 50, 50], fill=(30, 70, 130, 255), outline=(125, 211, 252, 255), width=3)
        d.ellipse([4, 24, 60, 40], outline=(245, 168, 42, 255), width=2)
        d.ellipse([10, 18, 54, 46], outline=(245, 168, 42, 255), width=2)
        return img

    def setup_tray(self):
        try:
            import pystray
            menu = pystray.Menu(
                pystray.MenuItem("Открыть", lambda i, it: self.root.after(0, self.show_window)),
                pystray.MenuItem("Старт", lambda i, it: self.root.after(0, self.start)),
                pystray.MenuItem("Стоп", lambda i, it: self.root.after(0, self.stop_engine)),
                pystray.MenuItem("Выход", lambda i, it: self.root.after(0, self.on_close)),
            )
            self.tray = pystray.Icon("FENnotKVN", self._tray_image(), "FENnotKVN", menu)
            threading.Thread(target=self.tray.run, daemon=True).start()
            self.root.withdraw()
            self.write("tray: enabled")
        except Exception as e:
            self.tray = None
            self.tray_var.set(False)
            self.write("tray failed: " + str(e))

    def remove_tray(self):
        try:
            if getattr(self, "tray", None) is not None:
                self.tray.stop()
        except Exception:
            pass
        self.tray = None
        self.show_window()
        self.write("tray: disabled")

    def show_window(self):
        self.root.deiconify()
        self.root.lift()
        try:
            self.root.focus_force()
        except Exception:
            pass

    def t01_check(self):
        # T01_KEY_RTT_20261205 — замер отклика Instagram через текущий ключ T01
        try:
            prof = json.loads((f.SETTINGS / "warp_profile.json").read_text(encoding="utf-8"))
        except Exception:
            prof = None
        if not prof or prof.get("source") == "mock":
            self.tip_lbl.config(text="Нет ключа T01 — вставьте vless:// / trojan:// / .conf")
            return
        self.set_step("Проверка узла T01…")

        def work():
            ok, ms = wg.probe_instagram_rtt(prof)
            txt = ("Узел готов • %d мс" % ms) if (ok and ms is not None) else "Узел не ответил"
            self.root.after(0, lambda: self.tip_lbl.config(text=txt))
            self.root.after(0, lambda: self._set_idle_status(("Туннель готов • " + txt) if ok else "Узел T01 не ответил — проверьте ключ"))

        threading.Thread(target=work, daemon=True).start()

    def t01_save(self, profile, src_label):
        try:
            settings = Path(f.SETTINGS)
            wg.save_json(settings / "warp_profile.json", profile)
            # FEN_V2_XRAY_20261218 — vless type=xhttp/splithttp/ws/grpc -> native xray config
            if wg.wants_xray(profile):
                wg.save_json(settings / "xray_config.json", wg.build_xray(profile, self.bypass_var.get()))
                self.write("T01 saved (" + src_label + "): " + str(profile.get("kind", "?")) + " -> xray")
            else:
                wg.save_json(settings / "warp_config.json", wg.build_singbox(profile, self.bypass_var.get()))
                self.write("T01 saved (" + src_label + "): " + str(profile.get("kind", "?")))
            return True
        except Exception as e:
            self.write("T01 save failed: " + str(e))
            return False

    def t01_import(self):
        # ANIM_STATES_20261204 — BUSY до фактической работы
        self.set_step("Настройка T01...")
        raw = simpledialog.askstring("Ключ / Ссылка T01", "vless:// или trojan:// ссылка, либо путь к .conf", parent=self.root)
        if not raw:
            self.restore_step()
            return
        raw = raw.strip()
        try:
            p = Path(raw)
            profile = wg.parse_wg_conf(p.read_text(encoding="utf-8", errors="replace")) if p.exists() else wg.parse_link(raw)
        except ValueError as e:
            self.write("T01 parse error: " + str(e))
            self.restore_step()
            return
        if self.t01_save(profile, "import"):
            self.t01_check()
        else:
            self.restore_step()

    # T02_TUNNEL_20261207 — второй туннель (полный), чтобы сервисы видели страну узла; T01 не затрагивает
    def _node_ready(self, p):
        if p.get("id") == "T02":
            return (Path(f.SETTINGS) / "t02_config.json").exists()
        return wg.has_real_node()

    def t02_save(self, profile, src_label):
        try:
            settings = Path(f.SETTINGS)
            wg.save_json(settings / "t02_profile.json", profile)
            # tunnel_only=False → весь трафик через узел (страна узла для Gemini/OpenRouter)
            # dns_resolver="remote" → DNS через туннель (без утечки на провайдера)
            wg.save_json(settings / "t02_config.json", wg.build_singbox(profile, self.bypass_var.get(), tunnel_only=False, dns_resolver="remote"))
            self.write("T02 saved (" + src_label + "): " + str(profile.get("kind", "?")))
            return True
        except Exception as e:
            self.write("T02 save failed: " + str(e))
            return False

    def t02_import(self):
        self.set_step("Настройка T02...")
        raw = simpledialog.askstring("Ключ / Ссылка T02", "vless:// или trojan:// ссылка (узел в нужной стране), либо путь к .conf", parent=self.root)
        if not raw:
            self.restore_step()
            return
        raw = raw.strip()
        try:
            p = Path(raw)
            profile = wg.parse_wg_conf(p.read_text(encoding="utf-8", errors="replace")) if p.exists() else wg.parse_link(raw)
        except ValueError as e:
            self.write("T02 parse error: " + str(e))
            self.restore_step()
            return
        self.t02_save(profile, "import")
        self.restore_step()

    def _fetch_proxy(self):
        # T01_FETCHPROXY_20261204 — SOCKS :1080 есть только у ciadpi (SOCKS5) и sing-box (mixed);
        # winws/winws2 прозрачные → прокси нет, источники качаются напрямую
        eng = (getattr(self, "cur_profile", None) or {}).get("engine")
        if self.proc is not None and self.proc.poll() is None and eng in ("ciadpi", "sing-box", "xray"):
            return "127.0.0.1:1080"
        return None

    def t01_auto(self):
        # ANIM_STATES_20261204 — BUSY до фактической работы
        # T01_PROGRESS_CALLBACK_20261204 — callback прогресса fetch; подбор в фоне (T01_ASYNC_FETCH_20261205), UI через after

        def progress(i, n, a):
            self.root.after(0, lambda: self.set_step("Включается туннель, ждите… %d/%d" % (i, n)))

        proxy = self._fetch_proxy()

        def work():
            profile = wg.fetch_free_tunnel_node(proxy=proxy, progress=progress)
            self.root.after(0, lambda: self._t01_auto_done(profile))

        self.set_step("Включается туннель, ждите…")
        self.write("T01 auto-pick: loading sources from settings/free_node_sources.json ...")
        threading.Thread(target=work, daemon=True).start()

    def _t01_auto_done(self, profile):
        if profile is None:
            self.write("T01 auto-pick: no sources or no network — add URLs to settings/free_node_sources.json")
            self.restore_step()
            return
        self.t01_save(profile, "auto " + str(profile.get("source", "")))
        self._set_idle_status("Туннель готов • Профиль T01 — нажмите СТАРТ")

    # T02_AUTOPICK_20261207 — подбор бесплатного узла для T02 (как T01), сохраняет в settings/t02_config.json
    def t02_auto(self):
        def progress(i, n, a):
            self.root.after(0, lambda: self.set_step("T02: подбор узла… %d/%d" % (i, n)))

        proxy = self._fetch_proxy()

        def work():
            profile = wg.fetch_free_tunnel_node(proxy=proxy, progress=progress)
            self.root.after(0, lambda: self._t02_auto_done(profile))

        self.set_step("T02: подбор узла…")
        self.write("T02 auto-pick: loading sources from settings/free_node_sources.json ...")
        threading.Thread(target=work, daemon=True).start()

    def _t02_auto_done(self, profile):
        if profile is None:
            self.write("T02 auto-pick: no sources or no network — add URLs to settings/free_node_sources.json")
            self.restore_step()
            return
        self.t02_save(profile, "auto " + str(profile.get("source", "")))
        self._set_idle_status("T02 готов • нажмите СТАРТ")

    def _profile_wants_xray(self):
        try:
            prof = json.loads((Path(f.SETTINGS) / "warp_profile.json").read_text(encoding="utf-8"))
            return wg.wants_xray(prof)
        except Exception:
            return False

    def line_diag_click(self):
        # FEN_V2_LINE_DIAG_20261218 — неблокирующий тест линии (~3-4с), окно не висит
        self.set_step("Тест линии…")
        self.lbl_diag.config(text="Тест линии: выполняется…")

        def work():
            try:
                res = line_diag.run_probe()
            except Exception as e:
                res = {"error": str(e), "best_mode": "W01", "services": []}
            self.root.after(0, lambda: self._line_diag_done(res))

        threading.Thread(target=work, daemon=True).start()

    def _line_diag_done(self, res):
        self._last_diag = res
        self.lbl_diag.config(text=line_diag.summary(res))
        self.restore_step()
        win = tk.Toplevel(self.root)
        win.title("FENnotKVN — тест линии")
        win.configure(bg=BG_HEX)
        txt = tk.Text(win, width=96, height=26, bg="#081326", fg="#CBD5E1")
        txt.pack(fill="both", expand=True, padx=8, pady=8)
        txt.insert("end", line_diag.summary(res) + "\n\n")
        txt.insert("end", "%-24s %-8s %-10s %-10s %-6s %-10s\n" % ("service", "dns", "tcp", "tls", "http", "mechanism"))
        for s in res.get("services", []):
            txt.insert("end", "%-24s %-8s %-10s %-10s %-6s %-10s\n" % (
                s.get("name"), s.get("dns"), s.get("tcp"), s.get("tls"), s.get("http"), s.get("mechanism")))
        txt.insert("end", "\nCDN: " + json.dumps(res.get("cdn", []), ensure_ascii=False) + "\n")
        txt.insert("end", "DoH: " + json.dumps(res.get("doh", {}), ensure_ascii=False) + "\n")
        txt.insert("end", "UDP: " + json.dumps(res.get("udp", {}), ensure_ascii=False) + "\n")
        txt.insert("end", "IPv6: %s | ECH: %s | best: %s\n" % (res.get("ipv6"), res.get("ech"), res.get("best_mode")))
        txt.config(state="disabled")

    def apply_best_mode(self):
        res = self._last_diag
        if not res:
            self.write("apply best: сначала нажмите «Тест линии»")
            return
        best = res.get("best_mode") or "W01"
        ids = [p["id"] for p in self.profiles]
        if best not in ids:
            best = "W01" if "W01" in ids else ids[0]
        self.var.set(best)
        self.tip_lbl.config(text="Линия проверена: рекомендован режим " + best + ". Нажмите СТАРТ.")
        self.write("apply best mode: " + best + " (" + line_diag.summary(res) + ")")

    def t01_warp(self):
        # WARP_REG_20261205 — авторегистрация WARP в фоне (через C03), окно не висит
        self.set_step("Создание туннеля WARP…")
        self.tip_lbl.config(text="Создание туннеля WARP…")
        self.write("WARP reg: /" + wg.WARP_REG_ENDPOINT + "/reg via C03 ...")

        def work():
            try:
                prof = wg.register_warp()
            except Exception as e:
                self.write("WARP reg failed: " + str(e))
                self.root.after(0, self.restore_step)
                return
            self.root.after(0, lambda: self.t01_save(prof, "warp"))
            self.root.after(0, lambda: self._set_idle_status("Туннель готов • Профиль T01 — нажмите СТАРТ"))

        threading.Thread(target=work, daemon=True).start()

    def restore_step(self):
        # ANIM_STATES_20261204 — возврат статуса после завершения работы
        running = self.proc is not None and self.proc.poll() is None
        self.set_step("Защита активна" if running else "Выключено", final=True)

    def _set_idle_status(self, text):
        # MODE_LABEL_20261205 — idle-статус с именем режима (без «Выключено»)
        self.busy = False
        self.step_final = True
        self.step_text = text
        self.step_tick = 0
        self.planet.set_state("IDLE")
        self.step_lbl.config(text=text, fg=GOLD)

    def _mode_name(self, profile=None):
        # MODE_LABEL_20261205 — под картинкой имя режима, а не общее «Защита активна»
        p = profile if profile is not None else getattr(self, "cur_profile", None)
        eng = (p or {}).get("engine")
        if eng == "hybrid":
            return "Гибрид"
        return "Туннель" if eng == "sing-box" else "DPI-защита"

    def set_step(self, text, final=False):
        # ANIM_STATES_20261204 — hook состояния + мгновенная строка под планетой
        if final and text != "Выключено":
            p = getattr(self, "cur_profile", None) or {}
            text = "РЕЖИМ: " + str(p.get("id", "?"))
            self.planet.set_state("ACTIVE")
            self.busy = False
        elif final:
            self.planet.set_state("IDLE")
            self.busy = False
        else:
            self.busy = True
            self.planet.set_state("BUSY")
        self.step_text = text
        self.step_tick = 0
        self.step_final = final
        col = "#4ADE80" if self.planet.state == "ACTIVE" else ("#FDE68A" if self.planet.state == "BUSY" else "#94A3B8")
        self.step_lbl.config(text=text, fg=col)

    def tick_step(self):
        if self._closing:
            return
        if self.step_final:
            col = "#94A3B8" if self.step_text == "Выключено" else ("#4ADE80" if self.planet.state == "ACTIVE" else GOLD)
            self.step_lbl.config(text=self.step_text, fg=col)
        else:
            t = self.step_tick
            col = FADE[t] if t <= 5 else ("#FFFBEB" if t <= 16 else FADE[max(0, 5 - (t - 16))])
            self.step_lbl.config(text=self.step_text, fg=col)
            self.step_tick += 1
        self.root.after(48, self.tick_step)

    def animate(self):
        if self._closing:
            return
        self.planet.next_frame()
        # ANIM_STATES_20261204 — интервал по состоянию: BUSY fade (медленно), ACTIVE вращение
        if self.planet.state == "BUSY":
            self.root.after(90, self.animate)
        elif self.planet.state == "ACTIVE":
            self.root.after(110, self.animate)
        else:
            self.root.after(38, self.animate)

    def toggle_debug(self):
        if self.debug_open:
            for w in (self.ind_frame, self.log, self.btn_stop_all, self.btn_copy):
                w.pack_forget()
        else:
            self.ind_frame.pack(fill="x", padx=8)
            self.log.pack(fill="both", expand=True, padx=8, pady=4)
            self.btn_stop_all.pack(side="left", padx=4)
            self.btn_copy.pack(side="left", padx=4)
        self.debug_open = not self.debug_open

    def paint(self, lbl, text, state):
        lbl.config(text=text, bg={"on": GREEN, "err": RED}.get(state, GRAY), fg=WHITE)

    def update_buttons(self, running):
        # ANIM_STATES_20261204 — СТАРТ активен в IDLE, СТОП — в ACTIVE/BUSY
        st = self.planet.state
        self.btn_start.config(state="normal" if st == "IDLE" and not running else "disabled")
        self.btn_stop.config(state="normal" if st in ("ACTIVE", "BUSY") or running else "disabled")

    def update_indicators(self):
        running = self.proc is not None and self.proc.poll() is None
        # ANIM_STATES_20261204 — единый источник truth: final+живой движок → ACTIVE, busy → BUSY, иначе IDLE
        if running and self.step_final:
            self.planet.set_state("ACTIVE")
        elif self.busy:
            self.planet.set_state("BUSY")
        else:
            self.planet.set_state("IDLE")
        if running:
            self.paint(self.lbl_engine, self._mode_name() + ": PID " + str(self.proc.pid), "on")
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
        # FW_POLL_BG_20261205 — netsh вне главного потока (кэш), иначе анимация дёргается каждые 300 мс
        fw_rule = self._fw_rule_on
        self.paint(self.lbl_fw, "Блок QUIC: " + ("ВКЛ" if fw_rule else "ВЫКЛ"), "on" if fw_rule else "off")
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
        # FEN_V2_XRAY_20261218 — imported xhttp/splithttp link -> native xray profile X01
        if p.get("id") == "T01" and self._profile_wants_xray():
            xp = next((x for x in self.profiles if x.get("engine") == "xray"), None)
            if xp is not None:
                p = xp
        # HYBRID_AUTO_20261205 — AUTO: W01 + опциональный туннель T01
        if p.get("engine") == "hybrid":
            self._start_auto(p)
            return
        # T01_START_AUTOFETCH_20261204 → T01_KEY_IMPORT_20261205: без ключа T01 не сканируем списки,
        # сразу диалог вставки личного ключа или кнопка «Сгенерировать WARP»
        if p["engine"] == "sing-box" and not self._node_ready(p):
            if p.get("id") == "T02":
                self.tip_lbl.config(text="T02 без ключа: вставьте vless:// / trojan:// / .conf (узел в нужной стране)")
                self.set_step("Нужен ключ T02")
                self.t02_import()
            else:
                self.tip_lbl.config(text="T01 без ключа: вставьте vless:// / trojan:// / .conf или нажмите «Сгенерировать WARP»")
                self.set_step("Нужен ключ T01")
                self.t01_import()
            return
        self._start_with_node(p, None)

    def _start_with_node(self, p, auto):
        if p["engine"] == "sing-box" and not self._node_ready(p):
            if auto is not None and p.get("id") != "T02" and self.t01_save(auto, "auto start"):
                pass
            else:
                self.tip_lbl.config(text='Нет профиля ' + str(p.get("id")) + ' — нажмите «Ключ / Ссылка ' + str(p.get("id")) + '»')
                return
        if self.proc and self.proc.poll() is None:
            self.stop_engine()
        self.cur_profile = p
        self.retries = 0
        self.user_stopped = False
        self.rolled_back = False
        # FEN_V2_XRAY_20261218 — ensure native xray config before launch
        if p.get("engine") == "xray" and not (Path(f.SETTINGS) / "xray_config.json").exists():
            try:
                prof = json.loads((Path(f.SETTINGS) / "warp_profile.json").read_text(encoding="utf-8"))
                wg.save_json(Path(f.SETTINGS) / "xray_config.json", wg.build_xray(prof, self.bypass_var.get()))
            except Exception as e:
                self.write("xray config generate failed: " + str(e))
        self.set_step("Прогрев драйвера...")
        # UI_ASYNC_START_20261205 — движок стартует сразу (быстрый Popen, self.proc доступен),
        # а прогрев 2.8 с, netsh и PAC-настройка уходят в фон; переход в ACTIVE — только через
        # self.after(0, ...), чтобы fade-анимация и вращение планеты не дёргались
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

        def work():
            ok = True
            try:
                time.sleep(f.WARMUP_S if p["engine"] != "ciadpi" else 0)
                if f.is_admin():
                    f.fw_add()
                else:
                    self.write("not-admin, firewall QUIC rule skipped")
                if p["engine"] == "ciadpi":
                    f.start_pac_server(f.SOCKS_PORT)
                    f.set_proxy_pac()
                    self.write("system proxy ON via PAC (SOCKS5), browsers connect transparently")
                elif p.get("id") == "T02":
                    # T02_TUNNEL_20261207 — полный туннель: системный прокси на mixed-инбаунд sing-box
                    f.set_proxy_direct(f.SOCKS_PORT)
                    f.set_autoconfig("")
                    self.write("T02 tunnel: system proxy ON 127.0.0.1:" + str(f.SOCKS_PORT) + " (весь трафик через узел)")
                elif p.get("engine") == "xray":
                    # FEN_V2_XRAY_20261218 — xray socks inbound handle HTTP too; direct system proxy
                    f.set_proxy_direct(f.SOCKS_PORT)
                    f.set_autoconfig("")
                    self.write("xray tunnel: system proxy ON 127.0.0.1:" + str(f.SOCKS_PORT) + " (XHTTP/WS/gRPC)")
                else:
                    f.restore_proxy(self.backup)
                    f.set_proxy(0, "")
                    f.set_autoconfig("")
                    self.write("transparent engine, PAC proxy forced OFF")
            except Exception as e:
                ok = False
                self.write("start failed: " + str(e))
            try:
                done = self._start_with_node_done if ok else (lambda: self.set_step("Ошибка запуска", final=True))
                self.root.after(0, done)
            except Exception:
                pass

        threading.Thread(target=work, daemon=True).start()

    def _start_with_node_done(self):
        cp = self.cur_profile or {}
        if cp.get("id") == "T02":
            self.paint(self.lbl_proxy, "Прокси: 127.0.0.1:%d (T02)" % f.SOCKS_PORT, "on")
        elif cp.get("engine") == "xray":
            self.paint(self.lbl_proxy, "Прокси: 127.0.0.1:%d (XRAY)" % f.SOCKS_PORT, "on")
        elif cp.get("engine") != "ciadpi":
            self.paint(self.lbl_proxy, "Системный прокси: ВЫКЛ", "off")
        self.set_step("Защита активна", final=True)

    def _start_auto(self, p):
        # HYBRID_AUTO_20261205 — W01 всегда + sing-box tunnel_only по ключу
        if self.proc and self.proc.poll() is None:
            self.stop_engine()
        self.cur_profile = p
        self.retries = 0
        self.user_stopped = False
        self.rolled_back = False
        self.set_step("Гибрид: запуск W01 + туннель…")
        # UI_ASYNC_START_20261205 — гибрид запускается в фоне, UI только через after
        f.SETTINGS.mkdir(parents=True, exist_ok=True)
        self.backup = f.load_backup()
        if self.backup is None:
            enable, server = f.get_proxy()
            self.backup = {"proxy_enable": enable, "proxy_server": server, "auto_config_url": f.get_autoconfig(), "saved_at": datetime.now().isoformat()}
            f.BACKUP.write_text(json.dumps(self.backup, ensure_ascii=False), encoding="utf-8")
            self.write("proxy backup saved: " + json.dumps(self.backup, ensure_ascii=False))

        def work():
            try:
                w01, sb = f.start_hybrid(f.SOCKS_PORT)
                time.sleep(f.WARMUP_S)
                if f.is_admin():
                    f.fw_add()
            except Exception as e:
                self.write("hybrid start failed: " + str(e))
                w01, sb = None, None
            try:
                self.root.after(0, lambda: self._start_auto_done(w01, sb))
            except Exception:
                pass

        threading.Thread(target=work, daemon=True).start()

    def _start_auto_done(self, w01, sb):
        self.proc = w01
        self.proc2 = sb
        if w01 is not None:
            threading.Thread(target=self.stream, args=(w01,), daemon=True).start()
        self.started = True
        self.update_buttons(True)
        self.tip_lbl.config(text=("Гибрид активен: DPI + Туннель T01" if sb is not None else "YouTube и X активны; для Instagram вставьте ключ T01"))
        self.set_step("Гибрид активен", final=True)

    def _update_tip(self):
        # TIPCARD_PROBES_20261204 — card reads files/probes_top.json (silent guard)
        pid = self.var.get()
        if not hasattr(self, "_tip_trace"):
            self._tip_trace = self.var.trace_add("write", lambda *_: self._update_tip())
        try:
            probes = json.loads((f.TOOL / "files" / "probes_top.json").read_text(encoding="utf-8"))
        except Exception:
            probes = None
        if probes:
            parts = []
            for cat in ("social", "messengers"):
                svc = [s.get("name", "?") for s in probes.get(cat, []) if pid in s.get("supported_modes", [])]
                if svc:
                    parts.append(cat + ": " + ", ".join(svc))
            tip = "Совет: активный режим " + pid + " — " + ("; ".join(parts) if parts else "сервисов в списке нет")
            tip += "\nДля Instagram/Facebook/Threads/LinkedIn нужен T01 (туннель)."
        elif pid in ("W02", "W01"):
            tip = "Совет: выбран быстрый DPI-режим (W02) — лучше всего для YouTube, видео и Discord на полной скорости. Для Instagram/Facebook нужен туннель."
        elif pid in ("C02", "C03"):
            tip = "Совет: активен резервный режим (C02) — подходит для базового доступа, если провайдер ограничивает W01/W02."
        else:
            tip = f"Совет: профиль {pid} — общий режим; для видео предпочтительнее W02."
        self.tip_lbl.config(text=tip)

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
        probed = 0
        for p in chain:
            if p is None or (p.get("mode") == "admin" and not f.is_admin()):
                continue
            self.set_step("Прогрев драйвера..." if probed == 0 else ("Тест " + str(probed) + "..."))
            ok, dt = f.attempt(p)
            probed += 1
            self.write("autotest " + p["id"] + " youtube+i.ytimg " + ("OK" if ok else "FAIL") + " " + format(dt, ".1f") + "s")
            if ok:
                winner = p
                break
        self.set_step("Отчёт...")
        self.paint(self.lbl_test, "Тест сети: " + ("OK" if winner else "FAIL"), "on" if winner else "err")
        self._update_tip()
        if winner:
            cfg = f.load_config()
            cfg["active_profile"] = winner["id"]
            f.save_config(cfg)
            self.var.set(winner["id"])
            self.write("smart switch: winner " + winner["id"] + " saved as active_profile")
            if was_running:
                self.set_step("Защита активна", final=True)
                self.write("smart switch: restarting engine on winner")
                self.start()
            else:
                self.set_step("Выключено", final=True)

    def stop_engine(self):
        if self.proc and self.proc.poll() is None:
            self.user_stopped = True
            self.proc.terminate()
            self.write("engine PID " + str(self.proc.pid) + " stopped")
            self.update_buttons(False)
        if getattr(self, "proc2", None) is not None and self.proc2.poll() is None:
            self.proc2.terminate()
            self.write("hybrid sing-box PID " + str(self.proc2.pid) + " stopped")
        self.proc2 = None
        self.retries = 0
        self.rolled_back = False
        self.cur_profile = None
        self.crash_t = None
        # ANIM_STATES_20261204 — остановка: IDLE, планета замирает на кадре 0
        self.set_step("Выключено", final=True)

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
        self._closing = True
        self.write("window closing, guaranteed rollback")
        try:
            if getattr(self, "tray", None) is not None:
                self.tray.stop()
        except Exception:
            pass
        self.rollback()
        self.root.destroy()


if __name__ == "__main__":
    import atexit
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("FENnotKVN.Client.1")
    except Exception:
        pass
    root = tk.Tk()
    app = App(root)
    atexit.register(app.rollback)
    try:
        root.mainloop()
    except Exception as e:
        app.write("mainloop error: " + str(e))
        app.rollback()
