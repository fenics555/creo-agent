# -*- coding: utf-8 -*-
r"""facts.py — СБОР ФАКТОВ ИЗ МОДЕЛИ для движка правил (закрытие долга волн 4–5).

Проблема была: правила написаны, движок работает, а факты брались только демонстрационные.
Здесь факты берутся из ЖИВЫХ файлов Creo БЕЗ самого Creo — читателем `creo_read.py`
(домашняя библиотека, класс Р).

ЖИВАЯ ПРОВЕРКА (03.10.2026): файл
`Z:\PTC\CREO-START\Libraries\Библиотека_стандартных_изделий\Болты_винты\g11074.prt.1`
→ **194 параметра**, среди них `NAME_1='Винт'`, `NAME_2='ГОСТ 11074-93'`, `STANDART`,
`GROUP='std'`, `ТИП='Стандарт'`.

ЧТО ДЕЛАЕТ ФАКТ: превращает параметры модели в плоский список объектов для `rules_engine`:
    {"item_name": "Винт", "parameter": "STANDART", "param_value": "GOST 11074-93",
     "feature": "PRT", "component": "g11074", "group": "std", "feat_type": "PARAM"}
Правила, написанные под признаки модели (резьба, диаметр, ползун), сработают, когда
модель содержит такие параметры; не содержит — правило честно молчит.
"""
import os
import sys
from pathlib import Path

AGENT = Path(__file__).resolve().parent
TOOLS = AGENT.parent
for _p in (AGENT, TOOLS):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import plm_bridge as _BR                 # noqa: E402  (V242: пути PLM Reader — один хозяин)
_PLM_READER = _BR.program_dir()          # самостоятельный проект D:\AI\tools\plm_reader
for _p in (_PLM_READER,):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import creo_read as CR   # noqa: E402


def model_path(name="", root=None):
    """Ищет файл модели по коду изделия: версия .1 приоритетнее, потом .prt/.asm.

    ВНИМАНИЕ: pathlib.rglob сравнивает РЕГИСТР строго, а файлы Creo лежат в нижнем
    регистре (`g11074.prt.1`) — поэтому поиск идёт через os.walk со сверкой вниз.
    Это найдено живой пробой 03.10.2026: rglob вернул пусто при существующем файле."""
    stem = (CR.stem(name) if name else "").lower()
    if not stem:
        return None
    roots = [Path(root)] if root else [Path(r"Z:\PTC\CREO-START\Libraries"),
                                        Path(r"Z:\PTC\Work")]
    want = [stem + ".prt.1", stem + ".asm.1", stem + ".prt", stem + ".asm"]
    best = None
    for r in roots:
        if not r.exists():
            continue
        for dirpath, dirnames, filenames in os.walk(str(r)):
            low = [f.lower() for f in filenames]
            for w in want:
                if w in low:
                    hit = os.path.join(dirpath, filenames[low.index(w)])
                    if w.endswith(".1"):          # версия приоритетнее
                        return hit
                    best = best or hit
            if len(dirpath) > 400 and best:      # уже нашли — дальше не лезем
                break
    return best


def facts_from_file(path):
    """Параметры одного файла модели → список объектов-фактов для движка правил."""
    raw = CR.read(str(path))
    toc = CR.parse_toc(raw)
    params = CR.params(raw, toc) or {}
    name = Path(path).name
    comp = CR.stem(name)
    out = []
    mirror = {"TOLERANCE": "tolerance", "FINISH": "finish",
              "MATERIAL": "material", "HATCH": "hatch"}  # C1: поля для нормоконтроля
    for pname, pval in params.items():
        fact = {"item_name": params.get("NAME_1") or comp,
                "parameter": pname,
                "param_value": pval,
                "feature": Path(name).suffix.upper().lstrip("."),
                "feat_type": "PARAM",
                "group": params.get("GROUP") or "",
                "component": comp,
                "source_file": str(path)}
        k = mirror.get(str(pname).upper())
        if k:
            fact[k] = pval
        out.append(fact)
    return out, len(params)


