# -*- coding: utf-8 -*-
r"""test_loop_watch_stress.py — автотест сторожа дома (loop_watch): петля, зависание, архив, авто-эстафета.

Назначение: проверить срабатывание сторожа на синтетической базе и песочнице — строка
КРАХ в INBOX, stale tool, заготовка Cline, авто-эстафета.
Проверяемый контур: loop_watch (STALL_SEC, разбор сессий Cline, Kilo DB, AUTOHANDOVER, DRY_RUN).
Команда запуска: python dev\test_loop_watch_stress.py
Изоляция: песочница PROBA\stress (самоочистка на старте, идемпотентность); боевые INBOX.md,
эстафеты и Kilo DB не трогались; DRY_RUN включён.
"""
# Комплексный автотест сторожа (изоляция PROBA, боевой INBOX не трогается).
import sys, os, json, time, sqlite3, shutil
from _paths import AGENT_DIR, PROBA_DIR, URN_DIR, TMP_LOG_DIR, AI_ROOT, PLM_DIR, ensure_agent_on_path
sys.path.insert(0, str(AGENT_DIR / "loop_watch"))
import loop_watch as lw
P = str(PROBA_DIR / "stress")
# Самоочистка изолированного каталога перед прогоном (REVIVE 08.12.2026): тест идемпотентен.
if os.path.exists(P):
    shutil.rmtree(P)
os.makedirs(P, exist_ok=True)
lw.INBOX = os.path.join(P, "inbox.txt")
lw.HANDOVER_LOG = os.path.join(P, "handover_log.json")
lw.HANDOVER_DIR = P
lw.DRY_RUN = True
lw.AUTOHANDOVER = True
lw.KILO_DB = os.path.join(P, "kilo_test.db")
lw.SESS = os.path.join(P, "cline_sessions")
os.makedirs(lw.SESS, exist_ok=True)
json.dump({"actModeOpenAiModelInfo": {"contextWindow": 1048576}}, open(os.path.join(P, "globalState.json"), "w", encoding="utf-8"))
open(os.path.join(P, "ESTAFETA_STRESS.md"), "w", encoding="utf-8").write("АВТОСТАРТ: ТЕСТ-ПРОМПТ-СТРЕСС\n")
now = int(time.time() * 1000)

con = sqlite3.connect(lw.KILO_DB)
con.execute("CREATE TABLE IF NOT EXISTS session (id TEXT PRIMARY KEY, parent_id TEXT, title TEXT, directory TEXT, time_updated INTEGER, time_archived INTEGER)")
con.execute("CREATE TABLE IF NOT EXISTS part (id INTEGER PRIMARY KEY, message_id TEXT, session_id TEXT, data TEXT)")
def sf(sid, inp, cr):
    con.execute("INSERT INTO part (message_id, session_id, data) VALUES (?,?,?)", ("m", sid, json.dumps({"type": "step-finish", "tokens": {"input": inp, "cache": {"read": cr}}, "limit": {"context": 262144}})))
def toolp(sid, name, inp):
    con.execute("INSERT INTO part (message_id, session_id, data) VALUES (?,?,?)", ("m", sid, json.dumps({"type": "tool", "tool": name, "state": {"input": inp}})))
def errp(sid, name, inp, msg):
    con.execute("INSERT INTO part (message_id, session_id, data) VALUES (?,?,?)",
                ("m", sid, json.dumps({"type": "tool", "tool": name,
                                       "state": {"status": "error", "input": inp, "error": msg}})))
def txtp(sid, text):
    con.execute("INSERT INTO part (message_id, session_id, data) VALUES (?,?,?)",
                ("m", sid, json.dumps({"type": "text", "text": text})))
def reasonp(sid, why):
    con.execute("INSERT INTO part (message_id, session_id, data) VALUES (?,?,?)",
                ("m", sid, json.dumps({"type": "step-finish", "reason": why,
                                       "tokens": {"input": 10, "cache": {"read": 0}},
                                       "limit": {"context": 262144}})))
rows = [("r72", None, "TEST72", "PROBA", now, None),
        ("r85", None, "TEST85", "PROBA", now, None),
        ("rloop", None, "TESTLOOP", "PROBA", now, None),
        ("rtext", None, "TESTTEXT", "PROBA", now, None),
        ("rabort", None, "TESTABORT", "PROBA", now, None),
        ("subloop", "r85", "3x одинаковые tool", "PROBA", now - (lw.STALL_SEC + 60) * 1000, None),
        ("subhang", "r72", "stale tool без step-finish", "PROBA", now - (lw.STALL_SEC + 60) * 1000, None),
        ("subdone", "r72", "завершён", "PROBA", now - (lw.STALL_SEC + 60) * 1000, None)]
