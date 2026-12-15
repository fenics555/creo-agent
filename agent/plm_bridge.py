# -*- coding: utf-8 -*-
r"""plm_bridge.py — тонкий мост Агента к самостоятельному проекту PLM Reader (V242, Этап 2).

План PLAN_PLM_EXTRACT_AND_RIVER_UI (Этап 2): ядро переехало в `D:\AI\tools\plm_reader\`.
В Агенте остаются ТОЛЬКО: мост-прокси на 8767 (plm_nav_api + web/registry) и регистрация
вкладки. Путь — ЕДИНЫЙ: его даёт `plm_home.py` проекта, а не копия в Агенте.

Никакой PLM-логики здесь нет: только резолвер путей + загрузка модулей проекта по явному
файлу (без гонки имён — в доме несколько `engine.py`).
"""
import importlib.util
import json
import os
import sys
from pathlib import Path

AGENT_DIR = Path(__file__).resolve().parent
TOOLS_DIR = AGENT_DIR.parent
HOME = Path(os.environ.get("PLM_READER_HOME") or (TOOLS_DIR / "plm_reader"))


def _load(name, path=None):
    """Загрузить модуль проекта по явному пути (не через sys.modules-гонку имён)."""
    p = Path(path or (HOME / (name + ".py")))
    if not p.is_file():
        return None
    spec = importlib.util.spec_from_file_location("plm_bridge_" + name, str(p))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_home = _load("plm_home")
if _home:
    HOME = Path(_home.HOME)
    DB_DIR = Path(_home.DB_DIR)
    DB_PATH = Path(_home.DB_FILE)
    UI_DIR = Path(_home.UI_HOME)
else:
    DB_DIR = HOME / "db"
    DB_PATH = DB_DIR / "plm_reader.db"
    UI_DIR = HOME / "ui" / "plm"


def module(name):
    """Модуль проекта по имени (creo_read, plm_logger, engine, plm_home...)."""
    return _load(name)


def program_dir():
    """Папка программы — единый источник: data/programs.json (cwd), иначе резолвер дома."""
    pj = AGENT_DIR / "data" / "programs.json"
    try:
        for p in json.loads(pj.read_text(encoding="utf-8-sig")):
            if p.get("id") == "plm_reader":
                cwd = str(p.get("cwd") or "")
                return (AGENT_DIR / cwd).resolve() if cwd else HOME
    except Exception:                                # noqa: BLE001
        pass
    return HOME


def emit(op, ok=True, detail="", ms=0, level=None, sublayer="bridge_api"):
    """Одна строка журнала проекта (подслой моста Агента). Молча, если проекта нет."""
    mod = module("plm_logger")
    if mod is None:
        return None
    return mod.emit(sublayer, level or ("ERROR" if not ok else "ACTION"), op, ms, ok, detail)


if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))
