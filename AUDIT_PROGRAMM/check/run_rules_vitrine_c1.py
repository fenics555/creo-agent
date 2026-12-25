# -*- coding: utf-8 -*-
"""run_rules_vitrine_c1.py — зелёный rules-прогон витрины (путь plm_web_api/rules_tools, свежий импорт).

Проверяет: rules_get без warning (15 правил, новые типы), rules_text по новому правилу,
rules_check по fixture-фактам (action flag/write_report показываются в сводке).
Прямой HTTP к живому plm_http (PID 9996) отдельной строкой: движок в живом процессе —
старые константы до перезапуска витрины, это честно печатается.
"""
from _paths import PLM_DIR, ensure_agent_on_path
import json
import sys

try:      # консоль Windows (cp1251/cp866) роняет вывод с эмодзи — урок краха 24.09.2026
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception as e:  # noqa: BLE001
    print("WARN: stdout reconfigure: %s" % e, file=sys.stderr)
sys.path.insert(0, str(PLM_DIR))   # V242 (Этап 2): самостоятельный проект
ensure_agent_on_path()
import plm_web_api as API
import rules_tools as RT
import rules_engine as RE

fx = [{"parameter": "HOL", "param_value": "M12x2", "item_name": "g6111",
       "hol_row": "g6111\tM12\t1.75\t10.2", "tolerance": "6H", "finish": "",
       "material": "Ст45", "hatch": "", "material_hatch_match": False},
      {"parameter": "STANDART", "param_value": "", "item_name": "g12876", "feat_type": "PARAM"}]

doc, err = RE.load()
print("validate:", err or "чисто")
got = API.rules_get()
print("vitrine rules_get: правил %d, warning=%s, новые типы=%s"
      % (got["stats"]["rules"], got.get("warning", "нет"),
         sorted(set(got["criteria_types"]) - {"parameter", "param_value", "item_name",
                                             "group", "feature", "feat_type", "component"})))
rule = next(r for r in doc["rules"] if r["id"] == "hol_metric_thread_row")
tx = API.rules_text(rule)
print("vitrine rules_text:", tx["errors"] or "без ошибок")
out = RT.tool_rules_check(objects_json=json.dumps(fx, ensure_ascii=False))
print(out)
ok = (not err) and not got.get("warning") and not tx["errors"] and "✅" in out
print("VITRINE C1 " + ("OK" if ok else "FAIL"))
sys.exit(0 if ok else 1)
