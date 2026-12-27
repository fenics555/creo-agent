# -*- coding: utf-8 -*-
"""_paths.py — единый модуль корней для чекеров AUDIT_PROGRAMM\\check (без литералов D:\\AI\\...).

Все корни вычисляются от расположения файла: check -> AUDIT_PROGRAMM -> tools -> AI.
Использование:
    from _paths import AGENT_DIR, PROBA_DIR, URN_DIR, ensure_agent_on_path
"""
from pathlib import Path
import ast
import re
import sys

CHECK_DIR = Path(__file__).resolve().parent          # ...\AUDIT_PROGRAMM\check
TOOLS_DIR = CHECK_DIR.parents[1]                     # D:\AI\tools
AI_ROOT = TOOLS_DIR.parent                           # D:\AI
AGENT_DIR = TOOLS_DIR / "agent"
# Сторож петель: новый дом AUDIT_PROGRAMM\watchdog\loop_watch (если уже переехал),
# иначе текущий tools\agent\loop_watch. Импорт теста — через этот путь, не литерал.
LOOP_WATCH_DIR = (TOOLS_DIR / "AUDIT_PROGRAMM" / "watchdog" / "loop_watch")
if not LOOP_WATCH_DIR.is_dir():
    LOOP_WATCH_DIR = AGENT_DIR / "loop_watch"
PLM_DIR = TOOLS_DIR / "plm_reader"
REPO_DIR = AI_ROOT / "repo"
TMP_DIR = AI_ROOT / "tmp"
TMP_LOG_DIR = TMP_DIR / "log"
URN_DIR = TMP_LOG_DIR / "urn"
SKILLS_CHECK_DIR = TMP_LOG_DIR / "reports" / "skills_check"  # пакет skills_check в reports (culture_check §1); единый источник пути
PROBA_DIR = AI_ROOT / "PROBA"


def ensure_agent_on_path() -> Path:
    """Добавить AGENT_DIR в sys.path (без дублей) и вернуть его."""
    p = str(AGENT_DIR)
    if p not in sys.path:
        sys.path.insert(0, p)
    return AGENT_DIR


def fix_stdio() -> None:
    """UTF-8 для stdout/stderr: не падать в cp1251/cp866-консоли при ручном запуске."""
    for _stream in ("stdout", "stderr"):
        try:
            getattr(sys, _stream).reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, OSError):
            return


ZONES = ("vendor", "temp", "archive", "tests", "dev", "prod")

# Общие константы проверок (единый дом; ранее дублировались в чекерах).
LOG_NAMES = {"emit", "log", "_warn", "_err", "warning", "error", "print",
             "exception", "critical"}
SECRET_RX = re.compile(
    r"(Bearer\s+[A-Za-z0-9._~+/=-]{8,}"
    r"|(?:api[_-]?key|apikey|access_token|token|password|passwd|secret|key)"
    r"\s*[:=]\s*(?!\*\*\*)[^\s\"',;}]{4,})", re.I)

# PLM sublayer-журналы (`*\\layers\\*.jsonl`): канон SUBLAYERS из plm_reader\plm_logger.py
# через AST, иначе дефолт. Единый дом SUBL_RX (ранее локально в log_compliance.py).
DEF_SUBL = ("db", "scanner", "worker", "bridge_api", "bridge_cli", "bridge_http",
            "ui", "scheduler", "updater")


def _plm_sublayers() -> set:
    p = PLM_DIR / "plm_logger.py"
    try:
        tree = ast.parse(p.read_text(encoding="utf-8"))
    except (OSError, SyntaxError):
        return set(DEF_SUBL)
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            t = node.targets[0]
            if isinstance(t, ast.Name) and t.id == "SUBLAYERS":
                try:
                    v = ast.literal_eval(node.value)
                except (ValueError, TypeError):
                    break
                if isinstance(v, (set, frozenset, list, tuple)) and v:
                    return set(v)
                break
    return set(DEF_SUBL)


_SUBL_RX = None


def get_subl_rx():
    """Ленивый кэш SUBL_RX: AST-разбор plm_logger.py — только при первом вызове.

    Импорт `_paths` больше не парсит plm_logger.py (нужен лишь log_compliance.py);
    повторные вызовы возвращают закэшированный regex.
    """
    global _SUBL_RX
    if _SUBL_RX is None:
        subl = _plm_sublayers()
        _SUBL_RX = re.compile(r"^(%s)\.jsonl$"
                              % "|".join(re.escape(x) for x in sorted(subl)))
    return _SUBL_RX


def classify_path(path) -> str:
    """Зона пути: vendor / temp / archive / tests / dev / prod (не уверен -> prod)."""
    try:
        parts = [p.lower() for p in Path(str(path)).parts]
    except Exception:                                        # noqa: BLE001
        return "prod"
    name = parts[-1] if parts else ""
    if any(p in ("__pycache__", "node_modules", ".venv", "venv", "site-packages") for p in parts):
        return "vendor"
    if any(p in ("proba", "tmp", "urn", ".pytest_cache") for p in parts):
        return "temp"
    if any(p in ("_disabled", "_legacy", "_trash") or p.startswith("backup") for p in parts):
        return "archive"
    if any(p in ("tests", "test") for p in parts) or name.startswith(("test_", "verify_")):
        return "tests"
    if "audit_programm" in parts:
        return "dev"
    for i in range(len(parts) - 2):
        if parts[i] == "tools" and parts[i + 1] == "agent" and parts[i + 2] == "dev":
            return "dev"
    if name.startswith("diag") or name in ("plan_run_tools.py", "tool_contract.py", "self_diag.py"):
        return "dev"
    return "prod"
