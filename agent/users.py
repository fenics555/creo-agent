# -*- coding: utf-8 -*-
r"""АГЕНТ v12 — users.py: профили, пароли, роли."""
import json, secrets, hashlib, time, os
from pathlib import Path
from core import log

UFILE = Path(r"D:\AI\tools\agent\data\users.json")
TOKENS = {}
ROLES = ["Инженер", "CREO-Программист", "Программист", "Технолог", "Оператор 1С", "Руководитель", "Администратор"]

def _load():
    if not UFILE.exists():
        UFILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = UFILE.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"users": []}, f, ensure_ascii=False, indent=2)
        os.replace(tmp, UFILE)
    text = UFILE.read_text(encoding="utf-8", errors="replace")
    try:
        d = json.loads(text)
    except Exception as e:
        ts = time.strftime("%Y%m%d_%H%M%S")
        dst = UFILE.with_name(UFILE.name + ".corrupt_" + ts)
        dst.write_text(text, encoding="utf-8")
        log("users: БИТЫЙ JSON, копия сохранена: %s" % dst)
        raise ValueError("users.json повреждён, копия: %s" % dst) from e
    if not isinstance(d, dict) or not isinstance(d.get("users"), list):
        raise ValueError("users.json имеет неверную форму (не dict/users-list)")
    return d

def _save(d):
    tmp = UFILE.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
    os.replace(tmp, UFILE)

def _hash(pw, salt):
    return hashlib.pbkdf2_hmac("sha256", (pw or "").encode("utf-8"), salt.encode("utf-8"), 120000).hex()

def _find(d, login):
    for u in d["users"]:
        if u.get("login") == login: return u
    return None

def add_user(login, pw, role="Инженер"):
    login = (login or "").strip()
    if not login: return False
    d = _load()
    if _find(d, login): return False
    salt = secrets.token_hex(8)
    d["users"].append({"login": login, "salt": salt, "hash": _hash(pw, salt),
                       "display_name": login, "role": role,
                       "created": time.strftime("%Y-%m-%d %H:%M"), "last_seen": ""})
    _save(d); log("user add: %s role=%s" % (login, role))
    return True

def check_login(login, pw):
    d = _load(); u = _find(d, login)
    if not u or _hash(pw, u.get("salt", "")) != u.get("hash"): return None
    u["last_seen"] = time.strftime("%Y-%m-%dT%H:%M")
    token = secrets.token_urlsafe(24)
    TOKENS[token] = {"login": login, "ts": time.time()}
    _save(d)
    return {"ok": True, "token": token, "login": login,
            "display_name": u.get("display_name", login), "role": u.get("role", "Инженер")}

TOKEN_TTL = 24 * 3600  # аудит 66c P9/I1: токен живёт сутки

def token_info(token):
    t = TOKENS.get(token)
    if not t:
        return None
    if time.time() - t.get("ts", 0) > TOKEN_TTL:
        TOKENS.pop(token, None)
        return None
    return t

def list_users():
    return [{"login": u["login"], "display_name": u.get("display_name", u["login"]),
             "role": u.get("role", "Инженер"), "created": u.get("created", ""),
             "last_seen": u.get("last_seen", "")} for u in _load()["users"]]

def get_profile(login):
    u = _find(_load(), login)
    if not u: return None
    return {"login": u["login"], "display_name": u.get("display_name", u["login"]), "role": u.get("role", "Инженер")}

def update_display_name(login, new_name):
    new_name = (new_name or "").strip()
    if not new_name or len(new_name) > 40: return False, "имя пустое или слишком длинное"
    d = _load(); u = _find(d, login)
    if not u: return False, "пользователь не найден"
    u["display_name"] = new_name; _save(d); log("user rename: %s -> %s" % (login, new_name))
    return True, new_name

def change_password(login, old_pw, new_pw):
    if len(new_pw or "") < 4: return False, "пароль слишком короткий"
    d = _load(); u = _find(d, login)
    if not u: return False, "пользователь не найден"
    if _hash(old_pw, u.get("salt", "")) != u.get("hash"): return False, "неверный старый пароль"
    u["salt"] = secrets.token_hex(8); u["hash"] = _hash(new_pw, u["salt"])
    _save(d); log("user password change: %s" % login)
    return True, "пароль изменён"

def admin_set_role(login, role):
    if role not in ROLES: return False, "неизвестная роль"
    d = _load(); u = _find(d, login)
    if not u: return False, "пользователь не найден"
    u["role"] = role; _save(d); log("user role: %s -> %s" % (login, role))
    return True, role

def admin_reset_password(login, new_pw):
    if len(new_pw or "") < 4: return False, "пароль слишком короткий"
    d = _load(); u = _find(d, login)
    if not u: return False, "пользователь не найден"
    u["salt"] = secrets.token_hex(8); u["hash"] = _hash(new_pw, u["salt"])
    _save(d); log("admin password reset: %s" % login)
    return True, "пароль сброшен"

def is_admin(login_or_dict):
    if isinstance(login_or_dict, dict):
        login = login_or_dict.get("login")
    else:
        login = login_or_dict
    u = _find(_load(), login)
    return bool(u) and u.get("role") == "Администратор"

