import time
import sqlite3
import shutil
# -*- coding: utf-8 -*-
"""db_profile_api_adapter.py — АДАПТЕР API для db_profile (боевой, переносимый).

Команды (5) — класс Р: профиль баз дома (только чтение mode=ro):
  A: status                  — состояние (список баз)
  B: settings_get/settings_set (write, apply)
  E: profile                 — профиль одной базы (read-only)
  E: run                     — профиль всех баз из настроек (read-only)
  D: log_list/log_tail       — журналы (у db_profile журнала нет — честный no_logs)

СИГНАТУРЫ ДВИЖКА (сверены 29.11.2026 по db_profile.py — НЕ угаданы):
  profile(path) -> {'path','exists','bytes','tables':[...],'error'};
  default_dbs() -> список Path; settings() -> dict; human(n) -> строка.
ОСОБЕННОСТЬ: у db_profile НЕТ окна (класс B) — API-поток поднимается через батник db_profile_api.bat.
ПРАВИЛА ДОМА (SKILL_api.md): пути от __file__; только чтение баз (mode=ro).
"""
import importlib.util
import json
import os
import sys

from db_profile_api import AgentApi, CommandError

HERE = os.path.dirname(os.path.abspath(__file__))


def _load(name):
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    path = os.path.join(HERE, name + '.py')
    spec = importlib.util.spec_from_file_location(name + '_api', path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name + '_api'] = mod
    spec.loader.exec_module(mod)
    return mod


def _mods(api):
    if not hasattr(api, '_mods'):
        api._mods = {}
    return api._mods


def _mod(api, name):
    m = _mods(api)
    if name not in m:
        m[name] = _load(name)
    return m[name]


def _settings_path():
    return os.path.join(HERE, 'settings', 'settings.json')


def _load_settings():
    p = _settings_path()
    if not os.path.isfile(p):
        return {}
    with open(p, encoding='utf-8') as fh:
        return json.load(fh)


def _log_dir():
    return os.path.join(HERE, 'log')


# ---------- A: состояние ----------
def h_status(cmd, api):
    d = _mod(api, 'db_profile')
    sp = _settings_path()
    dbs = [str(p) for p in d.default_dbs()]
    checks = {
        'config:settings': [{'componentType': 'system',
                             'status': 'pass' if os.path.isfile(sp) else 'warn'}],
        'db:registry': [{'componentType': 'datastore',
                         'observedValue': len(dbs), 'observedUnit': 'count',
                         'status': 'pass' if dbs else 'warn'}],
    }
    overall = 'pass' if all(e.get('status') == 'pass'
                            for arr in checks.values() for e in arr) else 'warn'
    # прежние поля сохранены — прежние читатели status не ломаются
    return {'ok': True, 'name': 'db_profile', 'settings_file': sp,
            'dbs': dbs, 'log_dir': _log_dir(),
            'status': overall, 'version': api.version, 'releaseId': api.version,
            'checks': checks}


# ---------- B: настройки ----------
def h_settings_get(cmd, api):
    return {'ok': True, 'settings': _load_settings()}


def h_settings_set(cmd, api):
    key = cmd.get('key')
    if not key:
        raise CommandError('нет key')
    st = _load_settings()
    if key not in st:
        raise CommandError('нет настройки «%s» (есть: %s)' % (key, ', '.join(st)), code='not_found')
    st[key] = cmd.get('value')
    p = _settings_path()
    tail_nl = True
    try:
        with open(p, 'rb') as fh:
            tail_nl = fh.read()[-1:] == b'\n'
    except OSError:
        tail_nl = True
    with open(p, 'w', encoding='utf-8', newline='') as fh:
        json.dump(st, fh, ensure_ascii=False, indent=1)
        if tail_nl:
            fh.write('\n')
    return {'ok': True, 'key': key, 'new': st[key], 'applied': True}


# ---------- E: профиль (read) ----------
def _info(d, path):
    from pathlib import Path
    info = d.profile(Path(path))
    info['human'] = d.human(info.get('bytes', 0))
    return info


