# -*- coding: utf-8 -*-
"""tool_contract.py — КОНТРАКТ ПРОГРАММЫ (`tool.json`), волна 2 (этап 1.5 плана).

ЗАЧЕМ: программа дома описывает себя ОДНИМ файлом `tool.json` рядом с движком.
Его читают: агент (`prog_tools`), витрина, окно. Код программы не нужен, чтобы узнать,
что она умеет, какие у неё настройки и какие модули надо положить рядом при переносе.

ПРИНЦИП ВОЛНЫ 1 (перенесён): обязательны только `id`, `title`, `engine`; остальное
необязательное, и БИТЫЙ контракт не должен ронять программу — читатель возвращает
честную ошибку, а исключение.

ФОРМАТ (минимальный, см. спеку волны 2):
    {"id": "config_audit", "title": "...", "engine": "config_audit.py",
     "kind": "check", "group": "Creo", "needs_creo": false, "class": "Р",
     "gui": "gui.py", "gui_bat": "...", "readme": "README.md",
     "cli": ["--help"], "inputs": [{"name": ..., "type": ..., "default": ..., "desc": ...}],
     "outputs": {"report": "...", "log": "..."}, "settings": "...json",
     "deps": ["creo_path"], "approval": false}
"""
import json
import importlib.util
import os
import re
import sys
import threading
import time
from pathlib import Path

_LOCK = threading.Lock()

AGENT = Path(__file__).resolve().parent
TOOLS = AGENT.parent

# Гарбаж-папки: не спускаем и tool.json оттуда не берём (как в bridge_tools, регистронезависимо).
# chrome_profile — профиль Chrome (chrome_kilo_bridge): сотни служебных папок, сыпет WinError 5; исключён по имени на любой глубине.
_EXCLUDE_DIRS = {"archive", "vendor", "_legacy", "_disabled", "_trash", "__pycache__", ".pytest_cache",
                 "chrome_profile", "chrome_profile_main"}
_EXCLUDE_PREFIXES = ("pre_", "backup")


def _excluded(name):
    n = str(name).lower()
    return n in _EXCLUDE_DIRS or any(n.startswith(p) for p in _EXCLUDE_PREFIXES)


def _iter_tool_jsons(root=None):
    """Рекурсивный обход tool.json от корня (по умолчанию TOOLS). Грязь исключена;
    порядок детерминированный: уровень (глубина), затем имя lowercase."""
    root = Path(root or TOOLS)
    found = []
    stack = [root]
    while stack:
        d = stack.pop()
        try:
            with os.scandir(d) as it:
                for e in it:
                    try:
                        if e.is_dir(follow_symlinks=False):
                            if not _excluded(e.name):
                                stack.append(Path(e.path))
                        elif e.name == "tool.json":
                            found.append(Path(e.path))
                    except OSError as err:
                        sys.stderr.write("обход: %s: %s\n" % (e.path, err))
        except OSError as err:
            sys.stderr.write("обход: %s: %s\n" % (d, err))
    return sorted(found, key=lambda p: (len(p.parts), str(p).lower()))


def _registry_entries():
    """Записи реестра programs.json: словарь с `programs` или плоский список (совместимость)."""
    try:
        data = json.loads((AGENT / "data" / "programs.json").read_text(encoding="utf-8-sig"))
    except Exception as err:                           # noqa: BLE001 — реестр может отсутствовать
        sys.stderr.write("реестр: %s: %s\n" % (AGENT / "data" / "programs.json", err))
        return []
    return data.get("programs", []) if isinstance(data, dict) else data
REQUIRED = ("id", "title", "engine")          # без этих контракт неполон
KINDS = ("check", "report", "act", "read", "admin", "other")   # те же, что у инструментов

_CACHE = {}      # путь -> (contract|None, ошибка)


