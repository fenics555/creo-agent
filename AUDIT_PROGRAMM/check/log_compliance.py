# -*- coding: utf-8 -*-
r"""log_compliance.py — гейт соответствия журналов/логов дома (Вариант Б, 25.12.2026).

Один чекер класса Р (READ-ONLY, только чтение) по трём контурам:
  * A1-A3 — `retention.json`: utf-8-sig, разрешённые ключи (парсятся из
    `CORE\CULTURE_files.md` §1, неизвестный -> WARN), опциональный `home_cap_mb`
    50..5000 (дефолт 500) и сумма логов <= cap;
  * B1-B6 — последние 200 строк последнего журнала `home\*.jsonl` (схема home_log:
    10 обязательных полей) и `*\layers\*.jsonl` (схема plm_logger): JSON, поля,
    layer/level в наборах, err_kind, отсутствие утечек секретов;
  * E1-E3 — ядро журнала: designated точки входа из `SKILL_core_home_log_and_diag.md`
    обязаны звать `install_hooks()`; константы `home_log.py` = §1 скилла;
    двухканальность plm_reader (autonomous `engine.log` НЕ ругаем);
  * F1-F3 — класс Р по `tool.json`: лог под `TMP_LOG_DIR`, запрет старого литерала
    `D:\AI\log\`, записи логов на `Z:\`/`repo\`.

Зона: `TMP_LOG_DIR` — целевой дом логов (не temp-шум); `classify_path` применяется
к источнику кода (prod -> CRITICAL, dev/tests/vendor/archive -> WARN).

CLI: python log_compliance.py [--all] [--program <id>] [--json]
RC: 0 — чисто (возможны WARN); 1 — есть CRITICAL; 2 — нечего проверять/ошибка вызова.
"""
from __future__ import annotations

import argparse
import ast
import json
import re
import sys

from pathlib import Path

from _paths import (AGENT_DIR, AI_ROOT, REPO_DIR, TMP_LOG_DIR,
                    classify_path)

try:                                             # консоль Windows роняет вывод с эмодзи
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:                                # noqa: BLE001, S110
    pass

HOME_DIR = TMP_LOG_DIR / "home"
RETENTION = TMP_LOG_DIR / "retention.json"
LOG_ROOT = TMP_LOG_DIR                              # --log-dir (изоляция/тесты)
SANDBOX = False
AGENT_HOME_LOG = AGENT_DIR / "home_log.py"
SKILL = REPO_DIR / "CORE" / "SKILL_core_home_log_and_diag.md"
CULTURE = REPO_DIR / "CORE" / "CULTURE_files.md"
TOOLS = AGENT_DIR.parent

# Схемы (сверяются с home_log.py:258-263 и plm_logger.py:180-195).
HOME_FIELDS = ("ts", "layer", "level", "program", "event", "msg",
               "err_kind", "run_id", "pid", "host")
LAYER_FIELDS = ("ts", "layer", "level", "program", "sublayer", "op",
                "ms", "ok", "err_kind")

# Дефолтные наборы — эталон при недоступном home_log.py / §1 скилла.
DEF_LAYERS = {"SYS", "BRIDGE", "PLM", "LLM"}
DEF_LEVELS = {"ERROR", "WARN", "ACTION", "INFO"}
DEF_ERR = {"NET_TIMEOUT", "DB_SQL", "AUTH_PERM", "CONTRACT", "PARSE_IO",
           "RUNTIME", "OK"}

# Две сервисные статьи журнала дома (не каталоги программ) — см. SKILL §2.
SERVICE_KEYS = {"home", "home_cap_mb"}

DATE_RX = re.compile(r"^\d{4}-\d{2}-\d{2}\.jsonl(\.\d+)?$")
SUBL_RX = re.compile(r"^(db|scanner|worker|bridge_api|bridge_cli|bridge_http|"
                     r"ui|scheduler|updater)\.jsonl$")
OLD_LOG_RX = re.compile(r"D:[\\/]+AI[\\/]+log[\\/]", re.I)
Z_REPO_LOG_RX = re.compile(r"(Z:[\\/]+[^\"'\s]*log|\\repo\\[^\"'\s]*log)", re.I)
SECRET_RX = re.compile(
    r"(Bearer\s+[A-Za-z0-9._~+/=-]{8,}"
    r"|(?:api[_-]?key|apikey|access_token|token|password|passwd|secret|key)"
    r"\s*[:=]\s*(?!\*\*\*)[^\s\"',;}]{4,})", re.I)

FINDINGS = []            # (sev, zone, code, msg)
CHECKED = {"retention": False, "journal": False, "layers": False, "code": False}


