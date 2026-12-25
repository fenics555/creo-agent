# -*- coding: utf-8 -*-
"""skills_index_api_adapter.py — АДАПТЕР API для skills_index (боевой, переносимый).

Группы A–E по frame_reference.json. Сигнатуры движка сверены (нога 14, skills_index.py):
  settings() -> dict; log(msg); ro(path) -> sqlite-conn (ro); cmd_build(a) — атрибуты a.model/a.keep/a.full.
Программа compliant: своя локальная БД db/skills_index.db (tool.json) — группа C реальная;
settings по объявлению settings/settings.json. Модель — через штатный шлюз 11510
(ключ gateway, UP-017.15, снят хардкод 11434 ногой 16); адаптер модель не переопределяет.
"""
import argparse
import importlib.util
import json
import os
import shutil
import sys

from skills_index_api import AgentApi, CommandError

HERE = os.path.dirname(os.path.abspath(__file__))
SETTINGS = os.path.join(HERE, 'settings', 'settings.json')


def _mod():
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    spec = importlib.util.spec_from_file_location('skills_index', os.path.join(HERE, 'skills_index.py'))
    m = importlib.util.module_from_spec(spec)
    sys.modules['skills_index'] = m
    spec.loader.exec_module(m)
    return m


def _settings():
    return _mod().settings()


def _db_path():
    return str(_mod().DB)


def _ident(name):
    """Имя таблицы для SQL. SQLite не принимает идентификатор через «?», поэтому его нельзя
    параметризовать. Безопасно здесь: имя — таблица СВОЕЙ БД из sqlite_master (для view — прошла
    проверку membership в tables), кавычки удваиваются, закрыть идентификатор и выйти в SQL нельзя;
    значения/LIMIT идут отдельно. Отсюда обоснованный noqa: S608."""
    return '"' + str(name).replace('"', '""') + '"'


# ---------- A: жизнь ----------
def h_status(cmd, api):
    m = _mod()
    return {'ok': True, 'name': 'skills_index', 'engine': 'skills_index.py',
            'settings_declared': 'settings/settings.json', 'db': _db_path(),
            'log_dir': str(m.LOGDIR)}


# ---------- B: настройки ----------
def h_settings_get(cmd, api):
    return {'ok': True, 'settings': _settings()}


def h_settings_spec(cmd, api):
    return {'ok': True, 'declared': 'settings/settings.json', 'keys': sorted(_settings())}


def h_settings_set(cmd, api):
    key = cmd.get('key')
    if not key:
        raise CommandError('нет key', code='bad_request')
    if not os.path.isfile(SETTINGS):
        raise CommandError('файл настроек не найден: %s' % SETTINGS, code='no_settings')
    st = _settings()
    try:
        shutil.copyfile(SETTINGS, SETTINGS + '.pre_')   # бэкап перед записью (SKILL_api)
    except OSError:
        pass
    st[key] = cmd.get('value')
    with open(SETTINGS, 'w', encoding='utf-8', newline='') as fh:
        json.dump(st, fh, ensure_ascii=False, indent=1)
    return {'ok': True, 'key': key, 'new': st[key], 'applied': True, 'backup': SETTINGS + '.pre_'}


# ---------- C: локальная БД (своя, строго в папке программы) ----------
def _conn():
    p = _db_path()
    if not os.path.isfile(p):
        raise CommandError('локальной БД нет: %s' % p, code='no_db')
    return _mod().ro(p)


def h_db_info(cmd, api):
    p = _db_path()
    conn = _conn()
    tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    return {'ok': True, 'db': p, 'bytes': os.path.getsize(p), 'tables': tables}


