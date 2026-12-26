#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""smart_search.py — V1 SMART SEARCH (класс «Р», Закон №7, Эталон V3): индекс узлов дома —
AST-символы, контракты tool.json, колонки боевой БД (skills_index.db), шапки скиллов.
FTS5, инкрементальный build по manifest (паттерн skills_index.py:156-158). Вывод — строки
файл:строка + сигнатура (полный файл не печатается). Пути — от __file__. RC: 0 ок / 1 пусто / 2 вызов.
CLI-мост: find|graph|rebuild|status. Тихих except нет: обработчики пишут в stderr."""
import argparse
import json
import os
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
INDEX_DIR = HERE.parent
TOOLS_ROOT = Path(os.environ.get("SMART_SEARCH_TOOLS_ROOT") or INDEX_DIR.parent)
REPO_ROOT = Path(os.environ.get("SMART_SEARCH_REPO_ROOT") or TOOLS_ROOT.parent)
DB_DIR = HERE / "db"
DB_PATH = Path(os.environ.get("SMART_SEARCH_DB") or DB_DIR / "smart_index.db")
SKILLS_DB = INDEX_DIR / "skills_index" / "db" / "skills_index.db"
APP_VERSION = "V1"
SKIP_DIRS = {".git", "__pycache__", ".venv", "venv", "backup", "_pre", "_legacy", "_disabled",
             ".ruff_cache", ".mypy_cache", "node_modules", "TEST", "tests",
             "_trash_clean", "_trash_dup", "api"}

if str(INDEX_DIR) not in sys.path:
    sys.path.insert(0, str(INDEX_DIR))
import ast_code_map  # noqa: E402 — паттерн дома: sys.path, затем импорт

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception as exc:  # noqa: BLE001 — reconfigure логируется, не глотается
    print("reconfigure: %s" % exc, file=sys.stderr)

DDL = ("CREATE TABLE IF NOT EXISTS nodes(id INTEGER PRIMARY KEY, kind TEXT, name TEXT, "
       "file TEXT, line INTEGER, sig TEXT)",
       "CREATE TABLE IF NOT EXISTS edges(src INTEGER, dst INTEGER, kind TEXT)",
       "CREATE TABLE IF NOT EXISTS files(path TEXT PRIMARY KEY, size INTEGER, mtime REAL)",
       "CREATE VIRTUAL TABLE IF NOT EXISTS nodes_fts USING fts5(name, sig, file, id)")


def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(DB_PATH))
    for ddl in DDL:
        con.execute(ddl)
    con.commit()
    return con


def _rel(p):
    q = p.resolve()
    try:
        if TOOLS_ROOT in q.parents:
            return q.relative_to(TOOLS_ROOT).as_posix()
        return "repo/" + q.relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return q.as_posix()                    # вне корней (песочница/внешняя БД) — полный путь


def _src_path(rel):
    if ":" in rel or rel.startswith("/"):
        return Path(rel)
    if rel.startswith("repo/"):
        return REPO_ROOT / rel[len("repo/"):]
    return TOOLS_ROOT / rel


def _wipe(con, rel):
    ids = [r[0] for r in con.execute("SELECT id FROM nodes WHERE file=?", (rel,))]
    if ids:
        ph = ",".join("?" * len(ids))
        con.execute("DELETE FROM edges WHERE src IN (%s) OR dst IN (%s)" % (ph, ph), ids + ids)  # noqa: S608 — ph из ?-плейсхолдеров, не данные
        con.execute("DELETE FROM nodes_fts WHERE id IN (%s)" % ph, ids)
    con.execute("DELETE FROM nodes WHERE file=?", (rel,))


def _add(con, kind, name, rel, line, sig):
    cur = con.execute("INSERT INTO nodes(kind,name,file,line,sig) VALUES(?,?,?,?,?)",
                      (kind, name, rel, line, sig))
    nid = cur.lastrowid
    con.execute("INSERT INTO nodes_fts(name, sig, file, id) VALUES(?,?,?,?)",
                (name, sig, rel, nid))
    return nid


def _same(con, rel, size, mtime, mode):
    if mode != "incremental":
        return False
    row = con.execute("SELECT size, mtime FROM files WHERE path=?", (rel,)).fetchone()
    return bool(row) and row[0] == size and abs(row[1] - mtime) < 1e-6


def _manifest_put(con, rel, size, mtime):
    con.execute("INSERT INTO files(path, size, mtime) VALUES(?,?,?) "
                "ON CONFLICT(path) DO UPDATE SET size=?, mtime=?", (rel, size, mtime, size, mtime))


def _build_ast(con, mode):
    todo = []
    for p in sorted(TOOLS_ROOT.rglob("*.py")):
        if any(part in SKIP_DIRS for part in p.parts):
            continue
        rel = _rel(p)
        st = p.stat()
        if _same(con, rel, st.st_size, st.st_mtime, mode):
            continue
        todo.append((p, rel, st.st_size, st.st_mtime))
    sym, funcs = {}, {}
    for p, rel, size, mtime in todo:
        try:
            analyzer, err = ast_code_map.analyze_source(
                p.read_text(encoding="utf-8-sig", errors="replace"), rel)
        except OSError as exc:
            print("SKIP %s: %s" % (rel, exc), file=sys.stderr)
            continue
        _wipe(con, rel)
        if err:
            print("SKIP %s: %s" % (rel, err), file=sys.stderr)
            _manifest_put(con, rel, size, mtime)
            continue
        funcs[rel] = analyzer.functions
        for fn in analyzer.functions:
            sym[(rel, fn.name)] = _add(con, "symbol", fn.name, rel, fn.start_line, fn.signature)
    name_id = {}
    for key, nid in sym.items():
        name_id.setdefault(key[1], nid)
    for rel, flist in funcs.items():
        for fn in flist:
            src = sym[(rel, fn.name)]
            for call in set(fn.calls):
                dst = name_id.get(call.split(".")[-1])
                if dst is not None:
                    con.execute("INSERT INTO edges(src, dst, kind) VALUES(?, ?, 'call')", (src, dst))  # noqa: S608 — literal kind в тексте
    for p, rel, size, mtime in todo:
        _manifest_put(con, rel, size, mtime)
    return len(todo)


def _build_contracts(con, mode):
    n = 0
    for tj in sorted(TOOLS_ROOT.rglob("tool.json")):
        rel = _rel(tj)
        st = tj.stat()
        if _same(con, rel, st.st_size, st.st_mtime, mode):
            continue
        try:
            txt = tj.read_text(encoding="utf-8-sig")
            data = json.loads(txt)
        except (OSError, ValueError) as exc:
            print("SKIP %s: %s" % (rel, exc), file=sys.stderr)
            continue
        _wipe(con, rel)
        pid = str(data.get("id") or tj.parent.name)
        for c in data.get("commands") or []:
            name = c.get("name") if isinstance(c, dict) else str(c)
            if not name:
                continue
            line = 1
            for i, ln in enumerate(txt.splitlines(), 1):
                if '"name"' in ln and str(name) in ln:
                    line = i
                    break
            _add(con, "contract", pid, rel, line, "class %s · %s" % (data.get("class") or "—", name))
        _manifest_put(con, rel, st.st_size, st.st_mtime)
        n += 1
    return n


def _build_columns(con, mode):
    if not SKILLS_DB.is_file():
        print("columns: нет боевой БД (%s)" % SKILLS_DB, file=sys.stderr)
        return 0
    rel = _rel(SKILLS_DB)
    st = SKILLS_DB.stat()
    if _same(con, rel, st.st_size, st.st_mtime, mode):
        return 0
    try:
        c2 = sqlite3.connect("file:%s?mode=ro" % str(SKILLS_DB).replace("\\", "/"), uri=True)
    except sqlite3.Error as exc:
        print("columns: %s" % exc, file=sys.stderr)
        return 0
    try:
        _wipe(con, rel)
        n = 0
        tables = [r[0] for r in c2.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        for tbl in tables:
            for r in c2.execute('PRAGMA table_info("%s")' % tbl.replace('"', "")).fetchall():  # noqa: S608 — имя таблицы из sqlite_master
                _add(con, "column", r[1], rel, 0, tbl)
                n += 1
    finally:
        c2.close()
    _manifest_put(con, rel, st.st_size, st.st_mtime)
    return n


def _build_skills(con, mode):
    n = 0
    for md in sorted(REPO_ROOT.rglob("SKILL_*.md")):
        if any(part in SKIP_DIRS for part in md.parts):
            continue
        rel = _rel(md)
        st = md.stat()
        if _same(con, rel, st.st_size, st.st_mtime, mode):
            continue
        try:
            txt = md.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            print("SKIP %s: %s" % (rel, exc), file=sys.stderr)
            continue
        _wipe(con, rel)
        lines = txt.splitlines()
        if lines:
            head = lines[0].lstrip("#").strip() or md.name
            desc = lines[1].strip() if len(lines) > 1 else ""
            _add(con, "skill", head, rel, 1, desc[:120])
            cnt = 0
            for i, ln in enumerate(lines, 1):
                s = ln.strip()
                if i > 1 and s.startswith("#"):
                    _add(con, "skill", s.lstrip("#").strip(), rel, i, "heading")
                    cnt += 1
                    if cnt >= 40:
                        break
        _manifest_put(con, rel, st.st_size, st.st_mtime)
        n += 1
    return n


def build(con, mode="incremental"):
    dead = 0
    for rel in [r[0] for r in con.execute("SELECT path FROM files")]:
        if not _src_path(rel).is_file():
            _wipe(con, rel)
            con.execute("DELETE FROM files WHERE path=?", (rel,))
            dead += 1
    n = _build_ast(con, mode) + _build_contracts(con, mode) + _build_columns(con, mode) \
        + _build_skills(con, mode)
    con.commit()
    return n + dead


def find(con, query, kind="all", limit=20):
    q = query.strip().strip('"').replace('"', "")
    return con.execute(
        "SELECT n.kind, n.name, n.file, n.line, n.sig FROM nodes_fts f JOIN nodes n ON n.id=f.id "
        "WHERE nodes_fts MATCH ? AND (?='all' OR n.kind=?) ORDER BY rank LIMIT ?",
        ('"%s"' % q, kind, kind, int(limit))).fetchall()


def graph(con, symbol, direction="callees", depth=3):
    row = con.execute("SELECT id, file, line, sig, name FROM nodes WHERE name=? AND kind='symbol'",
                      (symbol,)).fetchone()
    if row is None:
        row = con.execute(
            "SELECT n.id, n.file, n.line, n.sig, n.name FROM nodes_fts f JOIN nodes n ON n.id=f.id "
            "WHERE nodes_fts MATCH ? ORDER BY rank LIMIT 1",
            ('"%s"' % symbol.strip().strip('"').replace('"', ""),)).fetchone()
    if row is None:
        return None
    sql = ("SELECT e.dst FROM edges e WHERE e.src=? AND e.kind='call'" if direction == "callees"
           else "SELECT e.src FROM edges e WHERE e.dst=? AND e.kind='call'")
    out, seen, frontier = [], {row[0]}, [row[0]]
    for d in range(min(int(depth), 6)):
        nxt = []
        for nid in frontier:
            for t in [r[0] for r in con.execute(sql, (nid,))]:
                if t in seen:
                    continue
                seen.add(t)
                nxt.append(t)
                nd = con.execute("SELECT kind, name, file, line, sig FROM nodes WHERE id=?", (t,)).fetchone()
                out.append((d + 1, nd))
        frontier = nxt
    return (row, out)


def status(con):
    counts = {r[0]: r[1] for r in con.execute("SELECT kind, COUNT(*) FROM nodes GROUP BY kind")}
    files = con.execute("SELECT COUNT(*) FROM files").fetchone()[0]
    checks = {"db": {"status": "pass", "path": str(DB_PATH)},
              "storage": {"status": "pass", "files": files}}
    try:
        con.execute("INSERT INTO nodes_fts(nodes_fts) VALUES('integrity-check')")  # noqa: S608 — служебная команда FTS5
        checks["fts"] = {"status": "pass"}
    except sqlite3.Error as exc:
        print("fts: %s" % exc, file=sys.stderr)
        checks["fts"] = {"status": "fail", "error": str(exc)}
    overall = "pass" if all(c["status"] == "pass" for c in checks.values()) else "fail"
    return {"status": overall, "version": APP_VERSION, "checks": checks, "nodes": counts}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="smart_search.py",
                                 description="SMART SEARCH V1 — индекс узлов дома (FTS5).")
    sub = ap.add_subparsers(dest="cmd")
    p_reb = sub.add_parser("rebuild")
    p_reb.add_argument("--mode", choices=["full", "incremental"], default="incremental")
    p_find = sub.add_parser("find")
    p_find.add_argument("query")
    p_find.add_argument("--kind", choices=["symbol", "contract", "column", "skill", "all"], default="all")
    p_find.add_argument("--limit", type=int, default=20)
    p_graph = sub.add_parser("graph")
    p_graph.add_argument("symbol")
    p_graph.add_argument("--direction", choices=["callers", "callees"], default="callees")
    p_graph.add_argument("--depth", type=int, default=3)
    sub.add_parser("status")
    args = ap.parse_args(argv)
    if not args.cmd:
        ap.print_help()
        return 2
    con = connect()
    try:
        if args.cmd == "rebuild":
            print("rebuild %s: %d изменено" % (args.mode, build(con, args.mode)))
            return 0
        if args.cmd == "find":
            rows = find(con, args.query, args.kind, args.limit)
            if not rows:
                print("находок нет: %r" % args.query)
                return 1
            for kind, name, f, line, sig in rows:
                print("%s:%d [%s] %s — %s" % (f, line, kind, name, sig))
            return 0
        if args.cmd == "graph":
            res = graph(con, args.symbol, args.direction, args.depth)
            if res is None:
                print("символ не найден: %r" % args.symbol)
                return 1
            row, out = res
            print("%s:%d [symbol] %s — %s" % (row[1], row[2], row[4], row[3]))
            for d, nd in out:
                print("%d: %s:%d [%s] %s — %s" % (d, nd[2], nd[3], nd[0], nd[1], nd[4]))
            return 0
        print(json.dumps(status(con), ensure_ascii=False))
        return 0
    finally:
        con.close()


if __name__ == "__main__":
    sys.exit(main())
