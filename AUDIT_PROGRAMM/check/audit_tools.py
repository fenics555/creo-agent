# -*- coding: utf-8 -*-
r"""audit_tools.py (Cline, 04.10.2026) — ЧЕСТНЫЙ аудит ИНСТРУМЕНТОВ реестра.

Вопрос владельца после прогона: часть инструментов падает с
«missing 1 required positional argument: 'name'». Проверяем это ЖЁСТКО, без прогона
через LLM: сопоставляем объявленные параметры (`params` в TOOLS) с реальной сигнатурой `fn`.

Вердикты:
  OK        — у fn есть **kw или все объявленные параметры есть в сигнатуре;
  NO_KW     — у fn НЕТ **kwargs и есть обязательные позиционные, которых нет в params;
  PARAM_LIE — объявленный параметр не существует в сигнатуре fn;
  NO_PARAMS — у fn обязательные позиционные, но в params НЕ объявлены (модель их не пришлёт).

Запуск: cmd /c "python -X utf8 dev\audit_tools.py > out 2>&1"
Проверяемый контур: TOOLS-реестр v16 (объявленные params против сигнатур fn через ast).
Изоляция: только чтение; ничего не писала.
"""
import ast
from _paths import AGENT_DIR
import inspect
import sys

try:      # консоль Windows (cp1251/cp866) роняет вывод с эмодзи — урок краха 24.09.2026
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception as e:
    print("WARN: stdout reconfigure: %s" % e, file=sys.stderr)
AGENT = AGENT_DIR
sys.path.insert(0, str(AGENT))
import tools_registry as TR  # noqa: E402


def sig_of(fn):
    """(required-без-дефолта, has_kw, err, all_names) по исходнику ast. Лямбда (в т.ч. **kw) валидна."""
    if getattr(fn, "__name__", "") == "<lambda>":
        c = fn.__code__
        pos = list(c.co_varnames[:c.co_argcount])
        kwonly = list(c.co_varnames[c.co_argcount:c.co_argcount + c.co_kwonlyargcount])
        idx = c.co_argcount + c.co_kwonlyargcount
        extra = []
        if c.co_flags & inspect.CO_VARARGS:
            extra.append(c.co_varnames[idx]); idx += 1
        if c.co_flags & inspect.CO_VARKEYWORDS:
            extra.append(c.co_varnames[idx])
        ndef = len(fn.__defaults__ or ())
        required = pos[:len(pos) - ndef]
        return required, bool(c.co_flags & inspect.CO_VARKEYWORDS), None, set(pos + kwonly + extra)
    try:
        src = inspect.getsource(fn)
        tree = ast.parse(src.strip())
        node = tree.body[0]
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Lambda):
            node = node.value
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            return None, None, "не функция", None
        a = node.args
    except Exception as e:
        return None, None, "исходник не читается: %s" % str(e)[:40], None
    pos = [x.arg for x in a.posonlyargs] + [x.arg for x in a.args]
    kwonly = [x.arg for x in a.kwonlyargs]
    extra = ([a.vararg.arg] if a.vararg else []) + ([a.kwarg.arg] if a.kwarg else [])
    n_no_default = len(pos) - len(a.defaults)
    required = pos[:n_no_default]
    has_kw = a.kwarg is not None
    all_names = set(pos + kwonly + extra)
    return required, has_kw, None, all_names


def main():
    rows = []
    for t in TR.TOOLS:
        name = t.get("name", "?")
        fn = t.get("fn")
        params = t.get("params") or {}
        if not callable(fn):
            rows.append((name, "NO_FN", "в реестре нет вызываемой функции", ""))
            continue
        req, has_kw, err, all_names = sig_of(fn)
        if err:
            rows.append((name, "UNKNOWN", err, ""))
            continue
        req = [r for r in req if r not in ("self", "kw")]
        declared = set(params.keys())
        lie = sorted(declared - (all_names or set()) - {"_", "kw"})
        missing_decl = sorted(set(req) - declared)
        if not req and not missing_decl:
            verdict = "OK"
        elif has_kw:
            verdict = "OK (**kw спасает)"
        elif missing_decl:
            verdict = "NO_PARAMS: обязательные %s не объявлены" % ",".join(missing_decl)
        elif lie:
            verdict = "PARAM_LIE: в params есть %s, в сигнатуре нет" % ",".join(lie)
        else:
            verdict = "OK"
        note = ""
        if not has_kw and req:
            note = "обязательные: %s" % ",".join(req)
        rows.append((name, verdict, note, ",".join(declared)))

    bad = [r for r in rows if not r[1].startswith("OK")]
    print("=" * 100)
    print("АУДИТ ИНСТРУМЕНТОВ: %d всего, дефектных: %d" % (len(rows), len(bad)))
    print("=" * 100)
    for name, verdict, note, decl in sorted(rows, key=lambda r: (r[1].startswith("OK"), r[0])):
        mark = "  " if verdict.startswith("OK") else "!!"
        print("%s %-26s %s" % (mark, name, verdict))
        if note:
            print("      %s" % note)
        if decl:
            print("      params: %s" % decl)
    return 2 if not rows else (1 if bad else 0)


if __name__ == "__main__":
    sys.exit(main())