def h_db_stats(cmd, api):
    conn = _conn()
    out = {}
    for t in [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")]:
        out[t] = conn.execute("SELECT COUNT(*) FROM %s" % _ident(t)).fetchone()[0]  # noqa: S608 — имя из sqlite_master своей БД, кавычки удвоены
    return {'ok': True, 'db': _db_path(), 'rows': out}


def h_db_query(cmd, api):
    sql = str(cmd.get('sql') or '').strip()
    if not sql.lower().startswith('select'):
        raise CommandError('db_query — только SELECT', code='bad_request')
    conn = _conn()
    rows = conn.execute(sql).fetchmany(min(int(cmd.get('limit') or 100), 500))
    return {'ok': True, 'count': len(rows), 'rows': [list(r) for r in rows]}


def h_db_export(cmd, api):
    """write (apply): выгрузка копии своей БД — файл в папку программы (правило выгрузки)."""
    src = _db_path()
    outdir = os.path.join(HERE, 'export')
    os.makedirs(outdir, exist_ok=True)
    dst = os.path.join(outdir, os.path.basename(src))
    shutil.copyfile(src, dst)
    return {'ok': True, 'exported': dst, 'applied': True}


def h_db_backup(cmd, api):
    return h_db_export(cmd, api)


def h_db_view(cmd, api):
    conn = _conn()
    t = cmd.get('table')
    limit = max(1, min(int(cmd.get('limit') or 20), 200))
    tables = [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    if t and t not in tables:
        raise CommandError('нет таблицы: %s' % t, code='no_table')
    out = {}
    for tb in ([t] if t else tables[:5]):
        cur = conn.execute('SELECT * FROM %s LIMIT %d' % (_ident(tb), limit))  # noqa: S608 — tb прошла проверку membership в tables; limit — int
        cols = [c[0] for c in cur.description]
        out[tb] = [dict(zip(cols, r)) for r in cur.fetchall()]
    return {'ok': True, 'view': out}


def h_db_doctor(cmd, api):
    conn = _conn()
    ok = conn.execute('PRAGMA integrity_check').fetchone()[0]
    return {'ok': ok == 'ok', 'integrity': ok, 'ro': True, 'applied': True}


# ---------- D: логи ----------
def h_log_list(cmd, api):
    d = str(_mod().LOGDIR)
    out = []
    if os.path.isdir(d):
        for f in os.listdir(d):
            if f.lower().endswith(('.txt', '.log')):
                p = os.path.join(d, f)
                out.append({'name': f, 'dir': d, 'size': os.path.getsize(p),
                            'mtime': os.path.getmtime(p)})
    out.sort(key=lambda x: x['mtime'], reverse=True)
    return {'ok': True, 'count': len(out), 'logs': out[:50]}


# ---------- E: операции ----------
def h_run(cmd, api):
    """read: сводка по своей БД и настройкам (фактический read-статус программы)."""
    return h_db_stats({}, api)


def h_execute(cmd, api):
    """write (apply): штатный build СВОИМ методом программы (атрибуты a.model/a.keep/a.full)."""
    a = argparse.Namespace(model=cmd.get('model'), keep=cmd.get('keep'),
                           full=bool(cmd.get('full')))
    res = _mod().cmd_build(a)
    return {'ok': True, 'result': res, 'applied': True}


def h_search(cmd, api):
    """read: смысловой поиск по своей локальной БД."""
    p = _db_path()
    if not os.path.isfile(p):
        raise CommandError('локальной БД нет: %s' % p, code='no_db')
    m = _mod()
    s = m.settings()
    model = cmd.get('model') or s.get('model') or 'nomic-embed-text-v2-moe:latest'
    q = str(cmd.get('q') or cmd.get('query') or '').strip()
    if not q:
        raise CommandError('пустой запрос', code='bad_request')
    top = max(1, min(int(cmd.get('top') or s.get('top') or 5), 200))
    try:
        qv = m.embed(model, ['search_query: ' + q])[0]
    except Exception as e:
        raise CommandError('ошибка эмбеддинга запроса: %s' % e, code='engine_error') from e
    conn = m.ro(p)
    rows = conn.execute('SELECT path,head,vec FROM chunks').fetchall()
    conn.close()
    scored = sorted(((m.cos(qv, m.vunpack(r[2])), r[0], r[1]) for r in rows), reverse=True)
    out = []
    seen = set()
    for sc_, path, head in scored:
        if path in seen:
            continue
        seen.add(path)
        out.append({'score': round(sc_, 3), 'path': path, 'head': head})
        if len(out) >= top:
            break
    return {'ok': True, 'count': len(out), 'results': out}


def build_api(base_dir=None, log=None):
    api = AgentApi(name='skills_index', version='v1', base_dir=base_dir, log=log)
    api.add('status', h_status, doc='статус: БД, настройки, лог')
    api.add('settings_get', h_settings_get, doc='настройки skills_index')
    api.add('settings_spec', h_settings_spec, doc='объявленный path + ключи')
    api.add('settings_set', h_settings_set, doc='записать настройку (apply)',
            read=False, meta={'key': 'строка', 'value': 'значение', 'apply': 'true'})
    api.add('db_info', h_db_info, doc='локальная БД: путь/таблицы')
    api.add('db_stats', h_db_stats, doc='строки по таблицам')
    api.add('db_query', h_db_query, doc='SELECT (только SELECT)',
            meta={'sql': 'SELECT ...', 'limit': 'число|100'})
    api.add('db_export', h_db_export, doc='выгрузка копии БД в папку программы (write, apply)',
            read=False, meta={'apply': 'true'})
    api.add('db_backup', h_db_backup, doc='бэкап копии БД (write, apply)', read=False,
            meta={'apply': 'true'})
    api.add('db_view', h_db_view, doc='снимок строк таблиц (read)',
            meta={'table': 'имя|пусто', 'limit': 'число|20'})
    api.add('db_doctor', h_db_doctor, doc='integrity_check (write, нужен apply)',
            read=False, meta={'apply': 'true'})
    api.add('log_list', h_log_list, doc='журналы (через модуль-владелец)')
    api.add('run', h_run, doc='read: сводка БД/настроек')
    api.add('execute', h_execute, doc='build индекса (write, нужен apply)', read=False,
            meta={'model': 'модель|из настроек', 'keep': 'число', 'full': 'true|false', 'apply': 'true'})
    api.add('search', h_search, doc='read: смысловой поиск по индексу',
            meta={'q': 'запрос', 'top': 'число|5', 'model': 'модель|из настроек'})
    return api


if __name__ == '__main__':
    a = build_api()
    print('skills_index API: команд →', len(a.schema()))
    for c in a.schema():
        print('  %-14s %s%s' % (c['cmd'], c['doc'], '  [WRITE]' if c['write'] else ''))