def add(sev, zone, code, msg):
    FINDINGS.append({"sev": sev, "zone": zone, "code": code, "msg": msg})


def rel(p):
    try:
        return str(p.relative_to(AI_ROOT)).replace("\\", "/")
    except Exception:                            # noqa: BLE001
        return str(p)


def sev_for(base, path):
    """CRITICAL на prod-источнике, иначе WARN; TMP_LOG_DIR — всегда как задано."""
    try:
        if str(path).lower().startswith(str(TMP_LOG_DIR).lower()):
            return base
    except Exception:                            # noqa: BLE001, S110
        pass
    z = classify_path(path)
    return base if z == "prod" else "WARN"


# ----------------------------------------------------------------- A. retention
def allowed_retention_keys():
    """Ключи сроков — из строки «Ключи:» CULTURE_files.md §1 (без хардкода)."""
    keys = set()
    try:
        for line in CULTURE.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("Ключи:"):
                for tok in re.findall(r"`([^`]+)`\s+\d+", line):
                    for part in tok.split("/"):
                        part = part.strip()
                        if part:
                            keys.add(part)
                break
    except OSError:
        pass
    return keys | SERVICE_KEYS


def check_retention(program=None):
    CHECKED["retention"] = True
    if program:                                  # retention глобальна — не по программе
        return
    try:
        data = json.loads(RETENTION.read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict):
            raise ValueError("ожидался объект")
    except Exception as e:                       # noqa: BLE001
        add("CRITICAL", "prod", "A1", "retention.json не читается: %s" % e)
        return
    allowed = allowed_retention_keys()
    for k, v in data.items():
        if k in ("home", "home_cap_mb"):
            continue
        if k not in allowed:
            add("WARN", "prod", "A2", "retention.json: неизвестный ключ %r" % k)
        if not isinstance(v, int) or not (1 <= v <= 365):
            add("WARN", "prod", "A2", "retention.json: %r вне 1..365 (%r)" % (k, v))
    cap = 500
    if "home_cap_mb" in data:
        hv = data["home_cap_mb"]
        if not isinstance(hv, int) or not (50 <= hv <= 5000):
            add("WARN", "prod", "A3", "home_cap_mb вне 50..5000 (%r) — дефолт 500" % hv)
        elif isinstance(hv, int):
            cap = hv
    try:                                         # cap home_log считает по журналу home
        total = sum(f.stat().st_size for f in HOME_DIR.rglob("*") if f.is_file())
        if total > cap * 1024 * 1024:
            add("WARN", "prod", "A3", "сумма журнала home %.1f МБ > home_cap_mb %d"
                % (total / 1048576.0, cap))
    except OSError:
        pass


# ----------------------------------------------------------------- B. по строкам
def _last_lines(path, limit):
    try:
        return [x for x in path.read_text(encoding="utf-8", errors="replace").splitlines()
                if x.strip()][-limit:]
    except OSError:
        return []


def _select(files, limit):
    """Последние limit строк; возвращает (lineno_база, строки)."""
    return files, files[-limit:] if files else []


def check_rows(rows, fields, kind, src):
    for i, line in enumerate(rows, 1):
        try:
            obj = json.loads(line)
            if not isinstance(obj, dict):
                raise ValueError("не объект")
        except Exception:                        # noqa: BLE001
            add("CRITICAL", "prod", "B1", "%s: строка %d — битый JSON" % (rel(src), i))
            continue
        missing = [f for f in fields if f not in obj]
        if missing:
            add("CRITICAL", "prod", "B2", "%s: строка %d — нет полей %s"
                % (rel(src), i, ",".join(missing)))
        if obj.get("layer") not in DEF_LAYERS:
            add("CRITICAL", "prod", "B3", "%s: строка %d — layer=%r вне SYS/BRIDGE/PLM/LLM"
                % (rel(src), i, obj.get("layer")))
        if obj.get("level") not in DEF_LEVELS:
            add("CRITICAL", "prod", "B4", "%s: строка %d — level=%r вне набора"
                % (rel(src), i, obj.get("level")))
        if "err_kind" not in obj:
            add("WARN", "prod", "B5", "%s: строка %d — нет err_kind (старая строка)"
                % (rel(src), i))
        elif obj.get("err_kind") not in DEF_ERR:
            add("CRITICAL", "prod", "B5", "%s: строка %d — err_kind=%r вне набора"
                % (rel(src), i, obj.get("err_kind")))
        if kind == "layers" and obj.get("sublayer") is None:
            add("WARN", "prod", "B3", "%s: строка %d — нет sublayer" % (rel(src), i))
        blob = json.dumps({k: obj.get(k) for k in ("msg", "path", "data", "detail")},
                          ensure_ascii=False)
        m = SECRET_RX.search(blob)
        if m:
            add("CRITICAL", "prod", "B6", "%s: строка %d — утечка секрета (%s)"
                % (rel(src), i, m.group(0)[:24]))


