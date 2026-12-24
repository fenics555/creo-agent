"""Ротация токена моста steklosfera33.ru (регламент: после любой передачи файлов наружу и планово).

Порядок: бэкап → новый токен в локальном сниппете → push сниппета СТАРЫМ токеном → новый токен в конфиге →
проверка сайта пультом. При сбое — откат. Токен в журнал/вывод НЕ пишется.
usage: python site_token_rotate.py [--dry-run]
"""
import json, os, re, sys, time, hashlib, urllib.request, datetime, secrets, shutil

BASE = r"Z:\PTC\Каталоги (сборки, деталировка...)\000_АВТОМАТИЗАЦИЯ"
CFG = os.path.join(BASE, "site_bridge_config.json")
SNIP = os.path.join(BASE, "WP_СНИППЕТ_API_МОСТ.php")
API_ID = 9
API_NAME = "WP_СНИППЕТ_API_МОСТ"
PULT = "http://127.0.0.1:8770"
LOG = r"D:\AI\tmp\log\security\token_rotate.log"
TS = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")


def log(msg):
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    line = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S ") + msg
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")
    print(line, flush=True)


def post_json(site, path, payload, token, timeout=90):
    req = urllib.request.Request(site.rstrip("/") + path, data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json", "X-Steklo-Token": token})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, dict(r.headers), r.read()


def push_snippet(site, token, text, name, pid):
    sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
    payload = {"snippet": name, "snippet_id": pid, "content": text, "sha256": sha, "create": False}
    last = None
    for path in ("/wp-admin/admin-post.php?action=steklo3d_push_player", "/?steklo3d_api=push_player"):
        try:
            st, hdrs, body = post_json(site, path, payload, token)
        except Exception as e:
            last = {"ok": False, "error": "http " + str(e)}
            continue
        if "json" not in (hdrs.get("Content-Type") or "").lower():
            last = {"ok": False, "error": "not json %s" % st}
            continue
        try:
            j = json.loads(body.decode("utf-8"))
        except Exception:
            last = {"ok": False, "error": "bad json %s" % st}
            continue
        if j.get("ok") and (j.get("sha256_after") or "").lower() == sha:
            return {"ok": True, "id": j.get("id"), "route": path}
        return {"ok": False, "error": j.get("error") or "sha mismatch", "detail": j.get("detail", ""), "route": path}
    return last or {"ok": False, "error": "no route"}


def pult_site_ok():
    try:
        with urllib.request.urlopen(PULT + "/api/status", timeout=60) as r:
            j = json.loads(r.read().decode("utf-8"))
        site = j.get("site") or {}
        return bool(site.get("ok")), site
    except Exception as e:
        return False, {"error": str(e)}


def main():
    dry = "--dry-run" in sys.argv
    cfg = json.load(open(CFG, encoding="utf-8"))
    tf = cfg.get("token_file") or ""
    tf = os.path.join(BASE, tf) if not os.path.isabs(tf) else tf
    old = open(tf, encoding="utf-8").read().strip() if tf and os.path.isfile(tf) else cfg.get("token", "")
    site = cfg["site_url"]
    text = open(SNIP, encoding="utf-8").read()
    m = re.search(r"define\('STEKLO3D_SYNC_TOKEN',\s*'([^']+)'\)", text)
    if not m:
        log("СТОП: в сниппете не найден constant токена")
        return 2
    new = secrets.token_hex(16)
    if dry:
        log("DRY: токен найден, ротация возможна (значения не выводятся)")
        return 0
    shutil.copy2(CFG, CFG + ".bak_" + TS)
    shutil.copy2(SNIP, SNIP + ".bak_" + TS)
    text2 = text[:m.start(1)] + new + text[m.end(1):]
    open(SNIP, "w", encoding="utf-8", newline="").write(text2)
    log("сниппет обновлён локально (бэкап .bak_%s)" % TS)
    res = push_snippet(site, old, text2, API_NAME, API_ID)
    if not res.get("ok"):
        open(SNIP, "w", encoding="utf-8", newline="").write(text)
        log("ОТКАТ: push не удался (%s) — сниппет восстановлен" % res.get("error"))
        return 1
    log("push ok id=%s route=%s" % (res.get("id"), res.get("route")))
    if not (tf and os.path.isdir(os.path.dirname(tf))):
        log("СТОП: не найден token_file в конфиге")
        return 1
    shutil.copy2(tf, tf + ".bak_" + TS)
    tmp = tf + ".tmp"
    open(tmp, "w", encoding="utf-8").write(new)
    os.replace(tmp, tf)
    log("файл токена обновлён (бэкап .bak_%s)" % TS)
    ok, st = pult_site_ok()
    if not ok:
        # откат: вернуть старый токен на сайт новым, затем конфиг
        back = push_snippet(site, new, text, API_NAME, API_ID)
        tmp = tf + ".tmp"
        open(tmp, "w", encoding="utf-8").write(old)
        os.replace(tmp, tf)
        open(SNIP, "w", encoding="utf-8", newline="").write(text)
        log("ОТКАТ: сайт не подтвердил новый токен (%s); push_back=%s" % (st.get("error"), back.get("error")))
        return 1
    log("ПРОВЕРКА: сайт ok, версия wp=%s" % st.get("wp"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
