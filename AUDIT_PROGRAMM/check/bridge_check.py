# -*- coding: utf-8 -*-
r"""bridge_check.py — release-гейт «Закон Четырёх Мостов» (Закон №7).

Проверяет для программ классов «Р» и «Ж», объявивших `commands` в `tool.json`:
  • файловый API: `*_api_adapter.py` импортируется, `build_api()` реально содержит
    хендлер для КАЖДОЙ команды из `commands`;
  • CLI-вход: файл движка (`engine`) существует;
  • UI: если заявлен (`gui`/`gui_bat`) — файл существует;
  • README: существует и упоминает API/команды;
  • HTTP: если в `tool.json` объявлено поле `http` (`{"file": ..., "marker": ...}`) —
    указанный файл существует и содержит маркер.
  • Класс Ж: сверка `commands` (объекты `{name,...}`) ↔ `schema()` по именам — parity как у Р;
    затем `idem_key` и атомарная запись (`tmp + os.replace`) в `*_api.py` (advisory WARN: [IDEM_TODO]);
    операции с картой `self._idem` вне `with self._lock:` (advisory WARN: [IDEM_LOCK], RC=0).

Провал → exit 1 (блокирует сборку манифеста и push). Сбои импорта чужого адаптера
НЕ ломают проверку остальных программ: каждая программа изолирована.
"""
import argparse
import ast
import json
import re
import subprocess
import sys
import time
from pathlib import Path

from _paths import AGENT_DIR, ensure_agent_on_path, fix_stdio

fix_stdio()

AGENT = AGENT_DIR
try:
    ensure_agent_on_path()
    import tool_contract  # noqa: E402 — sys.path пополнен перед импортом (единый резолвер find_dir)
except ImportError as e:
    sys.stderr.write("bridge_check: tool_contract недоступен: %s\n" % e)
    tool_contract = None                  # fallback прежний: AGENT/pid, AGENT.parent/pid
_ADAPTER_TIMEOUT = 10


def _json_no_dups(pairs):
    """object_pairs_hook: повтор ключа в одном объекте JSON -> ValueError (дубль не проскакивает)."""
    seen, dups = set(), []
    for k, _v in pairs:
        if k in seen and k not in dups:
            dups.append(k)
        seen.add(k)
    if dups:
        raise ValueError("повторяющиеся ключи JSON: %s" % ", ".join(dups))
    return dict(pairs)


def _read_json_checked(p):
    """(данные, ошибка): ошибка — битый JSON или дубли ключей в одном объекте."""
    try:
        return json.loads(Path(p).read_text(encoding="utf-8-sig"),
                          object_pairs_hook=_json_no_dups), None
    except Exception as e:                               # noqa: BLE001
        return {}, str(e)


def _norm_name(c):
    """Имя команды из записи tool.json или schema(): dict → name/cmd, иначе str(c)."""
    if isinstance(c, dict):
        return str(c.get("name") or c.get("cmd") or "")
    return str(c)


def _cmd_names(cmds):
    """Множество имён команд tool.json: объекты commands → name/cmd, строки как есть; прочее — пропустить."""
    names = set()
    for c in cmds or []:
        n = _norm_name(c)
        if n:
            names.add(n)
    return names


def _adapter_file(pid, d):
    pref = d / ("%s_api_adapter.py" % pid)
    if pref.is_file():
        return pref
    ads = sorted(d.glob("*_api_adapter.py"))
    return ads[0] if ads else None


