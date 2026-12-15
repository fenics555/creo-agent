# -*- coding: utf-8 -*-
"""plm_exchange_export.py — Трек B: детерминированный Canonical Export из локальной БД V228.

Чтение строго `mode=ro` из `D:/AI/tools/plm_reader/db/plm_reader.db` (проект V242, Этап 2).
Схема 7 не меняется; `Z:/` не адресуется. Форматы: canonical_json, canonical_xml,
canonical_csv, 3dxml (вендорский адаптер по namespace `http://www.3ds.com/xsd/3DXML`).

CLI: python -m plm_exchange_export --model <MODEL> --format <FMT> [--out <DIR>]
"""
import argparse
import hashlib
import json
import os
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

AGENT_DIR = Path(__file__).resolve().parent
import plm_bridge as _BR            # noqa: E402  (V242: пути PLM Reader — один хозяин)
LOCAL_DB = _BR.DB_PATH              # самостоятельный проект plm_reader
NS_3DXML = "http://www.3ds.com/xsd/3DXML"
SCHEMA_ID = "plm.canonical.v1"
FORMATS = ("canonical_json", "canonical_xml", "canonical_csv", "3dxml")


def _home(level, event, msg="", **fields):
    try:
        import home_log as h
        h.emit("PLM", level, "plm_exchange_export", event, msg, **fields)
    except ImportError:
        pass
    except Exception:
        pass


def _nav():
    sys.path.insert(0, str(AGENT_DIR))
    import plm_nav_api as nav
    return nav


def _card(con, model):
    nav = _nav()
    c = nav._node_card(con, model)
    r = con.execute("SELECT status, system, confidence FROM graph_nodes WHERE model=? COLLATE NOCASE",
                    (model,)).fetchone()
    if r:
        c["status"] = r["status"] or "unverified"
        c["system"] = r["system"] or "creo"
        c["confidence"] = r["confidence"] or "real"
    else:
        c["status"] = "unverified"
        c["system"] = "creo"
        c["confidence"] = "real"
    return c


