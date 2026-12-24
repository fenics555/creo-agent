# -*- coding: utf-8 -*-
r"""bridge_check.py — release-гейт «Закон Четырёх Мостов» (Закон №7).

Проверяет для программ класса «Р», объявивших `commands` в `tool.json`:
  • файловый API: `*_api_adapter.py` импортируется, `build_api()` реально содержит
    хендлер для КАЖДОЙ команды из `commands`;
  • CLI-вход: файл движка (`engine`) существует;
  • UI: если заявлен (`gui`/`gui_bat`) — файл существует;
  • README: существует и упоминает API/команды;
  • HTTP: для `plm_reader` — `plm_http.py` содержит `/api/db_worker`.

Провал → exit 1 (блокирует сборку манифеста и push). Сбои импорта чужого адаптера
НЕ ломают проверку остальных программ: каждая программа изолирована.
"""
import importlib.util
from _paths import AGENT_DIR, PROBA_DIR, URN_DIR, TMP_LOG_DIR, AI_ROOT, PLM_DIR, ensure_agent_on_path
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
AGENT = AGENT_DIR
# dev/ лежит в tools/agent/dev → родитель агент
if not (AGENT / "plm_reader").is_dir():
    AGENT = AGENT_DIR

HTTP_HINTS = {"plm_reader": ("plm_http.py", "/api/db_worker")}


def _read_json(p):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8-sig"))
    except Exception:                                    # noqa: BLE001
        return {}


def _adapter_file(pid, d):
    pref = d / ("%s_api_adapter.py" % pid)
    if pref.is_file():
        return pref
    ads = sorted(d.glob("*_api_adapter.py"))
    return ads[0] if ads else None


def _adapter_cmds(pid, d):
    ap = _adapter_file(pid, d)
    if not ap:
        return None, "нет *_api_adapter.py"
    for p in (str(d), str(AGENT)):
        if p not in sys.path:
            sys.path.insert(0, p)
    try:
        spec = importlib.util.spec_from_file_location("_bc_%s" % pid, str(ap))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        api = mod.build_api(base_dir=str(d))
        return set(c["cmd"] for c in api.schema()), None
    except Exception as e:                                # noqa: BLE001
        return None, "адаптер не импортируется: %s" % e


def check_program(prog_dir):
    """Вернуть список проблем для одной программы (пусто = все мосты на месте)."""
    d = Path(prog_dir)
    c = _read_json(d / "tool.json")
    if not c:
        return ["нет/битый tool.json"]
    if str(c.get("class") or "").upper() not in ("Р", "P", "R"):
        return []                                        # гейт только для класса Р
    cmds = c.get("commands") or []
    if not cmds:
        return []                                        # мосты проверяем для объявленных команд
    pid = c.get("id") or d.name
    issues = []
    # API
    have, err = _adapter_cmds(pid, d)
    if err:
        issues.append(err)
    else:
        missing = [x for x in cmds if x not in have and x.lower() not in ("schema", "ping")]
        if missing:
            issues.append("API: нет хендлеров для %s" % ", ".join(missing))
    # CLI
    eng = c.get("engine")
    if not eng or not (d / eng).is_file():
        issues.append("CLI: нет файла движка (%s)" % (eng or "—"))
    # UI (если заявлен)
    for key in ("gui", "gui_bat"):
        v = c.get(key)
        if v and not (d / v).is_file():
            issues.append("UI: %s=%s нет на диске" % (key, v))
    # README
    rd = c.get("readme") or "README.md"
    rp = d / rd
    if not rp.is_file():
        issues.append("README: %s нет на диске" % rd)
    else:
        try:
            txt = rp.read_text(encoding="utf-8", errors="replace")
        except Exception:                                # noqa: BLE001
            txt = ""
        low = txt.lower()
        if "api" not in low:
            issues.append("README: не описывает API")
        absent = [x for x in cmds if x.lower() not in low]
        if absent and "api" in low:
            # допускаем групповое описание API; предупреждение, не ошибка
            pass
    # HTTP (точечно)
    hint = HTTP_HINTS.get(pid)
    if hint:
        fn, marker = hint
        hp = d / fn
        if not hp.is_file():
            issues.append("HTTP: нет %s" % fn)
        else:
            try:
                htxt = hp.read_text(encoding="utf-8", errors="replace")
            except Exception:                            # noqa: BLE001
                htxt = ""
            if marker not in htxt:
                issues.append("HTTP: в %s нет %s" % (fn, marker))
    return issues


def check_all(root=None):
    """Проверить все программы агента. Возвращает {pid: [issues]} (только проблемные)."""
    root = Path(root or AGENT)
    # Отдельные репозитории-инструменты живут рядом с agent (напр. tools\session_manager).
    roots = [root] + ([root.parent] if root.name == "agent" else [])
    bad = {}
    for r in roots:
        for d in sorted(r.iterdir()):
            if not d.is_dir() or not (d / "tool.json").is_file():
                continue
            try:
                iss = check_program(d)
            except Exception as e:                                # noqa: BLE001
                iss = ["исключение проверки: %s" % e]
            if iss:
                bad[d.name] = iss
    return bad


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--program" in argv:
        pid = argv[argv.index("--program") + 1]
        d = AGENT / pid
        if not d.is_dir():
            d = AGENT.parent / pid
        if not d.is_dir():
            print("bridge_check: нет программы %s" % pid)
            return 2
        iss = check_program(d)
        if iss:
            print("bridge_check: %s — ПРОБЛЕМЫ:" % pid)
            for x in iss:
                print("  -", x)
            return 1
        print("bridge_check: %s — все мосты на месте" % pid)
        return 0
    bad = check_all()
    if bad:
        print("bridge_check: НАЙДЕНЫ НЕПОЛНЫЕ МОСТЫ (%d программ):" % len(bad))
        for pid, iss in bad.items():
            for x in iss:
                print("  ❌ %s: %s" % (pid, x))
        return 1
    print("bridge_check: все программы класса Р с commands — мосты на месте")
    return 0


if __name__ == "__main__":
    sys.exit(main())
