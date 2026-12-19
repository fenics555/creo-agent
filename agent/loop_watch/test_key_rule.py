import json
import os
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

# Дом чисел — config/key_rule.json session_manager; эта папка только указатель (.clinerules §0.1).
CANON = r"D:\AI\tools\session_manager\config\key_rule.json"
kr = json.load(open(CANON, encoding="utf-8"))
if not kr:
    print("FAIL: canonical key_rule.json не читается")
    sys.exit(1)

exp = {"green_max": 45, "downshift": 78, "handover": 82, "stop": 85, "compress": 88}
fails = 0
for key in ("le_131072", "ge_262144"):
    band = (kr.get("bands") or {}).get(key) or {}
    print("bands %s: %s" % (key, json.dumps(band, ensure_ascii=False)))
    if band != exp:
        print("FAIL bands %s" % key)
        fails += 1
if (json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "key_rule.json"), encoding="utf-8") or {}).get("pointer")):
    print("OK   копия в agent\\loop_watch — указатель, чисел нет")
else:
    print("FAIL: копия содержит дублированные числа (один факт — один дом)")
    fails += 1

print("провалов:", fails)
sys.exit(1 if fails else 0)