def _adapter_cmds(pid, d):
    """Schema адаптера в отдельном процессе: чужий импорт не трогает sys.path родителя."""
    ap = _adapter_file(pid, d)
    if not ap:
        return None, "нет *_api_adapter.py"
    code = ("import json, sys\n"
            "d = %r\n"
            "for p in (d, %r):\n"
            "    if p not in sys.path:\n"
            "        sys.path.insert(0, p)\n"
            "try:\n"
            "    m = __import__(%r)\n"
            "    print('@@SCHEMA@@' + json.dumps(list(m.build_api(base_dir=d).schema()),"
            " ensure_ascii=False))\n"
            "except Exception as e:\n"
            "    print('@@ERR@@' + str(e))\n"
            % (str(d), str(AGENT), ap.stem))
    try:
        proc = subprocess.run([sys.executable, "-X", "utf8", "-c", code],
                              capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=_ADAPTER_TIMEOUT)
    except subprocess.TimeoutExpired:
        return None, "адаптер не импортируется: таймаут %d с" % _ADAPTER_TIMEOUT
    except OSError as e:                                  # noqa: BLE001
        return None, "адаптер не импортируется: %s" % e
    for line in (proc.stdout or "").splitlines():
        if line.startswith("@@SCHEMA@@"):
            try:
                data = json.loads(line[len("@@SCHEMA@@"):])
            except Exception as e:                        # noqa: BLE001
                return None, "адаптер не импортируется: schema() не JSON: %s" % e
            try:
                return {_norm_name(c) for c in data}, None
            except Exception as e:                        # noqa: BLE001
                return None, "адаптер не импортируется: schema() не cmd-записи: %s" % e
        if line.startswith("@@ERR@@"):
            return None, "адаптер не импортируется: %s" % line[len("@@ERR@@"):].strip()
    return None, "адаптер не импортируется: %s" % ((proc.stderr or "").strip()
                                                   or "нет маркера @@SCHEMA@@")


def _api_candidates(d, pid=None, issues=None):
    pid = str(pid or "")
    if not pid:
        data, err = _read_json_checked(d / "tool.json")
        if err and issues is not None:
            issues.append("tool.json не читается: %s" % err)
        pid = str(data.get("id") or "") or d.name
    pref = d / ("%s_api.py" % pid)
    cands = [pref] if pref.is_file() else []
    for p in sorted(d.glob("*_api*.py")):
        if p not in cands:
            cands.append(p)
    return cands


def _has_file_api(p):
    """Файловый API = присваивание self.din / self.dout (AST, не текст)."""
    try:
        tree = ast.parse(Path(p).read_text(encoding="utf-8-sig"))
    except (OSError, SyntaxError):
        return False
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) \
                        and t.value.id == "self" and t.attr in ("din", "dout"):
                    return True
        elif isinstance(node, ast.AnnAssign):
            t = node.target
            if isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) \
                    and t.value.id == "self" and t.attr in ("din", "dout"):
                return True
    return False


def _method_names(tree):
    return {n.name for n in ast.walk(tree)
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}


def _has_const(tree, attr, value):
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for t in node.targets:
                tname = t.attr if isinstance(t, ast.Attribute) else (
                    t.id if isinstance(t, ast.Name) else "")
                if tname == attr and any(isinstance(c, ast.Constant) and c.value == value
                                         for c in ast.walk(node.value)):
                    return True
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            args = node.args.args
            for arg, default in zip(args[len(args) - len(node.args.defaults):],
                                    node.args.defaults):
                if arg.arg == attr and isinstance(default, ast.Constant) and default.value == value:
                    return True
    return False


def _piscar_issues(d, pid=None):
    """Закон Писаря: каркас файлового API чистит in/out сам (SKILL_core_api §2)."""
    api_dir = d / "api"
    has_dirs = (api_dir / "in").is_dir() or (api_dir / "out").is_dir()
    issues = []
    cands = _api_candidates(d, pid, issues)
    triggers = [p for p in cands if _has_file_api(p)]
    if not has_dirs and not triggers:
        return issues
    if not cands:
        issues.append("Писарь: api\\in|out есть, но нет каркаса *_api.py")
        return issues
    target = triggers[0] if triggers else cands[0]
    try:
        tree = ast.parse(target.read_text(encoding="utf-8-sig"))
    except Exception as e:                                # noqa: BLE001
        return ["Писарь: каркас %s не разбирается: %s" % (target.name, e)]
    names = _method_names(tree)
    missing = [f for f in ("_rotate_out", "_purge_stale_in") if f not in names]
    if missing:
        issues.append("Писарь: в %s нет %s" % (target.name, ", ".join(missing)))
    if "_rotate_out" in names and not _has_const(tree, "keep_out", 200):
        issues.append("Писарь: в %s нет keep_out=200" % target.name)
    if "_purge_stale_in" in names and not _has_const(tree, "max_age", 600):
        issues.append("Писарь: в %s нет max_age=600" % target.name)
    return issues


