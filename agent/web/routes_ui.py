# -*- coding: utf-8 -*-
"""web/routes_ui.py — пользовательские настройки витрины 8765 (Этап 4).

GET  /api/ui/settings  — текущие настройки витрины + эффективная глубина логов PLM;
POST /api/ui/settings  — частичное сохранение (merge). Пишет `agent/data/ui_settings.json`
(UTF-8 без BOM) и, если задан `log_retention_days`, дублирует его в настройки проекта
`plm_reader/settings/settings.json` (ключ читает `plm_logger.retention_days()`).

Поля:
  start_screen: river | flower | overview (по умолчанию river)
  river_hours: глубина истории Реки, часы (0 = всё время)
  river_limit: сколько событий держать (20..1000)
  refresh_sec: частота автообновления, сек (1..120)
  stream_mode: sse | polling
  log_retention_days: глубина хранения логов PLM Reader, дней (1..365, по умолчанию 7)
"""
import json
import os

from web import auth

_AGENT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # .../agent
_TOOLS = os.path.dirname(_AGENT)
STORE = os.path.join(_AGENT, "data", "ui_settings.json")
PLM_SETTINGS = os.path.join(_TOOLS, "plm_reader", "settings", "settings.json")

DEFAULTS = {
    "start_screen": "river",
    "river_hours": 72,
    "river_limit": 200,
    "refresh_sec": 5,
    "stream_mode": "sse",
    "log_retention_days": 7,
}
_SCREENS = ("river", "flower", "overview")
_STREAMS = ("sse", "polling")


def _load_file(path, default):
    try:
        with open(path, encoding="utf-8-sig") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else dict(default)
    except Exception:
        return dict(default)


def _write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:  # UTF-8 без BOM
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def _clamp_int(v, lo, hi, dflt):
    try:
        return max(lo, min(hi, int(v)))
    except Exception:
        return dflt


def load_settings():
    d = dict(DEFAULTS)
    d.update(_load_file(STORE, DEFAULTS))
    if d.get("start_screen") not in _SCREENS:
        d["start_screen"] = DEFAULTS["start_screen"]
    if d.get("stream_mode") not in _STREAMS:
        d["stream_mode"] = DEFAULTS["stream_mode"]
    d["river_hours"] = _clamp_int(d.get("river_hours"), 0, 8760, DEFAULTS["river_hours"])
    d["river_limit"] = _clamp_int(d.get("river_limit"), 20, 1000, DEFAULTS["river_limit"])
    d["refresh_sec"] = _clamp_int(d.get("refresh_sec"), 1, 120, DEFAULTS["refresh_sec"])
    d["log_retention_days"] = _clamp_int(d.get("log_retention_days"), 1, 365, DEFAULTS["log_retention_days"])
    return d


def _effective_retention(ui):
    # источник истины для логов PLM — его settings.json, если ключ задан; иначе ui/дефолт
    plm = _load_file(PLM_SETTINGS, {})
    try:
        if plm.get("log_retention_days"):
            return int(plm["log_retention_days"])
    except Exception:
        pass
    return int(ui.get("log_retention_days") or DEFAULTS["log_retention_days"])


def save_settings(partial):
    cur = dict(DEFAULTS)
    cur.update(_load_file(STORE, DEFAULTS))
    changed = []
    for k in ("start_screen", "river_hours", "river_limit", "refresh_sec",
              "stream_mode", "log_retention_days"):
        if k in partial and partial[k] is not None:
            cur[k] = partial[k]
            changed.append(k)
    # нормализация применится в load_settings; здесь пишем нормализованное
    norm = load_settings()
    norm.update({k: cur[k] for k in changed})
    norm["start_screen"] = norm["start_screen"] if norm["start_screen"] in _SCREENS else DEFAULTS["start_screen"]
    norm["stream_mode"] = norm["stream_mode"] if norm["stream_mode"] in _STREAMS else DEFAULTS["stream_mode"]
    norm["river_hours"] = _clamp_int(norm.get("river_hours"), 0, 8760, DEFAULTS["river_hours"])
    norm["river_limit"] = _clamp_int(norm.get("river_limit"), 20, 1000, DEFAULTS["river_limit"])
    norm["refresh_sec"] = _clamp_int(norm.get("refresh_sec"), 1, 120, DEFAULTS["refresh_sec"])
    norm["log_retention_days"] = _clamp_int(norm.get("log_retention_days"), 1, 365, DEFAULTS["log_retention_days"])
    _write_json(STORE, norm)
    # глубина логов PLM Reader — в его собственные настройки (ключ читает plm_logger)
    if "log_retention_days" in changed:
        plm = _load_file(PLM_SETTINGS, {})
        plm["log_retention_days"] = norm["log_retention_days"]
        try:
            _write_json(PLM_SETTINGS, plm)
        except Exception:
            pass
    return norm


def _settings_payload():
    ui = load_settings()
    return {"ok": True, "settings": ui, "defaults": DEFAULTS,
            "retention_days": _effective_retention(ui)}


def handle_get(handler, p, qs):
    if p == "/api/ui/settings":
        return auth.json_response(handler, _settings_payload())
    return False


def handle_post(handler, p, b):
    if p != "/api/ui/settings":
        return False
    data = b if isinstance(b, dict) else {}
    try:
        norm = save_settings(data)
    except Exception as e:
        return auth.json_response(handler, {"ok": False, "error": "сохранение: %s" % e}, 500)
    return auth.json_response(handler, {"ok": True, "settings": norm,
                                        "retention_days": _effective_retention(norm)})