def h_profile(cmd, api):
    d = _mod(api, 'db_profile')
    path = cmd.get('path')
    if not path:
        raise CommandError('нет path', code='bad_request')
    return {'ok': True, 'info': _info(d, path)}


def h_run(cmd, api):
    d = _mod(api, 'db_profile')
    paths = cmd.get('dbs')
    if paths:
        if not isinstance(paths, list):
            paths = [x.strip() for x in str(paths).split(';') if x.strip()]
    else:
        paths = [str(p) for p in d.default_dbs()]
    infos = [_info(d, p) for p in paths]
    return {'ok': True, 'count': len(infos), 'infos': infos}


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



def _db_set():
    try:
        with open(os.path.join(HERE, 'settings', 'settings.json'), encoding='utf-8-sig') as f:
            return json.load(f)
    except Exception:
        return {}


def _db_path(cmd):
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

TOOLS = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))

def _db_health_path(cmd):
    # канон движка (default_dbs): относительные dbs — от tools\agent (скан-папка — не корень)
    v = str((_db_set().get('dbs') or {}).get(cmd.get('role') or 'agent') or '')
    if not v:
        raise CommandError('dbs.%s отсутствует в settings\\settings.json' % (cmd.get('role') or 'agent'), code='no_db')
    p = v if os.path.isabs(v) else os.path.join(TOOLS, 'agent', v.replace('/', os.sep))
    if not os.path.isfile(p):
        raise CommandError('база не найдена: %s' % p, code='no_db')
    return p

def h_schema(cmd, api):
    return {'ok': True, 'name': api.name, 'version': api.version,
            'commands': api.schema()}

def h_db_health(cmd, api):
    p = _db_health_path(cmd)
    c = _db_conn(p)
    try:
        integ = c.execute('PRAGMA integrity_check').fetchone()[0]
    finally:
        c.close()
    return {'ok': True, 'db': 'pass' if integ == 'ok' else 'fail',
            'path': p, 'size': os.path.getsize(p), 'integrity': integ}

def h_db_maintenance(cmd, api):
    # закон модуля — только чтение (mode=ro): VACUUM честный пропуск, факт — backup-копия
    p = _db_health_path(cmd)
    c = _db_conn(p)
    try:
        integ = c.execute('PRAGMA integrity_check').fetchone()[0]
    finally:
        c.close()
    bdir = os.path.join(HERE, 'backup')
    os.makedirs(bdir, exist_ok=True)
    out = os.path.join(bdir, os.path.basename(p) + '.pre_' + time.strftime('%Y-%m-%d_%H%M%S'))
    shutil.copyfile(p, out)
    return {'ok': True, 'vacuum': 'skipped (ro — закон: только чтение БД)',
            'backup': out, 'integrity': integ, 'applied': True}

def build_api(base_dir=None, log=None):
    """Собрать API db_profile (класс Р: профиль баз read-only)."""
    api = AgentApi(name='db_profile', version='v1', base_dir=base_dir, log=log)
    api.add('status', h_status, doc='состояние: список баз')
    api.add('schema', h_schema, doc='контракт команд (JSON Schema)')
    api.add('db_health', h_db_health, doc='БД по settings dbs: integrity+size (ro)', meta={'role': 'agent|harvest'})
    api.add('db_maintenance', h_db_maintenance, doc='БД по settings dbs: integrity+backup copy, vacuum пропущен (ro)',
            read=False, meta={'role': 'agent|harvest', 'apply': 'true'})
    api.add('settings_get', h_settings_get, doc='настройки db_profile')
    api.add('settings_set', h_settings_set, doc='записать настройку (apply)',
            read=False, meta={'key': 'строка', 'value': 'значение', 'apply': 'true'})
    api.add('profile', h_profile, doc='профиль одной базы (read-only)', meta={'path': 'файл базы'})
    api.add('run', h_run, doc='профиль всех баз (read-only)', meta={'dbs': 'список|из настроек'})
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
    print('db_profile API: команд →', len(a.schema()))
    for c in a.schema():
        print('  %-14s %s%s' % (c['cmd'], c['doc'], '  [WRITE]' if c['write'] else ''))