_GENERIC_CMDS = {"status", "ping", "schema", "health"}


_ADAPTER_CACHE = {}


def _adapter_texts(root):
    key = str(root)
    if key not in _ADAPTER_CACHE:
        items = []
        for p in root.rglob("*_api_adapter.py"):
            if "__pycache__" in p.parts:
                continue
            if any(str(x).lower().startswith("backup") for x in p.parts):
                continue
            try:
                items.append((p, p.read_text(encoding="utf-8", errors="replace")))
            except OSError:
                continue
        _ADAPTER_CACHE[key] = items
    return _ADAPTER_CACHE[key]


def _cross_program_adapter(d, cmd, own_adapter, pid):
    """Команду зовёт адаптер ДРУГОЙ программы, знающий этот pid (внешняя зависимость)."""
    lowpid = pid.lower()
    for p, txt in _adapter_texts(d.parent):
        if p == own_adapter:
            continue
        if lowpid not in txt.lower():               # адаптер не про эту программу
            continue
        if ("'%s'" % cmd) in txt or ('"%s"' % cmd) in txt:
            return p.name
    return ""


_VCACHE_RX = re.compile(r"\?v=(V\d+)")


def _version_cache_issues(d):
    """Инвариант: `version.json.version` (V<N>) == маркеры `?v=V<N>` в локальных *.html."""
    vj = d / "version.json"
    if not vj.is_file():
        return []
    data, err = _read_json_checked(vj)
    if err:
        return ["version.json не читается: %s" % err]
    ver = str(data.get("version") or "")
    if not re.fullmatch(r"V\d+", ver):
        return []
    issues = []
    for hp in sorted(d.rglob("*.html")):
        if any(p in ("__pycache__", "backup") or p.startswith("backup") for p in hp.parts):
            continue
        try:
            txt = hp.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for m in sorted(set(_VCACHE_RX.findall(txt))):
            if m != ver:
                try:
                    rel = hp.relative_to(d).as_posix()
                except ValueError:
                    rel = str(hp)
                issues.append("version_cache: %s ?v=%s != version.json %s" % (rel, m, ver))
    return issues


def _self_attr(node, attr):
    return isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) \
        and node.value.id == "self" and node.attr == attr


_IDEM_METHODS = {"get", "pop", "setdefault", "update", "clear", "__contains__"}


def _idem_lock_issues(tree, fname):
    """Класс Ж: операции с картой `self._idem` вне `with self._lock:`.

    Операция: подписка в Load/Store/Del, присваивание `self._idem = ...`,
    вызовы методов get/pop/setdefault/update/clear/__contains__ на `self._idem`.
    Безопасна, если в цепи предков есть `ast.With` с item `self._lock` (или `async with`).
    Advisory WARN (RC=0) — до Волны Ж (6 программ будут исправлены).
    """
    hits = []

    def is_op(node):
        if isinstance(node, ast.Subscript) and _self_attr(node.value, "_idem"):
            return True
        if isinstance(node, ast.Call):
            f = node.func
            if isinstance(f, ast.Attribute) and f.attr in _IDEM_METHODS \
                    and _self_attr(f.value, "_idem"):
                return True
        if isinstance(node, ast.Assign) and any(_self_attr(t, "_idem") for t in node.targets):
            return True
        if isinstance(node, ast.AnnAssign) and _self_attr(node.target, "_idem"):
            return True
        return False

    def walk(node, lock_depth):
        if isinstance(node, (ast.With, ast.AsyncWith)):
            locked = any(_self_attr(it.context_expr, "_lock") for it in node.items)
            inner = lock_depth + (1 if locked else 0)
            for it in node.items:
                walk(it.context_expr, lock_depth)
            for s in node.body:
                walk(s, inner)
            return
        if lock_depth == 0 and is_op(node):
            hits.append(node.lineno)
        for ch in ast.iter_child_nodes(node):
            walk(ch, lock_depth)

    walk(tree, 0)
    return ["WARN: [IDEM_LOCK] %s:%d self._idem без with self._lock" % (fname, ln)
            for ln in sorted(set(hits))]


