# -*- coding: utf-8 -*-
r"""log_compliance.py — гейт соответствия журналов/логов дома (Вариант Б, 25.12.2026).

Один чекер класса Р (READ-ONLY, только чтение) по трём контурам:
  * A1-A3 — `retention.json`: utf-8-sig, разрешённые ключи (парсятся из
    `CORE\CULTURE_files.md` §1, неизвестный -> WARN), опциональный `home_cap_mb`
    50..5000 (дефолт = CAP_MB из `home_log.py` через AST) и сумма журнала home <= cap;
  * B1-B6 — хвост (не более 200 строк и 256 КБ) последнего журнала `home\*.jsonl`
    (схема home_log, наборы из home_log.py) и `*\layers\*.jsonl` (схема plm_logger,
    наборы LEVELS/_ERR_KINDS/SUBLAYERS из plm_logger.py, фолбэк — дефолты): JSON,
    поля, layer/level/err_kind, отсутствие утечек секретов в этих строках;
  * E1-E3 — ядро журнала: designated точки входа (AST main-guard + `ENTRYPOINTS`)
    обязаны звать `install_hooks()`; константы `home_log.py` = §1 скилла;
    двухканальность plm_reader (autonomous `engine.log` НЕ ругаем);
  * F1-F3 — класс Р по `tool.json`: лог под `TMP_LOG_DIR\<pid>`, запрет старого
    литерала `D:\AI\log\` (только ast.Constant, без комментариев/docstrings),
    записи логов на `Z:\`/`repo\`.

Зона: `TMP_LOG_DIR` — целевой дом логов (не temp-шум); `classify_path` применяется
к источнику кода (prod -> CRITICAL, dev/tests/vendor/archive -> WARN).

CLI: python log_compliance.py [--all] [--program <id>] [--json] [--log-dir DIR]
RC: 0 — чисто (возможны WARN); 1 — есть CRITICAL; 2 — нечего проверять/ошибка вызова.
"""
from __future__ import annotations

import argparse
import ast
import json
import re
import sys

from pathlib import Path

from _paths import (AGENT_DIR, AI_ROOT, DEF_SUBL, PLM_DIR, REPO_DIR, TMP_LOG_DIR,
                    classify_path, SECRET_RX, get_subl_rx)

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

# Точки входа ядра (SKILL §2): обязаны ставить install_hooks().
ENTRYPOINTS = ("agent.py", "prog_host.py", "rules/gui.py")

# Две сервисные статьи журнала дома (не каталоги программ) — см. SKILL §2.
SERVICE_KEYS = {"home", "home_cap_mb"}

DATE_RX = re.compile(r"^\d{4}-\d{2}-\d{2}\.jsonl(\.\d+)?$")
OLD_LOG_RX = re.compile(r"D:[\\/]+AI[\\/]+log[\\/]", re.I)
Z_REPO_LOG_RX = re.compile(r"(Z:[\\/]+[^\"'\s]*log|\\repo\\[^\"'\s]*log)", re.I)

FINDINGS = []            # (sev, zone, code, msg)
CHECKED = {"retention": False, "journal": False, "layers": False,
           "dual": False, "code": False}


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


# ------------------------------------------------------- AST-хелперы общие
def _literal_sets(path, names):
    """Простые присваивания-литералы (NAME = <literal>) из файла через AST."""
    got = {}
    try:
        tree = ast.parse(Path(path).read_text(encoding="utf-8"))
    except (OSError, SyntaxError):
        return got
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            t = node.targets[0]
            if isinstance(t, ast.Name) and t.id in names:
                try:
                    got[t.id] = ast.literal_eval(node.value)
                except Exception:                # noqa: BLE001, S110
                    pass
    return got


def _as_set(v, default):
    return set(v) if isinstance(v, (set, frozenset, list, tuple)) and v else set(default)