def _newest(dir_path, rx):
    try:
        cand = [p for p in dir_path.glob("*.jsonl*") if rx.match(p.name)]
        return max(cand, key=lambda p: p.stat().st_mtime) if cand else None
    except OSError:
        return None


def check_journal():
    f = _newest(HOME_DIR, DATE_RX)
    if f:
        CHECKED["journal"] = True
        _, rows = _select(_last_lines(f, 200), 200)
        check_rows(rows, HOME_FIELDS, "home", f)


def layers_dirs():
    return [d for d in LOG_ROOT.glob("*/layers") if d.is_dir()] if LOG_ROOT.is_dir() else []


def check_layers(program=None):
    best = None
    for d in layers_dirs():
        if program and d.parent.name != program:
            continue
        f = _newest(d, SUBL_RX)
        if f and (best is None or f.stat().st_mtime > best.stat().st_mtime):
            best = f
    if best:
        CHECKED["layers"] = True
        _, rows = _select(_last_lines(best, 200), 200)
        check_rows(rows, LAYER_FIELDS, "layers", best)


# ------------------------------------------------------------ E. ядро журнала
def _home_log_consts():
    try:
        tree = ast.parse(AGENT_HOME_LOG.read_text(encoding="utf-8"))
    except (OSError, SyntaxError):
        return DEF_LAYERS, DEF_LEVELS, DEF_ERR
    got = {"LAYERS": None, "LEVELS": None, "ERR_KINDS": None}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            t = node.targets[0]
            if isinstance(t, ast.Name) and t.id in got:
                try:
                    got[t.id] = ast.literal_eval(node.value)
                except Exception:                # noqa: BLE001, S110
                    pass
    return (set(got["LAYERS"] or DEF_LAYERS), set(got["LEVELS"] or DEF_LEVELS),
            set(got["ERR_KINDS"] or DEF_ERR))


def _skill_line(substr):
    try:
        for line in SKILL.read_text(encoding="utf-8").splitlines():
            if substr in line:
                return line
    except OSError:
        pass
    return ""


def _tokens(line):
    return set(re.findall(r"`([A-Z_]+)`", line))


def check_constants():
    layers, levels, errs = _home_log_consts()
    s_layers = _tokens(_skill_line("4 слоя:")) or DEF_LAYERS
    s_levels = _tokens(_skill_line("4 уровня:")) or DEF_LEVELS
    s_errs = _tokens(_skill_line("err_kind:**") or _skill_line("err_kind")) or DEF_ERR
    if layers != s_layers:
        add("CRITICAL", "prod", "E2", "home_log.LAYERS %s != SKILL §1 %s"
            % (sorted(layers), sorted(s_layers)))
    if levels != s_levels:
        add("CRITICAL", "prod", "E2", "home_log.LEVELS %s != SKILL §1 %s"
            % (sorted(levels), sorted(s_levels)))
    if errs != s_errs:
        add("CRITICAL", "prod", "E2", "home_log.ERR_KINDS %s != SKILL §1 %s"
            % (sorted(errs), sorted(s_errs)))


def check_entrypoints():
    line = _skill_line("точках входа")
    eps = re.findall(r"`([^`]+\.(?:py|bat))`", line)
    for tok in eps:
        p = AGENT_DIR / tok.replace("\\", "/")
        if not p.is_file():
            add("WARN", "prod", "E1", "точка входа не найдена: %s (скилл §2)" % rel(p))
            continue
        try:
            txt = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if "install_hooks" not in txt:
            add(sev_for("CRITICAL", p), classify_path(p), "E1",
                "%s: точка входа ядра без install_hooks()" % rel(p))


def check_dual_channel():
    if not CHECKED["layers"]:
        return
    f = _newest(HOME_DIR, DATE_RX)
    if not f:
        add("WARN", "prod", "E3", "есть layers, но нет home-журнала — двухканальность?")
        return
    rows = _last_lines(f, 100)
    ok = False
    for line in rows:
        try:
            o = json.loads(line)
        except Exception:                        # noqa: BLE001, S112
            continue
        if o.get("layer") == "PLM" or "plm_reader" in str(o.get("program", "")):
            ok = True
            break
    if not ok:
        add("WARN", "prod", "E3",
            "plm_reader пишет layers, но в home нет строк layer=PLM (двухканальность порвана)")