def param_names(params) -> dict:
    """Имена параметров инструмента: JSON Schema (type=object + properties) или legacy dict param→hint."""
    if not isinstance(params, dict):
        return {}
    if params.get("type") == "object" and "properties" in params:
        props = params.get("properties")
        return props if isinstance(props, dict) else {}
    return params


def validate(d):
    """Проверка контракта: список строк об ошибках (пусто = валиден)."""
    errs = []
    if not isinstance(d, dict):
        return ["контракт не объект: %s" % type(d).__name__]
    for k in REQUIRED:
        if not str(d.get(k) or "").strip():
            errs.append("нет обязательного поля «%s»" % k)
    kind = (d.get("kind") or "other").lower()
    if kind not in KINDS:
        errs.append("kind=%s не из списка %s" % (kind, ", ".join(KINDS)))
    for f in ("engine", "gui", "gui_bat", "readme", "settings"):
        v = d.get(f)
        if v and not (str(v).lstrip().endswith(".json") or "/" in str(v) or "\\" in str(v)
                      or str(v).endswith((".py", ".bat", ".md"))):
            errs.append("%s=%s не похоже на файл" % (f, v))
    dep = d.get("deps")
    if dep is not None and not isinstance(dep, list):
        errs.append("deps должен быть списком, а не %s" % type(dep).__name__)
    inp = d.get("inputs")
    if inp is not None and not isinstance(inp, list):
        errs.append("inputs должен быть списком, а не %s" % type(inp).__name__)
    return errs


def resolve(path_str, base):
    """Путь из контракта: относительный считается от папки программы ('../x.py' разрешён)."""
    p = Path(str(path_str))
    return p if p.is_absolute() else (Path(base) / p)


def find_dir(name, root=None):
    """Папка программы по id — ЕДИНЫЙ резолвер (SSOT реестра tool.json):
    (a) cwd из programs.json — принимается только если папка на диске и tool.json внутри
    (устаревшая запись не маскирует индекс); (b) индекс tool.json (id == name, детерминированный порядок:
    корень tools, agent, AUDIT); (c) AGENT/name; (d) TOOLS/name; (e) TOOLS/AUDIT_PROGRAMM/name."""
    name_s = str(name).strip()
    for p in _registry_entries():
        if isinstance(p, dict) and p.get("id") == name_s:
            cwd = str(p.get("cwd") or "")
            if cwd:
                cand = (AGENT / cwd).resolve()
                if cand.is_dir() and (cand / "tool.json").is_file():
                    return cand
    for p in _iter_tool_jsons(root):
        c, _err = load(p)
        if c is not None and str(c.get("id")) == name_s:
            return p.parent
    name_p = Path(name_s)
    for base in (AGENT, TOOLS, TOOLS / "AUDIT_PROGRAMM"):
        cand = base / name_p
        if cand.exists():
            return cand
    return Path(root or AGENT) / name_p


def program_dir(name, root=None):
    """Папка программы — ЕДИНЫЙ источник: `find_dir` (programs.json cwd, индекс tool.json,
    затем AGENT/name, TOOLS/name, TOOLS/AUDIT_PROGRAMM/name).

    V242 (Этап 2): `plm_reader` переехал из папки Агента в самостоятельный проект,
    поэтому имя больше не равно папке; резолвер читает реестр программ (один хозяин путей).
    """
    return find_dir(name, root)


def contract(name, root=None):
    """Единственный источник истины о программе: её контракт tool.json по имени."""
    return load_dir(program_dir(name, root))


CANON_SETTINGS = "settings/settings.json"


def settings_path(prog, tool_dir=None, root=None):
    """Путь настроек программы: только из объявления контракта, иначе канон волны 2."""
    base = Path(tool_dir) if tool_dir else (Path(root or AGENT) / str(prog))
    decl = str((load_dir(base)[0] or {}).get("settings") or "")
    return resolve(decl, base) if decl else base / CANON_SETTINGS


