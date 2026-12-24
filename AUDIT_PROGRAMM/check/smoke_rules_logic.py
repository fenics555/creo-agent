# -*- coding: utf-8 -*-
"""smoke_rules_logic.py — AND/OR в rules_engine.check_rule."""
import sys
from _paths import AGENT_DIR, PROBA_DIR, URN_DIR, TMP_LOG_DIR, AI_ROOT, PLM_DIR, ensure_agent_on_path
from pathlib import Path
HERE = AGENT_DIR
sys.path.insert(0, str(HERE))
import rules_engine as R

obj = {"item_name": "PIN", "param_value": "A", "parameter": "P1"}
base = {"id": "t", "label": "test", "target": {"kind": "item_name", "name": "PIN"},
        "criteria": [
            {"type": "param_value", "op": "equal", "value": "A"},
            {"type": "parameter", "op": "equal", "value": "NOPE"},
        ]}
ok_and, _ = R.check_rule(dict(base, logic="and"), obj)
ok_or, _ = R.check_rule(dict(base, logic="or"), obj)
print("AND", ok_and, "OR", ok_or)
if ok_and or not ok_or:
    raise SystemExit("SMOKE FAIL")
print("SMOKE OK")
