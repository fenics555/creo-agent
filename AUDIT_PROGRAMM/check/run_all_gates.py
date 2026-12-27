#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""run_all_gates.py — единый оркестратор гейтов дома (stdlib, _paths, RC 0/1/2).

Режимы:
  --fast                 : быстрые гейты (умолчание)
  --full                 : fast + smoke/тесты/линтеры (vulture, type_complexity; PLM_SANDBOX=1 для smoke)
  --program <id>         : фильтр: глобальные гейты + гейты этой программы
  --update-baseline --reason "..." : записать легаси-фон (запрещено при F821/CRITICAL)
  --matrix               : перегенерировать матрицу «класс дефекта × гейт» в README
  --canary-only          : только канарейки (проверка «чекер не мёртв»)
  --canary-dir <dir>     : база путей канареек (для mutation-теста)
  --diff                 : только гейты, релевантные изменённым файлам (git status/diff)
  --diff-paths <file>    : изолированный список путей для --diff (тесты; вместо git)
  --sweep                : перекрёстный прогон всех *_check.py по активным узлам дома
                           (tool_contract.all_dirs + repo); матрица -> tmp\log\reports\
                           REPORT_SWEEP_<YYYY-MM-DD>.md; backup/archive/vendor — исключены

RC: 0 — чисто; 1 — есть новые/запрещённые находки или гейт упал; 2 — ошибка вызова.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import datetime as _dt
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from _paths import AGENT_DIR, CHECK_DIR, PLM_DIR, REPO_DIR, SKILLS_CHECK_DIR, TMP_LOG_DIR, ZONES, classify_path, ensure_agent_on_path

AUDIT = CHECK_DIR.parent
DATA = AUDIT / "data"
BASELINE = DATA / "gates_baseline.json"
README = AUDIT / "README.md"
PY = sys.executable
CREATE = getattr(subprocess, "CREATE_NO_WINDOW", 0)
TOOLS = AGENT_DIR.parent
_TOOLS_FWD = str(TOOLS).replace("\\", "/").rstrip("/").lower() + "/"
TIMES = {}

CHECK = str(CHECK_DIR)
AST = str(AUDIT / "index" / "ast_code_map.py")
RUFF = str(CHECK_DIR / "ruff_check.py")

