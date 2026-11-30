# -*- coding: utf-8 -*-
"""checks_api_adapter.py — АДАПТЕР API для checks (боевой, переносимый).

Команды (5) — класс Р: единый прогон проверок дома:
  A: status                  — состояние (число проверок)
  E: registry                — список зарегистрированных проверок (read)
  E: run                     — ЕДИНЫЙ ПРОГОН проверок (read; scope/only; можно отчёт)
  D: log_list/log_tail       — журналы

СИГНАТУРЫ ДВИЖКА (сверены 29.11.2026 по checks.py — НЕ угаданы):
  checks_run(scope="", only="", as_json=False) -> словарь (при as_json=True) или текст;
  registry(as_text=True) -> список (при as_text=False) или текст; write_report(res) -> путь.
ОСОБЕННОСТЬ: движок checks.py лежит в КОРНЕ агента (`..\\checks.py`) — адаптер грузит из родительской папки.
ПРАВИЛА ДОМА (SKILL_api.md): пути от __file__; все команды read-only (кроме отчёта по флагу).
"""
import importlib.util
import json
import os
import sys

from checks_api import AgentApi, CommandError

HERE = os.path.dirname(os.path.abspath(__file__))
PARENT = os.path.dirname(HERE)


def _load(name, folder):
    if folder not in sys.path:
        sys.path.insert(0, folder)
    path = os.path.join(folder, name + '.py')
    spec = importlib.util.spec_from_file_location(name + '_api', path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name + '_api'] = mod
    spec.loader.exec_module(mod)
    return mod


def _mods(api):
    if not hasattr(api, '_mods'):
        api._mods = {}
    return api._mods


def _engine(api):
    """Движок checks.py лежит в КОРНЕ агента (см. tool.json engine=..\\checks.py)."""
    m = _mods(api)
    if 'checks' not in m:
        m['checks'] = _load('checks', PARENT)
    return m['checks']


def _log_dir():
    d = os.path.join('D:', os.sep, 'AI', 'log', 'checks')
    return d if os.path.isdir(os.path.dirname(d)) else os.path.join(HERE, 'log')


# ---------- A: состояние ----------
def h_status(cmd, api):
    d = _engine(api)
    reg = d.registry(as_text=False)
    return {'ok': True, 'name': 'checks', 'checks_count': len(reg),
            'scopes': sorted({c.get('scope') for c in reg}),
            'log_dir': _log_dir()}


# ---------- E: реестр (read) ----------
def h_registry(cmd, api):
    d = _engine(api)
    reg = d.registry(as_text=False)
    return {'ok': True, 'count': len(reg),
            'checks': [{'id': c.get('id'), 'title': c.get('title'), 'scope': c.get('scope'),
                        'severity': c.get('severity')} for c in reg]}


# ---------- E: прогон (read) ----------
def h_run(cmd, api):
    """Единый прогон проверок дома. Read-only (кроме отчёта по флагу report)."""
    d = _engine(api)
    scope = cmd.get('scope') or ''
    only = cmd.get('only') or ''
    res = d.checks_run(scope=scope, only=only, as_json=True)
    report = None
    if cmd.get('report'):
        report = d.write_report(res)
    rows = res.get('rows', [])
    return {'ok': True, 'scope': res.get('scope'), 'checks': res.get('checks'),
            'passed': res.get('passed'), 'failed_checks': res.get('failed_checks'),
            'items': res.get('items'), 'failed_items': res.get('failed_items'),
            'percent': res.get('percent'), 'secs': round(res.get('secs', 0), 2),
            'rows': [{'id': r.get('id'), 'title': r.get('title'), 'scope': r.get('scope'),
                      'ok': r.get('ok'), 'detail': r.get('detail')} for r in rows],
            'report': report}


# ---------- D: логи ----------
def h_log_list(cmd, api):
    d = _log_dir()
    out = []
    if os.path.isdir(d):
        for f in os.listdir(d):
            if f.lower().endswith(('.txt', '.log')):
                p = os.path.join(d, f)
                out.append({'name': f, 'dir': d, 'size': os.path.getsize(p),
                            'mtime': os.path.getmtime(p)})
    out.sort(key=lambda x: x['mtime'], reverse=True)
    return {'ok': True, 'count': len(out), 'logs': out[:50]}


def h_log_tail(cmd, api):
    n = max(1, min(int(cmd.get('lines') or 50), 2000))
    d = _log_dir()
    name = cmd.get('name')
    if not name:
        r = h_log_list({}, api)
        if not r['logs']:
            raise CommandError('логов не найдено в %s' % d, code='no_logs')
        name = r['logs'][0]['name']
    path = os.path.join(d, name)
    if not os.path.isfile(path):
        raise CommandError('лог не найден: %s' % path, code='no_log')
    with open(path, encoding='utf-8', errors='replace') as fh:
        lines = fh.readlines()
    return {'ok': True, 'file': path, 'total_lines': len(lines),
            'returned': min(n, len(lines)), 'lines': [x.rstrip('\n') for x in lines[-n:]]}


def build_api(base_dir=None, log=None):
    """Собрать API checks (класс Р: единый прогон проверок дома, read-only)."""
    api = AgentApi(name='checks', version='v1', base_dir=base_dir, log=log)
    api.add('status', h_status, doc='состояние: число проверок + области')
    api.add('registry', h_registry, doc='список проверок (read-only)')
    api.add('run', h_run, doc='ЕДИНЫЙ ПРОГОН проверок (read-only)',
            meta={'scope': 'область|все', 'only': 'id через запятую', 'report': 'true = писать отчёт'})
    api.add('log_list', h_log_list, doc='журналы')
    api.add('log_tail', h_log_tail, doc='последние строки журнала',
            meta={'name': 'файл|свежий', 'lines': 'число'})
    return api


if __name__ == '__main__':
    a = build_api()
    print('checks API: команд →', len(a.schema()))
    for c in a.schema():
        print('  %-14s %s%s' % (c['cmd'], c['doc'], '  [WRITE]' if c['write'] else ''))
