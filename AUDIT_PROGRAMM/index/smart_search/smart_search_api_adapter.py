# -*- coding: utf-8 -*-
"""smart_search_api_adapter.py — V1 АДАПТЕР API для smart_search (класс «Р», Закон №7).
Команды (6): status, rebuild (write: apply + idem_key + trace_id), find, graph, schema, ping.
Сигнатуры движка сверены по smart_search.py (не угаданы): connect(), build(con, mode),
find(con, query, kind, limit), graph(con, symbol, direction, depth), status(con).
Гексагональ: адаптер импортирует движок, движок адаптера не знает. Диспетч по полю cmd
с fallback на имя файла и маршруты schema/ping — в каркасе. Пути — от __file__.
Схема params здесь = tool.json.commands (паритет build_api().schema() == реестр)."""
import os
import sys
import time

import smart_search as engine
from smart_search_api import SmartSearchApi, CommandError

APP_VERSION = "V1"
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

EMPTY = {"type": "object", "properties": {}, "additionalProperties": False}


def h_status(params, api):
    con = engine.connect()
    try:
        return engine.status(con)
    finally:
        con.close()


def h_rebuild(params, api):
    con = engine.connect()
    try:
        return {"processed": engine.build(con, str(params.get("mode") or "incremental"))}
    finally:
        con.close()


def h_find(params, api):
    con = engine.connect()
    try:
        rows = engine.find(con, str(params.get("query") or ""),
                           str(params.get("kind") or "all"), int(params.get("limit") or 20))
        return {"found": len(rows),
                "lines": ["%s:%d [%s] %s — %s" % (r[2], r[3], r[0], r[1], r[4]) for r in rows]}
    finally:
        con.close()


def h_graph(params, api):
    con = engine.connect()
    try:
        res = engine.graph(con, str(params.get("symbol") or ""),
                           str(params.get("direction") or "callees"),
                           int(params.get("depth") or 3))
        if res is None:
            raise CommandError("символ не найден", 1001)
        row, out = res
        lines = ["%s:%d [symbol] %s — %s" % (row[1], row[2], row[4], row[3])]
        for d, nd in out:
            lines.append("%d: %s:%d [%s] %s — %s" % (d, nd[2], nd[3], nd[0], nd[1], nd[4]))
        return {"found": True, "lines": lines}
    finally:
        con.close()


def h_schema(params, api):
    return {"name": api.name, "version": api.version, "commands": api.schema()}


def h_ping(params, api):
    return {"name": api.name, "version": api.version, "alive": True}


def build_api(base_dir=None):
    api = SmartSearchApi(name="smart_search", version=APP_VERSION, base_dir=base_dir)
    api.add("status", h_status, doc="сервисный статус (read, IETF-стиль)", read=True, params=EMPTY)
    api.add("rebuild", h_rebuild, doc="перестроить индекс (write: apply+idem_key+trace_id)",
            read=False,
            params={"type": "object", "properties": {
                "mode": {"type": "string", "enum": ["full", "incremental"]},
                "apply": {"type": "boolean"}, "idem_key": {"type": "string"},
                "trace_id": {"type": "string"}},
                "required": ["mode", "apply", "idem_key", "trace_id"],
                "additionalProperties": False})
    api.add("find", h_find, doc="поиск узлов по FTS (read)", read=True,
            params={"type": "object", "properties": {
                "query": {"type": "string"},
                "kind": {"type": "string", "enum": ["symbol", "contract", "column", "skill", "all"]},
                "limit": {"type": "integer"}},
                "required": ["query"], "additionalProperties": False})
    api.add("graph", h_graph, doc="граф вызовов символа (read)", read=True,
            params={"type": "object", "properties": {
                "symbol": {"type": "string"},
                "direction": {"type": "string", "enum": ["callers", "callees"]},
                "depth": {"type": "integer"}},
                "required": ["symbol"], "additionalProperties": False})
    api.add("schema", h_schema, doc="контракт команд (JSON Schema)", read=True, params=EMPTY)
    api.add("ping", h_ping, doc="проба живости", read=True, params=EMPTY)
    return api


if __name__ == "__main__":
    api = build_api()
    api.start()
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        api.stop()
        print("stopped: %s" % api.name)