def settings_types(prog, tool_dir=None, root=None):
    """Явная типизация ключевых параметров программы из контракта (inputs[].type)."""
    base = Path(tool_dir) if tool_dir else (Path(root or AGENT) / str(prog))
    out = {}
    for i in ((load_dir(base)[0] or {}).get("inputs") or []):
        if isinstance(i, dict) and i.get("name"):
            out[str(i["name"])] = str(i.get("type") or "str")
    return out


def cast_value(value, typ):
    """Приведение значения по ЯВНОМУ типу (тот же порядок полей, что в settings.py REGISTRY)."""
    if value is None or typ in (None, "", "any"):
        return value
    t = str(typ).lower()
    if isinstance(value, bool) or t == "bool":
        return value if isinstance(value, bool) else str(value).lower() in ("1", "true", "yes", "on", "да")
    try:
        if t == "int":
            return int(value)
        if t == "float":
            return float(value)
        if t == "list" and isinstance(value, str):
            return [x.strip() for x in value.split(",") if x.strip()]
    except (TypeError, ValueError):
        return value
    return value


def read_settings(prog, key, typ=None, default=None, tool_dir=None, root=None):
    """Единый резолвер настроек: путь — из контракта, значение — по явной типизации.

    Пустой/битый файл = default без падения. Ключ, объявленный в `inputs[].type`,
    приводится сам; тип можно задать и явно."""
    p = settings_path(prog, tool_dir=tool_dir, root=root)
    try:
        with open(p, encoding="utf-8-sig") as f:
            d = json.load(f)
    except Exception:
        return default
    if not isinstance(d, dict):
        return default
    v = d.get(key)
    if v is None:
        return default
    return cast_value(v, typ or settings_types(prog, tool_dir=tool_dir, root=root).get(key))


def problems(prog_dir, deps_root=None):
    """(ошибки, предупреждения) контракта по факту диска — для проверки автономности.

    Ошибки: engine/gui/gui_bat/readme/settings отсутствуют на диске; deps не найдены
    рядом с агентом. Предупреждения: жёсткие пути вида `X:\\...` в коде программы —
    при переносе на другой компьютер они ломаются (дом допустим: D:\\AI\\tmp\\log).
    """
    d = Path(prog_dir)
    c, err = load_dir(d)
    if c is None:
        return [err or "контракта нет"], []
    errs = list(validate(c))
    for f in ("engine", "gui", "gui_bat", "readme", "settings"):
        v = c.get(f)
        if not v:
            continue
        if not resolve(v, d).exists():
            errs.append("%s=%s нет на диске" % (f, v))
    root = Path(deps_root or AGENT)
    for dep in (c.get("deps") or []):
        name = str(dep).strip().replace("\\", "/")
        if not name:
            continue
        rel = Path(*name.split("/"))
        ok = ((root / rel).with_suffix(".py")).exists() or (root / rel).exists()
        if not ok:
            # внешняя библиотека (pip) — не наша папка: спрашиваем сборщик модулей
            try:
                ok = importlib.util.find_spec(rel.name) is not None
            except Exception:
                ok = False
        if not ok:
            errs.append("deps=%s нет рядом с агентом" % dep)
    hard = set()
    for p in d.glob("*.py"):
        try:
            txt = p.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        for m in re.findall(r"[rRuU]?[\"']([A-Za-z]:[\\/][^\"']*)[\"']", txt):
            hard.add(m[:2].upper())
    warns = ["жёсткие пути в коде: %s" % ", ".join(sorted(hard))] if hard else []
    # ── Закон №7 (Четыре Моста): мягкая подсветка забытого моста (warn, без поломки) ──
    cmds = c.get("commands") or []
    if cmds:
        rd = resolve(c.get("readme") or "README.md", d)
        try:
            rtxt = rd.read_text(encoding="utf-8", errors="replace") if rd.exists() else ""
        except Exception:                        # noqa: BLE001
            rtxt = ""
        if rtxt and ("API" not in rtxt):
            warns.append("4 моста: tool.json объявляет commands, но README не описывает API")
        if not (list(d.glob("*api_adapter.py")) or list(d.glob("api_adapter.py"))):
            warns.append("4 моста: tool.json объявляет commands, но нет *_api_adapter.py")
    return errs, warns


