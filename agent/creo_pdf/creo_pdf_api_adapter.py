import time
import sqlite3
import shutil
# -*- coding: utf-8 -*-
"""creo_pdf_api_adapter.py — АДАПТЕР API для creo_pdf (боевой, переносимый).

Группы A–E по frame_reference.json. Факты сверены (нога 14): движок — bat
(creo_pdf.bat), settings="settings/settings.json" (канон, решение 2 плана §5.3); БД локальной нет —
внешние ro-базы через env (ключ dbs — именованные роли, UP-017.17); без ключа `dbs.role` — честный
отказ (marked-fallback снят ногой 16). Сигнатуры env: find_logs_dir(), load(), save().
Запуск bat — cmd /c списком с CREATE_NO_WINDOW, вызов через shell снят.
"""
import importlib.util
import json
import os
import subprocess
import sys

from creo_pdf_api import AgentApi, CommandError

HERE = os.path.dirname(os.path.abspath(__file__))
CREATE = getattr(subprocess, "CREATE_NO_WINDOW", 0)
BAT = os.path.join(HERE, 'creo_pdf.bat')


def _env():
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    spec = importlib.util.spec_from_file_location('creo_pdf_env', os.path.join(HERE, 'creo_pdf_env.py'))
    m = importlib.util.module_from_spec(spec)
    sys.modules['creo_pdf_env'] = m
    spec.loader.exec_module(m)
    return m


# ---------- A: жизнь ----------
def h_status(cmd, api):
    return {'ok': True, 'name': 'creo_pdf', 'engine': 'creo_pdf.bat', 'bat': BAT,
            'settings_declared': 'settings/settings.json', 'settings_file': _env().CFG,
            'logs_dir': str(_env().find_logs_dir() or '')}


# ---------- B: настройки ----------
def h_settings_get(cmd, api):
    st = _env().load()
    return {'ok': True, 'settings_declared': 'settings/settings.json', 'settings_file': _env().CFG,
            'settings': st}


def h_settings_spec(cmd, api):
    return {'ok': True, 'declared': 'settings/settings.json', 'keys': sorted(_env().load())}


def h_settings_set(cmd, api):
    key = cmd.get('key')
    if not key:
        raise CommandError('нет key')
    st = _env().load()
    if key not in st:
        raise CommandError('нет настройки «%s» (есть: %s)' % (key, ', '.join(sorted(st))),
                           code='not_found')
    st[key] = cmd.get('value')
    _env().save(st)
    return {'ok': True, 'key': key, 'new': st[key], 'applied': True}


# ---------- C: база ----------
def h_db_info(cmd, api):
    p = _db_path(cmd)
    c = _db_conn(p)
    try:
        tables = [r[0] for r in c.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    finally:
        c.close()
    return {'ok': True, 'db': p, 'bytes': os.path.getsize(p), 'tables': len(tables), 'ro': True,
            'note': 'база по settings dbs (системное исключение решения 4), строгий ro'}


# ---------- D: логи ----------
def h_log_list(cmd, api):
    d = str(_env().find_logs_dir() or '')
    if not d or not os.path.isdir(d):
        raise CommandError('журналов не найдено', code='no_logs')
    out = []
    for f in os.listdir(d):
        if f.lower().endswith(('.txt', '.log')):
            p = os.path.join(d, f)
            out.append({'name': f, 'dir': d, 'size': os.path.getsize(p),
                        'mtime': os.path.getmtime(p)})
    out.sort(key=lambda x: x['mtime'], reverse=True)
    return {'ok': True, 'count': len(out), 'logs': out[:50]}


# ---------- E: операции ----------
def h_preview(cmd, api):
    return {'ok': True, 'preview': 'bat %s (существует=%s); java-классы binary, из API не исполняются'
            % (BAT, os.path.isfile(BAT))}


def h_execute(cmd, api):
    """write (apply): штатный bat движок, без вызова через shell, скрытый запуск."""
    if not os.path.isfile(BAT):
        raise CommandError('bat не найден: %s' % BAT, code='no_engine')
    p = subprocess.run(["cmd", "/c", BAT], capture_output=True, text=True,
                       timeout=int(cmd.get('timeout') or 300), creationflags=CREATE)
    return {'ok': p.returncode == 0, 'returncode': p.returncode,
            'stdout': (p.stdout or '')[-1000:], 'applied': True}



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
    api = AgentApi(name='creo_pdf', version='v1', base_dir=base_dir, log=log)
    api.add('status', h_status, doc='состояние: bat, настройки (пустые), logs_dir')
    api.add('settings_get', h_settings_get, doc='настройки settings/settings.json')
    api.add('settings_spec', h_settings_spec, doc='объявленный path settings/settings.json')
    api.add('settings_set', h_settings_set, doc='запись настроек — честный отказ', read=False,
            meta={'apply': 'true'})
    api.add('db_info', h_db_info, doc='локальная БД по settings dbs (ro)')
    api.add('log_list', h_log_list, doc='журналы через env.find_logs_dir()')
    api.add('preview', h_preview, doc='read: что исполняет движок')
    api.add('execute', h_execute, doc='запуск штатного bat (write, нужен apply)',
            read=False, meta={'timeout': 'число|300', 'apply': 'true'})
    api.add('db_stats', h_db_stats, doc='локальная БД по settings dbs (ro)', meta={'role': 'agent|harvest', 'limit': 'число'})
    api.add('db_view', h_db_view, doc='локальная БД по settings dbs (ro)', meta={'role': 'agent|harvest', 'limit': 'число'})
    api.add('db_query', h_db_query, doc='локальная БД по settings dbs (ro)', meta={'role': 'agent|harvest', 'limit': 'число'})
    api.add('db_export', h_db_export, doc='локальная БД по settings dbs (ro)', read=False, meta={'apply': 'true'})
    api.add('db_backup', h_db_backup, doc='локальная БД по settings dbs (ro)', read=False, meta={'apply': 'true'})
    api.add('db_doctor', h_db_doctor, doc='локальная БД по settings dbs (ro)', read=False, meta={'apply': 'true'})
    return api


if __name__ == '__main__':
    a = build_api()
    print('creo_pdf API: команд →', len(a.schema()))
    for c in a.schema():
        print('  %-14s %s%s' % (c['cmd'], c['doc'], '  [WRITE]' if c['write'] else ''))