# ------------------------------------------------------------- F. класс Р
def class_r_tools(program=None):
    out = []
    for tj in TOOLS.rglob("tool.json"):
        if "__pycache__" in tj.parts:
            continue
        if classify_path(tj) in ("archive", "vendor", "temp"):   # бэкапы/сборки не считаем
            continue
        try:
            m = json.loads(tj.read_text(encoding="utf-8-sig"))
        except Exception:                        # noqa: BLE001, S112
            continue
        if not isinstance(m, dict) or m.get("class") != "Р":
            continue
        if program and m.get("id") != program:
            continue
        out.append((tj.parent, m))
    return out


def check_class_r(program=None):
    for tdir, man in class_r_tools(program):
        CHECKED["code"] = True
        zone = classify_path(tdir)
        raw = ((man.get("outputs") or {}).get("log") or "").strip() if isinstance(
            man.get("outputs"), dict) else ""
        if raw and re.match(r"^[A-Za-z]:[\\/]", raw):
            norm = raw.replace("\\", "/").rstrip("/").lower()
            if not norm.startswith(str(TMP_LOG_DIR).replace("\\", "/").lower()):
                add(sev_for("CRITICAL", tdir), zone, "F1",
                    "%s: outputs.log вне TMP_LOG_DIR (%s)" % (man.get("id"), raw))
        for py in tdir.rglob("*.py"):
            if "__pycache__" in py.parts:
                continue
            pz = classify_path(py)
            if pz in ("archive", "vendor", "temp"):              # бэкапы/самомсборки — шум
                continue
            try:
                txt = py.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            if OLD_LOG_RX.search(txt):
                add(sev_for("CRITICAL", py), pz, "F2",
                    "%s: старый литерал D:\\AI\\log\\ — см. CULTURE §1" % rel(py))
            m = Z_REPO_LOG_RX.search(txt)
            if m:
                add("WARN", pz, "F3",
                    "%s: лог на Z:/repo (%s)" % (rel(py), m.group(0)[:24]))


# --------------------------------------------------------------------- CLI
def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Гейт соответствия журналов/логов дома (RC 0/1/2)")
    ap.add_argument("--all", action="store_true", help="весь дом (умолчание)")
    ap.add_argument("--program", default="", help="id программы (фильтр F/layers)")
    ap.add_argument("--json", action="store_true", help="JSON-вывод")
    ap.add_argument("--log-dir", default="", help="переопределить корень логов (изоляция/тесты)")
    args = ap.parse_args(argv)

    global LOG_ROOT, HOME_DIR, RETENTION, SANDBOX
    if args.log_dir:
        LOG_ROOT = Path(args.log_dir)
        HOME_DIR = LOG_ROOT / "home"
        RETENTION = LOG_ROOT / "retention.json"
        SANDBOX = True

    if not LOG_ROOT.is_dir():
        print("НЕТ корня логов: %s" % LOG_ROOT, file=sys.stderr)
        return 2

    check_retention(args.program)
    check_journal()
    check_layers(args.program)
    check_dual_channel()
    if not SANDBOX:                             # ядро/код — только на боевом доме
        check_constants()
        check_entrypoints()
        check_class_r(args.program)

    crit = [f for f in FINDINGS if f["sev"] == "CRITICAL"]
    warn = [f for f in FINDINGS if f["sev"] == "WARN"]
    rc = 1 if crit else (0 if any(CHECKED.values()) else 2)

    if args.json:
        print(json.dumps({"rc": rc, "checked": CHECKED,
                          "critical": len(crit), "warn": len(warn),
                          "findings": FINDINGS}, ensure_ascii=False, indent=1))
        return rc

    if not any(CHECKED.values()):
        print("нечего проверять: нет журналов/логов")
        return 2
    for f in FINDINGS:
        mark = "❌" if f["sev"] == "CRITICAL" else "⚠"
        print("%s [%s] %s: %s" % (mark, f["zone"], f["code"], f["msg"]))
    print("")
    print("проверено: retention=%s journal=%s layers=%s code=%s"
          % tuple(int(CHECKED[k]) for k in ("retention", "journal", "layers", "code")))
    print("ИТОГ: нарушений %d, предупреждений %d" % (len(crit), len(warn)))
    print("ЛОГ-СООТВЕТСТВИЕ: " + ("ЧИСТО" if not crit else "ЕСТЬ НАРУШЕНИЯ — см. ❌"))
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