def load(path):
    """Читает контракт по пути. Возвращает (контракт|None, ошибка|None)."""
    p = Path(path)
    key = str(p)
    try:
        mtime = p.stat().st_mtime
    except OSError:
        mtime = None
    if key in _CACHE and _CACHE[key][0] == mtime:
        return _CACHE[key][1]
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        res = (None, "контракта нет: %s" % p)
    except Exception as e:
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
            ts = time.strftime("%Y%m%d_%H%M%S")
            dst = p.with_name(p.name + ".corrupt_" + ts)
            dst.write_text(text, encoding="utf-8")
            res = (None, "контракт не читается (%s): %s; копия: %s" % (p, e, dst))
        except Exception:
            res = (None, "контракт не читается (%s): %s" % (p, e))
    else:
        errs = validate(d)
        if errs:
            res = (d, "контракт %s неполон: %s" % (p, "; ".join(errs)))
        else:
            res = (d, None)
    _CACHE[key] = (mtime, res)
    return res


def load_dir(prog_dir):
    """Читает `tool.json` из папки программы. Возвращает (контракт|None, ошибка|None)."""
    return load(Path(prog_dir) / "tool.json")


def all_contracts(root=None):
    """Все контракты дома: {id: (контракт, путь, ошибка)} — Service Discovery (SSOT).

    Рекурсивный обход от корня `tools` (или `root`): плоско `tools/<id>`, `agent/<id>`,
    `AUDIT_PROGRAMM/<id>` и глубже. Гарбаж-папки исключены (_EXCLUDE_DIRS/_PREFIXES).
    Дедуп по resolved-пути и по id: при конфликте детерминированно остаётся первый
    (по порядку обхода: мелкий уровень раньше, затем lowercase-имя — tools/agent раньше AUDIT)."""
    root = Path(root or TOOLS)
    out = {}
    seen = set()
    for p in _iter_tool_jsons(root):
        rp = str(p.resolve())
        if rp in seen:
            continue
        seen.add(rp)
        c, err = load(p)
        if c is None:
            continue
        pid = str(c.get("id") or p.parent.name)
        if pid in out:
            continue
        out[pid] = (c, p, err)
    return out


def all_dirs(root=None):
    """Папки программ по индексу tool.json: {id: путь} — для bridge_check и реестра."""
    return {pid: Path(p).parent for pid, (c, p, err) in all_contracts(root).items()}


def deps_of(prog_dir):
    """Список модулей агента, которые нужны программе при переносе."""
    c, _ = load_dir(prog_dir)
    return list((c or {}).get("deps") or [])


def save(contract, path):
    """Записывает контракт. Перед записью проверяет: мусор не пишем.

    (Добавлено в волне 5 при генерации контрактов для 11 программ.)"""
    errs = validate(contract)
    if errs:
        raise ValueError("не сохранено: %s" % "; ".join(errs[:5]))
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with _LOCK:
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps(contract, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, p)
    _CACHE.pop(str(p), None)
    return str(p)


def card(c):
    """Краткая строка контракта для витрины и журналов."""
    if not c:
        return "нет контракта"
    return "%s [%s/%s] движок=%s%s" % (
        c.get("id"), c.get("kind") or "other", c.get("group") or "общее",
        c.get("engine"), ", требует Creo" if c.get("needs_creo") else "")


if __name__ == "__main__":
    cs = all_contracts()
    print("контрактов: %d" % len(cs))
    for pid, (c, _, err) in cs.items():
        print(" %-16s %s" % (pid, card(c)))
        if err:
            print("   ВНИМАНИЕ: %s" % err)
    bad = [(k, e) for k, (c, p, e) in cs.items() if e]
    print("=== контрактов: %d, проблемных: %d ===" % (len(cs), len(bad)))