# -*- coding: utf-8 -*-
"""plm_exchange_import.py — Трек C: изолированный входной буфер exchange.db (L0–L1).

Ядро `plm_reader.db` (schema 7) НЕ меняется и НЕ пишется. Импорт идёт в отдельную
`D:/AI/tools/agent/data/exchange.db` (4 таблицы), маппинг читает core через mode=ro.
Форматы: canonical_json, canonical_xml, 3dxml. `Z:/` и UNC запрещены.
"""
import argparse
import hashlib
import json
import os
import re
import sqlite3
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

AGENT_DIR = Path(__file__).resolve().parent
DEFAULT_DB = AGENT_DIR / "data" / "exchange.db"
NS_3DXML = "http://www.3ds.com/xsd/3DXML"


def _home(level, event, msg="", **fields):
    try:
        import home_log as h
        h.emit("PLM", level, "plm_exchange_import", event, msg, **fields)
    except ImportError:
        pass
    except Exception:
        pass


def _db_path():
    p = os.environ.get("PLM_EXCHANGE_DB") or str(DEFAULT_DB)
    if re.match(r"^[Zz]:", p) or p.startswith("\\\\"):
        raise ValueError("exchange.db не может быть на Z:/UNC")
    return Path(p)


def _con():
    p = _db_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(p), timeout=8)
    con.row_factory = sqlite3.Row
    con.executescript("""
      CREATE TABLE IF NOT EXISTS packages(
        id INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT, format TEXT, file TEXT,
        sha256 TEXT, file_sha256 TEXT, sha_status TEXT, created TEXT, status TEXT,
        item_count INTEGER, note TEXT);
      CREATE TABLE IF NOT EXISTS items(
        id INTEGER PRIMARY KEY AUTOINCREMENT, package_id INTEGER, external_id TEXT,
        model TEXT, designation TEXT, name TEXT, rev TEXT, material TEXT, kind TEXT,
        qty INTEGER, level INTEGER);
      CREATE TABLE IF NOT EXISTS occurrences(
        id INTEGER PRIMARY KEY AUTOINCREMENT, package_id INTEGER, parent TEXT, child TEXT,
        instance_path TEXT, refset TEXT, load_state TEXT, qty INTEGER);
      CREATE TABLE IF NOT EXISTS map(
        id INTEGER PRIMARY KEY AUTOINCREMENT, package_id INTEGER, external_id TEXT,
        core_model TEXT, confidence TEXT, note TEXT);
      CREATE INDEX IF NOT EXISTS ix_ex_pkg ON items(package_id);
      CREATE INDEX IF NOT EXISTS ix_ex_occ ON occurrences(package_id);
      CREATE INDEX IF NOT EXISTS ix_ex_map ON map(package_id);
    """)
    con.commit()
    return con


def _safe_file(path):
    p = Path(str(path or "")).expanduser()
    s = str(p)
    if not s or re.match(r"^[Zz]:", s) or s.startswith("\\\\"):
        raise ValueError("путь импорта запрещён (Z:/UNC)")
    if not p.is_file():
        raise FileNotFoundError(s)
    return p


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def _norm(s):
    return str(s or "").strip()


def _core_map(item):
    nav = _get_nav()
    con = nav._con()
    try:
        m = _norm(item.get("model") or item.get("external_id"))
        if m:
            r = con.execute("SELECT model FROM snapshots WHERE model=? COLLATE NOCASE LIMIT 1", (m,)).fetchone()
            if r:
                return r[0], "model"
        des = _norm(item.get("designation"))
        if des:
            r = con.execute("SELECT model FROM snapshots WHERE designation=? COLLATE NOCASE LIMIT 1", (des,)).fetchone()
            if r:
                return r[0], "designation"
        if m:
            r = con.execute("SELECT model FROM graph_nodes WHERE model=? COLLATE NOCASE LIMIT 1", (m,)).fetchone()
            if r:
                return r[0], "graph"
    finally:
        con.close()
    return None, "none"


def _get_nav():
    sys.path.insert(0, str(AGENT_DIR))
    import plm_nav_api as nav
    return nav


