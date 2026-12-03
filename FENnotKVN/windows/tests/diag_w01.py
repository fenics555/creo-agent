import json
import ssl
import sys
import time
import urllib.request
from pathlib import Path

TOOL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOL))
import fennotkvn_win as f

prof = next(p for p in json.loads((TOOL / "strategies.json").read_text(encoding="utf-8"))["profiles"] if p["id"] == "W01")
proc = f.launch(prof, f.SOCKS_PORT)
for wait in (4, 2):
    time.sleep(wait)
    for host in (f.CTRL_HOST, f.CTRL_HOST2):
        try:
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            req = urllib.request.Request("https://" + host, headers={"User-Agent": "fennotkvn"})
            with urllib.request.urlopen(req, timeout=5, context=ctx) as r:
                print(host, "OK", r.status, "after wait", wait)
        except Exception as e:
            print(host, "ERR", repr(e), "after wait", wait)
proc.terminate()
proc.wait()
print("terminated, code", proc.returncode)