def _home_log_consts():
    got = _literal_sets(AGENT_HOME_LOG, {"LAYERS", "LEVELS", "ERR_KINDS"})
    return (_as_set(got.get("LAYERS"), DEF_LAYERS),
            _as_set(got.get("LEVELS"), DEF_LEVELS),
            _as_set(got.get("ERR_KINDS"), DEF_ERR))


def _plm_logger_consts():
    """Наборы слоёв из plm_logger.py (LEVELS/_ERR_KINDS/SUBLAYERS), фолбэк — дефолты."""
    got = _literal_sets(PLM_DIR / "plm_logger.py",
                        {"SUBLAYERS", "LEVELS", "_ERR_KINDS"})
    subl = _as_set(got.get("SUBLAYERS"), DEF_SUBL)
    levels = _as_set(got.get("LEVELS"), DEF_LEVELS)
    errs = set(DEF_ERR)
    raw = got.get("_ERR_KINDS")
    if isinstance(raw, (list, tuple)):
        kinds = [p[0] for p in raw
                 if isinstance(p, (list, tuple)) and p and isinstance(p[0], str)]
        if kinds:
            errs = set(kinds) | {"OK"}
    return subl, levels, errs


HOME_LAYERS, HOME_LEVELS, HOME_ERRS = _home_log_consts()
PLM_SUBL, PLM_LEVELS, PLM_ERRS = _plm_logger_consts()
PLM_LAYERS = {"PLM"}                             # plm_logger._row: layer="PLM"

HOME_LAYERS, HOME_LEVELS, HOME_ERRS = _home_log_consts()
try:
    _cap = _literal_sets(AGENT_HOME_LOG, {"CAP_MB"}).get("CAP_MB")
    CAP_MB = _cap if isinstance(_cap, int) and _cap > 0 else 500
except Exception:                                # noqa: BLE001, S110
    CAP_MB = 500

SUBL_RX = get_subl_rx()                          # ленивый кэш _paths (парсит plm_logger один раз)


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
    cap = CAP_MB
    if "home_cap_mb" in data:
        hv = data["home_cap_mb"]
        if not isinstance(hv, int) or not (50 <= hv <= 5000):
            add("WARN", "prod", "A3", "home_cap_mb вне 50..5000 (%r) — дефолт %d"
                % (hv, CAP_MB))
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
def _tail(path, limit, max_bytes=256 * 1024):
    """Хвост файла через seek с конца: не более limit строк и max_bytes байт."""
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            block = 8192
            data = b""
            read = 0
            while size > 0 and data.count(b"\n") <= limit and read < max_bytes:
                step = min(block, size, max_bytes - read)
                size -= step
                read += step
                f.seek(size)
                data = f.read(step) + data
        if size > 0 and data:                    # обрезали начало файла — убрать неполную строку
            data = data.split(b"\n", 1)[1] if b"\n" in data else b""
        rows = [x for x in data.decode("utf-8", "replace").splitlines() if x.strip()]
        return rows[-limit:]
    except OSError:
        return []


