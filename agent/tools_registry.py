# -*- coding: utf-8 -*-
# R2 TOOLS REGISTRY FACADE
"""Compatibility facade over engine/registry and engine/bus.

Public names and return contracts remain 1:1 for tests, http_handlers and blocks.
"""

from engine import bus
from engine.registry import KINDS, KIND_BY_BLOCK, GROUP_BY_BLOCK, CREO_BLOCKS, REGISTRY, ToolSpec
import tool_contract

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


def resolve(name):
    """Единый accessor реестра: имя -> блок исполнения ИЛИ контракт программы.

    Описания программ живут только в tool.json (tool_contract), исполняемые блоки —
    в engine REGISTRY. Вызывающий код не должен искать дважды: здесь одна точка."""
    t = REGISTRY.get(name)
    if t:
        return {"name": name, "source": "block", "tool": t}
    c, err = tool_contract.contract(name)
    if c:
        return {"name": name, "source": "contract", "contract": c, "error": err}
    return None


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


def _param_names(params):
    """Имена параметров инструмента: JSON Schema (type=object + properties) или legacy dict param→hint."""
    if not isinstance(params, dict):
        return {}
    if params.get("type") == "object" and "properties" in params:
        props = params.get("properties")
        return props if isinstance(props, dict) else {}
    return params


def describe():
    out = []
    for t in TOOLS:
        ps = ", ".join(_param_names(t.get("params") or t.get("args")).keys())
        d = (t.get("desc") or "").strip()
        if len(d) > 45:
            d = d[:43].rstrip(" ,.;:-") + "…"
        out.append("- %s(%s) — %s%s" % (t["name"], ps, d, " [СОГЛАСОВАНИЕ]" if t.get("approval") else ""))
    return "\n".join(out)


load_all()

import vision_audit
REGISTRY.add_block("vision_audit", vision_audit.TOOLS, vision_audit)
