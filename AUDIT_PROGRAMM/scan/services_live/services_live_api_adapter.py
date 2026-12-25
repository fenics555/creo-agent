# -*- coding: utf-8 -*-
"""services_live_api_adapter.py — АДАПТЕР API для services_live (боевой, переносимый).

Команды (5) — класс Р: проверка живых сервисов дома (порты):
  A: status                  — состояние (список сервисов)
  B: settings_get/settings_set (write, apply)
  E: check                   — проверить сервисы (read-only)
  D: log_list/log_tail       — журналы

СИГНАТУРЫ ДВИЖКА (сверены 29.11.2026 по services_live.py — НЕ угаданы):
  check() -> {'ok':bool, 'services':[{name,port,alive,health,required,good}], 'agent_pid':{ok,why}};
  alive(port,host,timeout) -> bool; default_services() -> список; settings() -> dict; render(res) -> текст.
ОСОБЕННОСТЬ: у services_live НЕТ окна (класс B) — API-поток поднимается батником services_live_api.bat.
ПРАВИЛА ДОМА (SKILL_api.md): пути от __file__; только чтение (проверка портов).
"""
import importlib.util
import json
import os
import sys

from services_live_api import AgentApi, CommandError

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
    d = _mod(api, 'services_live')
    sp = _settings_path()
    names = [s.get('name') for s in d.default_services()]
    checks = {
        'config:settings': [{'componentType': 'system',
                             'status': 'pass' if os.path.isfile(sp) else 'warn'}],
        'services:registry': [{'componentType': 'component',
                               'observedValue': len(names), 'observedUnit': 'count',
                               'status': 'pass' if names else 'warn'}],
    }
    overall = 'pass' if all(e.get('status') == 'pass'
                            for arr in checks.values() for e in arr) else 'warn'
    # прежние поля сохранены — прежние читатели status не ломаются
    return {'ok': True, 'name': 'services_live', 'settings_file': sp,
            'services': names, 'log_dir': _log_dir(),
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


# ---------- E: проверка (read) ----------
def h_check(cmd, api):
    d = _mod(api, 'services_live')
    res = d.check()
    return {'ok': True, 'all_ok': res.get('ok'), 'services': res.get('services', []),
            'agent_pid': res.get('agent_pid', {}),
            'text': d.render(res) if cmd.get('text') else None}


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



def h_schema(cmd, api):
    return {'ok': True, 'name': api.name, 'version': api.version,
            'commands': api.schema()}

def _h_db_no(cmd, api):
    raise CommandError('локальной БД в папке программы нет — группа C по эталону «при потребности» (frame_reference.json)', code='no_db')

def h_db_health(cmd, api):
    # БД нет — честный непротиворечивый ответ (tool.json: «локальная БД — честный отказ (нет)»)
    return {'ok': True, 'db': 'not_applicable', 'path': None, 'size': 0,
            'integrity': 'no_db', 'why': 'реестра БД у services_live нет — проверка портов'}

def build_api(base_dir=None, log=None):
    """Собрать API services_live (класс Р: проверка портов read-only)."""
    api = AgentApi(name='services_live', version='v1', base_dir=base_dir, log=log)
    api.add('status', h_status, doc='состояние: список сервисов')
    api.add('schema', h_schema, doc='контракт команд (JSON Schema)')
    api.add('settings_get', h_settings_get, doc='настройки services_live')
    api.add('settings_set', h_settings_set, doc='записать настройку (apply)',
            read=False, meta={'key': 'строка', 'value': 'значение', 'apply': 'true'})
    api.add('check', h_check, doc='проверить живые сервисы (read-only)',
            meta={'text': 'true = человекочитаемый вид'})
    api.add('log_list', h_log_list, doc='журналы')
    api.add('log_tail', h_log_tail, doc='последние строки журнала',
            meta={'name': 'файл|свежий', 'lines': 'число'})
    api.add('db_info', _h_db_no, doc='локальная БД — честный отказ (нет)')
    api.add('db_health', h_db_health, doc='локальная БД — честный ответ: не применимо (нет БД)')
    api.add('db_maintenance', _h_db_no, doc='локальная БД — честный отказ (нет)', read=False, meta={'apply': 'true'})
    api.add('db_stats', _h_db_no, doc='локальная БД — честный отказ (нет)')
    api.add('db_view', _h_db_no, doc='локальная БД — честный отказ (нет)')
    api.add('db_query', _h_db_no, doc='локальная БД — честный отказ (нет)')
    api.add('db_export', _h_db_no, doc='локальная БД — честный отказ (нет)', read=False, meta={'apply': 'true'})
    api.add('db_backup', _h_db_no, doc='локальная БД — честный отказ (нет)', read=False, meta={'apply': 'true'})
    api.add('db_doctor', _h_db_no, doc='локальная БД — честный отказ (нет)', read=False, meta={'apply': 'true'})
    return api


if __name__ == '__main__':
    a = build_api()
    print('services_live API: команд →', len(a.schema()))
    for c in a.schema():
        print('  %-14s %s%s' % (c['cmd'], c['doc'], '  [WRITE]' if c['write'] else ''))