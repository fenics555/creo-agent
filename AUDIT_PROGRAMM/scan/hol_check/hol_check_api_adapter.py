# -*- coding: utf-8 -*-
"""hol_check_api_adapter.py — АДАПТЕР API для hol_check (боевой, переносимый).

Команды (6) — класс Р: проверка таблиц отверстий (.hol), только чтение:
  A: status                  — состояние (hole_root, show_ok, log_dir)
  B: settings_get/settings_set (write, apply)
  E: run                     — проверка .hol (read-only, ищет разорванные имена колонок)
  D: log_list/log_tail       — журналы/CSV прогонов

СИГНАТУРЫ ДВИЖКА (сверены 29.11.2026 по hol_check.py — НЕ угаданы):
  scan(dirs=None) -> {'files':[пути], 'missing':[пути],
        'rows':[{'file','path','id','verdict','note'}], 'errors':N, 'warns':N, 'checked':N}
  write_report(res, secs=0.0) -> (путь .md-отчёта, путь .csv)
  main(argv) — argv[0] = имя скрипта, argv[1:] = папки.
ПРАВИЛА ДОМА (SKILL_api.md): пути от __file__; write только с apply; Z: — только чтение.
ВНИМАНИЕ: LOG_DIR/REPORT_DIR в движке — жёсткие (D:\\AI\\tmp\\log\\hol_check, D:\\AI\\tmp\\log\\reports) — дом-исключение.
"""
import importlib.util
import json
import os
import sys

from hol_check_api import AgentApi, CommandError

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
    """Папка CSV-логов движка: жёсткий D:\\AI\\tmp\\log\\hol_check, fallback <HERE>\\log."""
    st = _load_settings()
    d = st.get('log_dir') or os.path.join('D:', os.sep, 'AI', 'log', 'hol_check')
    if os.path.isabs(d):
        return d if os.path.isdir(os.path.dirname(d)) else os.path.join(HERE, 'log')
    return os.path.join(HERE, d)


# ---------- A: состояние ----------
def h_status(cmd, api):
    st = _load_settings()
    return {'ok': True, 'name': 'hol_check', 'settings_file': _settings_path(),
            'hole_root': st.get('hole_root'), 'show_ok': st.get('show_ok'),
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
    # Сохраняем СТИЛЬ исходного файла (LF + финальный \n как было) — иначе шум в git.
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


# ---------- E: прогон (проверка .hol) ----------
def _as_dirs(cmd, d):
    r = cmd.get('dirs')
    if r:
        return r if isinstance(r, list) else [x.strip() for x in str(r).split(';') if x.strip()]
    root = cmd.get('hole_root') or _load_settings().get('hole_root')
    if root:
        return [root, os.path.join(root, 'СТАРОЕ')]
    return None  # движок возьмёт DEFAULT_DIRS


def h_run(cmd, api):
    """Проверка таблиц отверстий (.hol). Read-only (кроме записи отчёта при report=true)."""
    d = _mod(api, 'hol_check')
    dirs = _as_dirs(cmd, d)
    res = d.scan(dirs)
    rows = res.get('rows', [])
    bad = [r for r in rows if r.get('verdict') != 'ok']
    report = None
    if cmd.get('report'):
        report = d.write_report(res, 0.0)
    return {'ok': True, 'checked': res.get('checked'), 'files': len(res.get('files', [])),
            'missing': res.get('missing', []), 'errors': res.get('errors'),
            'warns': res.get('warns'), 'rows': len(rows),
            'issues': [{'file': r.get('file'), 'id': r.get('id'), 'verdict': r.get('verdict'),
                        'note': r.get('note')} for r in bad[:200]],
            'report': report}


# ---------- D: логи ----------
def h_log_list(cmd, api):
    d = _log_dir()
    out = []
    if os.path.isdir(d):
        for f in os.listdir(d):
            if f.lower().endswith(('.txt', '.log', '.csv')):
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
    """Собрать API hol_check (класс Р: проверка .hol read-only; отчёт — по флагу report)."""
    api = AgentApi(name='hol_check', version='v1', base_dir=base_dir, log=log)
    api.add('status', h_status, doc='состояние: hole_root/show_ok')
    api.add('settings_get', h_settings_get, doc='настройки hol_check')
    api.add('settings_set', h_settings_set, doc='записать настройку (apply)',
            read=False, meta={'key': 'строка', 'value': 'значение', 'apply': 'true'})
    api.add('run', h_run, doc='проверка таблиц отверстий .hol (read-only)',
            meta={'dirs': 'список папок|из настроек', 'report': 'true = писать отчёт'})
    api.add('log_list', h_log_list, doc='журналы/CSV прогонов')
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
    print('hol_check API: команд →', len(a.schema()))
    for c in a.schema():
        print('  %-14s %s%s' % (c['cmd'], c['doc'], '  [WRITE]' if c['write'] else ''))