# kind: hard — RC обязан быть 0; legacy — RC1 допустим, только baseline-фон.
GATES = [
    {"id": "ruff_f821", "argv": [RUFF, str(AUDIT)], "fast": True, "full": True,
     "programs": None, "kind": "forbidden_only", "timeout": 300},
    # F841: мёртвые локальные (ruff). hard с 25.12.2026: 4 исторические находки
    # зачищены, baseline = []. Скрэтч/тесты/заглушки вне зоны.
    {"id": "ruff_f841", "argv": [RUFF, str(AUDIT), "--select", "F841",
                                 "--exclude", "_disabled", "--exclude", "backup",
                                 "--exclude", "__pycache__", "--exclude", "work",
                                 "--exclude", "TEST", "--exclude", "tests",
                                 "--exclude", "test_*.py"],
     "fast": True, "full": True, "programs": None, "kind": "hard", "timeout": 300},
    # ARG001: неиспользуемые аргументы. Только полный прогон; адаптеры/**kwargs отсечены ruff.toml.
    # hard с 25.12.2026: 7 исторических находок зачищены (переименование в _arg), baseline = [].
    {"id": "ruff_arg001", "argv": [RUFF, str(AUDIT), "--select", "ARG001"],
     "fast": False, "full": True, "programs": None, "kind": "hard", "timeout": 300},
    # vulture: мёртвый код (unused var/import/attr). --full; graceful skip без модуля.
    {"id": "vulture", "argv": [str(CHECK_DIR / "vulture_check.py")],
     "fast": False, "full": True, "programs": None, "kind": "legacy", "timeout": 300},
    # type_complexity: mypy (типы, var-annotated off) + radon cc (ранг F). --full; graceful skip.
    {"id": "type_complexity", "argv": [str(CHECK_DIR / "type_complexity_check.py")],
     "fast": False, "full": True, "programs": None, "kind": "legacy", "timeout": 600},
    {"id": "bridge_check", "argv": [str(CHECK_DIR / "bridge_check.py")], "fast": True,
     "full": True, "programs": None, "kind": "hard", "timeout": 300},
    {"id": "culture_check", "argv": [str(CHECK_DIR / "culture_check.py")], "fast": True,
     "full": True, "programs": None, "kind": "hard", "timeout": 300},
    {"id": "log_compliance", "argv": [str(CHECK_DIR / "log_compliance.py")], "fast": True,
     "full": True, "programs": None, "kind": "legacy", "timeout": 300},
    {"id": "z_guard", "argv": [str(CHECK_DIR / "z_guard_check.py"), str(AUDIT)], "fast": True,
     "full": True, "programs": None, "kind": "hard", "timeout": 120},
    {"id": "skills_check", "argv": [str(CHECK_DIR / "skills_check.py")], "fast": True,
     "full": True, "programs": None, "kind": "hard", "timeout": 300},
    {"id": "self_test", "argv": [str(CHECK_DIR / "self_test_audit_programm.py")], "fast": True,
     "full": True, "programs": None, "kind": "hard", "timeout": 600},
    {"id": "pkg_plm", "argv": [AST, "--pkg-check", str(PLM_DIR)], "fast": True, "full": True,
     "programs": ["plm_reader"], "kind": "hard", "timeout": 300},
    {"id": "pkg_agent", "argv": [AST, "--pkg-check", str(AGENT_DIR)], "fast": True, "full": True,
     "programs": ["agent"], "kind": "legacy", "timeout": 300},
    {"id": "silent_home", "argv": [str(CHECK_DIR / "silent_home_log_check.py"), CHECK],
     "fast": True, "full": True, "programs": None, "kind": "legacy", "timeout": 300},
    {"id": "ui_check", "argv": [str(CHECK_DIR / "ui_check.py")], "fast": True, "full": True,
     "programs": ["agent"], "kind": "hard", "timeout": 300},
    {"id": "ui_probe", "argv": [str(CHECK_DIR / "ui_probe.py")], "fast": True, "full": True,
     "programs": ["agent"], "kind": "legacy", "timeout": 300},
    {"id": "audit_settings", "argv": [str(CHECK_DIR / "audit_settings.py")], "fast": True,
     "full": True, "programs": None, "kind": "hard", "timeout": 300},
    {"id": "smoke_plm", "argv": [str(PLM_DIR / "smoke_plm_reader.py")], "fast": False,
     "full": True, "programs": ["plm_reader"], "kind": "hard", "timeout": 600},
    {"id": "tests_plm", "argv": [str(PLM_DIR / "run_all_tests.py"), "--quiet"], "fast": False,
     "full": True, "programs": ["plm_reader"], "kind": "legacy", "timeout": 600},
    {"id": "program_smoke", "argv": [str(CHECK_DIR / "program_smoke.py")], "fast": False,
     "full": True, "programs": None, "kind": "hard", "timeout": 180},
    {"id": "audit_tools", "argv": [str(CHECK_DIR / "audit_tools.py")], "fast": False,
     "full": True, "programs": None, "kind": "hard", "timeout": 120},
    {"id": "design_check", "argv": [str(CHECK_DIR / "design_check.py")], "fast": False,
     "full": True, "programs": None, "kind": "hard", "timeout": 120},
    {"id": "io_map", "argv": [str(CHECK_DIR / "io_map.py")], "fast": False,
     "full": True, "programs": None, "kind": "hard", "timeout": 120},
    {"id": "smoke_rules_logic", "argv": [str(CHECK_DIR / "smoke_rules_logic.py")], "fast": False,
     "full": True, "programs": None, "kind": "hard", "timeout": 120},
    {"id": "stop_button_check", "argv": [str(CHECK_DIR / "stop_button_check.py")], "fast": False,
     "full": True, "programs": None, "kind": "hard", "timeout": 120},
    {"id": "study_check", "argv": [str(CHECK_DIR / "study_check.py")], "fast": False,
     "full": True, "programs": None, "kind": "hard", "timeout": 120},
    {"id": "test_loop_watch_stress", "argv": [str(CHECK_DIR / "test_loop_watch_stress.py")], "fast": False,
     "full": True, "programs": None, "kind": "hard", "timeout": 180},
    {"id": "test_rules_c1", "argv": [str(CHECK_DIR / "test_rules_c1.py")], "fast": False,
      "full": True, "programs": None, "kind": "hard", "timeout": 120},
    # B4 (26.12.2026): F-класс по боевым программам (F401,F821,F841), cwd=TOOLS через ruff_check.
    # Только --full (не замедляет --fast); legacy — фон baseline, кроме F821 (strict forbidden).
    {"id": "ruff_f_llm_router", "argv": [RUFF, str(TOOLS / "llm_router"), "--select", "F401,F821,F841"],
      "fast": False, "full": True, "programs": ["llm_router"], "kind": "legacy", "timeout": 120},
    {"id": "ruff_f_chrome_kilo_bridge", "argv": [RUFF, str(TOOLS / "chrome_kilo_bridge"), "--select", "F401,F821,F841"],
      "fast": False, "full": True, "programs": ["chrome_kilo_bridge"], "kind": "legacy", "timeout": 120},
    {"id": "ruff_f_session_manager", "argv": [RUFF, str(TOOLS / "session_manager"), "--select", "F401,F821,F841"],
      "fast": False, "full": True, "programs": ["session_manager"], "kind": "legacy", "timeout": 120},
    {"id": "ruff_f_agent_settings", "argv": [RUFF, str(TOOLS / "agent_settings"), "--select", "F401,F821,F841"],
      "fast": False, "full": True, "programs": ["agent_settings"], "kind": "legacy", "timeout": 120},
    # B2 (26.12.2026): пилот ast-grep — api_call/prog_bridge_call write-команд без "apply": true
    # (канон дома, Эталон V3 §5). Только --full (не замедляет --fast); legacy — фон baseline;
    # graceful skip (RC0), если ast-grep-cli не установлен на чужом ПК.
    {"id": "ast_grep", "argv": [str(CHECK_DIR / "ast_grep_check.py")],
      "fast": False, "full": True, "programs": None, "kind": "legacy", "timeout": 120},
    # B2 (26.12.2026): пилот Import Linter — чистота слоёв Hexagonal (Эталон V3 §1),
    # контракт engine_purity. Только --full; legacy — фон baseline; graceful skip без модуля.
    {"id": "arch_layers", "argv": [str(CHECK_DIR / "arch_layers_check.py")],
      "fast": False, "full": True, "programs": ["plm_reader"], "kind": "legacy", "timeout": 120},
]