def _idem_issues(d, c):
    """Класс Ж: наличие `idem_key` и атомарной записи (`tmp + os.replace`) в `*_api.py`.

    Пока не внедрено в программах — advisory `WARN: [IDEM_TODO]` (RC=0, pre-push не ломает).
    Плюс advisory `WARN: [IDEM_LOCK]` — операции с картой self._idem вне `with self._lock:` (RC=0).
    """
    pid = c.get("id") or d.name
    pref = d / ("%s_api.py" % pid)
    cands = [pref] if pref.is_file() else []
    for p in sorted(d.glob("*_api.py")):
        if p not in cands:
            cands.append(p)
    if not cands:
        return ["WARN: [IDEM_TODO] %s: нет *_api.py (idem_key/atomic не проверить)" % pid]
    ap = cands[0]
    try:
        txt = ap.read_text(encoding="utf-8-sig", errors="replace")
        tree = ast.parse(txt)
    except Exception as e:                                # noqa: BLE001
        return ["WARN: [IDEM_TODO] %s: %s не разбирается: %s" % (pid, ap.name, e)]
    has_idem = False
    has_replace = False
    os_alias = "os"
    replace_names = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for a in n.names:
                if a.name == "os":
                    os_alias = a.asname or "os"
        elif isinstance(n, ast.ImportFrom) and n.module == "os":
            for a in n.names:
                if a.name == "replace":
                    replace_names.add(a.asname or "replace")
    for n in ast.walk(tree):
        if isinstance(n, ast.Name) and n.id == "idem_key" \
                and isinstance(n.ctx, (ast.Load, ast.Store)):
            has_idem = True
        elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == "idem_key":
            has_idem = True
        elif isinstance(n, ast.Attribute) and n.attr == "idem_key":
            has_idem = True
        elif isinstance(n, ast.keyword) and n.arg == "idem_key":
            has_idem = True
        elif isinstance(n, ast.arg) and n.arg == "idem_key":
            has_idem = True
        elif isinstance(n, ast.Call):
            f = n.func
            if isinstance(f, ast.Attribute) and f.attr == "replace" \
                    and isinstance(f.value, ast.Name) and f.value.id == os_alias:
                has_replace = True
            elif isinstance(f, ast.Name) and f.id in replace_names:
                has_replace = True
        elif isinstance(n, ast.Attribute) and n.attr == "replace" \
                and isinstance(n.value, ast.Name) and n.value.id == os_alias:
            has_replace = True                      # os.replace передан как callable (map/partial)
        elif isinstance(n, ast.Name) and n.id in replace_names \
                and isinstance(n.ctx, ast.Load):
            has_replace = True
    miss = []
    if not has_idem:
        miss.append("idem_key")
    if not has_replace:
        miss.append("atomic tmp+os.replace")
    issues = []
    if miss:
        issues.append("WARN: [IDEM_TODO] %s: в %s нет %s" % (pid, ap.name, ", ".join(miss)))
    issues.extend(_idem_lock_issues(tree, ap.name))
    return issues


