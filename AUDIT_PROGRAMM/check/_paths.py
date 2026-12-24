# -*- coding: utf-8 -*-
"""_paths.py — единый модуль корней для чекеров AUDIT_PROGRAMM\\check (без литералов D:\\AI\\...).

Все корни вычисляются от расположения файла: check -> AUDIT_PROGRAMM -> tools -> AI.
Использование:
    from _paths import AGENT_DIR, PROBA_DIR, URN_DIR, ensure_agent_on_path
"""
from pathlib import Path
import sys

CHECK_DIR = Path(__file__).resolve().parent          # ...\AUDIT_PROGRAMM\check
TOOLS_DIR = CHECK_DIR.parents[1]                     # D:\AI\tools
AI_ROOT = TOOLS_DIR.parent                           # D:\AI
AGENT_DIR = TOOLS_DIR / "agent"
PLM_DIR = TOOLS_DIR / "plm_reader"
REPO_DIR = AI_ROOT / "repo"
TMP_DIR = AI_ROOT / "tmp"
TMP_LOG_DIR = TMP_DIR / "log"
URN_DIR = TMP_LOG_DIR / "urn"
PROBA_DIR = AI_ROOT / "PROBA"


def ensure_agent_on_path() -> Path:
    """Добавить AGENT_DIR в sys.path (без дублей) и вернуть его."""
    p = str(AGENT_DIR)
    if p not in sys.path:
        sys.path.insert(0, p)
    return AGENT_DIR
