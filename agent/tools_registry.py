# -*- coding: utf-8 -*-
# R2 TOOLS REGISTRY FACADE
"""Compatibility facade over engine/registry and engine/bus.

Public names and return contracts remain 1:1 for tests, http_handlers and blocks.
"""

from engine import bus
from engine.registry import KINDS, KIND_BY_BLOCK, GROUP_BY_BLOCK, CREO_BLOCKS, REGISTRY, ToolSpec

TOOLS = REGISTRY.TOOLS
BLOCKS = REGISTRY.BLOCKS
_EMPTY = REGISTRY._EMPTY
_MODULES = REGISTRY._MODULES
_BY_NAME = REGISTRY._BY_NAME


def load_all():
    return REGISTRY.load_all()


def late_fill():
    return REGISTRY.late_fill()


def meta(t, block=None):
    return REGISTRY.meta(t, block)


def meta_of(name):
    return REGISTRY.meta_of(name)


def iter_tools(kind=None, group=None):
    for item in REGISTRY.iter_tools(kind, group):
        yield item


def card(kind=None, group=None):
    return REGISTRY.card(kind, group)


def get(name):
    return REGISTRY.get(name)


def spec(name):
    return REGISTRY.spec(name)


def execute(name, args, client=None, role_check=None, cancel_check=None, timeout=None, approval_check=None):
    return bus.execute_string(
        name,
        args,
        client=client,
        role_check=role_check,
        cancel_check=cancel_check,
        timeout=timeout,
        approval_check=approval_check,
    )


def describe():
    out = []
    for t in TOOLS:
        ps = ", ".join((t.get("params") or t.get("args") or {}).keys()) if (t.get("params") or t.get("args")) else ""
        d = (t.get("desc") or "").strip()
        if len(d) > 45:
            d = d[:43].rstrip(" ,.;:-") + "…"
        out.append("- %s(%s) — %s%s" % (t["name"], ps, d, " [СОГЛАСОВАНИЕ]" if t.get("approval") else ""))
    return "\n".join(out)


load_all()

import vision_audit
REGISTRY.add_block("vision_audit", vision_audit.TOOLS, vision_audit)
