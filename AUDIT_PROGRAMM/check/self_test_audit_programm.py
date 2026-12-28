#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""self_test_audit_programm.py — единый тест-раннер чекеров AUDIT_PROGRAMM (mutation-тесты).

В изолированной песочнице (URN_DIR/selftest_audit) гоняет позитивные (чистый макет -> ожидаемый RC)
и негативные (сломанный макет -> RC1/RC2) сценарии по ключевым чекерам дома. Для skills/culture/bridge
(нет произвольного target) — «smoke» на реальном доме (ожидается RC0).

CLI: python self_test_audit_programm.py
Коды возврата: 0 — все тесты PASS; 1 — есть FAIL; 2 — не удалось создать песочницу.
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import textwrap
import time
from pathlib import Path

from _paths import CHECK_DIR, URN_DIR, REPO_DIR, classify_path, fix_stdio

fix_stdio()

SANDBOX = URN_DIR / "selftest_audit"
TIMEOUT = 150   # 25.12.2026: подпроцесс не вешает раннер — rc=124 по таймауту

GOOD = textwrap.dedent('''\
    def log(m):
        pass

    def f():
        try:
            x = 1
        except Exception as e:
            log(e)
        return x
    ''')

SILENT = textwrap.dedent('''\
    def f():
        try:
            x = 1
        except Exception:
            pass
        return 0
    ''')

ZWRITE = textwrap.dedent('''\
    def save():
        open(r"Z:\\PTC\\x.txt", "w").write("x")
    ''')

RUF_OK = "def f():\n    return 1\n"
RUF_BAD = "def f():\n    return undefined_name\n"

REL_BAD = textwrap.dedent('''\
    def f():
        if False:
            from .. import core
            from ..loop import runner
        return 1
    ''')

REL_OK = textwrap.dedent('''\
    def g():
        if False:
            from . import util
            from .helpers import x
        return 0
    ''')

DEAD_A = textwrap.dedent('''\
    def dead_exported():
        return 1


    def used():
        return 2


    def lonely():
        return 9


    def _priv():
        return 3


    __all__ = ["dead_exported"]
    ''')

BC_ADAPTER = textwrap.dedent('''\
    class _Api:
        def schema(self):
            return [{"cmd": "c1"}]


    def build_api(base_dir=""):
        return _Api()
    ''')

BC_ADAPTER_EXT = textwrap.dedent('''\
    class _Api:
        def schema(self):
            return [{"cmd": "c1"}, {"cmd": "ext_cmd"}]


    def build_api(base_dir=""):
        return _Api()
    ''')


