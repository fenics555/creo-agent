# -*- coding: utf-8 -*-
"""test_rules_c1.py — C1: новые CRITERIA_TYPES + действия flag/write_report.

Тесты на диске: validate + check_rule по пяти новым типам, perform (flags + запись отчёта),
facts_from_hol на fixture-файле (TAB). Пишет только во урну. Тест-файл по .clinerules §0.
"""
from _paths import AGENT_DIR, CHECK_DIR, URN_DIR
import sys

try:      # консоль Windows (cp1251/cp866) роняет вывод с эмодзи — урок краха 24.09.2026
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception as e:  # noqa: BLE001
    print("WARN: stdout reconfigure: %s" % e, file=sys.stderr)

HERE = AGENT_DIR
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(CHECK_DIR.parent / "scan" / "hol_check"))   # facts.facts_from_hol: import hol_check
import rules_engine as R
import facts as FT

URN = URN_DIR / "test_rules_c1"
fail = []

def t(name, cond, evidence=""):
    print("%s %s %s" % ("OK " if cond else "FAIL", name, evidence))
    if not cond:
        fail.append(name)

doc, err = R.load()
t("validate file", not err, err or "")
s = R.stats(doc)
t("15 rules", s["rules"] == 15, "правил %d" % s["rules"])
new_types = {"hol_row", "tolerance", "finish", "param_required", "material_hatch_match"}
t("types in CRITERIA_TYPES", new_types <= set(R.CRITERIA_TYPES), str(R.CRITERIA_TYPES))
t("flag/write_report in ACTION_TYPES", {"flag", "write_report"} <= set(R.ACTION_TYPES), str(R.ACTION_TYPES))

# новые типы проходят validate, реальный файл — без ошибок
d1 = {"schema": 1, "rules": [{"id": "x", "label": "l",
      "criteria": [{"type": "hol_row", "op": "contains", "value": "M12"}],
      "action": {"type": "flag", "value": "v"}}]}
t("validate new type", not R.validate(d1), str(R.validate(d1)))
d2 = {"schema": 1, "rules": [{"id": "y", "label": "l",
      "criteria": [{"type": "item_name", "op": "equal", "value": "a"}],
      "action": {"type": "bad", "value": "v"}}]}
t("validate bad action caught", any("действие" in e for e in R.validate(d2)), str(R.validate(d2)))

# пять новых типов на фактах
f1 = {"parameter": "HOL", "param_value": "M12x2", "item_name": "g6111",
      "hol_row": "g6111\tM12\t1.75\t10.2", "tolerance": "6H", "finish": "",
      "material": "Ст45", "hatch": "", "material_hatch_match": False}
r1 = {"id": "r1", "label": "l", "criteria": [{"type": "hol_row", "op": "contains", "value": "M12"}],
      "action": {"type": "flag", "value": "v"}}
ok, det = R.check_rule(r1, f1)
t("hol_row", ok, "; ".join(det))
r2 = {"id": "r2", "label": "l", "criteria": [{"type": "tolerance", "op": "regexp_match", "value": "(?i)(H\\d{1,2}|\\d{1,2}H|ISO \\d{1,2})"}],
      "action": {"type": "write_report", "value": "v"}}
ok, det = R.check_rule(r2, f1)
t("tolerance", ok, "; ".join(det))
r3 = {"id": "r3", "label": "l", "criteria": [{"type": "finish", "op": "bool", "value": "0"}],
      "action": {"type": "flag", "value": "v"}}
ok, det = R.check_rule(r3, f1)
t("finish bool0", ok, "; ".join(det))
r4 = {"id": "r4", "label": "l", "criteria": [{"type": "param_required", "op": "bool", "value": "0"}],
      "action": {"type": "flag", "value": "v"}}
ok, det = R.check_rule(r4, {"parameter": "STANDART", "param_value": ""})
t("param_required bool0", ok, "; ".join(det))
ok2, _ = R.check_rule(r4, {"parameter": "STANDART", "param_value": "ГОСТ 11074-93"})
t("param_required bool1 не срабатывает на пустом", not ok2, "")
r5 = {"id": "r5", "label": "l", "criteria": [{"type": "material_hatch_match", "op": "bool", "value": "0"}],
      "action": {"type": "write_report", "value": "v"}}
ok, det = R.check_rule(r5, f1)
t("material_hatch_match", ok, "; ".join(det))
ok3, det = R.check_rule(r5, {"item_name": "x"})
t("material_hatch_match без поля молчит", not ok3, "; ".join(det))

# perform: flags + запись отчёта во урну
rep = URN / "test_rules_c1_report.txt"
if rep.exists():
    rep.unlink()
res = R.perform(doc, [f1, {"parameter": "STANDART", "param_value": "", "item_name": "g12876"}],
                report_path=str(rep))
t("perform flags", len(res["flags"]) >= 2, "flags=%d" % len(res["flags"]))
t("perform report written", rep.exists() and rep.read_text(encoding="utf-8").strip(), str(rep))

# facts_from_hol на fixture (TAB)
hol = URN / "test_rules_c1_fixture.hol"
hol.write_text("ГОСТ 6111-80\nKONICH 60\nTHREAD_DATA\nFASTENER_ID\tTHREAD\tPITCH\nM12x2\tM12\t1.75\n", encoding="utf-8")
facts, info = FT.facts_from_hol(hol)
t("facts_from_hol rows", info.get("rows") == 1, str(info))
t("hol_row field", facts and facts[0]["hol_row"].startswith("M12x2"), str(facts[0]["hol_row"]))
fz, iz = FT.collect("", hol_path=hol)
t("collect via hol", iz.get("rows") == 1 and fz and fz[0]["parameter"] == "HOL", str(iz))

print("TEST C1 " + ("OK" if not fail else "FAIL: " + ", ".join(fail)))
sys.exit(0 if not fail else 1)
