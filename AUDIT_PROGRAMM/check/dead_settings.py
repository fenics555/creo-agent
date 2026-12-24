# -*- coding: utf-8 -*-
r"""dead_settings.py — DEPRECATED-обёртка: мёртвые настройки.

Единственный дом логики — `audit_settings.py` (AST-чтение, динамические ключи, config.json).
Команда сохранена для совместимости: `python check\dead_settings.py`.
RC: 2 — реестр пуст/не читается; 1 — есть мёртвые; 0 — мёртвых нет.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import audit_settings as _A  # noqa: E402


if __name__ == "__main__":
    sys.exit(_A.main(only_dead=True))
