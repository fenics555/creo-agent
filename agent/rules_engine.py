# -*- coding: utf-8 -*-
r"""rules_engine.py — ДВИЖОК ПРАВИЛ ДОМА (волна 4, этап 2 плана).

АРХИТЕКТУРА ВЗЯТА У ВЕНДОРА (`repo\B&W\13_ДВИЖОК_ПРАВИЛ.md`, схема правила из `rule.xml`):
    правило · цель (объект) · критерий · условие, соединённые логикой and/or,
    плюс ссылка «что применить» (действие/цвет).
У вендора 61 правило и 986 критериев; логика — конъюнкции (1272 and против 23 or).
Значит и наш движок по умолчанию — «И», «ИЛИ» поддержан, но им rarely пользуются.

ДВА ВИДА ОДНОГО ПРАВИЛА (константа 6 волны 1 — «правила и текст, и форма»):
  - ФОРМА: JSON `data\rules.json` — его читает движок;
  - ТЕКСТ: `IF … THEN … END_IF` — его читает человек, `to_text()` печатает.

ПРАВИЛО (JSON):
    {"id": "holes_first", "label": "Сверлить первым", "enabled": true,
     "target": {"kind": "feature", "name": "EMX_SURFACE_FUNCTION"},
     "criteria": [{"type": "param_value", "op": "regexp_match", "value": ".*_BORE_FIRST"}],
     "action": {"type": "report", "value": "сверление до остальных операций"},
     "notes": "…"}

ОПЕРАЦИИ: equal, unequal, bool, regexp_match, contains, less, greater, less_equal, greater_equal.
Действия: report, flag, write_report (C1, 14.12.2026);Perform — run + исполнение flag/write_report.
"""
import json
import re
import os
import time
import threading
from pathlib import Path

_LOCK = threading.Lock()

AGENT = Path(__file__).resolve().parent
# Системное исключение (решение 4 плана §5.3, принято 06:37 UTC): data\rules.json — общий файл
# дома (его читает и агент, и окно); в папку программы не переносится. Путь настраивается ключом
# rules_file в settings программы (rules\settings\settings.json).
DEFAULT_RULES_FILE = AGENT / "data" / "rules.json"

def rules_file(path=None):
    """Путь к файлу правил: ключ rules_file из settings программы, иначе — общий файл дома."""
    if path:
        return Path(path)
    try:
        sp = AGENT / "rules" / "settings" / "settings.json"
        if sp.exists():
            v = str(json.loads(sp.read_text(encoding="utf-8-sig")).get("rules_file") or "")
            if v:
                p = Path(v)
                return p if p.is_absolute() else AGENT / v.replace("/", os.sep)
    except Exception:
        pass
    return DEFAULT_RULES_FILE

RULES_FILE = rules_file()          # имя сохранено для потребителей (rules_tools, routes_omni, gui)


def report_file(path=None):
    """C1: путь для action=write_report — ключ report_file из settings программы, иначе None (не пишем)."""
    if path:
        return Path(path)
    try:
        sp = AGENT / "rules" / "settings" / "settings.json"
        if sp.exists():
            v = str(json.loads(sp.read_text(encoding="utf-8-sig")).get("report_file") or "")
            if v:
                p = Path(v)
                return p if p.is_absolute() else AGENT / v.replace("/", os.sep)
    except Exception:
        pass
    return None

SCHEMA_VERSION = 1

OPS = ("equal", "unequal", "bool", "regexp_match", "contains",
       "less", "greater", "less_equal", "greater_equal")
CRITERIA_TYPES = ("parameter", "param_value", "item_name", "group",
                  "feature", "feat_type", "component",
                  # C1 (нормоконтроль, 14.12.2026): строка .hol, допуск, отделка,
                  # обязательность параметра, соответствие штриховки материалу
                  "hol_row", "tolerance", "finish", "param_required",
                  "material_hatch_match")
# C1: действия — report (текст в сводку), flag (отметка нарушения), write_report (строка в отчёт)
ACTION_TYPES = ("report", "flag", "write_report")


class RuleError(Exception):
    """Правило или файл правил нечитаемы — с честным текстом, не молча."""