def _data(model):
    nav = _nav()
    model = nav._safe_model(model)
    con = nav._con()
    try:
        card = _card(con, model)
        occ = [dict(r) for r in con.execute(
            "SELECT parent, child, instance_path, refset, load_state, SUM(qty) AS qty, source "
            "FROM occurrences WHERE parent=? COLLATE NOCASE OR child=? COLLATE NOCASE "
            "GROUP BY parent, child, instance_path, refset, load_state ORDER BY parent, child",
            (model, model)).fetchall()]
        if not occ:
            occ = [{"parent": r[0], "child": r[1], "instance_path": r[0] + ">" + r[1],
                    "refset": "", "load_state": "", "qty": r[2] or 1, "source": "links"}
                   for r in con.execute(
                       "SELECT parent, child, SUM(COALESCE(qty,1)) FROM links WHERE parent=? COLLATE NOCASE "
                       "AND (origin IS NULL OR origin<>'built') GROUP BY parent, child ORDER BY child",
                       (model,)).fetchall()]
        for o in occ:
            o["refset"] = o.get("refset") or "—"
            o["load_state"] = o.get("load_state") or "—"
        bom = [dict(r) for r in con.execute(
            "WITH RECURSIVE b(root,child,lvl,qty,path) AS ("
            " SELECT parent,child,1,COALESCE(qty,1),parent||'>'||child FROM links "
            " WHERE parent=? COLLATE NOCASE AND (origin IS NULL OR origin<>'built') "
            " AND (source IS NULL OR source NOT IN ('mentions','family')) "
            " UNION ALL "
            " SELECT b.root,l.child,b.lvl+1,b.qty*COALESCE(l.qty,1),b.path||'>'||l.child "
            " FROM b JOIN links l ON l.parent=b.child "
            " WHERE instr(b.path,'>'||l.child)=0 AND b.lvl<12 "
            " AND (l.origin IS NULL OR l.origin<>'built') "
            " AND (l.source IS NULL OR l.source NOT IN ('mentions','family')) "
            ") SELECT child, SUM(qty) AS qty, MAX(lvl) AS lvl FROM b GROUP BY child ORDER BY child",
            (model,)).fetchall()]
        models = [model] + [b["child"] for b in bom]
        links = []
        if models:
            ph = ",".join("?" for _ in models)
            links = [dict(r) for r in con.execute(
                'SELECT "from","to",kind,dir,origin,qty,channel,status,system,confidence FROM graph_edges '
                'WHERE "from" IN (%s) OR "to" IN (%s) ORDER BY "from","to"' % (ph, ph),
                models + models).fetchall()]
        for b in bom:
            c = _card(con, b["child"])
            b.update(designation=c.get("designation") or "", name=c.get("name") or "",
                     rev=c.get("rev") or "", material=c.get("material") or "",
                     kind=c.get("kind") or "", unit="pcs")
        try:
            schema = con.execute("SELECT v FROM meta WHERE k='schema_version'").fetchone()
            schema = int(schema[0]) if schema and str(schema[0]).isdigit() else 7
        except Exception:
            schema = 7
        st = LOCAL_DB.stat() if LOCAL_DB.is_file() else None
        base = {
            "schema": SCHEMA_ID,
            "format_version": 1,
            "item": card,
            "occurrences": occ,
            "bom": bom,
            "links": links,
            "provenance": {
                "source_db": str(LOCAL_DB),
                "source_mtime": st.st_mtime if st else 0,
                "source_size": st.st_size if st else 0,
                "schema_version": schema,
                "tool": "plm_reader V228 / plm_exchange_export",
                "level": "L0-L1",
            },
        }
        raw = json.dumps(base, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return base, hashlib.sha256(raw.encode("utf-8")).hexdigest()
    finally:
        con.close()


def canonical_json(model):
    base, sha = _data(model)
    base = dict(base)
    base["package_sha256"] = sha
    return (json.dumps(base, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8"), sha


def canonical_xml(model):
    base, sha = _data(model)
    root = ET.Element("CanonicalBOM", {
        "schema": SCHEMA_ID, "model": model, "package_sha256": sha,
        "source_db": base["provenance"]["source_db"],
        "schema_version": str(base["provenance"]["schema_version"]),
    })
    item = ET.SubElement(root, "Item")
    for k in ("model", "designation", "name", "rev", "material", "kind", "unit", "system", "status"):
        item.set(k, str(base["item"].get(k) or ""))
    occ = ET.SubElement(root, "Occurrences")
    for o in base["occurrences"]:
        ET.SubElement(occ, "Occurrence", {k: str(o.get(k) or "") for k in
                                          ("parent", "child", "instance_path", "refset", "load_state", "qty", "source")})
    bom = ET.SubElement(root, "BOM")
    for b in base["bom"]:
        ET.SubElement(bom, "Row", {k: str(b.get(k) or "") for k in
                                   ("child", "designation", "name", "rev", "material", "kind", "qty", "lvl", "unit")})
    links = ET.SubElement(root, "Links")
    for l in base["links"]:
        ET.SubElement(links, "Link", {k: str(l.get(k) or "") for k in
                                      ("from", "to", "kind", "dir", "origin", "qty", "channel", "status", "system")})
    data = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    return data + b"\n", sha


def canonical_csv(model):
    base, sha = _data(model)
    import csv
    import io
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["model", "designation", "name", "rev", "material", "qty", "lvl", "kind", "unit", "status"])
    for b in base["bom"]:
        w.writerow([b.get("child"), b.get("designation"), b.get("name"), b.get("rev"), b.get("material"),
                    b.get("qty"), b.get("lvl"), b.get("kind"), b.get("unit"), "unverified"])
    w.writerow(["# package_sha256", sha])
    data = ("\ufeff" + buf.getvalue()).encode("utf-8")
    return data, sha


def threedxml(model):
    base, sha = _data(model)
    ET.register_namespace("", NS_3DXML)
    root = ET.Element("{%s}X3DXML" % NS_3DXML, {
        "SchemaVersion": "4.0", "PackageSHA256": sha})
    title = ET.SubElement(root, "{%s}Title" % NS_3DXML)
    title.text = base["item"].get("designation") or model
    ps = ET.SubElement(root, "{%s}ProductStructure" % NS_3DXML)
    root_ref = ET.SubElement(ps, "{%s}Reference3D" % NS_3DXML, {
        "id": model, "Name": base["item"].get("name") or model})
    ET.SubElement(root_ref, "{%s}SchemaVersion" % NS_3DXML).text = "4.0"
    for b in base["bom"]:
        inst = ET.SubElement(ps, "{%s}Instance3D" % NS_3DXML, {
            "id": "inst_" + str(b.get("child")), "Reference": str(b.get("child")),
            "Name": str(b.get("designation") or b.get("name") or b.get("child")),
            "Qty": str(b.get("qty") or 0), "Level": str(b.get("lvl") or 0)})
        ET.SubElement(inst, "{%s}Title" % NS_3DXML).text = str(b.get("name") or b.get("child"))
    data = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    return data + b"\n", sha


BUILDERS = {"canonical_json": canonical_json, "canonical_xml": canonical_xml,
            "canonical_csv": canonical_csv, "3dxml": threedxml}


def build_package(model, fmt):
    if fmt not in BUILDERS:
        raise ValueError("формат: %s" % "|".join(FORMATS))
    b, sha = BUILDERS[fmt](model)
    ext = {"canonical_json": "json", "canonical_xml": "xml", "canonical_csv": "csv", "3dxml": "3dxml"}[fmt]
    safe = "".join(c for c in model if c.isalnum() or c in "-_") or "model"
    _home("INFO", "export", "%s %s bytes=%d sha=%s" % (model, fmt, len(b), sha[:12]))
    return b, "PLM_%s_%s.%s" % (safe, fmt, ext), sha


def main():
    ap = argparse.ArgumentParser(description="PLM Canonical Export (read-only)")
    ap.add_argument("--model", required=True)
    ap.add_argument("--format", default="canonical_json", choices=FORMATS)
    ap.add_argument("--out", default="D:\\AI\\PROBA\\exports")
    a = ap.parse_args()
    try:
        b, name, sha = build_package(a.model, a.format)
    except Exception as e:
        print("EXPORT FAIL: %s" % e)
        return 2
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    p = out / name
    p.write_bytes(b)
    print("%s | bytes=%d | sha256=%s" % (p, len(b), sha))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