def _write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def build_sandbox():
    if SANDBOX.exists():
        shutil.rmtree(SANDBOX, ignore_errors=True)
    SANDBOX.mkdir(parents=True, exist_ok=True)
    _write(SANDBOX / "silent_clean" / "good.py", GOOD)
    _write(SANDBOX / "silent_bad" / "bad.py", SILENT)
    _write(SANDBOX / "z_clean" / "zc.py", "def g():\n    return open(r'D:/tmp/x.txt', 'w')\n")
    _write(SANDBOX / "z_bad" / "zb.py", ZWRITE)
    _write(SANDBOX / "ruff_clean.py", RUF_OK)
    _write(SANDBOX / "ruff_bad.py", RUF_BAD)
    _write(SANDBOX / "pkg_ok" / "a.py", "X = 1\n")
    _write(SANDBOX / "pkg_ok" / "b.py", "from a import X\n")
    _write(SANDBOX / "pkg_bad_attr" / "a.py", "X = 1\n")
    _write(SANDBOX / "pkg_bad_attr" / "b.py", "from a import Nope\n")
    _write(SANDBOX / "pkg_cycle" / "a.py", "import b\n")
    _write(SANDBOX / "pkg_cycle" / "b.py", "import a\n")
    _write(SANDBOX / "pkg_orphan" / "solo.py", "ONLY = 1\n")
    (SANDBOX / "gates_empty").mkdir(parents=True, exist_ok=True)
    _write(SANDBOX / "bridge_portable_bad" / "prog" / "tool.json",
           '{"class": "\u0420", "portable": "dev/nope.py"}\n')
    _write(SANDBOX / "bridge_portable_ok" / "prog" / "tool.json",
           '{"class": "\u0420", "portable": "shared/pc.py"}\n')
    _write(SANDBOX / "bridge_portable_ok" / "shared" / "pc.py", "X = 1\n")
    _write(SANDBOX / "portable_rel_bad" / "portable_rel_bad.py", REL_BAD)
    _write(SANDBOX / "portable_rel_ok" / "portable_rel_ok.py", REL_OK)
    _write(SANDBOX / "diff_empty.txt", "")
    _write(SANDBOX / "diff_repo.txt", "repo/CORE/SKILL_x.md\n")
    # program_smoke: ok (rc0) и bad (Traceback)
    _write(SANDBOX / "ps_root_ok" / "ps_ok" / "tool.json",
           '{"id": "ps_ok", "class": "\u0420", "engine": "ps_ok.py"}\n')
    _write(SANDBOX / "ps_root_ok" / "ps_ok" / "ps_ok.py", "print('usage: ok')\n")
    _write(SANDBOX / "ps_root_bad" / "ps_bad" / "tool.json",
           '{"id": "ps_bad", "class": "\u0420", "engine": "ps_bad.py"}\n')
    _write(SANDBOX / "ps_root_bad" / "ps_bad" / "ps_bad.py", "raise RuntimeError('boom')\n")
    # --dead-func
    _write(SANDBOX / "pkg_deadfunc" / "a.py", DEAD_A)
    _write(SANDBOX / "pkg_deadfunc" / "b.py", "from a import used\nx = used()\n")
    # --dead-vars: 3 универсальных сценария (любые имена) + чистый defensive-init
    _write(SANDBOX / "dv_linear" / "x.py",
           "def f():\n    res = 1 + 1\n    res = 2 + 2\n    return res\n")
    _write(SANDBOX / "dv_chain" / "x.py",
           "def f():\n    alpha = 1\n    beta = alpha + 1\n    gamma = beta * 2\n"
           "    return 0\n")
    _write(SANDBOX / "dv_bypass" / "x.py",
           "def f(v):\n    right = v + 1\n    fresh = v + 2\n    return right\n")
    _write(SANDBOX / "dv_clean" / "x.py",
           "def calc(v):\n    return v\n\n\ndef g(flag):\n    note = None\n    try:\n"
           "        note = calc(flag)\n    except Exception:\n        note = 'err'\n    return note\n"
           "\n\ndef h(v):\n    acc = 0\n    for i in range(v):\n        acc = acc + i\n"
           "    return acc\n")
    # bridge_check: HTTP из tool.json + schema_parity external
    _write(SANDBOX / "bc_http_ok" / "tool.json",
           '{"id": "bchok", "class": "\u0420", "engine": "bchok.py", "commands": ["c1"], '
           '"readme": "README.md", "http": {"file": "h.py", "marker": "/api/x"}}\n')
    _write(SANDBOX / "bc_http_ok" / "bchok.py", "pass\n")
    _write(SANDBOX / "bc_http_ok" / "bchok_api_adapter.py", BC_ADAPTER)
    _write(SANDBOX / "bc_http_ok" / "README.md", "api docs\n")
    _write(SANDBOX / "bc_http_ok" / "h.py", 'X = "/api/x"\n')
    _write(SANDBOX / "bc_http_bad" / "tool.json",
           '{"id": "bchbad", "class": "\u0420", "engine": "bchbad.py", "commands": ["c1"], '
           '"readme": "README.md", "http": {"file": "h.py", "marker": "/api/missing"}}\n')
    _write(SANDBOX / "bc_http_bad" / "bchbad.py", "pass\n")
    _write(SANDBOX / "bc_http_bad" / "bchbad_api_adapter.py", BC_ADAPTER)
    _write(SANDBOX / "bc_http_bad" / "README.md", "api docs\n")
    _write(SANDBOX / "bc_http_bad" / "h.py", 'X = "/api/x"\n')
    # дубли ключей JSON (tool.json): object_pairs_hook обязан поймать
    _write(SANDBOX / "bc_dup_keys" / "tool.json",
           '{"id": "dup1", "class": "\u0420", "id": "dup2"}\n')
    # U+FEFF в ТЕЛЕ .py (не BOM): culture_check §11 обязан дать путь+строку
    _write(SANDBOX / "feff_body" / "tools" / "AUDIT_PROGRAMM" / "check" / "bad_feff.py",
           "X = 1\nY = \ufeff2\n")
    _write(SANDBOX / "feff_clean" / "tools" / "AUDIT_PROGRAMM" / "check" / "ok.py",
           "X = 1\n")
    _write(SANDBOX / "bc_sp" / "tool.json",
           '{"id": "spx", "class": "\u0420", "engine": "spx.py", "commands": ["c1"], '
           '"readme": "README.md"}\n')
    _write(SANDBOX / "bc_sp" / "spx.py", "pass\n")
    _write(SANDBOX / "bc_sp" / "spx_api_adapter.py", BC_ADAPTER_EXT)
    _write(SANDBOX / "bc_sp" / "README.md", "api docs\n")
    _write(SANDBOX / "other_api_adapter.py", 'PID = "spx"\nCMD = \'ext_cmd\'\n')
    # class Ж: IDEM_TODO (нет idem_key/os.replace) и ok (есть оба)
    _write(SANDBOX / "zh_todo" / "tool.json",
           '{"id": "zh_todo", "class": "\u0416", "engine": "zh_todo.py"}\n')
    _write(SANDBOX / "zh_todo" / "zh_todo.py", "pass\n")
    _write(SANDBOX / "zh_todo" / "zh_todo_api.py", "def f():\n    return 1\n")
    _write(SANDBOX / "zh_ok" / "tool.json",
           '{"id": "zh_ok", "class": "\u0416", "engine": "zh_ok.py"}\n')
    _write(SANDBOX / "zh_ok" / "zh_ok.py", "pass\n")
    _write(SANDBOX / "zh_ok" / "zh_ok_api.py",
           "import os\n\n\ndef idem_key(x):\n    return x\n\n\ndef save(p, d):\n"
           "    os.replace(p + '.tmp', p)\n")
    # битая §-ссылка для skills_check (песочница)
    _write(SANDBOX / "skref" / "repo" / "SKILL_ref_test.md",
           "name: ref_test\ndescription: test\n\n## 1. Intro\n"
           "see §99 and SKILL_nope.md §7 and .clinerules §9.99 and placeholder §N and §X and SKILL_X.md §3\n")
    # инвариант 1: живые ссылки на узлы дома
    _write(SANDBOX / "pkg_liveref" / "a.py",
           'REFS = ["AUDIT_PROGRAMM/check/ruff_check.py", "AUDIT_PROGRAMM/check/__nope__.py",\n'
           '        "repo/__nope__.md", "SKILL_core_edit_gotchas.md",\n'
           '        "SKILL_core_edit_gotchas_missing.md", "tools/agent/git_sync.py",\n'
           '        "tools/__nope__/x.py", "SKILL_<name>.md"]\n')
    # инвариант 2: версия релиза == кэш витрины
    _write(SANDBOX / "vc_bad" / "tool.json", '{"id": "vc_bad", "class": "X"}\n')
    _write(SANDBOX / "vc_bad" / "version.json", '{"version": "V9"}\n')
    _write(SANDBOX / "vc_bad" / "index.html", '<script src="a.js?v=V8"></script>\n')
    _write(SANDBOX / "vc_ok" / "tool.json", '{"id": "vc_ok", "class": "X"}\n')
    _write(SANDBOX / "vc_ok" / "version.json", '{"version": "V9"}\n')
    _write(SANDBOX / "vc_ok" / "index.html", '<script src="a.js?v=V9"></script>\n')
    # инвариант 3: pythonw_io
    _write(SANDBOX / "pyio" / "x_gui.py", "import sys\n\n\ndef f():\n    sys.stderr.write('x')\n")
    _write(SANDBOX / "pyio" / "y_gui.py",
           "import sys\n\n\ndef f():\n    if sys.stderr:\n        sys.stderr.write('y')\n")
    _write(SANDBOX / "pyio" / "z_other.py", "import sys\n\n\ndef f():\n    sys.stderr.write('z')\n")
    # инвариант 4: полнота CODE_FILES поставки
    _write(SANDBOX / "comp" / "engine.py", "X = 1\n")
    _write(SANDBOX / "comp" / "rogue_worker.py", "X = 1\n")
    # P0 batch1: культура на пустом root, z_guard module-level, --diff зона tools
    (SANDBOX / "cul_empty").mkdir(parents=True, exist_ok=True)
    _write(SANDBOX / "zmod" / "zmod_bad.py",
           'open("' + "Z" + ':/tmp/x.txt", "w").write("x")\n')
    _write(SANDBOX / "diff_tools.txt", "tools/llm_router/llm_router.py\n")
    build_log_fixtures()


