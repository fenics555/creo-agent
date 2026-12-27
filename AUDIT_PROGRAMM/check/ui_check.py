# -*- coding: utf-8 -*-
r"""ui_check.py — регрессионный тест витрины Агента v16.

Назначение: целостность JS и опорных элементов витрины после правок
ui\app.js, ui\index.html, ui\subprograms.html.
Проверяемый контур: баланс скобок/кавычек/шаблонов (js_balance, node --check когда есть),
опорные id и функции витрины, подключение /ui/app.js, отсутствие устаревших маркеров (wiz_pdf).
Команда запуска: python dev\ui_check.py (после правок витрины).
Изоляция: боевые пути не писались; temp — свой каталог PROBA\agent8767\testtmp_uicheck
(уборка в finally: снимаем только свои файлы, чужое не трогает). node --check — с timeout.
"""
import json
import re
import shutil as _sh
import subprocess as _sp2
import sys
from pathlib import Path
from _paths import AGENT_DIR, PROBA_DIR

try:      # cp1251-консоль не должна портить/ронять вывод (эмодзи и кириллица)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception as e:                           # noqa: BLE001
    print("WARN: stdout reconfigure: %s" % e, file=sys.stderr)

sys.path.insert(0, str(Path(__file__).parent))
import js_balance  # noqa: E402  (сканер без node: строки/комментарии/регулярки/шаблоны)

NODE_TIMEOUT = 30                                   # node --check не должен вешать прогон
UI = AGENT_DIR / "ui"
TMP = PROBA_DIR / "agent8767" / "testtmp_uicheck"  # свой temp, чужое не трогает
TMP_FILE = TMP / 'leg12_step3_2_subprograms_inline.js'
PATHS = [
    (str(AGENT_DIR / "ui" / "app.js"), 'app.js'),
    (str(AGENT_DIR / "ui" / "index.html"), 'index.html'),
]


def version_cache_issues(prog_dir):
    """Инвариант: `version.json.version` (V<N>) == маркеры `?v=V<N>` в локальных *.html."""
    prog = Path(prog_dir)
    vj = prog / "version.json"
    if not vj.is_file():
        return []
    try:
        ver = str(json.loads(vj.read_text(encoding="utf-8-sig")).get("version") or "")
    except Exception:                                # noqa: BLE001
        return []
    if not re.fullmatch(r"V\d+", ver):
        return []
    issues = []
    for hp in sorted(prog.rglob("*.html")):
        if any(p in ("__pycache__", "backup") or p.startswith("backup") for p in hp.parts):
            continue
        try:
            t = hp.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for m in sorted(set(re.findall(r"\?v=(V\d+)", t))):
            if m != ver:
                try:
                    rel = hp.relative_to(prog).as_posix()
                except ValueError:
                    rel = str(hp)
                issues.append("version_cache: %s ?v=%s != version.json %s" % (rel, m, ver))
    return issues


def cleanup_temp():
    """Убираем только своё: файл пробы и свой каталог, если он пуст. Чужое не трогает."""
    try:
        if TMP_FILE.is_file():
            TMP_FILE.unlink()
        if TMP.is_dir() and not any(TMP.iterdir()):
            TMP.rmdir()
    except OSError as e:
        print('INFO: ui_check temp cleanup: %s' % e)


if "--version-check-dir" in sys.argv:
    _i = sys.argv.index("--version-check-dir")
    if _i + 1 >= len(sys.argv):
        print("--version-check-dir требует DIR", file=sys.stderr)
        sys.exit(2)
    _vc = version_cache_issues(sys.argv[_i + 1])
    for _x in _vc:
        print(_x)
    print("VERSION_CACHE: " + ("OK" if not _vc else "MISMATCH (%d)" % len(_vc)))
    sys.exit(1 if _vc else 0)

# ===== добавлено 24.09.2026 (вариант 2 окна): баланс JS + опорные элементы витрины =====
# node в системе нет, поэтому баланс скобок/кавычек/шаблонов проверяем сами (толерантный счётчик).