def _iter_strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from _iter_strings(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            yield from _iter_strings(v)


def _secret_hit(obj):
    for s in _iter_strings(obj):
        m = SECRET_RX.search(s)
        if m:
            return m.group(0)
    return ""


def check_rows(rows, fields, kind, src):
    if kind == "layers":
        layer_set, level_set, err_set = PLM_LAYERS, PLM_LEVELS, PLM_ERRS
    else:
        layer_set, level_set, err_set = HOME_LAYERS, HOME_LEVELS, HOME_ERRS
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
        if obj.get("layer") not in layer_set:
            add("CRITICAL", "prod", "B3", "%s: строка %d — layer=%r вне набора"
                % (rel(src), i, obj.get("layer")))
        if obj.get("level") not in level_set:
            add("CRITICAL", "prod", "B4", "%s: строка %d — level=%r вне набора"
                % (rel(src), i, obj.get("level")))
        if "err_kind" not in obj:
            add("WARN", "prod", "B5", "%s: строка %d — нет err_kind (старая строка)"
                % (rel(src), i))
        elif obj.get("err_kind") not in err_set:
            add("CRITICAL", "prod", "B5", "%s: строка %d — err_kind=%r вне набора"
                % (rel(src), i, obj.get("err_kind")))
        if kind == "layers":
            sl = obj.get("sublayer")
            if sl is None:
                add("WARN", "prod", "B3", "%s: строка %d — нет sublayer" % (rel(src), i))
            elif sl not in PLM_SUBL:
                add("CRITICAL", "prod", "B3", "%s: строка %d — sublayer=%r вне набора"
                    % (rel(src), i, sl))
        hit = _secret_hit(obj)
        if hit:
            add("CRITICAL", "prod", "B6", "%s: строка %d — утечка секрета (%s)"
                % (rel(src), i, hit[:24]))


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
        check_rows(_tail(f, 200), HOME_FIELDS, "home", f)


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
        check_rows(_tail(best, 200), LAYER_FIELDS, "layers", best)


# ------------------------------------------------------------ E. ядро журнала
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
    s_layers = _tokens(_skill_line("4 слоя:")) or DEF_LAYERS
    s_levels = _tokens(_skill_line("4 уровня:")) or DEF_LEVELS
    s_errs = _tokens(_skill_line("err_kind:**") or _skill_line("err_kind")) or DEF_ERR
    if HOME_LAYERS != s_layers:
        add("CRITICAL", "prod", "E2", "home_log.LAYERS %s != SKILL §1 %s"
            % (sorted(HOME_LAYERS), sorted(s_layers)))
    if HOME_LEVELS != s_levels:
        add("CRITICAL", "prod", "E2", "home_log.LEVELS %s != SKILL §1 %s"
            % (sorted(HOME_LEVELS), sorted(s_levels)))
    if HOME_ERRS != s_errs:
        add("CRITICAL", "prod", "E2", "home_log.ERR_KINDS %s != SKILL §1 %s"
            % (sorted(HOME_ERRS), sorted(s_errs)))


def _main_guard(tree):
    for n in ast.walk(tree):
        if isinstance(n, ast.If) and isinstance(n.test, ast.Compare):
            left = n.test.left
            if isinstance(left, ast.Name) and left.id == "__name__":
                if any(isinstance(c, ast.Constant) and c.value == "__main__"
                       for c in n.test.comparators):
                    return True
    return False


def _calls_install_hooks(tree):
    for n in ast.walk(tree):
        if isinstance(n, ast.Call):
            f = n.func
            nm = f.attr if isinstance(f, ast.Attribute) else (
                f.id if isinstance(f, ast.Name) else "")
            if nm == "install_hooks":
                return True
    return False


def check_entrypoints():
    # 1) designated ENTRYPOINTS (SKILL §2): нет install_hooks -> CRITICAL (prod)
    for tok in ENTRYPOINTS:
        p = AGENT_DIR / tok
        if not p.is_file():
            add("WARN", "prod", "E1", "точка входа не найдена: %s (SKILL §2)" % rel(p))
            continue
        try:
            tree = ast.parse(p.read_text(encoding="utf-8", errors="replace"))
        except (OSError, SyntaxError):
            continue
        if not _calls_install_hooks(tree):
            add(sev_for("CRITICAL", p), classify_path(p), "E1",
                "%s: точка входа ядра без install_hooks()" % rel(p))
    # 2) AST-обход prod agent\*.py: main-guard c home_log, но без install_hooks -> WARN
    for p in AGENT_DIR.glob("*.py"):
        if p.name in ("home_log.py",):
            continue
        if classify_path(p) != "prod":
            continue
        try:
            txt = p.read_text(encoding="utf-8", errors="replace")
            tree = ast.parse(txt)
        except (OSError, SyntaxError):
            continue
        if "home_log" in txt and _main_guard(tree) and not _calls_install_hooks(tree):
            add("WARN", "prod", "E1", "%s: main-guard c home_log без install_hooks()"
                % rel(p))


def check_dual_channel():
    if not CHECKED["layers"]:
        return
    CHECKED["dual"] = True
    f = _newest(HOME_DIR, DATE_RX)
    if not f:
        add("WARN", "prod", "E3", "есть layers, но нет home-журнала — двухканальность?")
        return
    ok = False
    for line in _tail(f, 100):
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


def _string_consts(tree):
    """Все строковые ast.Constant, кроме docstrings (комментариев в AST нет вовсе)."""
    doc = set()
    for n in ast.walk(tree):
        if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            body = getattr(n, "body", None)
            if body and isinstance(body[0], ast.Expr) \
                    and isinstance(body[0].value, ast.Constant) \
                    and isinstance(body[0].value.value, str):
                doc.add(id(body[0].value))
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in doc:
            yield n.value


def check_class_r(program=None):
    for tdir, man in class_r_tools(program):
        CHECKED["code"] = True
        zone = classify_path(tdir)
        pid = str(man.get("id") or tdir.name)
        outs = man.get("outputs")
        raw = (outs.get("log") or "").strip() if isinstance(outs, dict) else ""
        if raw and re.match(r"^[A-Za-z]:[\\/]", raw):
            norm = raw.replace("\\", "/").rstrip("/").lower()
            base = TMP_LOG_DIR.as_posix().lower()
            expect = (TMP_LOG_DIR / pid).as_posix().lower()
            if not (norm == base or norm.startswith(base + "/")):
                add(sev_for("CRITICAL", tdir), zone, "F1",
                    "%s: outputs.log вне TMP_LOG_DIR (%s)" % (pid, raw))
            elif norm != expect and not norm.startswith(expect + "/"):
                add("WARN", zone, "F1",
                    "%s: outputs.log не под TMP_LOG_DIR/%s (%s)" % (pid, pid, raw))
        for py in tdir.rglob("*.py"):
            if "__pycache__" in py.parts:
                continue
            pz = classify_path(py)
            if pz in ("archive", "vendor", "temp"):              # бэкапы/сборки — шум
                continue
            try:
                tree = ast.parse(py.read_text(encoding="utf-8", errors="replace"))
            except (OSError, SyntaxError):
                continue
            for val in _string_consts(tree):
                if OLD_LOG_RX.search(val):
                    add(sev_for("CRITICAL", py), pz, "F2",
                        "%s: старый литерал D:\\AI\\log\\ — см. CULTURE §1" % rel(py))
                    break
            for val in _string_consts(tree):
                m = Z_REPO_LOG_RX.search(val)
                if m:
                    add("WARN", pz, "F3", "%s: лог на Z:/repo (%s)"
                        % (rel(py), m.group(0)[:24]))
                    break


# --------------------------------------------------------------------- CLI
def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Гейт соответствия журналов/логов дома (RC 0/1/2)")
    ap.add_argument("--all", action="store_true", help="весь дом (умолчание)")
    ap.add_argument("--program", default="", help="id программы (фильтр F/layers)")
    ap.add_argument("--json", action="store_true", help="JSON-вывод")
    ap.add_argument("--log-dir", default="", help="переопределить корень логов (изоляция/тесты)")
    args = ap.parse_args(argv)

    FINDINGS.clear()                             # сброс состояния между вызовами
    for k in CHECKED:
        CHECKED[k] = False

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
    keys = ("retention", "journal", "layers", "dual", "code")
    print("проверено: " + " ".join("%s=%d" % (k, int(CHECKED[k])) for k in keys))
    print("ИТОГ: нарушений %d, предупреждений %d" % (len(crit), len(warn)))
    print("ЛОГ-СООТВЕТСТВИЕ: " + ("ЧИСТО" if not crit else "ЕСТЬ НАРУШЕНИЯ — см. ❌"))
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
