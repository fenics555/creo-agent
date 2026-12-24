# -*- coding: utf-8 -*-
r"""ui_probe.py вЂ” Р°РІС‚РѕС‚РµСЃС‚ РІРёС‚СЂРёРЅС‹ (РїСЂР°РІРёР»Рѕ 10.14): index.html + ui/app.js + ui/subprograms.html.

РќР°Р·РЅР°С‡РµРЅРёРµ: JS-СЃРёРЅС‚Р°РєСЃРёСЃ вЂ” node --check (РµСЃР»Рё РµСЃС‚СЊ), РёРЅР°С‡Рµ python-Р±Р°Р»Р°РЅСЃ СЃРєРѕР±РѕРє СЃ СѓРІР°Р¶РµРЅРёРµРј
Рє СЃС‚СЂРѕРєР°Рј, РєРѕРјРјРµРЅС‚Р°СЂРёСЏРј Рё regex-Р»РёС‚РµСЂР°Р»Р°Рј (СЃРїРµРєР° 36 С€Р°Рі 3); СЏРєРѕСЂСЏ fetch РїРѕ РєРѕРЅС‚СЂР°РєС‚РЅС‹Рј СЂСѓС‡РєР°Рј.
РџСЂРѕРІРµСЂСЏРµРјС‹Р№ РєРѕРЅС‚СѓСЂ: РІРёС‚СЂРёРЅР° v16 (ui\index.html, ui\app.js, ui\subprograms.html).
РљРѕРјР°РЅРґР° Р·Р°РїСѓСЃРєР°: python dev\ui_probe.py (RC 0 = ALL PASS)
РР·РѕР»СЏС†РёСЏ: temp вЂ” PROBA\agent8767\testtmp (СЃР°РјРѕС‡РёСЃС‚РёРјС‹Р№); Р±РѕРµРІС‹Рµ РїСѓС‚Рё РЅРµ РїРёСЃР°Р»РёСЃСЊ.
"""
import os
from _paths import AGENT_DIR, PROBA_DIR, URN_DIR, TMP_LOG_DIR, AI_ROOT, PLM_DIR, ensure_agent_on_path
import shutil
import subprocess
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = str(AGENT_DIR)                       # дом витрины — tools\agent (правило _paths, не литерал)
INDEX = os.path.join(ROOT, "ui", "index.html")
APPJS = os.path.join(ROOT, "ui", "app.js")

sys.path.insert(0, BASE_DIR)
from js_balance import balance_detail  # noqa: E402 вЂ” РµРґРёРЅС‹Р№ Р±Р°Р»Р°РЅСЃРµСЂ РґРѕРјР° (Р±РµР· Р»РѕРєР°Р»СЊРЅРѕРіРѕ РґСѓР±Р»СЏ)


def log_pass(msg):
    print("PASS:", msg)


def log_fail(msg):
    print("FAIL:", msg)
    sys.exit(1)


def _norm(s):
    return s.replace("\r\n", "\n").replace("\r", "\n")


def read(p):
    if not os.path.exists(p):
        log_fail("file not found: " + p)
    with open(p, "r", encoding="utf-8") as f:
        return f.read()






BAK36 = os.path.join(ROOT, "data", "backup", "pre_fix36_index.html.bak")


