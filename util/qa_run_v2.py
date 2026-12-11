# -*- coding: utf-8 -*-
"""QA regression runner for CREO-AGENT. Stdlib only."""
import urllib.request, json, re, time, os, datetime, subprocess, sys, socket
CREATE = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # Python\SKILL_python_hidden_run.md §3

# П0.6: BASE из ENV; секретов в коде нет — ENV QA_LOGIN/QA_PW или data\secrets.json.
BASE = os.environ.get("QA_BASE", "http://127.0.0.1:8765")
TOKEN = None
LOG_FILE = r"D:\AI\tools\agent_log_%s.txt" % re.sub(r"[^A-Za-z0-9]", "", socket.gethostname()).lower()


def _secret(key):
    env = os.environ.get("QA_" + key.split("_", 1)[-1].upper())
    if env:
        return env
    try:
        sp = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "secrets.json")
        return json.load(open(sp, encoding="utf-8")).get(key) or ""
    except Exception:
        return ""


def post(path, data):
    req = urllib.request.Request(
        BASE + path,
        json.dumps(data).encode("utf-8"),
        {"Content-Type": "application/json", "X-Token": TOKEN or ""},
    )
    r = urllib.request.urlopen(req, timeout=180)
    return json.loads(r.read().decode("utf-8"))


def login():
    global TOKEN
    l, p = _secret("qa_login"), _secret("qa_pw")
    if not l or not p:
        raise SystemExit("qa_v2: нет кредитов — ENV QA_LOGIN/QA_PW или secrets.json (П0.6)")
    r = post("/login", {"login": l, "pw": p})
    if r.get("ok"):
        TOKEN = r.get("token")
        return TOKEN
    post("/register", {"login": l, "pw": p})
    r = post("/login", {"login": l, "pw": p})
    TOKEN = r.get("token")
    return TOKEN


def ask(q, mode=1):
    return post("/ask", {"token": TOKEN, "q": q, "mode": mode})


def extract_tools(log_lines):
    tools = []
    for l in log_lines:
        m = re.match(r"^\s*([A-Za-z0-9_]+)\(", l)
        if m:
            tools.append(m.group(1))
    return list(dict.fromkeys(tools))


def lat_ratio(text):
    if not text:
        return 0.0
    cleaned = re.sub(r"[A-Za-z]:\\[^ ]+|/[^ ]+|[A-Za-z0-9_-]+\.(?:prt|asm|drw|step)", "", text)
    letters = [c for c in cleaned if c.isalpha()]
    latin = [c for c in letters if c.isascii()]
    return len(latin) / len(letters) if letters else 0.0


def is_pid_running(pid):
    try:
        check = subprocess.run(["tasklist", "/FI", f"PID eq {pid}"], capture_output=True, text=True,
                               creationflags=CREATE)
        return str(pid) in check.stdout
    except Exception:
        return False