def _parity_issues(d, pid, declared):
    """Сверка tool.json commands ↔ build_api().schema() по множеству имён команд."""
    have, err = _adapter_cmds(pid, d)
    if err:
        return [err]
    issues = []
    missing = sorted(x for x in declared if x not in have and x.lower() not in ("schema", "ping"))
    if missing:
        issues.append("API: нет хендлеров для %s" % ", ".join(missing))
    if have:
        own = _adapter_file(pid, d)
        for cmd in sorted(set(have) - declared - {"schema", "ping"}):
            hit = "" if cmd in _GENERIC_CMDS else _cross_program_adapter(d, cmd, own, pid)
            if hit:
                issues.append("schema_parity '%s' нет в tool.json, зовётся из %s "
                              "(внешняя — контракт не объявлен)" % (cmd, hit))
            else:
                issues.append("WARN: schema_parity '%s' есть в schema(), нет в tool.json "
                              "(внутренняя)" % cmd)
    return issues


def _settings_dup_issues(d):
    """settings\\settings.json: дубли ключей в одном объекте — тоже дефект манифеста."""
    sp = d / "settings" / "settings.json"
    if not sp.is_file():
        return []
    _data, err = _read_json_checked(sp)
    if err and "повторяющиеся ключи" in err:
        return ["settings.json: %s" % err]
    return []


def check_program(prog_dir):
    """Вернуть список проблем для одной программы (пусто = все мосты на месте)."""
    d = Path(prog_dir)
    jissues = _settings_dup_issues(d)
    c, jerr = _read_json_checked(d / "tool.json")
    if jerr:
        return ["tool.json: %s" % jerr] + jissues
    if not c:
        return ["нет/битый tool.json"] + jissues
    vcache = _version_cache_issues(d)
    cls = str(c.get("class") or "").upper()
    cmds = c.get("commands") or []
    pid = c.get("id") or d.name
    if cls in ("Ж", "ZH", "J"):                          # класс Ж: parity + идемпотентность (WARN)
        issues = jissues + list(vcache)
        if cmds:
            issues.extend(_parity_issues(d, pid, _cmd_names(cmds)))
        issues.extend(_idem_issues(d, c))
        return issues
    if cls not in ("Р", "P", "R"):
        return jissues + vcache                          # гейт только для классов Р/Ж
    if not cmds:
        return jissues + vcache                          # мосты проверяем для объявленных команд
    issues = jissues + list(vcache)
    # API + schema_parity по именам (commands могут быть объектами)
    issues.extend(_parity_issues(d, pid, _cmd_names(cmds)))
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
    # Писарь: чистоту api\in|out держит сам каркас (SKILL_core_api §2)
    issues.extend(_piscar_issues(d, pid))
    # HTTP (из манифеста: поле "http": {"file": ..., "marker": ...})
    http = c.get("http")
    if isinstance(http, dict) and http.get("file") and http.get("marker"):
        fn, marker = str(http["file"]), str(http["marker"])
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


def _skip_manifest(path):
    parts = [p.lower() for p in Path(path).parts]
    return any(p.startswith("backup") or p in ("__pycache__", "_legacy", "_disabled", "_trash")
               for p in parts)


def _portable_issues(base):
    """Поле `portable` любого tool.json обязано указывать на существующий файл.

    Путь относительный к корню `tools` (напр. `AUDIT_PROGRAMM/check/portable_check.py`);
    абсолютный — берётся как есть. Нет файла -> issue (пуш блокируется)."""
    base = Path(base)
    bad = {}
    for tj in base.rglob("tool.json"):
        if _skip_manifest(tj):
            continue
        try:
            key = tj.parent.relative_to(base).as_posix()
            if key == ".":
                key = tj.parent.name
        except ValueError:
            key = tj.parent.name
        c, err = _read_json_checked(tj)
        if err:
            bad.setdefault(key, []).append("tool.json не читается: %s" % err)
            continue
        if not isinstance(c, dict):
            continue
        port = str(c.get("portable") or "").strip()
        if not port:
            continue
        is_abs = (len(port) >= 3 and port[1] == ":" and port[2] in "\\/") \
            or port.startswith("\\\\") or port.startswith("/")
        cand = Path(port) if is_abs else (base / port)
        if not cand.is_file():
            bad.setdefault(key, []).append("portable: файла нет (%s)" % port)
    return bad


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
    # Поле `portable` любого tool.json (в т.ч. вложенных AUDIT_PROGRAMM\*) — файл обязан существовать.
    tools_root = root.parent if root.name == "agent" else root
    for k, v in _portable_issues(tools_root).items():
        bad.setdefault(k, []).extend(v)
    return bad