def _parse_json(raw):
    d = json.loads(raw.decode("utf-8"))
    claimed = _norm(d.get("package_sha256"))
    calc = ""
    if claimed:
        base = dict(d)
        base.pop("package_sha256", None)
        calc = _sha(json.dumps(base, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8"))
        if calc != claimed:
            raise ValueError("SHA-256 canonical_json не совпал")
    item = d.get("item") if isinstance(d.get("item"), dict) else {}
    items = []
    if item:
        items.append(dict(item, external_id=item.get("model") or item.get("designation") or "",
                          qty=1, level=0))
    for b in d.get("bom") or []:
        items.append({"model": b.get("child") or "", "external_id": b.get("child") or "",
                      "designation": b.get("designation") or "", "name": b.get("name") or "",
                      "rev": b.get("rev") or "", "material": b.get("material") or "",
                      "kind": b.get("kind") or "", "qty": int(b.get("qty") or 0),
                      "level": int(b.get("lvl") or 0)})
    occ = [dict(o) for o in (d.get("occurrences") or [])]
    return {"format": "canonical_json", "claimed": claimed, "sha_status": "verified" if claimed and calc == claimed else ("missing" if not claimed else "mismatch"),
            "item": item, "items": items, "occurrences": occ}


def _parse_xml(raw):
    r = ET.fromstring(raw)
    claimed = r.get("package_sha256") or r.get("PackageSHA256") or ""
    if r.tag.endswith("X3DXML"):
        fmt = "3dxml"
        title = r.find("{%s}Title" % NS_3DXML)
        root_item = {"model": "", "designation": title.text if title is not None else "",
                     "name": title.text if title is not None else "", "rev": "", "material": "", "kind": "ASM"}
        refs = r.findall(".//{%s}Reference3D" % NS_3DXML)
        if refs:
            root_item.update(model=refs[0].get("id") or "", name=refs[0].get("Name") or root_item["name"])
        inst = r.findall(".//{%s}Instance3D" % NS_3DXML)
        items = [dict(root_item, external_id=root_item.get("model") or root_item.get("designation"), qty=1, level=0)]
        occ = []
        for x in inst:
            items.append({"model": x.get("Reference") or "", "external_id": x.get("Reference") or "",
                          "designation": x.get("Name") or "", "name": x.get("Name") or "",
                          "rev": "", "material": "", "kind": "PART", "qty": int(x.get("Qty") or 0),
                          "level": int(x.get("Level") or 0)})
            occ.append({"parent": root_item.get("model") or "", "child": x.get("Reference") or "",
                        "instance_path": (root_item.get("model") or "") + ">" + (x.get("Reference") or ""),
                        "refset": "—", "load_state": "—", "qty": int(x.get("Qty") or 0)})
        return {"format": fmt, "claimed": claimed, "sha_status": "present" if len(claimed) == 64 else "missing",
                "item": root_item, "items": items, "occurrences": occ}
    if r.tag != "CanonicalBOM":
        raise ValueError("неизвестный XML-корень: %s" % r.tag)
    item = dict(r.find("Item").attrib) if r.find("Item") is not None else {}
    items = [dict(item, external_id=item.get("model") or item.get("designation") or "", qty=1, level=0)]
    occ = []
    for x in r.findall("./Occurrences/Occurrence"):
        occ.append(dict(x.attrib))
    for x in r.findall("./BOM/Row"):
        items.append({"model": x.get("child") or "", "external_id": x.get("child") or "",
                      "designation": x.get("designation") or "", "name": x.get("name") or "",
                      "rev": x.get("rev") or "", "material": x.get("material") or "",
                      "kind": x.get("kind") or "", "qty": int(x.get("qty") or 0),
                      "level": int(x.get("lvl") or 0)})
    return {"format": "canonical_xml", "claimed": claimed,
            "sha_status": "present" if len(claimed) == 64 else "missing",
            "item": item, "items": items, "occurrences": occ}


def parse_file(path, fmt="auto"):
    p = _safe_file(path)
    raw = p.read_bytes()
    file_sha = _sha(raw)
    if fmt in ("auto", ""):
        fmt = "canonical_json" if p.suffix.lower() == ".json" else "3dxml" if p.suffix.lower() == ".3dxml" else "canonical_xml"
    if fmt == "canonical_json":
        d = _parse_json(raw)
    elif fmt in ("canonical_xml", "3dxml"):
        d = _parse_xml(raw)
        if fmt == "3dxml" and d["format"] != "3dxml":
            raise ValueError("файл не 3DXML")
        if fmt == "canonical_xml" and d["format"] != "canonical_xml":
            raise ValueError("файл не CanonicalBOM")
    else:
        raise ValueError("формат: canonical_json|canonical_xml|3dxml|auto")
    d["file"] = str(p)
    d["file_sha256"] = file_sha
    return d


def import_file(path, fmt="auto", apply=False):
    d = parse_file(path, fmt)
    maps = []
    for it in d["items"]:
        core, conf = _core_map(it)
        maps.append({"external_id": it.get("external_id") or it.get("model") or "",
                     "core_model": core, "confidence": conf,
                     "note": "" if core else "нет в core"})
    report = {"file": d["file"], "format": d["format"], "sha256": d["claimed"],
              "file_sha256": d["file_sha256"], "sha_status": d["sha_status"],
              "items": len(d["items"]), "occurrences": len(d["occurrences"]),
              "matched": sum(1 for m in maps if m["core_model"]), "unmatched": sum(1 for m in maps if not m["core_model"]),
              "apply": bool(apply), "maps": maps[:200]}
    if not apply:
        report["ok"] = True
        report["dry_run"] = True
        _home("INFO", "import_dry", "%s %s matched=%s/%s" % (d["format"], d["file"], report["matched"], report["items"]))
        return report
    con = _con()
    try:
        cur = con.cursor()
        cur.execute("INSERT INTO packages(source,format,file,sha256,file_sha256,sha_status,created,status,item_count,note) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?)",
                    ("import", d["format"], d["file"], d["claimed"], d["file_sha256"], d["sha_status"],
                     time.strftime("%Y-%m-%d %H:%M:%S"), "applied", len(d["items"]), ""))
        pid = cur.lastrowid
        for it in d["items"]:
            cur.execute("INSERT INTO items(package_id,external_id,model,designation,name,rev,material,kind,qty,level) "
                        "VALUES (?,?,?,?,?,?,?,?,?,?)",
                        (pid, it.get("external_id") or it.get("model") or "", it.get("model") or "",
                         it.get("designation") or "", it.get("name") or "", it.get("rev") or "",
                         it.get("material") or "", it.get("kind") or "", int(it.get("qty") or 0),
                         int(it.get("level") or 0)))
        for o in d["occurrences"]:
            cur.execute("INSERT INTO occurrences(package_id,parent,child,instance_path,refset,load_state,qty) "
                        "VALUES (?,?,?,?,?,?,?)",
                        (pid, o.get("parent") or "", o.get("child") or "", o.get("instance_path") or "—",
                         o.get("refset") or "—", o.get("load_state") or "—", int(o.get("qty") or 0)))
        for m in maps:
            cur.execute("INSERT INTO map(package_id,external_id,core_model,confidence,note) VALUES (?,?,?,?,?)",
                        (pid, m["external_id"], m["core_model"], m["confidence"], m["note"]))
        con.commit()
        report["ok"] = True
        report["dry_run"] = False
        report["package_id"] = pid
        _home("ACTION", "import_apply", "%s %s pid=%s matched=%s" % (d["format"], d["file"], pid, report["matched"]))
        return report
    finally:
        con.close()


def list_packages():
    con = _con()
    try:
        rows = [dict(r) for r in con.execute(
            "SELECT id,source,format,file,sha256,sha_status,created,status,item_count "
            "FROM packages ORDER BY id DESC LIMIT 200").fetchall()]
        return {"ok": True, "items": rows, "total": len(rows), "db": str(_db_path())}
    finally:
        con.close()


def show_package(pid):
    con = _con()
    try:
        p = con.execute("SELECT * FROM packages WHERE id=?", (int(pid),)).fetchone()
        if not p:
            return {"ok": False, "error": "пакет не найден"}
        items = [dict(r) for r in con.execute("SELECT * FROM items WHERE package_id=? ORDER BY level,id", (pid,)).fetchall()]
        occ = [dict(r) for r in con.execute("SELECT * FROM occurrences WHERE package_id=?", (pid,)).fetchall()]
        maps = [dict(r) for r in con.execute("SELECT * FROM map WHERE package_id=?", (pid,)).fetchall()]
        return {"ok": True, "package": dict(p), "items": items, "occurrences": occ, "map": maps}
    finally:
        con.close()


def main():
    ap = argparse.ArgumentParser(description="PLM exchange import (isolated exchange.db)")
    ap.add_argument("--file")
    ap.add_argument("--format", default="auto", choices=("auto", "canonical_json", "canonical_xml", "3dxml"))
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--show", type=int)
    a = ap.parse_args()
    if a.list:
        print(json.dumps(list_packages(), ensure_ascii=False, indent=2))
        return 0
    if a.show is not None:
        print(json.dumps(show_package(a.show), ensure_ascii=False, indent=2))
        return 0
    if not a.file:
        print("нужен --file или --list/--show")
        return 2
    try:
        r = import_file(a.file, a.format, a.apply)
        print(json.dumps(r, ensure_ascii=False, indent=2))
        return 0
    except Exception as e:
        print("IMPORT FAIL: %s" % e)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