RET_OK = '{"urn": 14, "root": 14, "reports": 28, "agent": 56, "home": 5}\n'
LOG_OK = ('{"ts": "2026-01-01T00:00:00", "layer": "SYS", "level": "INFO", '
          '"program": "x", "event": "e", "msg": "m", "err_kind": "OK", '
          '"run_id": "r", "pid": 1, "host": "h"}\n')
LOG_SECRET = LOG_OK.replace('"msg": "m"', '"msg": "token=secret123abc"')
LOG_BADLAYER = LOG_OK.replace('"layer": "SYS"', '"layer": "FOO"')


def build_log_fixtures():
    """Изолированные корни логов для mutation-тестов log_compliance (--log-dir)."""
    for name, row in (("log_ok", LOG_OK), ("log_secret", LOG_SECRET),
                      ("log_badlayer", LOG_BADLAYER)):
        root = SANDBOX / name
        _write(root / "retention.json", RET_OK)
        _write(root / "home" / "2026-01-01.jsonl", row)


def run(argv):
    try:
        proc = subprocess.run([sys.executable, "-X", "utf8", *argv],
                              capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        return 124
    return proc.returncode


def run_out(argv):
    env = dict(os.environ, PYTHONUTF8="1", PLM_SANDBOX="1", PYTHONDONTWRITEBYTECODE="1")
    try:
        proc = subprocess.run([sys.executable, "-X", "utf8", *[str(x) for x in argv]],
                              cwd=str(CHECK_DIR.parent), env=env, capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        return 124, "ТАЙМАУТ %d с" % TIMEOUT
    return proc.returncode, (proc.stdout or "") + "\n" + (proc.stderr or "")


def cross_checkers():
    """Перекрёстные связи чекеров (перенос 48 проверок из tmp-скрипта).

    Без запуска run_all_gates (иначе рекурсия: гейт -> self_test -> гейт); агрегатор
    проверяется снаружи. Возвращает (всего, провалов).
    """
    import json
    import re
    C = CHECK_DIR
    AST = C.parent / "index" / "ast_code_map.py"
    PLM = C.parents[1] / "plm_reader"
    AGENT = C.parents[1] / "agent"
    REPO = REPO_DIR
    smoke_log = SANDBOX / "smoke_diag_log"
    smoke_log.mkdir(parents=True, exist_ok=True)
    probes = [
        ("ruff", [C / "ruff_check.py", C.parent], (0, 1)),
        ("bridge", [C / "bridge_check.py"], (0,)),
        ("bridge_plm", [C / "bridge_check.py", "--program", "plm_reader"], (0,)),
        ("bridge_ses", [C / "bridge_check.py", "--program", "session_manager"], (0,)),
        ("culture", [C / "culture_check.py"], (0,)),
        ("skills", [C / "skills_check.py"], (0,)),
        ("silent", [C / "silent_home_log_check.py", C], (0, 1)),
        ("audit_set", [C / "audit_settings.py"], (0,)),
        ("dead_set", [C / "dead_settings.py"], (0, 1)),
        ("ui_check", [C / "ui_check.py"], (0,)),
        ("ui_probe", [C / "ui_probe.py"], (0, 1)),
        ("smoke_diag", [C / "smoke_diag.py", "--log-dir", str(smoke_log)], (0,)),
        ("pkg_plm", [AST, "--pkg-check", PLM], (0,)),
        ("pkg_agent", [AST, "--pkg-check", AGENT], (0,)),   # agent чист: TEST-импорты через plm_reader.engine; детект держит sandbox-мутация
        ("md_graph", [AST, "--md-graph", REPO], (0,)),
        ("log_live", [C / "log_compliance.py"], (0,)),
        ("bridge_parity", [C / "bridge_check.py", "--program", "plm_reader"], (0,)),
        ("bridge_portable", [C / "bridge_check.py", "--root", str(C.parents[1])], (0,)),
    ]
    outs, total, fail = {}, 0, 0
    for name, argv, exp in probes:
        rc, out = run_out(argv)
        outs[name] = out
        total += 2
        if rc not in exp:
            fail += 1
            print("  FAIL %s rc=%d" % (name, rc))
        if "Traceback (most recent call last)" in out:
            fail += 1
            print("  FAIL %s: Traceback" % name)
    total += 1
    if len(re.findall(r"F821", outs["ruff"])):
        fail += 1
        print("  FAIL ruff: F821 != 0")
    total += 1
    if "Нет такого имени в импорте (0)" not in outs["pkg_plm"]:
        fail += 1
        print("  FAIL pkg_plm: есть нет-имена")
    total += 1
    m = re.search(r"C \(мёртвая\) = (\d+)", outs["audit_set"])
    d = re.search(r": (\d+) из", outs["dead_set"])
    if not (m and d and m.group(1) == d.group(1)):
        fail += 1
        print("  FAIL настройки: audit C != dead")
    total += 1
    if "ALL GREEN" not in outs["ui_check"] or "node --check + js_balance" not in outs["ui_probe"]:
        fail += 1
        print("  FAIL витрина: ui_check/ui_probe расходятся")
    total += 1
    crit = len([l for l in outs["silent"].splitlines() if "[CRITICAL]" in l])
    sm = re.search(r"CRITICAL=(\d+)", outs["silent"])
    if not (sm and int(sm.group(1)) == crit):
        fail += 1
        print("  FAIL silent: CRITICAL счётчик != строк")
    total += 3
    for name, argv in (("pkg", [AST, "--pkg-check", PLM, "--json"]),
                       ("silent", [C / "silent_home_log_check.py", C, "--json"]),
                       ("log", [C / "log_compliance.py", "--json"])):
        _, out = run_out(argv)
        try:
            json.JSONDecoder().raw_decode(out[out.index("{"):])   # raw_decode: JSON не ломается хвостом stderr (TIME-строка)
        except Exception:
            fail += 1
            print("  FAIL json %s" % name)
    total += 2
    if "SMOKE OK" not in outs["smoke_diag"]:
        fail += 1
        print("  FAIL smoke_diag: нет SMOKE OK")
    if "orphans=0" not in outs["md_graph"]:
        fail += 1
        print("  FAIL md_graph: orphans != 0")
    total += 1
    if "schema_parity" in outs.get("bridge_parity", ""):
        fail += 1
        print("  FAIL bridge_parity: остались schema_parity (паритет не закрыт)")
    total += 1
    # согласованность ключей карт run_all_gates: GATES/CANARIES/GATE_AREAS — один и тот же реестр гейтов
    maps_script = SANDBOX / "maps_keys_check.py"
    maps_script.write_text("import sys\nsys.path.insert(0, r'%s')\nimport run_all_gates as g\n"
                           "ids_g = {x['id'] for x in g.GATES}\nids_c = set(g.CANARIES)\n"
                           "ids_a = set(g.GATE_AREAS)\n"
                           "print('maps OK' if ids_g == ids_c == ids_a else 'maps FAIL ' + repr(sorted(ids_g)))\n"
                           % str(C), encoding="utf-8")
    _rc, out_map = run_out([maps_script])
    if "maps OK" not in out_map:
        fail += 1
        print("  FAIL maps keys: расхождение GATES/CANARIES/GATE_AREAS — %s" % out_map.strip())
    total += 2
    rc_rb, _ = run_out([C / "portable_check.py", str(SANDBOX / "portable_rel_bad")])
    if rc_rb != 1:
        fail += 1
        print("  FAIL portable rel2: rc=%d (ожидался 1)" % rc_rb)
    rc_ro, _ = run_out([C / "portable_check.py", str(SANDBOX / "portable_rel_ok")])
    if rc_ro != 0:
        fail += 1
        print("  FAIL portable rel1 ok: rc=%d (ожидался 0)" % rc_ro)
    total += 2
    rc_e, out_e = run_out([C / "run_all_gates.py", "--diff",
                           "--diff-paths", str(SANDBOX / "diff_empty.txt")])
    if rc_e != 0 or "DIFF: выбрано 0 из" not in out_e:
        fail += 1
        print("  FAIL diff empty: rc=%d (ожидался 0 гейтов, EXIT=0)" % rc_e)
    rc_r, out_r = run_out([C / "run_all_gates.py", "--diff",
                           "--diff-paths", str(SANDBOX / "diff_repo.txt")])
    if rc_r != 0 or not re.search(r"DIFF: выбрано 2 из \d+ гейтов", out_r):
        fail += 1
        print("  FAIL diff repo: rc=%d (ожидался culture+skills=2)" % rc_r)
    total += 2
    rc_pso, _ = run_out([C / "program_smoke.py", "--root", str(SANDBOX / "ps_root_ok")])
    if rc_pso != 0:
        fail += 1
        print("  FAIL program_smoke ok: rc=%d" % rc_pso)
    rc_psb, out_psb = run_out([C / "program_smoke.py", "--root", str(SANDBOX / "ps_root_bad")])
    if rc_psb != 1 or "Traceback" not in out_psb:
        fail += 1
        print("  FAIL program_smoke bad: rc=%d (нужен 1 + Traceback)" % rc_psb)
    total += 1
    rc_df, out_df = run_out([AST, "--pkg-check", str(SANDBOX / "pkg_deadfunc"), "--dead-func"])
    if rc_df != 0 or "lonely()" not in out_df or "dead_exported()" in out_df or "_priv()" in out_df:
        fail += 1
        print("  FAIL dead-func: rc=%d" % rc_df)
    total += 3

    total += 4
    rc_dl, out_dl = run_out([AST, "--dead-vars", str(SANDBOX / "dv_linear"), "--strict"])
    if rc_dl != 1 or "DEAD f()" not in out_dl:
        fail += 1
        print("  FAIL dead-vars linear: rc=%d (ожидался 1 + DEAD f())" % rc_dl)
    rc_dc2, out_dc2 = run_out([AST, "--dead-vars", str(SANDBOX / "dv_chain"), "--strict"])
    if rc_dc2 != 1 or "DEADCHAIN f()" not in out_dc2:
        fail += 1
        print("  FAIL dead-vars chain: rc=%d (ожидался 1 + DEADCHAIN f())" % rc_dc2)
    rc_db, out_db = run_out([AST, "--dead-vars", str(SANDBOX / "dv_bypass"), "--strict"])
    if rc_db != 1 or "BYPASSED f()" not in out_db:
        fail += 1
        print("  FAIL dead-vars bypass: rc=%d (ожидался 1 + BYPASSED f())" % rc_db)
    rc_dc, out_dc = run_out([AST, "--dead-vars", str(SANDBOX / "dv_clean"), "--strict"])
    if rc_dc != 0 or re.search(r"DEAD \w+\(\)|DEADCHAIN \w+\(\)|BYPASSED \w+\(\)", out_dc):
        fail += 1
        print("  FAIL dead-vars clean: rc=%d (ложное срабатывание)" % rc_dc)

    def _bc_code(name):
        return ("import sys; sys.path.insert(0, r'%s'); import bridge_check as b; "
                "print(b.check_program(r'%s'))" % (C, SANDBOX / name))

    def _bc_file(name):
        p = SANDBOX / "bc_fixtures" / (name + ".py")
        _write(p, _bc_code(name))
        return p

    _rc, out_h1 = run_out([_bc_file("bc_http_ok")])
    if "HTTP" in out_h1:
        fail += 1
        print("  FAIL HTTP ok: HTTP сработал на валидном")
    _rc, out_h2 = run_out([_bc_file("bc_http_bad")])
    if "HTTP:" not in out_h2:
        fail += 1
        print("  FAIL HTTP bad: не поймал отсутствие маркера")
    _rc, out_dk = run_out([_bc_file("bc_dup_keys")])
    if "повторяющиеся ключи" not in out_dk:
        fail += 1
        print("  FAIL json dup keys: дубль ключей в tool.json не пойман")
    if "повторяющиеся" in out_h1:
        fail += 1
        print("  FAIL json dup keys: ложное срабатывание на валидном tool.json")
    total += 1
    rc_fb, out_fb = run_out([C / "culture_check.py", "--root", str(SANDBOX / "feff_body")])
    if rc_fb != 1 or "U+FEFF в теле" not in out_fb or "bad_feff.py:2" not in out_fb:
        fail += 1
        print("  FAIL feff body: rc=%d (ожидался 1 + bad_feff.py:2)" % rc_fb)
    _rc, out_fc = run_out([C / "culture_check.py", "--root", str(SANDBOX / "feff_clean")])
    if "U+FEFF в теле .py/.md/.json/.html не найден" not in out_fc:
        fail += 1
        print("  FAIL feff clean: ложное срабатывание")
    total += 2
    _rc, out_sp = run_out([_bc_file("bc_sp")])
    if "schema_parity" not in out_sp or "WARN: schema_parity" in out_sp:
        fail += 1
        print("  FAIL schema_parity external: не CRITICAL")
    total += 2
    _rc, out_zt = run_out([_bc_file("zh_todo")])
    if "IDEM_TODO" not in out_zt:
        fail += 1
        print("  FAIL idem todo: нет WARN [IDEM_TODO]")
    _rc, out_zo = run_out([_bc_file("zh_ok")])
    if "IDEM_TODO" in out_zo or "[]" not in out_zo:
        fail += 1
        print("  FAIL idem ok: ложный IDEM_TODO")
    total += 1
    _rc, out_sk = run_out([C / "skills_check.py", str(SANDBOX / "skref")])
    if ("broken §ref §99" not in out_sk or "SKILL_nope.md §7" not in out_sk
            or ".clinerules §9.99" not in out_sk):
        fail += 1
        print("  FAIL skills §ref: битые ссылки не пойманы")
    total += 1
    _rc, out_lr = run_out([AST, "--pkg-check", str(SANDBOX / "pkg_liveref")])
    if ("__nope__.py" not in out_lr or "repo/__nope__.md" not in out_lr
            or "SKILL_core_edit_gotchas_missing.md" not in out_lr
            or "ruff_check.py" in out_lr or "git_sync.py" in out_lr
            or "SKILL_<name>.md" in out_lr):
        fail += 1
        print("  FAIL live-refs: неверный резолв ссылок")
    total += 3
    _rc, out_vcb = run_out([_bc_file("vc_bad")])
    if "version_cache" not in out_vcb:
        fail += 1
        print("  FAIL version_cache (bridge bad): не поймано")
    _rc, out_vco = run_out([_bc_file("vc_ok")])
    if "version_cache" in out_vco or "[]" not in out_vco:
        fail += 1
        print("  FAIL version_cache (bridge ok): ложное срабатывание")
    _rc, out_vcu = run_out([C / "ui_check.py", "--version-check-dir", str(SANDBOX / "vc_bad")])
    if _rc != 1 or "MISMATCH" not in out_vcu:
        fail += 1
        print("  FAIL version_cache (ui_check): rc=%d" % _rc)
    total += 1
    _rc, out_pio = run_out([C / "silent_home_log_check.py", str(SANDBOX / "pyio")])
    if ("PYTHONW_IO" not in out_pio or "x_gui.py" not in out_pio
            or "y_gui.py" in out_pio or "z_other.py" in out_pio):
        fail += 1
        print("  FAIL pythonw_io: неверный AST-детект guard")
    total += 1
    code_comp = ("import sys; sys.path.insert(0, r'%s'); import make_version_json as m; "
                 "print(m.code_completeness_issues(r'%s'))"
                 % (C.parent.parent / "plm_reader", SANDBOX / "comp"))
    p_comp = SANDBOX / "bc_fixtures" / "code_comp.py"
    _write(p_comp, code_comp)
    _rc, out_cmp = run_out([p_comp])
    if "rogue_worker.py" not in out_cmp or "engine.py" in out_cmp:
        fail += 1
        print("  FAIL code completeness: не поймана полнота CODE_FILES")
    total += 3
    _rc, out_ce = run_out([C / "culture_check.py", "--root", str(SANDBOX / "cul_empty")])
    if _rc not in (0, 1) or "Traceback" in out_ce:
        fail += 1
        print("  FAIL culture empty root: rc=%d/Traceback" % _rc)
    _rc, out_zg = run_out([C / "z_guard_check.py", str(SANDBOX / "zmod")])
    if _rc != 1 or "<module>" not in out_zg:
        fail += 1
        print("  FAIL z_guard module-level: rc=%d (нужен 1 + <module>)" % _rc)
    _rc, out_dt = run_out([C / "run_all_gates.py", "--diff",
                           "--diff-paths", str(SANDBOX / "diff_tools.txt")])
    if _rc != 0 or not re.search(r"DIFF: выбрано 3 из \d+ гейтов", out_dt):
        fail += 1
        print("  FAIL diff tools: rc=%d (ожидался tools=3)" % _rc)
    # mutation: дубли ключей JSON не должны проскакивать (связка _json_no_dups/_read_json_checked/
    # _version_cache_issues); песочница — урна tmp, не рабочее дерево
    sys.path.insert(0, str(C))
    import bridge_check as bc
    dup_dir = SANDBOX / "mut_dup_json"
    dup_dir.mkdir(parents=True, exist_ok=True)
    dup_file = dup_dir / "version.json"
    dup_file.write_text('{"version": "V1", "version": "V2"}', encoding="utf-8")
    _data, err = bc._read_json_checked(dup_file)
    vci = bc._version_cache_issues(dup_dir)
    if err is not None and "ключи" in err and vci:
        print("  PASS dup_json: дубли ключей пойманы (_read_json_checked + _version_cache_issues)")
    else:
        fail += 1
        print("  FAIL dup_json: err=%r, vci=%r" % (err, vci))
    total += 1
    return total, fail


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="mutation-раннер чекеров AUDIT_PROGRAMM")
    ap.add_argument("--cross", action="store_true",
                    help="тяжёлые перекрёстные проверки")
    opts = ap.parse_args(argv)
    try:
        build_sandbox()
    except OSError as e:
        print("не удалось создать песочницу: %s" % e, file=sys.stderr)
        return 2

    C = CHECK_DIR
    AST = C.parent / "index" / "ast_code_map.py"
    sb = SANDBOX
    missing = sb / "no_such_path"
    creosb = sb / "creo_sandbox_empty"
    creosb.mkdir(parents=True, exist_ok=True)

    cases = [
        # (имя, путь_чекера, argv, ожидаемый_rc)
        ("silent clean",  C / "silent_home_log_check.py", [str(sb / "silent_clean")], 0),
        ("silent bad",    C / "silent_home_log_check.py", [str(sb / "silent_bad")], 1),
        ("z_guard clean", C / "z_guard_check.py", [str(sb / "z_clean")], 0),
        ("z_guard bad",   C / "z_guard_check.py", [str(sb / "z_bad")], 1),
        ("ast skeleton ok", AST, ["--skeleton", str(sb / "ruff_clean.py")], 0),
        ("ast skeleton missing", AST, ["--skeleton", str(missing)], 2),
        ("ast graph ok",  AST, ["--graph", str(sb / "silent_clean")], 0),
        ("ast pkg ok", AST, ["--pkg-check", str(sb / "pkg_ok")], 0),
        ("ast pkg missing attr", AST, ["--pkg-check", str(sb / "pkg_bad_attr")], 1),
        ("ast pkg cycle", AST, ["--pkg-check", str(sb / "pkg_cycle")], 1),
        ("ast pkg orphan info", AST, ["--pkg-check", str(sb / "pkg_orphan")], 0),
        ("ast pkg orphan strict", AST, ["--pkg-check", str(sb / "pkg_orphan"), "--strict"], 1),
        ("ast pkg missing path", AST, ["--pkg-check", str(sb / "no_such_path")], 2),
        ("gates canary ok", C / "run_all_gates.py", ["--canary-only"], 0),
        ("gates canary broken", C / "run_all_gates.py",
         ["--canary-only", "--canary-dir", str(sb / "gates_empty")], 1),
        ("ruff clean",    C / "ruff_check.py", [str(sb / "ruff_clean.py")], 0),
        ("ruff bad",      C / "ruff_check.py", [str(sb / "ruff_bad.py")], 1),
        ("portable missing", C / "portable_check.py", [str(missing)], 2),
        ("skills smoke",  C / "skills_check.py", [], 0),
        ("culture smoke", C / "culture_check.py", [], 0),
        ("bridge smoke",  C / "bridge_check.py", [], 0),
        ("log clean",     C / "log_compliance.py", ["--log-dir", str(sb / "log_ok")], 0),
        ("log secret",    C / "log_compliance.py", ["--log-dir", str(sb / "log_secret")], 1),
        ("log badlayer",  C / "log_compliance.py", ["--log-dir", str(sb / "log_badlayer")], 1),
        ("bridge portable ok",  C / "bridge_check.py",
         ["--root", str(sb / "bridge_portable_ok")], 0),
        ("bridge portable bad", C / "bridge_check.py",
         ["--root", str(sb / "bridge_portable_bad")], 1),
        ("smoke creo e2e", C / "smoke_creo_e2e.py", [], 0),
        ("smoke creo e2e rc2", C / "smoke_creo_e2e.py",
         ["--no-net", "--sandbox", str(creosb)], 2),
    ]

    rows = []
    fail = 0
    for name, chk, args, exp in cases:
        if not Path(chk).exists():
            rows.append((name, exp, "MISSING", False))
            fail += 1
            continue
        got = run([str(chk), *args])
        ok = (got == exp)
        if not ok:
            fail += 1
        rows.append((name, exp, got, ok))

    print("%-24s %-8s %-6s %s" % ("ТЕСТ", "ОЖИД.", "ПОЛУЧ.", "ИТОГ"))
    print("-" * 52)
    for name, exp, got, ok in rows:
        print("%-24s %-8s %-6s %s" % (name, exp, got, "PASS" if ok else "FAIL"))
    print("-" * 52)
    zcases = {
        r"D:\AI\tools\plm_reader\engine.py": "prod",
        r"D:\AI\tools\plm_reader\tests\test_x.py": "tests",
        r"D:\AI\tools\plm_reader\settings\backup_update\x.py": "archive",
        r"D:\AI\tools\AUDIT_PROGRAMM\check\silent_home_log_check.py": "dev",
        r"D:\AI\tools\agent\TEST\TEST_x.py": "tests",
        r"D:\AI\tmp\log\urn\x.py": "temp",
        r"D:\AI\tools\agent\.venv\lib\x.py": "vendor",
        r"D:\AI\tools\agent\creo_render\CreoRender.java": "prod",
        r"D:\AI\tools\agent\diag_report.py": "dev",
        r"D:\AI\tools\agent\creo_export\creo_export_api.py": "prod",
    }
    zbad = [k for k, v in zcases.items() if classify_path(k) != v]
    rows.append(("zones classify", "OK", "%d/%d" % (len(zcases) - len(zbad), len(zcases)),
                 not zbad))
    fail += 1 if zbad else 0
    rc_s, out_s = run_out([C / "silent_home_log_check.py", C, "--json"])
    zs_ok = '"zones"' in out_s and '"zone": "dev"' in out_s
    rows.append(("silent zones json", 0, rc_s, zs_ok))
    fail += 1 if not zs_ok else 0
    rc_p, out_p = run_out([AST, "--pkg-check", C.parents[1] / "plm_reader", "--json"])
    zp_ok = '"zones"' in out_p and '"missing"' in out_p
    rows.append(("pkg zones json", 0, rc_p, zp_ok))
    fail += 1 if not zp_ok else 0
    if opts.cross:
        ctot, cfail = cross_checkers()
        print("CROSS: %d/%d PASS" % (ctot - cfail, ctot))
    else:
        ctot, cfail = 0, 0
        print("CROSS: пропущен (нужен флаг --cross)")
    total = len(rows) + ctot
    print("ИТОГО: %d/%d PASS" % (total - fail - cfail, total))
    return 0 if (fail + cfail) == 0 else 1


if __name__ == "__main__":
    _t0 = time.time()
    _rc = main()
    print("TIME self_test_audit_programm %.2fs" % (time.time() - _t0), file=sys.stderr)
    raise SystemExit(_rc)
