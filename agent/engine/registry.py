# -*- coding: utf-8 -*-
# R2 ENGINE REGISTRY
"""Strict tool contract and registry data layer.

Registry owns contract data only. It does not execute tools and must not be
imported by `tools_registry` through a back-reference from blocks.
"""

import importlib
import threading
from dataclasses import dataclass, field
from pathlib import Path

from core import log

KINDS = ("check", "report", "act", "read", "admin", "other")

KIND_BY_BLOCK = {
    "diagnostic_tools": "check", "scanner_tools": "check", "study_tools": "check",
    "similar_tools": "check", "behavior_tools": "check",
    "map_tools": "report", "timeline_tools": "report", "predict_tools": "report",
    "pdf_tools": "read", "db_tools": "read", "plm_reader_tools": "read",
    "knowledge_tools": "read", "passport_tools": "read", "memory_tools": "read",
    "memory_facts_tools": "read", "trail_tools": "read", "spec_tools": "read",
    "help_tools": "read", "graph_tools": "read", "web_tools": "read",
    "nightly_tools": "read",
    "git_tools": "admin", "fleet_tools": "admin", "users_tools": "admin",
    "role_tools": "admin", "settings_tools": "admin", "sync_tools": "admin",
    "backup_tools": "admin", "purge_tools": "admin", "prog_tools": "admin",
    "learn_tools": "admin",
    "copy_tools": "act", "rename_tools": "act", "file_hand_tools": "act",
    "draft_tools": "act", "chat_tools": "act",
    "find_tools": "act", "creo_tools": "act", "creo_ops_tools": "act",
    "vision_tools": "act", "vision_audit": "act",
}

GROUP_BY_BLOCK = {
    "diagnostic_tools": "диагностика", "scanner_tools": "диагностика",
    "study_tools": "диагностика",
    "creo_tools": "Creo", "creo_ops_tools": "Creo",
    "pdf_tools": "PDF", "db_tools": "БД", "plm_reader_tools": "PLM",
    "git_tools": "флот", "fleet_tools": "флот", "sync_tools": "флот",
}

CREO_BLOCKS = {"creo_tools", "creo_ops_tools"}


@dataclass
class ToolSpec:
    name: str
    desc: str = ""
    args: dict = field(default_factory=dict)
    kind: str = "other"
    group: str = "общее"
    needs_creo: bool = False
    handler: object = None
    block: str = ""
    source: str = ""
    approval: bool = False
    timeout: int = 0

    @classmethod
    def from_dict(cls, d, block=""):
        kind, group, needs_creo, source = REGISTRY.meta(d, block)
        args = d.get("args") or d.get("params") or {}
        return cls(
            name=str(d.get("name") or ""),
            desc=str(d.get("desc") or ""),
            args=args,
            kind=kind,
            group=group,
            needs_creo=bool(needs_creo),
            handler=d.get("fn"),
            block=str(block or d.get("source") or ""),
            source=str(source or block or ""),
            approval=bool(d.get("approval")),
            timeout=int(d.get("timeout") or 0),
        )


class Registry:
    def __init__(self):
        self.TOOLS = []
        self.BLOCKS = []
        self._EMPTY = []
        self._MODULES = {}
        self._BY_NAME = {}

    def load_all(self):
        self.TOOLS[:] = []
        self.BLOCKS[:] = []
        self._MODULES.clear()
        self._EMPTY.clear()
        here = Path(__file__).resolve().parent.parent
        for p in sorted(here.glob("*_tools.py")):
            name = p.stem
            try:
                m = importlib.import_module(name)
                block_tools = getattr(m, "TOOLS", [])
                if block_tools:
                    self.TOOLS.extend(block_tools)
                self.BLOCKS.append(name)
                self._MODULES[name] = m
                if not block_tools:
                    self._EMPTY.append(name)
                log("реестр: блок <%s> подключён автоматически, инструментов: %d" % (name, len(block_tools)))
            except Exception as e:
                log("реестр: блок <%s> НЕ загружен: %s" % (name, e))

    def add_block(self, name, tools, module=None):
        if tools:
            self.TOOLS.extend(tools)
        self.BLOCKS.append(name)
        if module is not None:
            self._MODULES[name] = module
        if not tools:
            self._EMPTY.append(name)

    def late_fill(self):
        late = []
        for name in self._EMPTY:
            m = self._MODULES.get(name)
            got = list(getattr(m, "TOOLS", []) or [])
            if got:
                self.TOOLS.extend(got)
                late.append("%s(+%d)" % (name, len(got)))
        if late:
            log("реестр: блоки добраны после импорта (циклический импорт): %s" % ", ".join(late))
        return late

    def meta(self, t, block=None):
        b = block or ""
        kind = (t.get("kind") or KIND_BY_BLOCK.get(b) or "other").strip().lower()
        return (
            kind if kind in KINDS else "other",
            (t.get("group") or GROUP_BY_BLOCK.get(b) or b.replace("_tools", "") or "общее"),
            bool(t.get("needs_creo", b in CREO_BLOCKS)),
            t.get("source") or b,
        )

    def meta_of(self, name):
        return self._BY_NAME.get(name, ("other", "", False, ""))

    def iter_tools(self, kind=None, group=None):
        for b in self.BLOCKS:
            for t in getattr(self._MODULES.get(b, object), "TOOLS", []):
                k, g, nc, src = self.meta(t, b)
                self._BY_NAME[t["name"]] = (k, g, nc, src or b)
                if kind and k != kind:
                    continue
                if group and g != group:
                    continue
                yield k, g, t

    def card(self, kind=None, group=None):
        items = list(self.iter_tools(kind, group))
        lines = ["КАРТА ИНСТРУМЕНТОВ (всего %d%s%s)" % (
            len(items),
            "; kind=%s" % kind if kind else "",
            "; group=%s" % group if group else ""), ""]
        by_kind, by_group = {}, {}
        for k, g, t in items:
            by_kind.setdefault(k, []).append(t["name"])
            by_group.setdefault(g, []).append(t["name"])
        lines.append("— ПО ТИПУ (kind) —")
        for k in KINDS:
            if k in by_kind:
                lines.append("  %-7s %3d : %s" % (k, len(by_kind[k]), ", ".join(sorted(by_kind[k]))))
        lines.append("— ПО ПРЕДМЕТУ (group) —")
        for g in sorted(by_group):
            lines.append("  %-12s %3d : %s" % (g, len(by_group[g]), ", ".join(sorted(by_group[g]))))
        if kind or group:
            lines.append("— ПОЛНЫЕ ОПИСАНИЯ —")
            for k, g, t in items:
                ps = ", ".join((t.get("params") or t.get("args") or {}).keys())
                lines.append("- %s(%s) [%s/%s] — %s" % (t["name"], ps, k, g, t.get("desc") or ""))
        return "\n".join(lines)

    def get(self, name):
        for t in self.TOOLS:
            if t["name"] == name:
                return t
        return None

    def spec(self, name):
        t = self.get(name)
        return ToolSpec.from_dict(t, t.get("source") or "") if t else None


REGISTRY = Registry()
