# -*- coding: utf-8 -*-
r"""copy_api_adapter.py — АДАПТЕР API для copy (боевой, переносимый).

Группы A–E по frame_reference.json. Сигнатуры движка сверены (нога 14, copy_server.py):
  load_port(default=PORT), log_line(s), sweep_tmp(hours), port_busy(host, port).
settings — по объявлению tool.json (settings/settings.json).
Костыль копии (copy_server.py:5 — этикетка data\copy_settings.json при фактическом
settings\settings.json) — СНЯТ (нога 15, шаг 5.3): этикетка унифицирована по объявленному
адресу плана §5.3 (решение 3). Адаптер его не повторяет.
Переносимость: пути от __file__, жёстких дисков в адаптере нет (лог — через модуль).
"""
import importlib.util
import json
import os
import shutil
import sys
import time

from copy_api import AgentApi, CommandError

HERE = os.path.dirname(os.path.abspath(__file__))
SETTINGS = os.path.join(HERE, 'settings', 'settings.json')


def _mod():
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    spec = importlib.util.spec_from_file_location('copy_server', os.path.join(HERE, 'copy_server.py'))
    m = importlib.util.module_from_spec(spec)
    sys.modules['copy_server'] = m
    spec.loader.exec_module(m)
    return m


def _settings():
    if not os.path.isfile(SETTINGS):
        return {}
    with open(SETTINGS, encoding='utf-8') as fh:
        return json.load(fh)


# ---------- A: жизнь ----------
def h_status(cmd, api):
    m = _mod()
    return {'ok': True, 'name': 'copy', 'settings_declared': 'settings/settings.json',
            'settings_file': SETTINGS, 'port': m.load_port(), 'log_dir': str(m.LOG_DIR),
            'tmp_dir': str(m.TMP_DIR)}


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


# ---------- C: база ----------
def h_db_info(cmd, api):
    raise CommandError('локальной БД в папке программы нет — группа C по эталону «при потребности»',
                       code='no_db')


# ---------- D: логи ----------
def h_log_list(cmd, api):
    d = str(_mod().LOG_DIR)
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
    r = h_log_list({}, api)
    if not r['logs']:
        raise CommandError('логов не найдено', code='no_logs')
    name = cmd.get('name') or r['logs'][0]['name']
    path = os.path.join(r['logs'][0]['dir'], name)
    if not os.path.isfile(path):
        raise CommandError('лог не найден: %s' % path, code='no_log')
    with open(path, encoding='utf-8', errors='replace') as fh:
        lines = fh.readlines()
    return {'ok': True, 'file': path, 'total_lines': len(lines),
            'returned': min(n, len(lines)), 'lines': [x.rstrip('\n') for x in lines[-n:]]}


# ---------- E: операции ----------
def h_run(cmd, api):
    """read: сводка временных папок службы (маркированных TMP_PREFIX/TMP_MARK), ничего не удаляет."""
    m = _mod()
    n = 0
    try:
        for f in os.listdir(str(m.TMP_DIR)):
            if f.startswith(m.TMP_PREFIX) or f.endswith(m.TMP_MARK):
                n += 1
    except OSError:
        pass
    return {'ok': True, 'tmp_marked': n, 'tmp_dir': str(m.TMP_DIR),
            'hours_setting': int(_settings().get('sweep_hours', 24))}


def h_execute(cmd, api):
    """write (apply): штатная самоочистка — sweep_tmp СВОИМ методом программы."""
    m = _mod()
    removed = m.sweep_tmp(int(cmd.get('hours') or _settings().get('sweep_hours', 24)))
    return {'ok': True, 'removed': removed, 'applied': True}



def _h_db_no(cmd, api):
    raise CommandError('локальной БД в папке программы нет — группа C по эталону «при потребности» (frame_reference.json)', code='no_db')

def build_api(base_dir=None, log=None):
    api = AgentApi(name='copy', version='v1', base_dir=base_dir, log=log)
    api.add('status', h_status, doc='состояние: порт, настройки, лог, tmp')
    api.add('settings_get', h_settings_get, doc='настройки copy')
    api.add('settings_spec', h_settings_spec, doc='объявленный path + ключи')
    api.add('settings_set', h_settings_set, doc='записать настройку (apply)',
            read=False, meta={'key': 'строка', 'value': 'значение', 'apply': 'true'})
    api.add('db_info', h_db_info, doc='локальная БД (нет — честный ответ)')
    api.add('log_list', h_log_list, doc='журналы')
    api.add('log_tail', h_log_tail, doc='последние строки журнала',
            meta={'name': 'файл|свежий', 'lines': 'число'})
    api.add('run', h_run, doc='сводка tmp (read, ничего не удаляет)')
    api.add('execute', h_execute, doc='самоочистка tmp (write, нужен apply)',
            read=False, meta={'hours': 'число|24', 'apply': 'true'})
    api.add('db_stats', _h_db_no, doc='локальная БД — честный отказ (нет)')
    api.add('db_view', _h_db_no, doc='локальная БД — честный отказ (нет)')
    api.add('db_query', _h_db_no, doc='локальная БД — честный отказ (нет)')
    api.add('db_export', _h_db_no, doc='локальная БД — честный отказ (нет)', read=False, meta={'apply': 'true'})
    api.add('db_backup', _h_db_no, doc='локальная БД — честный отказ (нет)', read=False, meta={'apply': 'true'})
    api.add('db_doctor', _h_db_no, doc='локальная БД — честный отказ (нет)', read=False, meta={'apply': 'true'})
    return api


if __name__ == '__main__':
    a = build_api()
    print('copy API: команд →', len(a.schema()))
    for c in a.schema():
        print('  %-14s %s%s' % (c['cmd'], c['doc'], '  [WRITE]' if c['write'] else ''))
    a.start()
    while True:
        time.sleep(30)