def can_manage_users(login):
    u = _find(_load(), login)
    return bool(u) and u.get("role") in ("Администратор", "Руководитель")

def ensure_admin():
    """Аудит 66c P8/H1: дефолтного admin/admin больше нет. Пустой users.json ->
    админ создаётся из data\\secrets.json (М4); secrets недоступен -> админа нет,
    лог и стоп-состояние, а не дверь с дефолтным ключом."""
    if _find(_load(), "admin"):
        return
    try:
        s = json.loads((UFILE.parent / "secrets.json").read_text(encoding="utf-8"))
        pw = s.get("admin_pw") or s.get("admin_password") or ""
        if pw:
            add_user("admin", pw, role="Администратор")
        else:
            log("admin не создан: в secrets.json нет admin_pw")
    except Exception:
        log("admin не создан: secrets.json недоступен")

ensure_admin()


# # == ROLE PERMS ==
def _perms_db():
    import core
    c = core.db()
    c.execute("CREATE TABLE IF NOT EXISTS role_deny(role TEXT, tool TEXT, UNIQUE(role, tool))")
    c.commit()
    return c

def role_denied(role, tool):
    try:
        c = _perms_db()
        r = c.execute("SELECT 1 FROM role_deny WHERE role=? AND tool=?", (role or "", tool or "")).fetchone()
        c.close(); return bool(r)
    except Exception:
        return False

def role_deny_set(role, tool, deny):
    c = _perms_db()
    if deny: c.execute("INSERT OR IGNORE INTO role_deny(role, tool) VALUES(?,?)", (role, tool))
    else: c.execute("DELETE FROM role_deny WHERE role=? AND tool=?", (role, tool))
    c.commit(); c.close()

def role_deny_list(role):
    c = _perms_db()
    r = [x[0] for x in c.execute("SELECT tool FROM role_deny WHERE role=?", (role or "",))]
    c.close(); return r


# ==== ДЕФОЛТНАЯ ПОЛИТИКА РОЛЕЙ (слово владельца 23.11.2026) ====
# «Админские инструменты — только админу; настройки поведения ИИ и выбора модели — тоже».
# Политика живёт в БД (role_deny), но здесь зафиксирован дефолт: после чистой установки
# или пересоздания data он применяется сам (версия растёт — правки владельца не затираются).
ROLE_POLICY_VERSION = 1
ADMIN_ONLY_TOOLS = [
    "user_add", "user_role", "users_list", "role_tools_set",
    "settings_set",
    "prog_run", "prog_export",
    "backup_housekeeping", "purge_execute",
    "fleet_pull", "fleet_commit", "fleet_push", "fleet_sync",
    "git_commit", "git_push", "git_pull",
    "nightly_run", "index_run", "scan_run", "model_rules",
]
NON_ADMIN_ROLES = ["Инженер", "CREO-Программист", "Программист", "Технолог",
                   "Оператор 1С", "Руководитель"]


def ensure_role_policy():
    """Применить дефолтную политику, если её версия в БД меньше текущей. Идемпотентно."""
    try:
        c = _perms_db()
        c.execute("CREATE TABLE IF NOT EXISTS role_policy(ver INTEGER)")
        row = c.execute("SELECT ver FROM role_policy").fetchone()
        ver = int(row[0]) if row else 0
        if ver >= ROLE_POLICY_VERSION:
            c.close()
            return ver
        for role in NON_ADMIN_ROLES:
            for tool in ADMIN_ONLY_TOOLS:
                c.execute("INSERT OR IGNORE INTO role_deny(role, tool) VALUES(?,?)", (role, tool))
        if row:
            c.execute("UPDATE role_policy SET ver=?", (ROLE_POLICY_VERSION,))
        else:
            c.execute("INSERT INTO role_policy(ver) VALUES(?)", (ROLE_POLICY_VERSION,))
        c.commit(); c.close()
        try:
            log("роли: применена дефолтная политика v%d (%d ролей × %d инструментов)"
                % (ROLE_POLICY_VERSION, len(NON_ADMIN_ROLES), len(ADMIN_ONLY_TOOLS)))
        except Exception:
            pass
    except Exception:
        return 0
    return ROLE_POLICY_VERSION


def admin_delete_user(login):
    """Удалить пользователя из users.json (любая форма файла). True, если удалил."""
    import json as _json
    from pathlib import Path as _P
    p = _P(__file__).resolve().parent / "data" / "users.json"
    d = _json.loads(p.read_text(encoding="utf-8"))
    def _hit(x):
        return isinstance(x, dict) and x.get("login") == login
    ch = False
    if isinstance(d, list):
        n = [x for x in d if not _hit(x)]; ch = len(n) != len(d); out = n
    elif isinstance(d, dict) and isinstance(d.get("users"), list):
        n = [x for x in d["users"] if not _hit(x)]; ch = len(n) != len(d["users"]); d["users"] = n; out = d
    elif isinstance(d, dict) and login in d:
        d.pop(login); ch = True; out = d
    else:
        out = d
    if ch:
        tmp = p.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            _json.dump(out, f, ensure_ascii=False, indent=1)
        os.replace(tmp, p)
    return ch
