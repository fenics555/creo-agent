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

_PORTS = {"ollama": 11434, "creoson": 8080}


def _router_port():
    """Порт роутера — из единого источника настройки `llm_url`, константы нет."""
    try:
        return int(str(settings.get("llm_url") or "").split("//", 1)[1].split("/")[0].split(":")[1])
    except (IndexError, ValueError):
        return 11510


def handle(handler):
    if not auth.token(handler):
        # П1.5: честный статус — 401, а не 200 с error.
        return auth.json_response(handler, {"error": "no token"}, 401)
    from agent_sched import _wd_port
    d = {"ok": True, "cmd": "health", "agent": True, "version": settings.AGENT_VERSION}
    for name, port in _PORTS.items():
        d[name] = _wd_port(port)
    d["router"] = _wd_port(_router_port())
    if hasattr(handler, "_watchdog_card"):
        d["watchdog"] = handler._watchdog_card()
    return auth.json_response(handler, d)