def validate(doc):
    """Проверка документа правил. Возвращает список ошибок (пусто = валиден)."""
    errs = []
    if not isinstance(doc, dict):
        return ["корень должен быть объектом, а не %s" % type(doc).__name__]
    if doc.get("schema") != SCHEMA_VERSION:
        errs.append("schema=%s, ожидался %s" % (doc.get("schema"), SCHEMA_VERSION))
    rules = doc.get("rules")
    if not isinstance(rules, list):
        return errs + ["rules должен быть списком"]
    ids = set()
    for i, r in enumerate(rules):
        if not isinstance(r, dict):
            errs.append("правило #%d не объект" % i)
            continue
        rid = str(r.get("id") or "").strip()
        if not rid:
            errs.append("правило #%d: нет id" % i)
        elif rid in ids:
            errs.append("правило #%d: дубль id «%s»" % (i, rid))
        else:
            ids.add(rid)
        if not str(r.get("label") or "").strip():
            errs.append("правило %s: нет label" % (rid or i))
        cr = r.get("criteria")
        if not isinstance(cr, list) or not cr:
            errs.append("правило %s: criteria должен быть непустым списком" % (rid or i))
        else:
            logic = str(r.get("logic") or "and").lower()
            if logic not in ("and", "or"):
                errs.append("правило %s: logic должен быть and|or, а не %r" % (rid or i, r.get("logic")))
            for j, c in enumerate(cr):
                if not isinstance(c, dict):
                    errs.append("правило %s: критерий #%d не объект" % (rid or i, j))
                    continue
                if c.get("op") not in OPS:
                    errs.append("правило %s: неизвестная операция %r (есть %s)"
                                % (rid or i, c.get("op"), ", ".join(OPS)))
                if c.get("type") not in CRITERIA_TYPES:
                    errs.append("правило %s: неизвестный тип %r" % (rid or i, c.get("type")))
        act = r.get("action")
        if act is not None and (not isinstance(act, dict) or act.get("type") not in ACTION_TYPES):
            errs.append("правило %s: действие должно быть объектом с типом %s"
                        % (rid or i, ", ".join(ACTION_TYPES)))
    return errs


def load(path=None):
    """Читает документ правил. Возвращает (doc, ошибка|None)."""
    p = Path(rules_file(path))
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None, "файла правил нет: %s" % p
    except Exception as e:
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
            ts = time.strftime("%Y%m%d_%H%M%S")
            dst = p.with_name(p.name + ".corrupt_" + ts)
            dst.write_text(text, encoding="utf-8")
            return None, "файл правил не читается (%s): %s; копия: %s" % (p, e, dst)
        except Exception:
            return None, "файл правил не читается (%s): %s" % (p, e)
    errs = validate(doc)
    if errs:
        return doc, "правила неполны: %s" % "; ".join(errs[:5])
    return doc, None
def save(doc, path=None):
    """Сохраняет документ правил. Перед записью проверяет — мусор не пишем."""
    errs = validate(doc)
    if errs:
        raise RuleError("не сохранено: %s" % "; ".join(errs[:5]))
    p = Path(rules_file(path))
    p.parent.mkdir(parents=True, exist_ok=True)
    with _LOCK:
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, p)
    return str(p)


def _cmp(op, got, want):
    """Одна операция. Числа сравниваются числами, остальное — строкой."""
    if op == "equal":
        return str(got) == str(want)
    if op == "unequal":
        return str(got) != str(want)
    if op == "bool":
        b = str(got).strip().lower()
        return (b in ("1", "true", "yes", "да")) == (str(want).strip().lower()
                                                    in ("1", "true", "yes", "да"))
    if op == "regexp_match":
        try:
            return re.search(str(want), str(got)) is not None
        except re.error as e:
            raise RuleError("кривый регулярный вызов %r: %s" % (want, e))
    if op == "contains":
        return str(want) in str(got)
    try:
        a, b = float(got), float(want)
    except (TypeError, ValueError):
        return False
    return {"less": a < b, "greater": a > b,
            "less_equal": a <= b, "greater_equal": a >= b}[op]


def get_field(obj, ctype):
    """Достаёт значение критерия из объекта (словаря фактов)."""
    if not isinstance(obj, dict):
        return None
    if ctype == "parameter":
        return obj.get("parameter")
    if ctype == "param_value":
        return obj.get("param_value")
    if ctype == "item_name":
        return obj.get("item_name")
    if ctype == "group":
        return obj.get("group")
    if ctype == "feature":
        return obj.get("feature")
    if ctype == "feat_type":
        return obj.get("feat_type")
    if ctype == "component":
        return obj.get("component")
    # C1: param_required — есть ли у факта заполненный параметр (op bool: 1 — заполнен, 0 — пуст/нет)
    if ctype == "param_required":
        return "1" if str(obj.get("param_value") or "").strip() else "0"
    return obj.get(ctype)


def check_rule(rule, obj):
    """Проверяет правило против объекта. Возвращает (совпало, подробности[list]).

    logic=and — все критерии должны совпасть (поведение по умолчанию, как у вендора).
    logic=or  — достаточно одного совпадения; подробности содержат все критерии.
    """
    target = rule.get("target") or {}
    detail = []
    if target:
        tk = target.get("kind")
        tv = str(target.get("name") or "")
        real = str(get_field(obj, tk) or "")
        if tk and tv and tv.lower() != real.lower():
            return False, ["цель не та: %s=%s (ищем %s)" % (tk, real or "—", tv)]
    logic = str(rule.get("logic") or "and").lower()
    if logic not in ("and", "or"):
        logic = "and"
    results = []
    for c in rule.get("criteria") or []:
        got = get_field(obj, c.get("type"))
        # C1: вычисляемое поле без данных — правило молчит честно, не считает None «ложью»
        if c.get("type") == "material_hatch_match" and got is None:
            detail.append("material_hatch_match: данных нет — молчим честно")
            results.append(False)
            if logic == "and":
                return False, detail
            continue
        try:
            good = _cmp(c.get("op"), got, c.get("value"))
        except RuleError as e:
            detail.append(str(e))
            results.append(False)
            continue
        detail.append("%s %s %r → %s (получено %r)"
                      % (c.get("type"), c.get("op"), c.get("value"),
                         "ДА" if good else "нет", got))
        results.append(bool(good))
        if logic == "and" and not good:
            return False, detail
    if not results:
        return False, detail
    if logic == "or":
        return any(results), detail
    return True, detail


