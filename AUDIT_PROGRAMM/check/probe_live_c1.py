# -*- coding: utf-8 -*-
r"""probe_live_c1.py — живая проверка C1 на локальной модели (без CREOSON, без Z:).

CREOSON на момент приёмки не отвечает (127.0.0.1:8080 — отказ соединения), поэтому
живая часть — факты creo_read по локальным моделям A1 (D:\AI\PROBA\models).
"""
import io
import sys
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, str(Path(r"D:\AI\tools\agent")))
import facts as FT
import rules_engine as RE

doc, err = RE.load()
base = Path(r"D:\AI\PROBA\models")
total = 0
for m in ("00080-04", "00081-01", "00082-07", "00080-00"):
    objs, info = FT.collect(m, root=str(base))
    if info.get("error"):
        print("%s: %s" % (m, info["error"]))
        continue
    res = RE.run(objs, doc)
    total += len(res["hits"])
    print("%s: фактов %d, совпадений %d" % (m, len(objs), len(res["hits"])))
    for h in res["hits"][:3]:
        print("   %s → %s" % (h["rule"], h["action_type"]))
print("живая проверка C1: правил %d, всего совпадений %d (CREOSON: не отвечает)" %
      ((doc or {}).get("rules") and RE.stats(doc)["rules"], total))
