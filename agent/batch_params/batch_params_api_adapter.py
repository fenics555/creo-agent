# -*- coding: utf-8 -*-
"""batch_params_api_adapter.py — АДАПТЕР API для batch_params (боевой, переносимый).

Команды (7) — класс Р: пакетная правка параметров моделей (план + применение):
  A: status                  — состояние (root)
  B: settings_get/settings_set (write, apply)
  E: plan                    — построить план (read-only, без Creo)
  E: apply                   — применить план (WRITE: нужен apply + живой CREOSON/Creo)
  D: log_list/log_tail       — журналы

СИГНАТУРЫ ДВИЖКА (сверены 29.11.2026 — НЕ угаданы):
  plan.build_plan(root=None, params=None, limit=MAX_FILES, only=None) -> {root,missing,files,params,steps,counts,total,will_change,generated};
  plan.write_plan(plan) -> путь; plan.find_models(root, limit) -> (files, missing); plan.parse_params(items) -> params;
  apply.apply_plan(plan, approve=False, copy_only=True, dry_run=False, on_log=None) -> res (требует CREOSON);
  apply.creoson_alive(timeout) -> bool.
ПРАВИЛА ДОМА (SKILL_api.md): пути от __file__; write только с apply; Creo нужен ТОЛЬКО для apply.
"""
import importlib.util
import json
import os
import sys

from batch_params_api import AgentApi, CommandError

HERE = os.path.dirname(os.path.abspath(__file__))
PARENT = os.path.dirname(HERE)   # корень агента
# Движок plan.py импортирует `creo_read`, который живёт в plm_reader (находка 30.11.2026:
# сам `python plan.py` падает с ModuleNotFoundError — дефект движка; адаптер даёт путь явно).
# V242 (Этап 2): plm_reader — самостоятельный проект, путь даёт plm_bridge (один хозяин).
if PARENT not in sys.path:
    sys.path.insert(0, PARENT)
import plm_bridge as _BR           # noqa: E402
PLM = str(_BR.program_dir())
TOOLS = str(_BR.TOOLS_DIR)


def _load(name):
    for p in (HERE, PARENT, TOOLS, PLM):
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
    st = _load_settings()
    return {'ok': True, 'name': 'batch_params', 'settings_file': _settings_path(),
            'root': st.get('root'), 'log_dir': _log_dir()}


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


# ---------- E: plan (read) ----------
def h_plan(cmd, api):
    """Построить план правки параметров. Read-only, Creo НЕ нужен."""
    d = _mod(api, 'plan')
    st = _load_settings()
    root = cmd.get('root') or st.get('root')
    params = cmd.get('params')
    only = cmd.get('only')
    plan = d.build_plan(root=root, params=params, only=only)
    write_path = None
    if cmd.get('save') and not plan.get('error'):
        write_path = d.write_plan(plan)
    return {'ok': True, 'error': plan.get('error'), 'root': plan.get('root'),
            'files': len(plan.get('files', [])), 'params': plan.get('params'),
            'total': plan.get('total'), 'counts': plan.get('counts'),
            'will_change': plan.get('will_change'), 'steps': plan.get('steps', [])[:200],
            'saved': write_path}


# ---------- E: apply (WRITE, требует Creo) ----------
def h_apply(cmd, api):
    """Применить план. WRITE: нужен apply=true; требует ЖИВОЙ CREOSON/Creo."""
    d = _mod(api, 'plan')
    ap = _mod(api, 'apply')
    st = _load_settings()
    root = cmd.get('root') or st.get('root')
    plan = d.build_plan(root=root, params=cmd.get('params'), only=cmd.get('only'))
    if plan.get('error'):
        raise CommandError(plan['error'], code='bad_plan')
    dry = bool(cmd.get('dry_run'))
    res = ap.apply_plan(plan, approve=bool(cmd.get('approve')), copy_only=bool(cmd.get('copy_only', True)),
                        dry_run=dry)
    return {'ok': True, 'dry_run': dry, 'result': res}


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
    """Собрать API batch_params (класс Р: plan read; apply write — только с apply)."""
    api = AgentApi(name='batch_params', version='v1', base_dir=base_dir, log=log)
    api.add('status', h_status, doc='состояние: root')
    api.add('settings_get', h_settings_get, doc='настройки batch_params')
    api.add('settings_set', h_settings_set, doc='записать настройку (apply)',
            read=False, meta={'key': 'строка', 'value': 'значение', 'apply': 'true'})
    api.add('plan', h_plan, doc='план правки параметров (read-only, без Creo)',
            meta={'root': 'папка|из настроек', 'params': 'список ИМЯ=ЗНАЧЕНИЕ', 'only': 'список файлов', 'save': 'true'})
    api.add('apply', h_apply, doc='применить план (WRITE: нужен apply; требует CREOSON/Creo)',
            read=False, meta={'params': 'ИМЯ=ЗНАЧЕНИЕ', 'root': 'папка', 'dry_run': 'true', 'apply': 'true'})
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
    print('batch_params API: команд →', len(a.schema()))
    for c in a.schema():
        print('  %-14s %s%s' % (c['cmd'], c['doc'], '  [WRITE]' if c['write'] else ''))