# --diff: какую зону изменений «покрывает» гейт (audit/agent/plm/repo).
# Правки только в repo -> culture+skills; только AUDIT_PROGRAMM -> без pkg_plm/pkg_agent и т.д.
GATE_AREAS = {
    "ruff_f821": {"audit"},
    "ruff_f841": {"audit"},
    "ruff_arg001": {"audit"},
    "vulture": {"audit"},
    "type_complexity": {"audit"},
    "bridge_check": {"audit", "agent", "plm", "tools"},
    "culture_check": {"audit", "repo", "tools"},
    "log_compliance": {"audit", "agent", "plm", "tools"},
    "z_guard": {"audit"},
    "skills_check": {"repo"},
    "self_test": {"audit"},
    "pkg_plm": {"plm"},
    "pkg_agent": {"agent"},
    "silent_home": {"agent", "plm"},
    "ui_check": {"agent"},
    "ui_probe": {"agent"},
    "audit_settings": {"audit", "agent"},
    "smoke_plm": {"plm"},
    "tests_plm": {"plm"},
    "program_smoke": {"audit", "agent", "plm"},
    "audit_tools": {"audit", "tools"},
    "design_check": {"agent"},
    "io_map": {"audit", "agent", "plm"},
    "smoke_rules_logic": {"agent"},
    "stop_button_check": {"agent"},
    "study_check": {"audit"},
    "test_loop_watch_stress": {"tools"},
    "test_rules_c1": {"agent"},
    "ruff_f_llm_router": {"tools"},
    "ruff_f_chrome_kilo_bridge": {"tools"},
    "ruff_f_session_manager": {"tools"},
    "ruff_f_agent_settings": {"tools"},
    "ast_grep": {"audit", "agent", "plm", "tools"},
    "arch_layers": {"audit", "plm"},
}

# Канарейки: чекер обязан «видеть» живой объект (иначе он мёртв, как ui_probe после переноса).
CANARIES = {
    "ruff_f821": ("AUDIT_PROGRAMM/check/ruff_check.py", "ruff.toml"),
    "ruff_f841": ("AUDIT_PROGRAMM/check/ruff_check.py", "args.select"),
    "ruff_arg001": ("AUDIT_PROGRAMM/ruff/ruff.toml", "ARG001"),
    "vulture": ("AUDIT_PROGRAMM/check/vulture_check.py", "vulture"),
    "type_complexity": ("AUDIT_PROGRAMM/check/type_complexity_check.py", "mypy"),
    "bridge_check": ("AUDIT_PROGRAMM/check/bridge_check.py", "_piscar_issues"),
    "culture_check": ("AUDIT_PROGRAMM/check/culture_check.py", "retention.json"),
    "log_compliance": ("AUDIT_PROGRAMM/check/log_compliance.py", "install_hooks"),
    "z_guard": ("AUDIT_PROGRAMM/check/z_guard_check.py", "Z_GUARD"),
    "skills_check": ("AUDIT_PROGRAMM/check/skills_check.py", "baseline"),
    "self_test": ("AUDIT_PROGRAMM/check/self_test_audit_programm.py", "pkg_ok"),
    "pkg_plm": ("plm_reader/plm_queries.py", "def "),
    "pkg_agent": ("agent/core.py", "def "),
    "silent_home": ("AUDIT_PROGRAMM/check/silent_home_log_check.py", "_is_critical"),
    "ui_check": ("agent/ui/app.js", "function chatSend"),
    "ui_probe": ("agent/ui/app.js", "function"),
    "audit_settings": ("AUDIT_PROGRAMM/check/audit_settings.py", "config.json"),
    "smoke_plm": ("plm_reader/smoke_plm_reader.py", "SMOKE OK"),
    "tests_plm": ("plm_reader/run_all_tests.py", "tests"),
    "program_smoke": ("AUDIT_PROGRAMM/check/program_smoke.py", "Traceback"),
    "audit_tools": ("AUDIT_PROGRAMM/check/audit_tools.py", "def sig_of"),
    "design_check": ("AUDIT_PROGRAMM/check/design_check.py", "def find_windows"),
    "io_map": ("AUDIT_PROGRAMM/check/io_map.py", "def norm_file"),
    "smoke_rules_logic": ("AUDIT_PROGRAMM/check/smoke_rules_logic.py", "import "),
    "stop_button_check": ("AUDIT_PROGRAMM/check/stop_button_check.py", "def chk"),
    "study_check": ("AUDIT_PROGRAMM/check/study_check.py", "def chk"),
    "test_loop_watch_stress": ("AUDIT_PROGRAMM/check/test_loop_watch_stress.py", "def sf"),
    "test_rules_c1": ("AUDIT_PROGRAMM/check/test_rules_c1.py", "def t"),
    "ruff_f_llm_router": ("AUDIT_PROGRAMM/check/ruff_check.py", "args.select"),
    "ruff_f_chrome_kilo_bridge": ("AUDIT_PROGRAMM/check/ruff_check.py", "args.select"),
    "ruff_f_session_manager": ("AUDIT_PROGRAMM/check/ruff_check.py", "args.select"),
    "ruff_f_agent_settings": ("AUDIT_PROGRAMM/check/ruff_check.py", "args.select"),
    "ast_grep": ("AUDIT_PROGRAMM/ast_grep/rules/write_without_apply.yml", "write-without-apply"),
    "arch_layers": ("AUDIT_PROGRAMM/.importlinter", "engine_purity"),
}

