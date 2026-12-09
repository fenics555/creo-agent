import time
import sqlite3
import shutil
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
    reg = _engine(api).registry(as_text=False)
    return {'ok': True, 'count': len(reg), 'checks': reg}


# ---------- E: прогон (read) ----------
def h_run(cmd, api):
    """Единый прогон проверок дома. Read-only (кроме отчёта по флагу report)."""
    d = _engine(api)
    res = d.checks_run(scope=cmd.get('scope') or '', only=cmd.get('only') or '', as_json=True)
    if cmd.get('report'):
        res['report'] = d.write_report(res)
    return {'ok': True, **res}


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



def _contract():
    """Свой контракт программы — единственный источник схемы и пути настроек."""
    try:
        with open(os.path.join(HERE, 'tool.json'), encoding='utf-8-sig') as f:
            return json.load(f) or {}
    except Exception:
        return {}


def _settings_path():
    decl = str(_contract().get('settings') or '')
    if not decl:
        return ''
    return decl if os.path.isabs(decl) else os.path.join(HERE, decl.replace('/', os.sep))


def _db_set():
    p = _settings_path()
    if not p:
        return {}
    try:
        with open(p, encoding='utf-8-sig') as f:
            return json.load(f) or {}
    except Exception:
        return {}


def _db_path(cmd):
    if not _settings_path():
        raise CommandError('у checks настроек нет (settings="") — dbs взять неоткуда (инвариант п.4)',
                           code='no_settings')
    dbs = _db_set().get('dbs') or {}
    role = cmd.get('role') or 'agent'
    v = str(dbs.get(role) or '')
    if not v:
        raise CommandError('dbs.%s отсутствует в settings\\settings.json' % role, code='no_db')
    p = v if os.path.isabs(v) else os.path.join(os.path.dirname(HERE), v.replace('/', os.sep))
    if not os.path.isfile(p):
        raise CommandError('база не найдена: %s' % p, code='no_db')
    return p


def _db_conn(path):
    return sqlite3.connect('file:%s?mode=ro' % str(path).replace('\\', '/'), uri=True)

def h_db_info(cmd, api):
    p = _db_path(cmd)
    c = _db_conn(p)
    try:
        tables = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    finally:
        c.close()
    return {'ok': True, 'db': p, 'bytes': os.path.getsize(p), 'tables': len(tables), 'ro': True}

def h_db_stats(cmd, api):
    p = _db_path(cmd)
    c = _db_conn(p)
    try:
        stats = {t: c.execute('SELECT COUNT(*) FROM "%s"' % t).fetchone()[0]
                 for t in (r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"))}
    finally:
        c.close()
    return {'ok': True, 'db': p, 'stats': stats}

def h_db_view(cmd, api):
    c = _db_conn(_db_path(cmd))
    c.row_factory = sqlite3.Row
    try:
        tables = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        t = cmd.get('table')
        if t and t not in tables:
            raise CommandError('нет таблицы: %s' % t, code='no_table')
        limit = min(int(cmd.get('limit') or 20), 200)
        out = {}
        for tb in ([t] if t else tables[:5]):
            out[tb] = [dict(r) for r in c.execute('SELECT * FROM "%s" LIMIT %d' % (tb, limit))]
    finally:
        c.close()
    return {'ok': True, 'view': out}

def h_db_query(cmd, api):
    q = str(cmd.get('query') or cmd.get('sql') or '').strip()
    if not q:
        raise CommandError('нет query')
    if not q.upper().startswith('SELECT'):
        raise CommandError('db_query — только SELECT', code='not_select')
    c = _db_conn(_db_path(cmd))
    c.row_factory = sqlite3.Row
    try:
        rows = [dict(r) for r in c.execute(q)]
    finally:
        c.close()
    return {'ok': True, 'rows': rows[:1000]}

def h_db_export(cmd, api):
    p = _db_path(cmd)
    c = _db_conn(p)
    try:
        data = {}
        for (t,) in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"):
            data[t] = [dict(r) for r in c.execute('SELECT * FROM "%s" LIMIT %d' % (t, min(int(cmd.get('limit') or 1000), 10000)))]
    finally:
        c.close()
    rep = os.path.join(HERE, 'reports')
    os.makedirs(rep, exist_ok=True)
    out = os.path.join(rep, 'db_export_%s.json' % time.strftime('%Y-%m-%d_%H%M%S'))
    with open(out, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False)
    return {'ok': True, 'file': out, 'tables': len(data), 'applied': True}

def h_db_backup(cmd, api):
    p = _db_path(cmd)
    bdir = os.path.join(HERE, 'backup')
    os.makedirs(bdir, exist_ok=True)
    out = os.path.join(bdir, os.path.basename(p) + '.pre_' + time.strftime('%Y-%m-%d_%H%M%S'))
    shutil.copyfile(p, out)
    return {'ok': True, 'backup': out, 'applied': True}

def h_db_doctor(cmd, api):
    c = _db_conn(_db_path(cmd))
    try:
        ok = c.execute('PRAGMA integrity_check').fetchone()[0]
    finally:
        c.close()
    return {'ok': ok == 'ok', 'integrity': ok, 'ro': True, 'applied': True}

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
    api.add('db_info', h_db_info, doc='локальная БД по settings dbs (ro)', meta={'role': 'agent|harvest', 'limit': 'число'})
    api.add('db_stats', h_db_stats, doc='локальная БД по settings dbs (ro)', meta={'role': 'agent|harvest', 'limit': 'число'})
    api.add('db_view', h_db_view, doc='локальная БД по settings dbs (ro)', meta={'role': 'agent|harvest', 'limit': 'число'})
    api.add('db_query', h_db_query, doc='локальная БД по settings dbs (ro)', meta={'role': 'agent|harvest', 'limit': 'число'})
    api.add('db_export', h_db_export, doc='локальная БД по settings dbs (ro)', read=False, meta={'apply': 'true'})
    api.add('db_backup', h_db_backup, doc='локальная БД по settings dbs (ro)', read=False, meta={'apply': 'true'})
    api.add('db_doctor', h_db_doctor, doc='локальная БД по settings dbs (ro)', read=False, meta={'apply': 'true'})
    return api


if __name__ == '__main__':
    a = build_api()
    print('checks API: команд →', len(a.schema()))
    for c in a.schema():
        print('  %-14s %s%s' % (c['cmd'], c['doc'], '  [WRITE]' if c['write'] else ''))