def _resolve_prog_dir(pid):
    """Папка программы по id: единый резолвер tool_contract.find_dir (agent\\, tools\\,
    AUDIT_PROGRAMM\\<группа>\\<id>); fallback — прежние AGENT/pid, AGENT.parent/pid."""
    if tool_contract is not None:
        try:
            d = Path(tool_contract.find_dir(pid))
            if d.is_dir():
                return d
        except OSError as e:                                      # noqa: BLE001
            sys.stderr.write("bridge_check: find_dir(%s): %s\n" % (pid, e))
    for d in (AGENT / str(pid), AGENT.parent / str(pid)):
        if d.is_dir():
            return d
    return None


def _parts(issues):
    crit = [x for x in issues if not str(x).startswith("WARN: ")]
    warn = [x for x in issues if str(x).startswith("WARN: ")]
    return crit, warn


def main(argv=None):
    ap = argparse.ArgumentParser(description="bridge_check — закон Четырёх Мостов (Закон №7)")
    ap.add_argument("--root", help="проверить только portable-пути tool.json под каталогом")
    ap.add_argument("--program", help="id программы (мосты одной программы)")
    args = ap.parse_args(list(sys.argv[1:] if argv is None else argv))
    if args.root is not None:
        base = Path(args.root)
        bad = _portable_issues(base)
        if bad:
            print("bridge_check: portable-пути битые (%d):" % len(bad))
            for key, iss in bad.items():
                for x in iss:
                    print("  ❌ %s: %s" % (key, x))
            return 1
        print("bridge_check: portable-пути на месте")
        return 0
    if args.program is not None:
        pid = args.program
        d = _resolve_prog_dir(pid)
        if d is None:
            print("bridge_check: нет программы %s" % pid)
            return 2
        print("bridge_check: %s — папка: %s" % (pid, d))
        crit, warn = _parts(check_program(d))
        for x in warn:
            print("  ⚠ %s: %s" % (pid, x))
        if crit:
            print("bridge_check: %s — ПРОБЛЕМЫ:" % pid)
            for x in crit:
                print("  -", x)
            return 1
        print("bridge_check: %s — все мосты на месте%s"
              % (pid, " (есть WARN)" if warn else ""))
        return 0
    bad = check_all()
    crit_map, warn_map = {}, {}
    for pid, iss in bad.items():
        c, w = _parts(iss)
        if c:
            crit_map[pid] = c
        if w:
            warn_map[pid] = w
    for pid, iss in warn_map.items():
        for x in iss:
            print("  ⚠ %s: %s" % (pid, x))
    if crit_map:
        print("bridge_check: НАЙДЕНЫ НЕПОЛНЫЕ МОСТЫ (%d программ):" % len(crit_map))
        for pid, iss in crit_map.items():
            for x in iss:
                print("  ❌ %s: %s" % (pid, x))
        return 1
    n_warn = sum(len(v) for v in warn_map.values())
    print("bridge_check: все программы классов Р/Ж с commands — мосты на месте"
          + ("" if not n_warn else " (WARN: %d)" % n_warn))
    return 0


if __name__ == "__main__":
    _t0 = time.time()
    _rc = main()
    print("TIME bridge_check %.2fs" % (time.time() - _t0), file=sys.stderr)
    sys.exit(_rc)