# Матрица «класс дефекта -> ловящие гейты» (генерируется в README по --matrix).
DEFFECTS = {
    "ImportError / нет атрибута в from X import Y": ("pkg_plm, pkg_agent, smoke_plm (п.9)"),
    "Синтаксис / F821 / FAIL / ❌ (strict forbidden)": ("ruff_f821 (strict forbidden; baseline не прячет FAIL)"),
    "F401/F841/F811 (гигиена)": ("ruff_f821 — фон, не блокирует; F841 новых — ruff_f841 (hard с 25.12.2026)"),
    "F-класс по боевым программам (F401/F821/F841 вне AUDIT)": ("ruff_f_llm_router, ruff_f_chrome_kilo_bridge, ruff_f_session_manager, ruff_f_agent_settings (--full, legacy; B4 26.12.2026)"),
    "ARG001 (неиспользуемые аргументы, вне адаптеров/**kw)": ("ruff_arg001 (--full, hard с 25.12.2026)"),
    "Мёртвый код (неиспользуемые переменные/импорты) — vulture": ("vulture (--full, legacy)"),
    "Сложность/типы (mypy-ошибки, radon-ранг F)": ("type_complexity (--full, legacy)"),
    "Dead store / застрявшая old_*/new_*": ("ast_code_map --dead-vars --strict (advisory, вне гейтов)"),
    "Живые ссылки на узлы дома (live-refs)": ("pkg_plm, pkg_agent, self_test"),
    "Единство версии релиза и кэша витрины (version.json == ?v=V<N>)": ("bridge_check, ui_check"),
    "pythonw_io (sys.stderr/stdout.write без guard в *_gui/*_http/*_api)": ("silent_home, self_test"),
    "Мёртвый код / публичные функции без вызовов (--dead-func)": ("pkg_plm, pkg_agent"),
    "idem_key / атомарная запись class Ж (IDEM_TODO)": ("bridge_check"),
    "schema_parity (внешний CRITICAL)": ("bridge_check"),
    "Полнота CODE_FILES поставки plm_reader": ("make_version_json --verify (хук plm_reader; в гейтах не дублируется)"),
    "Цикл импортов": ("pkg_plm, pkg_agent"),
    "Мёртвый модуль/сирота": ("pkg_plm, pkg_agent"),
    "Закон Писаря (api in/out)": ("bridge_check"),
    "Мосты API/CLI/UI/README/HTTP": ("bridge_check"),
    "Дрейф настроек / мёртвый ключ": ("audit_settings"),
    "Тихий except (CRITICAL/MINOR)": ("silent_home, self_test"),
    "Гейт мёртв (путь/канарейка)": ("canaries (run_all_gates)"),
    "Культура файлов / retention": ("culture_check"),
    "Журнал/логи: поля, слои, секреты, install_hooks": ("log_compliance"),
    "Витрина/JS-баланс": ("ui_check, ui_probe"),
    "Сломанный --help движка программы": ("program_smoke (--full)"),
    "Запись на Z:/UNC без защиты": ("z_guard (--fast)"),
    "Пишущие вызовы api_call/prog_bridge_call без \"apply\": true (канон, Эталон V3 §5)": ("ast_grep (--full, legacy; правило write_without_apply.yml, B2)"),
    "Ядро импортирует адаптеры/gui/web (Hexagonal, Эталон V3 §1)": ("arch_layers (--full, legacy; контракт engine_purity, B2)"),
}

FORBIDDEN_RE = re.compile(
    r"(F821|Traceback|исключение:|invalid-syntax|E902|SyntaxError|^FAIL |^❌)",
    re.IGNORECASE)
ZONERX = re.compile(r"\[(prod|tests|archive|dev|vendor|temp)\]")
FINDING_RE = re.compile(r"(\.py:\d+|^\s*❌|^FAIL |^NEW: )")
_NORM_RX = re.compile(r"(\.py):\d+(?::\d+)?:")


def _canon_path(s: str) -> str:
    """Путь находки -> канон относительно TOOLS_DIR (не зависит от cwd запуска)."""
    s = s.replace("\\", "/")
    low = s.lower()
    if low.startswith(_TOOLS_FWD):
        s = s[len(_TOOLS_FWD):]
    elif low.startswith("tools/"):
        s = s[len("tools/"):]
    return s


def _norm_finding(s: str) -> str:
    """Ключ находки без номера строки: path.py:123: -> path.py: (line-agnostic baseline)."""
    return _NORM_RX.sub(r"\1:", _canon_path(s))


def _now() -> str:
    return _dt.datetime.now().strftime("%d.%m.%Y %H:%M")