def _js_parts(p):
    t = p.read_text(encoding='utf-8', errors='replace')
    if p.suffix != '.html':
        return t
    parts, i = [], 0
    while True:
        a = t.find('<script', i)
        if a < 0:
            break
        a = t.find('>', a) + 1
        b = t.find('</script>', a)
        if b < 0:
            break
        if 'src=' not in t[max(0, a - 130):a]:
            parts.append(t[a:b])
        i = b + 9
    return '\n'.join(parts)


def _balance(src):
    return js_balance.balance(src)


bad = False
try:
    for p, label in PATHS:
        try:
            with open(p, 'r', encoding='utf-8') as f:
                content = f.read()
        except Exception as e:
            print('Error reading file %s: %s' % (label, e))
            sys.exit(1)
        for i, line in enumerate(content.splitlines()):
            if '\\`' in line or '\\${' in line:
                print('%s:%d: %s' % (label, i + 1, line.strip()))
                bad = True

    for _f in (UI / 'app.js', UI / 'index.html'):
        if not _f.exists():
            print('НЕТ ФАЙЛА: %s' % _f)
            bad = True
            continue
        _err = _balance(_js_parts(_f))
        if _err:
            print('%s: JS не сбалансирован — %s' % (_f.name, _err))
            bad = True
    # Нога 17 (08.12.2026): проверка _legacy\ui_variants снята — папки на диске нет (счётчик),
    # раскладка витрины v4, subprograms.html закрыта блоком UP-017.3 ниже.
    _idx = (UI / 'index.html').read_text(encoding='utf-8', errors='replace') if (UI / 'index.html').exists() else ''
    _app = (UI / 'app.js').read_text(encoding='utf-8', errors='replace') if (UI / 'app.js').exists() else ''
    for _x in version_cache_issues(AGENT_DIR):
        print(_x)
        bad = True
    # 23.11.2026: «вариант 2» (rail/zone/applyLayout) заменён витриной «макет B&W» (коммит d85d546,
    # раскладка v4, затем текущая чат-витрина). Опорные элементы обновлены по фактическому коду.
    for _where, _txt, _what in (
            ('index.html', _idx, 'id="login-screen"'), ('index.html', _idx, 'id="center"'),
            ('index.html', _idx, 'id="chat-msgs"'), ('index.html', _idx, 'id="chat-input"'),
            ('index.html', _idx, 'id="btn-send"'), ('index.html', _idx, 'id="right"'),
            ('index.html', _idx, 'data-tab="overview"'), ('index.html', _idx, 'id="ind-ollama"'),
            ('index.html', _idx, 'id="screen-tools"'), ('index.html', _idx, 'id="tools-list"'),
            ('index.html', _idx, 'id="tool-run-btn"'), ('index.html', _idx, 'id="kpi-model"'),
            ('index.html', _idx, 'id="screen-people"'), ('index.html', _idx, 'id="settings-list"'),
            ('index.html', _idx, 'id="model-select"'), ('index.html', _idx, 'id="screen-maint"'),
            ('index.html', _idx, 'id="run-checks"'), ('index.html', _idx, 'id="donut"'),
            ('index.html', _idx, 'id="spark"'), ('index.html', _idx, 'id="ctx-bar"'),
            ('index.html', _idx, 'id="screen-rules"'), ('index.html', _idx, 'id="rules-files"'),
            ('index.html', _idx, 'id="rules-preview"'), ('index.html', _idx, 'id="ctx-warn"'),
            ('index.html', _idx, 'id="btn-new-session"'), ('index.html', _idx, 'id="btn-handover"'),
            ('index.html', _idx, 'id="screen-chat"'), ('index.html', _idx, 'id="chat-head"'),
            ('index.html', _idx, 'id="chat-ctx-bar"'), ('index.html', _idx, 'id="chat-ctx-pct"'),
            ('index.html', _idx, 'id="chat-mode"'),
            ('index.html', _idx, 'id="boot-error"'),
            ('app.js', _app, 'function chatSend'), ('app.js', _app, 'function loadStatus'),
            ('app.js', _app, 'function loadTools'), ('app.js', _app, 'function setTab'),
            ('app.js', _app, 'function togglePanel'), ('app.js', _app, 'function hasToken'),
            ('app.js', _app, 'function runTool'), ('app.js', _app, 'function loadPeople'),
            ('app.js', _app, 'function loadSettings'), ('app.js', _app, 'function login'),
            ('app.js', _app, 'function loadModels'), ('app.js', _app, 'function modelChanged'),
            ('app.js', _app, 'function renderDonut'), ('app.js', _app, 'function renderSpark'),
            ('app.js', _app, 'function maintRun'), ('app.js', _app, 'function refreshSpark'),
            ('app.js', _app, 'function loadRules'), ('app.js', _app, 'function rulesSave'),
             ('app.js', _app, 'function newSession'), ('app.js', _app, 'function handover'),
             ('index.html', _idx, 'id="bridges-health"'),
             ('app.js', _app, 'function loadBridgesHealth'), ('app.js', _app, 'function renderBridgesHealth')):
        if _what not in _txt:
            print('%s: пропал опорный элемент варианта 2: %s' % (_where, _what))
            bad = True
    if '<script src="/ui/app.js' not in _idx:
        # 23.11.2026 (живой баг): при `<script src="app.js">` сервер отдавал index.html вместо JS
        # (статику он раздаёт только по /ui/<файл>), и витрина молча не работала.
        print('index.html: скрипт витрины не подключён через /ui/app.js — JS не загрузится')
        bad = True
    DEPRECATED = [('index.html', 'wiz_pdf'), ('app.js', 'wiz_pdf'), ('app.js', 'open_pdf_wizard')]
    for _where, _what in DEPRECATED:
        _txt = _idx if _where == 'index.html' else _app
        if _what in _txt:
            print('%s: устаревшее не убрано: %s' % (_where, _what))
            bad = True

    # ===== UP-017.3 (нога 12, шаг 3.2, 08.12.2026): витрина ui\subprograms.html =====
    SUB = UI / 'subprograms.html'
    if not SUB.exists():
        print('НЕТ ФАЙЛА: %s' % SUB)
        bad = True
    else:
        _sub = SUB.read_text(encoding='utf-8', errors='replace')
        if '<script>' not in _sub:
            print('subprograms.html: нет inline-JS — страница не загрузится')
            bad = True
        else:
            _js = _js_parts(SUB)
            try:
                TMP.mkdir(parents=True, exist_ok=True)
                TMP_FILE.write_text(_js, encoding='utf-8')
                _node = _sh.which('node')
                if _node:
                    r = _sp2.run([_node, '--check', str(TMP_FILE)], capture_output=True, text=True,
                                 timeout=NODE_TIMEOUT)
                    if r.returncode != 0:
                        print('subprograms.html: node --check inline-JS не прошёл — %s' % ((r.stderr or r.stdout)[:300],))
                        bad = True
                    else:
                        print('subprograms.html: node --check inline-JS PASS')
                else:
                    _err = _balance(_js)
                    if _err:
                        print('subprograms.html: JS не сбалансирован — %s' % _err)
                        bad = True
            except Exception as e:
                print('subprograms.html: inline-JS check aborted - %s' % e)
                bad = True
        for _anchor in ('fetchList', 'fetchSettings', 'fetchDb', 'fetchReports', 'fetchExport', 'fetchRun', 'fetchApply'):
            if _anchor not in _sub:
                print('subprograms.html: пропал якорь fetch: %s' % _anchor)
                bad = True
finally:
    cleanup_temp()

if not bad:
    print('ALL GREEN (экранирование, баланс JS, опорные элементы витрины)')
else:
    sys.exit(1)