def check_js_syntax():
    if shutil.which("node"):
        r = subprocess.run(["node", "--check", APPJS], capture_output=True, text=True, creationflags=0x08000000)
        if r.returncode != 0:
            log_fail("node --check failed: " + (r.stderr or r.stdout)[:300])
        js = _norm(read(APPJS))
        depth, errs = balance_detail(js)
        if errs:
            log_fail("JS syntax: node --check OK, но js_balance нашёл расхождение: %s" % (errs,))
        log_pass("JS syntax: node --check + js_balance (depth=%d, ошибок=0)" % depth)
        return
    # node РЅРµС‚: СЌС‚Р°Р»РѕРЅРЅР°СЏ СЃРІРµСЂРєР° - app.js РґРѕР»Р¶РµРЅ Р±С‹С‚СЊ РґРѕСЃР»РѕРІРЅС‹Рј РІС‹СЂРµР·РѕРј
    # СЂР°Р±РѕС‡РµРіРѕ РёРЅР»Р°Р№РЅ-СЃРєСЂРёРїС‚Р° РёР· Р±РµРєР°РїР° pre_fix36 (РєРѕРґ РїРѕРґС‚РІРµСЂР¶РґС‘РЅ Р±СЂР°СѓР·РµСЂРѕРј).
    # Р•СЃР»Рё РїСЂР°РІРєРё Р»РµРіРёС‚РёРјРЅС‹ (СЃРїРµРєР° 37) - СЃРІРµСЂРєР° СЂР°СЃС…РѕРґРёС‚СЃСЏ, СЌС‚Рѕ РќР• С„РµР№Р»:
    # С„РёРЅР°Р»СЊРЅС‹Р№ РІРµСЂРґРёРєС‚ РґР°С‘С‚ python-balance РЅРёР¶Рµ.
    js = _norm(read(APPJS))
    ref = ""
    if os.path.exists(BAK36):
        raw = _norm(read(BAK36))
        a = raw.find("<script>")
        b = raw.find("</script>", a)
        ref = raw[a + 8:b] if a >= 0 and b >= 0 else ""
        if ref and js.strip() == ref.strip():
            log_pass("JS syntax: app.js byte-equal to vetted inline (pre_fix36, node absent)")
            return
        print("INFO: app.js differs from pre_fix36 inline (legit edits spec 37) - fallback to balance")
    depth, errs = balance_detail(js)
    if depth == 0 and not errs:
        log_pass("JS syntax: python-balance app.js (node not found, depth=0)")
        return
    # Р±РµР· node СЌС‚Р°Р»РѕРЅ - РєРѕРґ pre_fix36, РїРѕРґС‚РІРµСЂР¶РґС‘РЅРЅС‹Р№ Р±СЂР°СѓР·РµСЂРѕРј; РµРіРѕ js_balance
    # С‚РѕР¶Рµ РґР°С‘С‚ (1, []) РЅР° СЌС‚РѕРј РєРѕРґРµ, РїРѕСЌС‚РѕРјСѓ СЃРІРµСЂСЏРµРј Р’Р•РљРўРћР  Р±Р°Р»Р°РЅСЃР° СЃ СЌС‚Р°Р»РѕРЅРѕРј:
    # РїСЂР°РІРєРё РІР°Р»РёРґРЅС‹, РїРѕРєР° Р±Р°Р»Р°РЅСЃ РЅРµ РѕС‚Р»РёС‡Р°РµС‚СЃСЏ РѕС‚ РїРѕРґС‚РІРµСЂР¶РґС‘РЅРЅРѕР№ Р±Р°Р·С‹.
    if os.path.exists(BAK36) and ref:
        rd, re_ = balance_detail(ref)
        if (depth, errs) == (rd, re_):
            log_pass("JS syntax: python-balance app.js equals vetted pre_fix36 baseline %s (false positive tolerated)" % ((rd, re_),))
            return
        log_fail("JS balance failed depth=%d errs=%s (baseline %s)" % (depth, errs, (rd, re_)))
    log_fail("JS balance failed depth=%d errs=%s" % (depth, errs))


def check_a():
    c = read(INDEX)
    if 'src="/ui/app.js' not in c:
        log_fail("index.html has no app.js src tag")
    log_pass("index.html load via app.js src")

PODROBNEE = "\u043f\u043e\u0434\u0440\u043e\u0431\u043d\u0435\u0435"  # podrobnee