def _forbidden(line: str) -> bool:
    if FORBIDDEN_RE.search(line):
        return True
    if "[CRITICAL]" in line or re.search(r"CRITICAL=[1-9]", line):
        z = ZONERX.search(line)
        return not (z and z.group(1) in ("tests", "archive"))   # тесты/архив — «понижено»
    return False


def _findings(out: str) -> list[str]:
    res = []
    for raw in out.splitlines():
        s = raw.strip()
        if not s:
            continue
        if _forbidden(s) or FINDING_RE.search(s):
            res.append(s)
    return res


def _area_of(rel: str, root_label: str = "") -> str:
    """Зона изменённого пути: audit / agent / plm / repo / tools."""
    s = str(rel).replace("\\", "/").lstrip("\ufeff").strip().strip('"')
    if root_label == "repo" or s.startswith("repo/"):
        return "repo"
    low = s.lower()
    if "audit_programm" in low:
        return "audit"
    if low.startswith("plm_reader") or "/plm_reader/" in low:
        return "plm"
    if low.startswith("agent") or "/agent/" in low:
        return "agent"
    return "tools"


def _git_lines(root: Path, argv: list[str]) -> list[str]:
    try:
        p = subprocess.run(["git", "-C", str(root), *argv], capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return []
    if p.returncode != 0:
        return []
    return (p.stdout or "").splitlines()


def _changed_areas(diff_paths: Path | None) -> set[str]:
    """Зоны изменений: из изолированного файла (тесты) или git status/diff tools+repo."""
    areas = set()
    if diff_paths:
        try:
            lines = diff_paths.read_text(encoding="utf-8").splitlines()
        except OSError:
            lines = []
        for ln in lines:
            if ln.strip():
                areas.add(_area_of(ln))
        return areas
    for root, label in ((TOOLS, "tools"), (REPO_DIR, "repo")):
        if not root.is_dir():
            continue
        rels = set()
        for ln in _git_lines(root, ["status", "--porcelain", "-uall"]):
            body = ln[3:] if len(ln) > 3 else ""
            if "->" in body:                        # rename: old -> new
                body = body.split("->", 1)[1]
            if body.strip():
                rels.add(body.strip().strip('"'))
        for ln in _git_lines(root, ["diff", "--name-only", "HEAD"]):
            if ln.strip():
                rels.add(ln.strip())
        for rel in rels:
            areas.add(_area_of(rel, label))
    return areas


def _load_baseline() -> dict:
    try:
        return json.loads(BASELINE.read_text(encoding="utf-8"))
    except Exception:                                        # noqa: BLE001
        return {"meta": {}, "gates": {}}


def _canary_check(gates: list[dict], canary_dir: Path | None) -> list[str]:
    bad = []
    for g in gates:
        spec = CANARIES.get(g["id"])
        if not spec:
            continue
        rel, marker = spec
        base = canary_dir if canary_dir else TOOLS
        p = base / rel
        try:
            txt = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            bad.append("%s: канарейка не найдена (%s)" % (g["id"], p))
            continue
        if marker not in txt:
            bad.append("%s: в %s нет маркера %r — гейт мёртв?" % (g["id"], p, marker))
    return bad


def _select(args) -> list[dict]:
    gates = [dict(g) for g in GATES if (g["full"] if args.full else g["fast"])]
    if args.full:                                       # тяжёлый cross — только в полном прогоне
        for g in gates:
            if g["id"] == "self_test":
                g["argv"] = list(g["argv"]) + ["--cross"]
    if args.program:
        gates = [g for g in gates if g["programs"] is None or args.program in g["programs"]]
    return gates


def _run(g: dict) -> tuple[int, str]:
    try:
        p = subprocess.run([PY, "-X", "utf8", *g["argv"]], cwd=str(AUDIT),
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace", creationflags=CREATE, timeout=g["timeout"])
        return p.returncode, (p.stdout or "") + "\n" + (p.stderr or "")
    except subprocess.TimeoutExpired:
        return 2, "ТАЙМАУТ %d с" % g["timeout"]
    except FileNotFoundError as e:
        return 2, "не запускается: %s" % e


def _run_timed(g: dict) -> tuple[int, str, float]:
    _t0 = time.time()
    rc, out = _run(g)
    return rc, out, time.time() - _t0


MAX_WORKERS = 4


def _summary_rows_parallel(gates, base, zacc, max_workers: int = MAX_WORKERS):
    """--fast: независимые гейты в пуле (конфликтов нет — чекеры read-only,
    sandbox self_test ищет по своим путям); вывод — строго в исходном порядке GATES."""
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as ex:
        res = list(ex.map(_run_timed, gates))
    rows = []
    for g, (rc, out, dt) in zip(gates, res):
        TIMES[g["id"]] = dt
        st, bad, new = _evaluate(g, rc, out, base)
        det = "rc=%d новых=%d" % (rc, len(new))
        if g["id"] == "ruff_f821" and st == "PASS":
            det = "rc=%d, F821=0 — фон F401/F841/F811" % rc
        rows.append((g["id"], st, det))
        for m in re.finditer(ZONERX, out):
            zacc[m.group(1)] = zacc.get(m.group(1), 0) + 1
        if bad:
            for b in bad:
                rows.append(("", "  " + b, ""))
    return rows


def _evaluate(g: dict, rc: int, out: str, base: dict) -> tuple[str, list[str], list[str]]:
    finds = _findings(out)
    forbidden = [x for x in finds if _forbidden(x)]
    prev = base.get("gates", {}).get(g["id"], [])
    prev_norm = {_norm_finding(x) for x in prev}
    new = [x for x in finds if _norm_finding(x) not in prev_norm]
    if rc == 2:
        return "FAIL", ["rc=2 (нечего/ошибка вызова)"] + (finds[:3]), new
    if forbidden:
        return "FAIL", forbidden[:5], []
    if g["kind"] == "forbidden_only":
        return "PASS", [], []
    if g["kind"] == "hard":
        if rc != 0:
            return "FAIL", ["rc=%d" % rc] + (finds[:5] or ["нет вывода"]), new
        return "PASS", [], []
    if new:
        return "FAIL", new[:5], new
    return "PASS", [], []


def _summary_rows(gates, base, zacc=None, matrix_only=False):
    rows = []
    for g in gates:
        if matrix_only:
            rows.append((g["id"], "—", "—"))
            continue
        _t0 = time.time()
        rc, out = _run(g)
        TIMES[g["id"]] = time.time() - _t0
        st, bad, new = _evaluate(g, rc, out, base)
        det = "rc=%d новых=%d" % (rc, len(new))
        if g["id"] == "ruff_f821" and st == "PASS":
            det = "rc=%d, F821=0 — фон F401/F841/F811" % rc
        rows.append((g["id"], st, det))
        if zacc is not None:
            for m in re.finditer(ZONERX, out):
                zacc[m.group(1)] = zacc.get(m.group(1), 0) + 1
        if bad:
            for b in bad:
                rows.append(("", "  " + b, ""))
    return rows


def _update_baseline(gates, reason: str) -> int:
    base = _load_baseline()
    prev_all = base.get("gates", {})
    gate_ids = {g["id"] for g in GATES}
    acc = {k: v for k, v in prev_all.items() if k in gate_ids}   # чистка мёртвых ключей baseline
    dead = sorted(set(prev_all) - set(acc))
    if dead:
        print("purged мёртвые ключи baseline: %s" % ", ".join(dead))
    forbidden = []
    delta = {}
    for g in gates:
        rc, out = _run(g)
        finds = _findings(out)
        forbidden.extend(x for x in finds if _forbidden(x))
        if g["kind"] == "hard":
            acc[g["id"]] = []
        elif g["kind"] == "forbidden_only":
            acc[g["id"]] = sorted(set(_norm_finding(x) for x in finds if _forbidden(x)))
        else:
            acc[g["id"]] = sorted(set(_norm_finding(x) for x in finds))
        prev = [_norm_finding(x) for x in prev_all.get(g["id"], [])]
        cur = acc[g["id"]]
        added = [x for x in cur if x not in prev]
        removed = [x for x in prev if x not in cur]
        delta[g["id"]] = {"added": len(added), "removed": len(removed)}
        if added or removed:
            print("  delta %s: +%d / -%d" % (g["id"], len(added), len(removed)))
    if forbidden:
        print("BASELINE ОТКАЗ: есть CRITICAL/F821 — их нельзя прятать в baseline:")
        for x in forbidden[:10]:
            print("  ", x)
        return 1
    for _k, _v in list(acc.items()):                 # FAIL/❌ не прячем даже в старом фоне
        if isinstance(_v, list):
            acc[_k] = [x for x in _v if not _forbidden(x)]
    skill = SKILLS_CHECK_DIR / "skills_check_baseline.txt"   # фактический пакет skills_check (было: прямой файл в reports — никогда не существовал)
    if skill.is_file():
        raw_skill = skill.read_text(encoding="utf-8")
        if raw_skill.strip():                        # пустой файл не трогаем (не меняем mtime)
            legacy = [l.strip() for l in raw_skill.splitlines() if l.strip()]
            acc["skills_check"] = sorted(set(acc.get("skills_check", []) + legacy))
            skill.write_text("", encoding="utf-8")
            print("перенесено из skills_check_baseline.txt: %d" % len(legacy))
    BASELINE.parent.mkdir(parents=True, exist_ok=True)
    BASELINE.write_text(json.dumps({"meta": {"updated": _now(), "reason": reason},
                                    "gates": acc}, ensure_ascii=False, indent=1),
                        encoding="utf-8")
    tot_add = sum(d["added"] for d in delta.values())
    tot_rem = sum(d["removed"] for d in delta.values())
    print("baseline записан: %s (гейтов=%d, причина=%r, +%d/-%d)"
          % (BASELINE, len(acc), reason, tot_add, tot_rem))
    try:                                                 # снимок тренда для истории
        trend_dir = TMP_LOG_DIR / "audit_trend"
        trend_dir.mkdir(parents=True, exist_ok=True)
        snap = {"ts": _now(), "reason": reason, "added": tot_add,
                "removed": tot_rem, "delta": delta}
        tp = trend_dir / ("%s.json" % _dt.datetime.now().strftime("%Y-%m-%d"))
        tp.write_text(json.dumps(snap, ensure_ascii=False, indent=1), encoding="utf-8")
        print("тренд: %s" % tp)
    except OSError as e:                                 # noqa: BLE001, S110
        print("тренд не записан: %s" % e)
    return 0


def _matrix() -> int:
    begin = "<!-- GATES_MATRIX:BEGIN -->"
    end = "<!-- GATES_MATRIX:END -->"
    lines = [begin, "| Класс дефекта | Ловит |", "|---|---|"]
    for name, gates in DEFFECTS.items():
        lines.append("| %s | %s |" % (name, gates))
    lines.append(end)
    block = "\n".join(lines)
    try:
        txt = README.read_text(encoding="utf-8")
    except OSError as e:
        print("README не читается: %s" % e, file=sys.stderr)
        return 2
    if begin in txt and end in txt:
        new = re.sub(re.escape(begin) + r".*?" + re.escape(end), block, txt, flags=re.S)
    else:
        new = txt.rstrip() + "\n\n" + block + "\n"
    if new == txt:
        print("--matrix: README актуален — ничего не писали (read-only, Z-1)")
        return 0
    README.write_text(new, encoding="utf-8")
    print("матрица гейтов обновлена в %s" % README)
    return 0


# p.2b (Z-1, 26.12.2026): как каждый чекер принимает цель — по свежему чтению main():
# pos = позиционный аргумент пути, root = --root, global = скан всего дома (аргумента нет).
# skills_check НЕ таргетится по узлам: в песочничном режиме пишет ВНУТРИ копии
# (skills_check.py:39-44) — прогон один раз глобально, без аргумента.
SWEEP_MODES = {
    "ast_grep_check.py": "pos", "culture_check.py": "pos", "portable_check.py": "pos",
    "ruff_check.py": "pos", "silent_home_log_check.py": "pos", "vulture_check.py": "pos",
    "z_guard_check.py": "pos", "bridge_check.py": "root", "skills_check.py": "global",
}


def _sweep() -> int:
    disc = ""
    try:
        ensure_agent_on_path()
        import tool_contract
        nodes = {pid: Path(p) for pid, p in tool_contract.all_dirs().items()}
    except Exception as e:                                            # noqa: BLE001
        disc = "РАСХОЖДЕНИЕ: tool_contract.all_dirs() недоступна: %s" % e
        nodes = {}
    nodes["repo"] = REPO_DIR
    active = {pid: p for pid, p in nodes.items()
              if p.is_dir() and classify_path(p) not in ("archive", "vendor")}
    checkers = sorted(CHECK_DIR.glob("*_check.py"))
    if not active or not checkers:
        print("--sweep: нечего прогонять", file=sys.stderr)
        return 2
    rows = []
    t0 = time.time()
    env = dict(os.environ, PYTHONUTF8="1")
    for cp in checkers:
        mode = SWEEP_MODES.get(cp.name, "global")
        timeout = 120 if cp.name == "portable_check.py" else 60
        targets = sorted(active.items(), key=lambda kv: kv[0]) if mode != "global" else [("(house)", None)]
        for nid, node in targets:
            argv = [PY, "-X", "utf8", str(cp)]
            if node is not None:
                argv += ["--root", str(node)] if mode == "root" else [str(node)]
            _t = time.time()
            try:
                pr = subprocess.run(argv, env=env, cwd=str(AUDIT), capture_output=True,
                                    text=True, encoding="utf-8", errors="replace",
                                    creationflags=CREATE, timeout=timeout)
                rc, out = pr.returncode, (pr.stdout or "") + "\n" + (pr.stderr or "")
            except subprocess.TimeoutExpired:
                rc, out = 2, "ТАЙМАУТ %d с" % timeout
            except FileNotFoundError as e:                            # noqa: BLE001
                rc, out = 2, "не запускается: %s" % e
            note = "SKIP" if "SKIP" in out else ""
            rows.append((nid, cp.name, rc, time.time() - _t, len(_findings(out)), note))
    dur = time.time() - t0
    tot = sum(r[4] for r in rows)
    lines = ["# REPORT_SWEEP %s" % _dt.datetime.now().strftime("%Y-%m-%d %H:%M"), "",
             "Узлов: %d (tool_contract.all_dirs() + repo); чекеров: %d; время: %.1f с; находок: %d."
             % (len(active), len(checkers), dur, tot),
             "Расхождение: %s" % (disc or "нет — tool_contract.all_dirs() подтверждена (agent\\tool_contract.py:343)"),
             "Исключения: backup/archive/vendor (tool_contract._EXCLUDE_DIRS + classify_path);",
             "global-чекеры (без аргумента цели) — один прогон на дом; skills_check не таргетится",
             "(пишет в песочницу); отсутствующие инструменты — graceful SKIP (rc0).",
             "",
             "| Узел | Чекер | RC | Время | Находки |",
             "|---|---|---|---|---|"]
    for nid, name, rc, dt, finds, note in rows:
        lines.append("| %s | %s | %d | %.2f с | %d%s |"
                     % (nid, name, rc, dt, finds, (" SKIP" if note else "")))
    try:
        rep = TMP_LOG_DIR / "reports"
        rep.mkdir(parents=True, exist_ok=True)
        rp = rep / ("REPORT_SWEEP_%s.md" % _dt.datetime.now().strftime("%Y-%m-%d"))
        rp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except OSError as e:                                              # noqa: BLE001
        print("--sweep: отчёт не записан: %s" % e, file=sys.stderr)
        return 2
    print("--sweep: узлов=%d, чекеров=%d, время=%.1f с, находок=%d -> %s"
          % (len(active), len(checkers), dur, tot, rp))
    for r in [x for x in rows if x[2] != 0 or x[4]][:15]:
        print("  rc=%d %s | %s | находок=%d%s" % (r[2], r[0], r[1], r[4], (" SKIP" if r[5] else "")))
    return 1 if tot else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Единый оркестратор гейтов AUDIT_PROGRAMM (RC 0/1/2)")
    scope = ap.add_mutually_exclusive_group()
    scope.add_argument("--fast", action="store_true", help="быстрые гейты (умолчание)")
    scope.add_argument("--full", action="store_true", help="fast + smoke/тесты (PLM_SANDBOX=1)")
    act = ap.add_mutually_exclusive_group()
    act.add_argument("--update-baseline", action="store_true", help="записать легаси-фон")
    act.add_argument("--matrix", action="store_true", help="перегенерировать матрицу в README")
    act.add_argument("--canary-only", action="store_true", help="только канарейки")
    act.add_argument("--sweep", action="store_true",
                     help="перекрёстный прогон *_check.py по узлам дома (REPORT_SWEEP_<date>.md)")
    ap.add_argument("--program", default="", help="id программы (agent, plm_reader)")
    ap.add_argument("--reason", default="", help="причина обновления baseline (обязательна)")
    ap.add_argument("--canary-dir", type=Path, default=None, help="база канареек (mutation)")
    ap.add_argument("--diff", action="store_true",
                    help="только гейты, релевантные изменённым файлам (git status/diff)")
    ap.add_argument("--diff-paths", type=Path, default=None,
                    help="изолированный список путей для --diff (тесты; вместо git)")
    args = ap.parse_args(argv)
    args.fast = not args.full
    TIMES.clear()
    if args.full:                                             # p.2a (Z-1, 26.12.2026): гейт-подпроцессы
        os.environ.setdefault("PLM_SANDBOX", "1")             # с sandbox-флагом

    if args.matrix:
        return _matrix()
    if args.sweep:
        return _sweep()

    gates = _select(args)
    if args.diff:
        total = len(gates)
        areas = _changed_areas(args.diff_paths)
        gates = [g for g in gates if GATE_AREAS.get(g["id"], set()) & areas]
        print("DIFF: выбрано %d из %d гейтов (зоны: %s)"
              % (len(gates), total, ",".join(sorted(areas)) or "нет"))
        if not gates:
            return 0
    if not gates and not args.canary_only:
        print("нет гейтов для --program %r" % args.program, file=sys.stderr)
        return 2

    if args.canary_only:
        bad = _canary_check(GATES, args.canary_dir)
        if bad:
            print("КАНАРЕЙКИ: ПРОВАЛ (%d)" % len(bad))
            for b in bad:
                print("  ", b)
            return 1
        print("КАНАРЕЙКИ: OK (%d)" % len(CANARIES))
        return 0

    if args.update_baseline:
        if not args.reason:
            print("--update-baseline требует --reason", file=sys.stderr)
            return 2
        return _update_baseline(gates, args.reason)

    base = _load_baseline()
    if not BASELINE.exists():
        print("baseline не найден: %s" % BASELINE)
        print("запусти: --update-baseline --reason \"<причина>\" "
              "(легаси-фон без baseline считается Новым и валит гейт)")
    canary_bad = _canary_check(gates, args.canary_dir)
    zacc = {}
    t0 = time.time()
    if args.fast and len(gates) > 1:
        rows = _summary_rows_parallel(gates, base, zacc)
    else:
        rows = _summary_rows(gates, base, zacc)
    print("%-18s %-6s %s" % ("ГЕЙТ", "ИТОГ", "ДЕТАЛИ"))
    print("-" * 60)
    for name, st, det in rows:
        if name:
            print("%-18s %-6s %s" % (name, st, det))
        else:
            print("%-18s %-6s %s" % ("", "", det))
    print("-" * 60)
    if zacc:
        print("ЗОНЫ (теги находок): " +
              " ".join("%s=%d" % (z, zacc[z]) for z in ZONES if zacc.get(z)))
    dur = time.time() - t0
    print("TIME: total=%.1f с" % dur)
    for _gk in sorted(TIMES, key=lambda k: -TIMES[k]):
        print("  TIME %-16s %.1f с" % (_gk, TIMES[_gk]))
    if dur > 60:
        print("ПРЕДУПРЕЖДЕНИЕ: прогон гейтов > 60 с (медленно/ночь)")
    fails = [r for r in rows if r[0] and r[1] == "FAIL"]
    if canary_bad:
        print("КАНАРЕЙКИ: ПРОВАЛ (%d)" % len(canary_bad))
        for b in canary_bad:
            print("  ", b)
    if fails or canary_bad:
        print("ИТОГ: FAIL (гейтов-провалов=%d, канареек=%d)" % (len(fails), len(canary_bad)))
        return 1
    print("ИТОГ: OK (гейтов=%d)" % len(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
