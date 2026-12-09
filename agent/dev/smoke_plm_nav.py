# -*- coding: utf-8 -*-
"""smoke_plm_nav.py — P1 smoke: CLI/API-функции PLM Navigator (read-only)."""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
os.environ.setdefault("PLM_DATA_DIR", str(HERE / "plm_reader" / "db"))
os.environ.setdefault("PLM_DB", str(HERE / "plm_reader" / "db" / "plm_reader.db"))

import plm_nav_api as A  # noqa: E402

problems = []


def check(name, fn):
    try:
        res = fn()
        ok = bool(res.get("ok"))
        print("%-22s %s" % (name, "OK" if ok else "FAIL"))
        if not ok:
            problems.append((name, res.get("error")))
        return res
    except Exception as e:
        print("%-22s FAIL %s" % (name, e))
        problems.append((name, str(e)))
        return {}


st = check("status", A.scan_status)
tops = check("tops", lambda: A.tops({"limit": 5}))
check("facets", lambda: A.facets({}))
check("search", lambda: A.search("00080", 5))
if tops.get("items"):
    m = tops["items"][0]["model"]
    check("children", lambda: A.children({"model": m, "depth": 2}))
    check("bom", lambda: A.consolidated(m, 4))
    check("occurrences", lambda: A.occurrences(m))
    check("variants", lambda: A.variants(m))
    check("revisions", lambda: A.revisions(m))
    try:
        b, card = A.docx_bytes(m)
        print("%-22s %s" % ("docx", "OK" if b[:2] == b"PK" and len(b) > 500 else "FAIL"))
        if not (b[:2] == b"PK" and len(b) > 500):
            problems.append(("docx", "не zip/OOXML"))
    except Exception as e:
        print("%-22s FAIL %s" % ("docx", e))
        problems.append(("docx", str(e)))
    right = (tops["items"][1]["model"] if len(tops.get("items")) > 1 else m)
    check("compare", lambda: A.compare({"left": m, "right": right, "basis": "designation",
                                        "format": "structured"}))
print("schema_expected=7 db=%s" % st.get("db"))
if problems:
    print("SMOKE FAIL", problems)
    raise SystemExit(1)
print("SMOKE OK")