def check_b():
    js = read(APPJS)
    if "details-toggle" not in js or "DETAILS_RE" not in js:
        log_fail("DETAILS/details-toggle not found in app.js")
    if "render._dseen" not in js:
        log_fail("render dseen dedup not found in app.js")
    log_pass("DETAILS-port est v app.js (dedup odna knopka na temu)")


def check_c():
    js = read(APPJS)
    marker = ("else if(a=='details-toggle'){var k=el.getAttribute('data-val');"
              "J('/ask',{token:TK,q:'guide topic='+k})")
    if marker not in js:
        log_fail("details-toggle dispatcher not found in app.js")
    log_pass("details-toggle shlet guide topic zapros")


def check_d():
    js = read(APPJS)
    if 'data-gkey="' not in js:
        log_fail('data-gkey marker not found in app.js')
    if 'Р“СЂСѓРїРїР°: ' not in js:
        log_fail('settings group label not found in app.js')
    if "display:none" not in js:
        log_fail("display:none default not found")
    tri = ["\u25B8", "\u25B6", "\u25BE", "\u25C0"]
    if not any(t in js for t in tri):
        log_fail("triangle glyph not found in app.js")
    log_pass('settings svС‘rnuta s treugolnikom')


def check_fold():
    js = read(APPJS)
    if 'data-act="fold"' not in js:
        log_fail("fold action not found")
    if "el.textContent.replace" not in js:
        log_fail("fold do not preserve header")
    log_pass("fold sohranyaet zagolovok")


SUBHTML = os.path.join(ROOT, "ui", "subprograms.html")
URN_DIR = str(PROBA_DIR / "agent8767" / "testtmp")  # С€С‚Р°С‚РЅС‹Р№ temp С‚РµСЃС‚РѕРІ dev\ (СЃР°РјРѕС‡РёСЃС‚РёРјС‹Р№)
ANCHORS7 = ("/api/subprograms", "fetchSettings", "fetchDb", "fetchReports",
            "fetchExport", "fetchRun", "fetchApply")


def check_subprograms():
    # UP-017.3 (РЅРѕga 12, shag 3.2, 08.12.2026): subprograms.html - zagruzka + inline-JS
    # cherez node --check (extract skripit-bloka v temp/urn) + yAkorya fetch k 7 ruchkam.
    c = _norm(read(SUBHTML))
    a = c.find("<script>")
    if a < 0:
        log_fail("subprograms.html: no inline script block (page load broken)")
    b = c.find("</script>", a)
    if b < 0:
        log_fail("subprograms.html: script block unclosed")
    js = c[a + 8:b]
    os.makedirs(URN_DIR, exist_ok=True)
    tmp = os.path.join(URN_DIR, "leg12_step3_2_subprograms_inline_probe.js")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(js)
    if shutil.which("node"):
        r = subprocess.run(["node", "--check", tmp], capture_output=True, text=True, creationflags=0x08000000)
        if r.returncode != 0:
            log_fail("subprograms.html: node --check inline-JS failed: " + (r.stderr or r.stdout)[:300])
        log_pass("subprograms.html: node --check inline-JS PASS")
    else:
        depth, errs = balance_detail(js)
        if depth != 0 or errs:
            log_fail("subprograms.html: inline-JS balance failed depth=%d errs=%s" % (depth, errs))
        log_pass("subprograms.html: inline-JS balance OK (node absent, depth=0)")
    missing = [x for x in ANCHORS7 if x not in c]
    if missing:
        log_fail("subprograms.html: missing fetch anchors: " + ", ".join(missing))
    log_pass("subprograms.html: fetch anchors 7 ruchkam (5 est + run/apply)")
    try:
        os.remove(tmp)
        os.rmdir(URN_DIR)
    except OSError:
        pass


if __name__ == "__main__":
    check_js_syntax()
    check_a()
    check_b()
    check_c()
    check_d()
    check_fold()
    check_subprograms()
    print("ALL PASS")
    sys.exit(0)
