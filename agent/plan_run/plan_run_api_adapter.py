# -*- coding: utf-8 -*-
"""plan_run_api_adapter.py — АДАПТЕР API для plan_run (боевой, переносимый).

Команды (6) — класс Ж: запуск планов задач (проверка плана + исполнение):
  A: status                  — состояние (версия, модули)
  E: validate                — проверить план (read)
  E: from_bp                 — план из batch_params (read)
  E: run                     — исполнить план (WRITE: нужен apply; требует CREOSON/Creo)
  D: log_list/log_tail       — журналы

СИГНАТУРЫ ДВИЖКА (сверены 29.11.2026 — НЕ угаданы):
  plan_fmt.validate(plan) -> список ошибок; plan_fmt.from_batch_params(bp) -> план;
  plan_fmt.save_plan(plan, out_dir) -> путь; plan_fmt.load_plan(path) -> план; plan_fmt.brief(plan, limit) -> текст;
  runner.run_plan(plan, approve=False, dry_run=False, on_log=None) -> {rc, detail, results}.
ПРАВИЛА ДОМА (SKILL_api.md): пути от __file__; write только с apply; Creo нужен ТОЛЬКО для run.
"""
import importlib.util
import json
import os
import sys

from plan_run_api import AgentApi, CommandError

HERE = os.path.dirname(os.path.abspath(__file__))
PARENT = os.path.dirname(HERE)


def _load(name):
    for p in (HERE, PARENT):
        if p not in sys.path:
            sys.path.insert(0, p)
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


def _log_dir():
    return os.path.join(HERE, 'log')


# ---------- A: состояние ----------
def h_status(cmd, api):
    d = _mod(api, 'runner')
    return {'ok': True, 'name': 'plan_run', 'version': str(getattr(d, 'APP_VERSION', '')),
            'log_dir': _log_dir()}


# ---------- E: план (read) ----------
def h_validate(cmd, api):
    f = _mod(api, 'plan_fmt')
    plan = cmd.get('plan')
    if not isinstance(plan, dict):
        raise CommandError('нет plan (объект)', code='bad_request')
    errs = f.validate(plan)
    return {'ok': True, 'valid': not errs, 'errors': errs,
            'brief': f.brief(plan) if cmd.get('brief') else None}


def h_from_bp(cmd, api):
    f = _mod(api, 'plan_fmt')
    bp = cmd.get('bp') or cmd.get('plan')
    if not isinstance(bp, dict):
        raise CommandError('нет bp (план batch_params)', code='bad_request')
    plan = f.from_batch_params(bp)
    return {'ok': True, 'plan': plan, 'brief': f.brief(plan) if cmd.get('brief') else None}


# ---------- E: run (WRITE) ----------
def h_run(cmd, api):
    """Исполнить план. WRITE: нужен apply=true; требует ЖИВОЙ CREOSON/Creo."""
    r = _mod(api, 'runner')
    plan = cmd.get('plan')
    if not isinstance(plan, dict):
        raise CommandError('нет plan (объект)', code='bad_request')
    logs = []
    res = r.run_plan(plan, approve=bool(cmd.get('approve')), dry_run=bool(cmd.get('dry_run')),
                     on_log=lambda s: logs.append(str(s)))
    return {'ok': True, 'rc': res.get('rc'), 'detail': res.get('detail'),
            'results': res.get('results', [])[:200], 'log': logs[-50:]}


# ---------- D: логи ----------
def h_log_list(cmd, api):
    d = _log_dir()
    out = []
    if os.path.isdir(d):
        for f in os.listdir(d):
            if f.lower().endswith(('.txt', '.log', '.json')):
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



def _h_db_no(cmd, api):
    raise CommandError('локальной БД в папке программы нет — группа C по эталону «при потребности» (frame_reference.json)', code='no_db')

def build_api(base_dir=None, log=None):
    """Собрать API plan_run (класс Ж: validate/from_bp read; run write — только с apply)."""
    api = AgentApi(name='plan_run', version='v1', base_dir=base_dir, log=log)
    api.add('status', h_status, doc='состояние: версия')
    api.add('validate', h_validate, doc='проверить план (read-only)', meta={'plan': 'объект плана', 'brief': 'true'})
    api.add('from_bp', h_from_bp, doc='план из batch_params (read-only)', meta={'bp': 'план batch_params', 'brief': 'true'})
    api.add('run', h_run, doc='исполнить план (WRITE: нужен apply; требует CREOSON/Creo)',
            read=False, meta={'plan': 'объект плана', 'dry_run': 'true', 'apply': 'true'})
    api.add('log_list', h_log_list, doc='журналы')
    api.add('log_tail', h_log_tail, doc='последние строки журнала',
            meta={'name': 'файл|свежий', 'lines': 'число'})
    api.add('db_info', _h_db_no, doc='локальная БД — честный отказ (нет)')
    api.add('db_stats', _h_db_no, doc='локальная БД — честный отказ (нет)')
    api.add('db_view', _h_db_no, doc='локальная БД — честный отказ (нет)')
    api.add('db_query', _h_db_no, doc='локальная БД — честный отказ (нет)')
    api.add('db_export', _h_db_no, doc='локальная БД — честный отказ (нет)', read=False, meta={'apply': 'true'})
    api.add('db_backup', _h_db_no, doc='локальная БД — честный отказ (нет)', read=False, meta={'apply': 'true'})
    api.add('db_doctor', _h_db_no, doc='локальная БД — честный отказ (нет)', read=False, meta={'apply': 'true'})
    return api


if __name__ == '__main__':
    a = build_api()
    print('plan_run API: команд →', len(a.schema()))
    for c in a.schema():
        print('  %-14s %s%s' % (c['cmd'], c['doc'], '  [WRITE]' if c['write'] else ''))