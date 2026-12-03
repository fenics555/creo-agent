import json
import sys
import time
import urllib.request
import ssl
from pathlib import Path

TOOL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOL))
import fennotkvn_win as f

prof = next(p for p in json.loads((TOOL / "strategies.json").read_text(encoding="utf-8"))["profiles"] if p["id"] == "W01")
a = f.launch(prof, f.SOCKS_PORT)
time.sleep(2)
print("engine A", a.pid, "alive:", a.poll() is None)
a.terminate()
a.wait()
print("A terminated, code", a.returncode, "waited 0s")
b = f.launch(prof, f.SOCKS_PORT)
time.sleep(4)
print("engine B", b.pid, "alive:", b.poll() is None)
for host in (f.CTRL_HOST, f.CTRL_HOST2):
    try:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        req = urllib.request.Request("https://" + host, headers={"User-Agent": "fennotkvn"})
        with urllib.request.urlopen(req, timeout=5, context=ctx) as r:
            print(host, "OK", r.status)
    except urllib.error.HTTPError as e:
        print(host, "HTTP", e.code)
    except Exception as e:
        print(host, "ERR", repr(e))
b.terminate()
b.wait()
print("B terminated, code", b.returncode)