for r in rows:
    con.execute("INSERT INTO session VALUES (?,?,?,?,?,?)", r)
sf("r72", 90000, 98744)
sf("r85", 122823, 100000)
for i in range(3):
    toolp("subloop", "read", "same.json")
sf("subdone", 100, 0)
toolp("subhang", "read", "x.json")
# 09.12.2026: петли ГЛАВНОЙ Kilo-сессии (новый контур kilo_loop).
sf("rloop", 10, 0)
for _ in range(2):
    errp("rloop", "read", {"filePath": "same.json"}, "File not found: same.json")
sf("rtext", 10, 0)
for _ in range(3):
    txtp("rtext", "Повторяющийся текст ответа агента, петля")
sf("rabort", 10, 0)
reasonp("rabort", "aborted")
con.commit()

# Cline-заготовки: s72 — через api_conversation_history.json (факт: его нет в живых — путь теста),
# s85 — через messages.json (живой факт).
for name, recs, prompt in [("s72", [{"role": "assistant", "metrics": {"inputTokens": 754996}}], "СТРЕСС72"),
                           ("s85", [{"role": "assistant", "metrics": {"inputTokens": 891291}}], "СТРЕСС85")]:
    d = os.path.join(lw.SESS, name)
    os.makedirs(d, exist_ok=True)
    json.dump({"prompt": prompt}, open(os.path.join(d, name + ".json"), "w", encoding="utf-8"))
    json.dump({"messages": recs}, open(os.path.join(d, name + ".messages.json"), "w", encoding="utf-8"))
json.dump([{"role": "assistant", "metrics": {"inputTokens": 754996}}], open(os.path.join(lw.SESS, "s72", "api_conversation_history.json"), "w", encoding="utf-8"))

last = {"state": {}}
lw.kilo_pass(last)
inbox = open(lw.INBOX, encoding="utf-8").read()
checks = [
    ("Kilo 72 downshift", "71%" in inbox or "72%" in inbox),
    ("Kilo 85 СТОП", "85%" in inbox and "СТОП" in inbox),
    ("Kilo petlya subagent", "3x одинаковые tool" in inbox),
    ("Kilo hang subagent", "subhang" in inbox or "stale tool" in inbox),
    ("Завершённый НЕ спамит", "subdone" not in inbox),
    ("Kilo АВТОСТАРТ", "ESTAFETA_STRESS.md" in inbox),
    ("Kilo главный tool-loop", "ПЕТЛЯ KILO" in inbox and "tool-loop" in inbox and "TESTLOOP" in inbox),
    ("Kilo главный text-loop", "text-loop" in inbox and "TESTTEXT" in inbox),
    ("Kilo главный aborted", "aborted" in inbox and "TESTABORT" in inbox),
]
lw.SESSION_ID = "s72"
lw.cline_window(last)
lw.SESSION_ID = "s85"
lw.cline_window(last)
inbox = open(lw.INBOX, encoding="utf-8").read()
checks += [("Cline 72 downshift", "72%" in inbox and "Cline" in inbox),
           ("Cline 85 СТОП", "85%" in inbox and "Cline" in inbox and "СТРЕСС85" in inbox)]
lw.kilo_pass(last)
lw.cline_window(last)  # повтор: дедуп state
inbox2 = open(lw.INBOX, encoding="utf-8").read()
checks += [("Дедуп state (повтор молчит)", inbox2 == inbox)]
lw.kilo_pass(last)
lw.cline_window(last)
inbox3 = open(lw.INBOX, encoding="utf-8").read()
e = inbox3.count("[ЭСТАФЕТА]")
checks += [("Дедup дубля АВТОСТАРТ (ровно 2 строки)", e == 2),
           ("find_launcher отвечает (None без CLI — норма)", lw.find_launcher() in (None, None) or lw.find_launcher()[0] is not None)]
for name, ok in checks:
    print(("PASS " if ok else "FAIL ") + name)
print("launcher:", lw.find_launcher())
print("handover log keys:", sorted(json.load(open(lw.HANDOVER_LOG, encoding="utf-8")).keys()))
# Идемпотентность: при PASS тест сам чистит temp; при FAIL песочница остаётся как evidence.
_all_ok = all(ok for _, ok in checks)
if _all_ok:
    shutil.rmtree(P, ignore_errors=True)
else:
    print("песочница оставлена (FAIL): %s" % P)
sys.exit(0 if _all_ok else 1)
