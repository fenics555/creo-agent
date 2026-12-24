# -*- coding: utf-8 -*-
"""cmnm_scan_api_adapter.py — АДАПТЕР API для cmnm_scan (боевой, переносимый).

Команды (6) — класс Р, только чтение файлов Creo (Creo не нужен):
  A: status                  — состояние (roots, exclude, limit, log_dir)
  B: settings_get/settings_set (write, apply)
  E: run                     — сверка внутреннего имени (CMNM) с именем файла (read-only)
  D: log_list/log_tail       — журналы прогонов

СИГНАТУРЫ ДВИЖКА (сверены 29.11.2026 по cmnm_scan.py — НЕ угаданы):
  scan(roots, limit=0, progress=None, exclude=None) -> {'files':int,'nofield':int,
        'bad':[(полный_путь, внутр_имя, имя_файла), ...], 'seconds':float}
  exclude_list(exclude) -> список нормализованных путей
  missing_roots(roots) -> список отсутствующих папок
ПРАВИЛА ДОМА (SKILL_api.md): пути от __file__; write только с apply; чужие файлы не меняем.
"""
import importlib.util
import json
import os
import sys

from cmnm_scan_api import AgentApi, CommandError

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
    """Папка отчётов: из настроек (относительная — от HERE), иначе <HERE>\\log."""
    st = _load_settings()
    d = st.get('log_dir') or 'log'
    return d if os.path.isabs(d) else os.path.join(HERE, d)


# ---------- A: состояние ----------
def h_status(cmd, api):
    st = _load_settings()
    return {'ok': True, 'name': 'cmnm_scan', 'settings_file': _settings_path(),
            'roots': st.get('roots', []), 'exclude': st.get('exclude', []),
            'limit': st.get('limit'), 'log_dir': _log_dir()}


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
    # Сохраняем СТИЛЬ исходного файла: newline='' (LF, не CRLF) и наличие финального \n,
    # как было в файле до записи — иначе шум в git (у cmnm_scan исходник с \n, у dup_scan без).
    p = _settings_path()
    tail_nl = False
    try:
        with open(p, 'rb') as fh:
            tail_nl = fh.read()[-1:] == b'\n'
    except OSError:
        tail_nl = True
    with open(p, 'w', encoding='utf-8', newline='') as fh:
        json.dump(st, fh, ensure_ascii=False, indent=2)
        if tail_nl:
            fh.write('\n')
    return {'ok': True, 'key': key, 'new': st[key], 'applied': True}


# ---------- E: прогон (сверка CMNM) ----------
def _as_roots(cmd):
    r = cmd.get('roots')
    if r:
        return r if isinstance(r, list) else [x.strip() for x in str(r).split(';') if x.strip()]
    return _load_settings().get('roots') or []


def h_run(cmd, api):
    """Сверка внутреннего имени (CMNM) с именем файла. Read-only (ничего не пишет)."""
    d = _mod(api, 'cmnm_scan')
    st = _load_settings()
    roots = _as_roots(cmd)
    if not roots:
        raise CommandError('нет roots (ни в команде, ни в настройках)', code='no_roots')
    ex = cmd.get('exclude')
    if ex is None:
        ex = st.get('exclude') or []
    elif isinstance(ex, str):
        ex = [x.strip() for x in ex.split(';') if x.strip()]
    limit = int(cmd.get('limit', st.get('limit') or 0) or 0)
    res = d.scan(roots, limit=limit, exclude=ex)
    # res — СЛОВАРЬ: {'files','nofield','bad':[(full,nm,fn)],'seconds'}
    bad = [{'file': fn, 'internal': nm, 'path': full} for full, nm, fn in res['bad'][:200]]
    return {'ok': True, 'files': res.get('files'), 'nofield': res.get('nofield'),
            'mismatch': len(res.get('bad', [])), 'bad': bad,
            'missing_roots': d.missing_roots(roots),
            'seconds': round(res.get('seconds', 0), 2)}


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



def _h_db_no(cmd, api):
    raise CommandError('локальной БД в папке программы нет — группа C по эталону «при потребности» (frame_reference.json)', code='no_db')

def build_api(base_dir=None, log=None):
    """Собрать API cmnm_scan (класс Р: сверка имён read-only, Creo не нужен)."""
    api = AgentApi(name='cmnm_scan', version='v1', base_dir=base_dir, log=log)
    api.add('status', h_status, doc='состояние: roots/exclude/limit')
    api.add('settings_get', h_settings_get, doc='настройки cmnm_scan')
    api.add('settings_set', h_settings_set, doc='записать настройку (apply)',
            read=False, meta={'key': 'строка', 'value': 'значение', 'apply': 'true'})
    api.add('run', h_run, doc='сверка внутреннего имени (CMNM) с именем файла (read-only)',
            meta={'roots': 'список|из настроек', 'exclude': 'список папок',
                  'limit': 'число (0 = все)'})
    api.add('log_list', h_log_list, doc='журналы прогонов')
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
    print('cmnm_scan API: команд →', len(a.schema()))
    for c in a.schema():
        print('  %-14s %s%s' % (c['cmd'], c['doc'], '  [WRITE]' if c['write'] else ''))
