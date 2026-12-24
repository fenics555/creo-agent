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
import threading
import time
from pathlib import Path

_LOCK = threading.Lock()

AGENT = Path(__file__).resolve().parent
REQUIRED = ("id", "title", "engine")          # без этих контракт неполон
KINDS = ("check", "report", "act", "read", "admin", "other")   # те же, что у инструментов

_CACHE = {}      # путь -> (contract|None, ошибка)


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


def program_dir(name, root=None):
    """Папка программы — ЕДИНЫЙ источник: `data/programs.json` (`cwd`), иначе `AGENT/<name>`.

    V242 (Этап 2): `plm_reader` переехал из папки Агента в самостоятельный проект,
    поэтому имя больше не равно папке; резолвер читает реестр программ (один хозяин путей).
    """
    pj = AGENT / "data" / "programs.json"
    try:
        for p in json.loads(pj.read_text(encoding="utf-8-sig")):
            if p.get("id") == str(name):
                cwd = str(p.get("cwd") or "")
                return (AGENT / cwd).resolve() if cwd else (Path(root or AGENT) / str(name))
    except Exception:                                # noqa: BLE001
        pass
    return Path(root or AGENT) / str(name)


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
    """Все контракты под программами агента: {id: (контракт, путь, ошибка)}."""
    root = Path(root or AGENT)
    out = {}
    for p in sorted(root.glob("*/tool.json")):
        c, err = load(p)
        if c is None:
            continue
        out[str(c.get("id") or p.parent.name)] = (c, p, err)
    return out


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
    for pid, (c, p, err) in cs.items():
        print(" %-16s %s" % (pid, card(c)))
        if err:
            print("   ВНИМАНИЕ: %s" % err)
    bad = [(k, e) for k, (c, p, e) in cs.items() if e]
    print("=== контрактов: %d, проблемных: %d ===" % (len(cs), len(bad)))