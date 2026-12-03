# -*- coding: utf-8 -*-
# R3 WEB AUTH
"""Shared token/admin checks and secure JSON headers for thin web routers."""

import json as _json

import users


def token(handler):
    return users.token_info(handler.headers.get("X-Token") or "")


def admin(handler):
    prof = token(handler)
    if not prof or not users.is_admin(prof.get("login") or ""):
        return None
    return prof


def client(handler, body):
    u = users.token_info((body or {}).get("token") or handler.headers.get("X-Token") or "")
    return u["login"] if u else None


def security_headers(handler):
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self' 'unsafe-inline'")
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.send_header("X-Frame-Options", "DENY")
    handler.send_header("Referrer-Policy", "no-referrer")
    handler.send_header("Cache-Control", "no-store")


def json_response(handler, data, code=200):
    b = _json.dumps(data, ensure_ascii=False).encode()
    handler.send_response(code)
    security_headers(handler)
    handler.send_header("Content-Length", str(len(b)))
    handler.end_headers()
    handler.wfile.write(b)
    return True


json = json_response
