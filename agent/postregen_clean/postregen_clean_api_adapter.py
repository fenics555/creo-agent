# -*- coding: utf-8 -*-
"""postregen_clean_api_adapter.py — АДАПТЕР API для postregen_clean (боевой, переносимый).

Команды (7) — класс Ж: очистка пост-регенерации в моделях (план + применение):
  A: status                  — состояние (root, mask, postregen)
  B: settings_get/settings_set (write, apply)
  E: plan                    — построить план очистки (read-only, без Creo)
  E: apply                   — применить план (WRITE: нужен apply + живой CREOSON/Creo)
  D: log_list/log_tail       — журналы

СИГНАТУРЫ ДВИЖКА (сверены 29.11.2026 — НЕ угаданы):
  plan.build_plan(root=None, mask="*.asm", limit=MAX_FILES, postregen=True, param_masks="",
        rename_map="", need_stack=True, only=None, on_step=None) -> план;
  plan.write_plan(plan) -> путь; apply.apply_plan(plan, approve=False, dry_run=False, on_log=None) -> res (требует CREOSON).
ПРАВИЛА ДОМА (SKILL_api.md): пути от __file__; write только с apply; Creo нужен ТОЛЬКО для apply.
"""
import importlib.util
import json
import os
import sys

from postregen_clean_api import AgentApi, CommandError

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
    return {'ok': True, 'name': 'postregen_clean', 'settings_file': _settings_path(),
            'root': st.get('root'), 'mask': st.get('mask'), 'postregen': st.get('postregen'),
            'log_dir': _log_dir()}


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
    """Построить план очистки пост-регенерации. Read-only, Creo НЕ нужен."""
    d = _mod(api, 'plan')
    st = _load_settings()
    root = cmd.get('root') or st.get('root')
    mask = cmd.get('mask') or st.get('mask') or '*.asm'
    postregen = cmd.get('postregen')
    if postregen is None:
        postregen = str(st.get('postregen', 'да')).lower() in ('да', 'true', '1', 'yes')
    only = cmd.get('only') or None
    plan = d.build_plan(root=root, mask=mask, postregen=bool(postregen),
                        param_masks=cmd.get('param_masks') or st.get('param_masks') or '',
                        rename_map=cmd.get('rename_map') or st.get('rename_map') or '',
                        need_stack=not bool(cmd.get('no_stack')), only=only)
    write_path = None
    if cmd.get('save'):
        write_path = d.write_plan(plan)
    steps = plan.get('steps', []) if isinstance(plan, dict) else []
    return {'ok': True, 'root': (plan or {}).get('root'), 'total': (plan or {}).get('total'),
            'counts': (plan or {}).get('counts'), 'steps': steps[:200], 'saved': write_path}


# ---------- E: apply (WRITE, требует Creo) ----------
def h_apply(cmd, api):
    """Применить план очистки. WRITE: нужен apply=true; требует ЖИВОЙ CREOSON/Creo."""
    d = _mod(api, 'plan')
    ap = _mod(api, 'apply')
    st = _load_settings()
    root = cmd.get('root') or st.get('root')
    mask = cmd.get('mask') or st.get('mask') or '*.asm'
    postregen = cmd.get('postregen')
    if postregen is None:
        postregen = str(st.get('postregen', 'да')).lower() in ('да', 'true', '1', 'yes')
    plan = d.build_plan(root=root, mask=mask, postregen=bool(postregen),
                        param_masks=cmd.get('param_masks') or st.get('param_masks') or '',
                        rename_map=cmd.get('rename_map') or st.get('rename_map') or '',
                        need_stack=False, only=cmd.get('only') or None)
    dry = bool(cmd.get('dry_run'))
    logs = []
    res = ap.apply_plan(plan, approve=bool(cmd.get('approve')), dry_run=dry,
                        on_log=lambda s: logs.append(str(s)))
    return {'ok': True, 'dry_run': dry, 'result': res, 'log': logs[-50:]}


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
    """Собрать API postregen_clean (класс Ж: plan read; apply write — только с apply)."""
    api = AgentApi(name='postregen_clean', version='v1', base_dir=base_dir, log=log)
    api.add('status', h_status, doc='состояние: root/mask/postregen')
    api.add('settings_get', h_settings_get, doc='настройки postregen_clean')
    api.add('settings_set', h_settings_set, doc='записать настройку (apply)',
            read=False, meta={'key': 'строка', 'value': 'значение', 'apply': 'true'})
    api.add('plan', h_plan, doc='план очистки пост-регенерации (read-only, без Creo)',
            meta={'root': 'папка|из настроек', 'mask': 'маска файлов', 'postregen': 'true|false', 'save': 'true'})
    api.add('apply', h_apply, doc='применить план (WRITE: нужен apply; требует CREOSON/Creo)',
            read=False, meta={'root': 'папка', 'mask': 'маска', 'dry_run': 'true', 'apply': 'true'})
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
    print('postregen_clean API: команд →', len(a.schema()))
    for c in a.schema():
        print('  %-14s %s%s' % (c['cmd'], c['doc'], '  [WRITE]' if c['write'] else ''))