def run(objects, doc=None, only=None):
    """Прогоняет правила по объектам. Возвращает сводку и совпадения."""
    doc = doc or load()[0]
    if not doc:
        return {"error": "правил нет", "rules": 0, "objects": 0, "hits": []}
    hits, considered = [], 0
    for r in doc.get("rules") or []:
        if not r.get("enabled", True):
            continue
        if only and r.get("id") not in only:
            continue
        considered += 1
        for o in objects:
            good, detail = check_rule(r, o)
            if good:
                hits.append({"rule": r["id"], "label": r.get("label"),
                             "object": o.get("item_name") or o.get("feature") or "—",
                             "action": (r.get("action") or {}).get("value", ""),
                             "action_type": (r.get("action") or {}).get("type", "report"),
                             "detail": detail})
    return {"error": None, "rules": considered, "objects": len(objects), "hits": hits}


def perform(doc=None, objects=None, report_path=None, only=None):
    """C1: прогон + ИСПОЛНЕНИЕ действий.

    flag         — совпадения идут в summary в `flags` (отметка нарушения);
    write_report — строки «время · правило · объект» дописываются в файл отчёта
                   (arg report_path, иначе ключ report_file из settings; без него — не пишем);
    report       — остаётся только в hits.
    Возвращает сводку run() плюс flags/report."""
    doc = doc or load()[0]
    res = run(objects, doc, only)
    res["flags"] = [h for h in res.get("hits", []) if h["action_type"] == "flag"]
    rep = [h for h in res.get("hits", []) if h["action_type"] == "write_report"]
    res["report"] = ""
    p = report_file(report_path)
    if rep and p:
        p.parent.mkdir(parents=True, exist_ok=True)
        with _LOCK:
            with p.open("a", encoding="utf-8") as f:
                for h in rep:
                    f.write("%s\t%s\t%s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), h["rule"], h["object"]))
        res["report"] = str(p)
    return res


def to_text(rule):
    """ОДНО правило текстом (вид B&W: IF … THEN … END_IF)."""
    lines = ['IF %s == "%s"' % ((rule.get("target") or {}).get("kind", "object"),
                                (rule.get("target") or {}).get("name", "*"))]
    for c in rule.get("criteria") or []:
        lines.append('   %s %s "%s"' % (c.get("type"), c.get("op"), c.get("value")))
    lines.append('THEN %s' % (rule.get("action") or {}).get("value", "—"))
    lines.append("END_IF")
    return "\n".join(lines)


def all_text(doc=None):
    """Все правила текстом, в порядке файла (порядок важен — как у вендора)."""
    doc = doc or load()[0]
    return "\n\n".join(to_text(r) for r in (doc or {}).get("rules") or [])


def move(doc, rid, delta):
    """Порядок правил важен: сдвиг на delta (-1 вверх, +1 вниз). Возвращает новый индекс."""
    rules = doc.get("rules") or []
    i = next((k for k, r in enumerate(rules) if r.get("id") == rid), None)
    if i is None:
        raise RuleError("нет правила %r" % rid)
    j = i + delta
    if not (0 <= j < len(rules)):
        return i
    rules[i], rules[j] = rules[j], rules[i]
    return j


def stats(doc=None):
    """Сводка: сколько правил, по типам критериев и операциям (как у вендора: 61/986)."""
    doc = doc or load()[0]
    rules = (doc or {}).get("rules") or []
    by_type, by_op, crit = {}, {}, 0
    for r in rules:
        for c in r.get("criteria") or []:
            crit += 1
            by_type[c.get("type")] = by_type.get(c.get("type"), 0) + 1
            by_op[c.get("op")] = by_op.get(c.get("op"), 0) + 1
    return {"rules": len(rules), "criteria": crit,
            "enabled": sum(1 for r in rules if r.get("enabled", True)),
            "by_type": by_type, "by_op": by_op}


if __name__ == "__main__":
    doc, err = load()
    print("rules.json: %s" % (err or "прочитан, ошибок нет"))
    s = stats(doc)
    print("правил: %d (включено %d), критериев: %d" % (s["rules"], s["enabled"], s["criteria"]))
    print("по типам: %s" % s["by_type"])
    print("по операциям: %s" % s["by_op"])
    print("-" * 78)
    print(all_text(doc))