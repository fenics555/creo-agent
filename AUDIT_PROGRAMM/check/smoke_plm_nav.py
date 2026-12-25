# -*- coding: utf-8 -*-
"""smoke_plm_nav.py — P1 smoke: CLI/API-функции PLM Navigator (read-only)."""
import json
from _paths import AGENT_DIR
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = AGENT_DIR      # корень агента
TOOLS = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(TOOLS))
import plm_bridge as _BR  # noqa: E402  (V242: пути PLM Reader — один хозяин)
sys.path.insert(0, str(_BR.program_dir()))
os.environ.setdefault("PLM_DATA_DIR", str(_BR.DB_DIR))
os.environ.setdefault("PLM_DB", str(_BR.DB_PATH))

import plm_nav_api as A  # noqa: E402
import plm_exchange_export as X  # noqa: E402
import plm_exchange_import as I  # noqa: E402
import plm_scheduler as PS  # noqa: E402

problems = []
_TMP = []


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
check("tops_nonempty", lambda: {"ok": bool(tops.get("items"))})
if not tops.get("items"):
    raise SystemExit(1)
try:
    m = tops["items"][0]["model"]
    check("children", lambda: A.children({"model": m, "depth": 2}))
    check("bom", lambda: A.consolidated(m, 4))
    check("occurrences", lambda: A.occurrences(m))
    check("variants", lambda: A.variants(m))
    check("revisions", lambda: A.revisions(m))
    shas = set()
    for fmt in X.FORMATS:
        try:
            b, name, sha = X.build_package(m, fmt)
            ok = len(b) > 100 and len(sha) == 64
            if fmt == "canonical_json":
                ok = ok and json.loads(b.decode("utf-8"))["schema"] == "plm.canonical.v1"
            elif fmt == "canonical_xml":
                # S314 снят: XML здесь СВОЙ — bytes генерирует X.build_package, это не внешние данные;
                # defusedxml — новая зависимость, по заданию нельзя.
                ok = ok and ET.fromstring(b).tag == "CanonicalBOM"  # noqa: S314
            elif fmt == "canonical_3dxml" or fmt == "3dxml":
                ok = ok and ET.fromstring(b).tag == "{http://www.3ds.com/xsd/3DXML}X3DXML"  # noqa: S314 (тот же свой XML)
            elif fmt == "canonical_csv":
                ok = ok and b[:3] == b"\xef\xbb\xbf"
            shas.add(sha)
            print("%-22s %s" % ("export_" + fmt, "OK" if ok else "FAIL"))
            if not ok:
                problems.append(("export_" + fmt, "неверный формат"))
        except Exception as e:
            print("%-22s FAIL %s" % ("export_" + fmt, e))
            problems.append(("export_" + fmt, str(e)))
    print("%-22s %s" % ("export_sha", "OK" if len(shas) == 1 else "FAIL"))
    if len(shas) != 1:
        problems.append(("export_sha", "SHA пакета различается по форматам"))
    td = tempfile.mkdtemp(prefix="plm_export_cli_")
    _TMP.append(td)
    env = dict(os.environ)
    env["PLM_DB"] = str(_BR.DB_PATH)
    env["PLM_DATA_DIR"] = str(_BR.DB_DIR)
    r = subprocess.run([sys.executable, "-X", "utf8", str(HERE / "plm_exchange_export.py"),
                        "--model", m, "--format", "canonical_json", "--out", td],
                       capture_output=True, text=True, env=env, timeout=60)
    cli_ok = r.returncode == 0 and any(Path(td).glob("*.json"))
    print("%-22s %s" % ("export_cli", "OK" if cli_ok else "FAIL"))
    if not cli_ok:
        problems.append(("export_cli", r.stdout + r.stderr))
    # Трек C: export -> import в temp exchange.db -> core не меняется
    try:
        _tdir = tempfile.mkdtemp(prefix="plm_exchange_")
        _TMP.append(_tdir)
        tdx = Path(_tdir) / "exchange.db"
        os.environ["PLM_EXCHANGE_DB"] = str(tdx)
        files = []
        for fmt in ("canonical_json", "3dxml"):
            b, name, _ = X.build_package(m, fmt)
            fp = Path(td) / name
            fp.write_bytes(b)
            files.append(fp)
        core = Path(os.environ["PLM_DB"])
        h0 = hashlib.sha256(core.read_bytes()).hexdigest()
        ids = []
        for fp in files:
            rep = I.import_file(str(fp), "auto", True)
            ids.append(rep.get("package_id"))
        h1 = hashlib.sha256(core.read_bytes()).hexdigest()
        lst = I.list_packages()
        show = I.show_package(ids[0])
        ok = (len(ids) == 2 and all(ids) and h0 == h1 and lst.get("total") == 2
              and show.get("ok") and show.get("items"))
        print("%-22s %s" % ("exchange_roundtrip", "OK" if ok else "FAIL"))
        if not ok:
            problems.append(("exchange_roundtrip", "import/core/list/show"))
    except Exception as e:
        print("%-22s FAIL %s" % ("exchange_roundtrip", e))
        problems.append(("exchange_roundtrip", str(e)))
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
finally:
    for _d in _TMP:
        shutil.rmtree(_d, ignore_errors=True)
sch = PS.add_schedule("23:59", ["doctor"])
sid = (sch.get("item") or {}).get("id")
print("%-22s %s" % ("schedule_add", "OK" if sid else "FAIL"))
if not sid:
    problems.append(("schedule_add", sch.get("error")))
else:
    ok_ls = any(x.get("id") == sid for x in PS.list_schedule().get("items", []))
    print("%-22s %s" % ("schedule_list", "OK" if ok_ls else "FAIL"))
    rm = PS.remove_schedule(sid)
    print("%-22s %s" % ("schedule_remove", "OK" if rm.get("ok") else "FAIL"))
    if not rm.get("ok"):
        problems.append(("schedule_remove", "не удалён"))
print("schema_expected=7 db=%s" % st.get("db"))
if problems:
    print("SMOKE FAIL", problems)
    raise SystemExit(1)
print("SMOKE OK")
