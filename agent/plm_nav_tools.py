# -*- coding: utf-8 -*-
"""plm_nav_tools.py — инструмент Агента для нового PLM-пульта (read-only)."""
import plm_nav_api


def plm_top_assemblies(limit=40, q="", material="", sort="name", hide_fasteners=0, **kw):
    """Верхние сборки PLM: модель с составом, не входящая ни в одну сборку."""
    res = plm_nav_api.tops({"limit": limit, "q": q, "material": material, "sort": sort,
                            "hide_fasteners": bool(hide_fasteners)})
    if not res.get("ok"):
        return "PLM tops: %s" % (res.get("error") or "ошибка")
    lines = ["ВЕРХНИЕ СБОРКИ PLM · показано %s из %s" % (res.get("shown"), res.get("total"))]
    for i in res.get("items") or []:
        lines.append("%-22s %-40s детей %-5s рев %-3s %s" % (
            (i.get("designation") or i.get("model") or "")[:22],
            (i.get("name") or i.get("model") or "")[:40],
            i.get("n_down") or 0, i.get("rev") or "",
            "превью" if i.get("has_media") else "без превью"))
    if len(lines) == 1:
        lines.append("ничего не найдено (локальная база PLM пуста или фильтры строгие)")
    return "\n".join(lines)


TOOLS = [
    {"name": "plm_top_assemblies",
     "desc": "PLM: корневые верхние сборки (n_down>0, n_up=0) с пагинацией и фильтрами",
     "params": {"limit": "сколько (40)", "q": "поиск по обозначению/имени/пути",
                "material": "материал", "sort": "name|children|date",
                "hide_fasteners": "1 = скрыть крепёж"},
     "fn": plm_top_assemblies, "kind": "read", "group": "PLM", "source": "plm_nav_tools"},
]
