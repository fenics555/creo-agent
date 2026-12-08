# -*- coding: utf-8 -*-
# R3 WEB HEALTH
"""Единый обработчик /health контракта панели (CR-001, К-4, Этап 2).

Уровень auth-контракта: token. Старый путь /api/health — алиас к единому
обработчику через реестр. Уровень гейта был спорный (token vs admin): решение
ожидает приёмки владельцем (§1.9) — не-админ-клиенты на /api/health раньше
получали «нужен админ-токен». Ответ-ошибка сохраняется кодом 200, как в
evidence Этапа 1.
"""
from web import auth
import settings

_PORTS = {"ollama": 11434, "creoson": 8080, "router": 11510}


def handle(handler):
    if not auth.token(handler):
        return auth.json_response(handler, {"error": "no token"})
    from agent_sched import _wd_port
    d = {"ok": True, "cmd": "health", "agent": True, "version": settings.AGENT_VERSION}
    for name, port in _PORTS.items():
        d[name] = _wd_port(port)
    if hasattr(handler, "_watchdog_card"):
        d["watchdog"] = handler._watchdog_card()
    return auth.json_response(handler, d)