def facts_from_hol(path):
    """C1: строки данных .hol → объекты-факты (по форматам hol_check: TAB или 2+ пробелов).

    Поля: parameter=HOL, group=HOL, feat_type=HOL_ROW, hol_row — строка как есть,
    tolerance/finish/material/hatch — если такие колонки есть в файле (обычно нет — пусто,
    правило честно молчит). Файл НЕ ищется: путь даётся явно (Z: без слова владельца не обходится)."""
    sys.path.insert(0, str(AGENT / "hol_check"))
    import hol_check as H
    text, enc = H.read_text(str(path))
    if text is None:
        return [], {"error": enc, "file": str(path)}
    lines = text.splitlines()
    sec = H.find_sections(lines)
    td = sec.get("THREAD_DATA")
    if td is None or td + 1 >= len(lines):
        return [], {"error": "нет секции THREAD_DATA или строки колонок", "file": str(path)}
    head, delim = H.split_cols(lines[td + 1])
    if not head:
        return [], {"error": "пустая шапка колонок", "file": str(path)}
    facts, skipped = [], 0
    for ln in lines[td + 2:]:
        if not ln.strip():
            continue
        cols, _d = H.split_cols(ln)
        if len(cols) != len(head):
            skipped += 1
            continue
        row = dict(zip(head, cols))
        facts.append({"item_name": row.get("FASTENER_ID") or "",
                      "parameter": "HOL",
                      "param_value": row.get("FASTENER_ID") or "",
                      "feature": Path(str(path)).suffix.upper().lstrip("."),
                      "feat_type": "HOL_ROW",
                      "group": "HOL",
                      "component": Path(str(path)).stem,
                      "hol_row": ln.strip(),
                      "tolerance": row.get("TOLERANCE") or "",
                      "finish": row.get("FINISH") or "",
                      "material": row.get("MATERIAL") or "",
                      "hatch": row.get("HATCH") or "",
                      "source_file": str(path)})
    return facts, {"file": str(path), "enc": enc, "delim": delim,
                   "rows": len(facts), "skipped": skipped}


def collect(name="", root=None, limit=400, hol_path=None):
    """Собирает факты по изделию. Возвращает (список фактов, сводка).

    C1: hol_path — путь к .hol (факты из строк таблицы добавляются к параметрам);
    если файл модели не найден, но .hol есть — работают только hol-факты."""
    p = model_path(name, root)
    if p is None:
        if not hol_path:
            return [], {"error": "файл модели не найден по «%s»" % (name or "пусто"),
                        "searched": [str(x) for x in ([Path(root)] if root else
                                                       [Path(r"Z:\PTC\CREO-START\Libraries"),
                                                        Path(r"Z:\PTC\Work")])]}
        facts, info = facts_from_hol(hol_path)
        if info.get("error"):
            return [], info
        info["params"] = 0
        info["facts"] = len(facts[:limit])
        return facts[:limit], info
    try:
        facts, n = facts_from_file(p)
    except Exception as e:
        return [], {"error": "не читается %s: %s" % (p, e)}
    if hol_path:
        hf, hinfo = facts_from_hol(hol_path)
        facts.extend(hf)
        info = {"file": str(p), "params": n, "hol": hinfo}
    else:
        info = {"file": str(p), "params": n}
    if not facts:
        return [], {"error": "фактов нет: %s" % p}
    return facts[:limit], dict(info, facts=len(facts[:limit]))


if __name__ == "__main__":
    sys.stdout = sys.stdout if hasattr(sys.stdout, "write") else sys.stdout
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    q = sys.argv[1] if len(sys.argv) > 1 else "G11074"
    facts, info = collect(q)
    print("СБОР ФАКТОВ по «%s»: %s" % (q, info))
    for f in facts[:10]:
        print("  %-22s = %s" % (f["parameter"], str(f["param_value"])[:60]))