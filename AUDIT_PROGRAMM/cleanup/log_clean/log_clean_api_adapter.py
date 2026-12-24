# -*- coding: utf-8 -*-
"""log_clean_api_adapter.py — АДАПТЕР API для log_clean (боевой, переносимый).

Команды (7) — класс Р: уборка логов (перенос в корзину, НЕ удаление):
  A: status                  — состояние (root, days, mode, trash_days)
  B: settings_get/settings_set (write, apply)
  E: scan                    — план уборки (read-only)
  E: clean                   — уборка (WRITE: нужен apply; mode=trash переносит в корзину)
  D: log_list/log_tail       — журналы прогонов

СИГНАТУРЫ ДВИЖКА (сверены 29.11.2026 по engine.py — НЕ угаданы):
  scan(root=None, days_default=DEFAULT_DAYS) -> СПИСОК записей
        [{'folder','path','days','files','old','old_bytes','locked','newest','oldest'}]
  clean(root=None, mode='trash', days_default=DEFAULT_DAYS, report=True) -> отчёт-словарь
        {'когда','каталог','режим','перенесено':[...],'удалено':[...],'пропущено':[...],'байт'}
  get_retention() -> dict; save_retention(d) -> None.
ПРАВИЛА ДОМА (SKILL_api.md): пути от __file__; write только с apply; уборка НЕ удаляет навсегда (корзина).
ВНИМАНИЕ: LOG_ROOT/RETENTION_FILE в движке — жёсткие (D:\\AI\\tmp\\log, retention.json) — дом-исключение для лога.
"""
import importlib.util
import json
import os
import sys

from log_clean_api import AgentApi, CommandError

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
    """Журналы уборки: D:\\AI\\tmp\\log\\log_clean (как в движке), fallback <HERE>\\log."""
    d = os.path.join('D:', os.sep, 'AI', 'log', 'log_clean')
    return d if os.path.isdir(os.path.dirname(d)) else os.path.join(HERE, 'log')


# ---------- A: состояние ----------
def h_status(cmd, api):
    d = _mod(api, 'engine')
    st = _load_settings()
    return {'ok': True, 'name': 'log_clean', 'settings_file': _settings_path(),
            'root': st.get('root'), 'days': st.get('days'), 'mode': st.get('mode'),
            'trash_days': st.get('trash_days'),
            'retention': d.get_retention(), 'log_dir': _log_dir()}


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


# ---------- E: scan (план уборки, read) ----------
def _root(cmd):
    return cmd.get('root') or _load_settings().get('root')


def h_scan(cmd, api):
    """План уборки: сколько файлов и что старше срока. Read-only."""
    d = _mod(api, 'engine')
    rows = d.scan(_root(cmd))
    old = sum(r.get('old', 0) for r in rows)
    old_bytes = sum(r.get('old_bytes', 0) for r in rows)
    return {'ok': True, 'folders': len(rows), 'old': old, 'old_bytes': old_bytes,
            'plan': rows[:200]}


# ---------- E: clean (уборка, WRITE) ----------
def h_clean(cmd, api):
    """Уборка логов. WRITE: каркас требует apply=true. mode=trash (корзина) | delete."""
    d = _mod(api, 'engine')
    st = _load_settings()
    mode = cmd.get('mode') or st.get('mode') or 'trash'
    report = bool(cmd.get('report', True))
    rep = d.clean(_root(cmd), mode=mode, report=report)
    return {'ok': True, 'когда': rep.get('когда'), 'режим': rep.get('режим'),
            'перенесено': len(rep.get('перенесено', [])),
            'удалено': len(rep.get('удалено', [])),
            'пропущено': len(rep.get('пропущено', [])),
            'байт': rep.get('байт'),
            'detail': rep.get('перенесено', [])[:100]}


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
    """Собрать API log_clean (класс Р: scan read; clean write — только с apply)."""
    api = AgentApi(name='log_clean', version='v1', base_dir=base_dir, log=log)
    api.add('status', h_status, doc='состояние: root/days/mode + retention')
    api.add('settings_get', h_settings_get, doc='настройки log_clean')
    api.add('settings_set', h_settings_set, doc='записать настройку (apply)',
            read=False, meta={'key': 'строка', 'value': 'значение', 'apply': 'true'})
    api.add('scan', h_scan, doc='план уборки: что старше срока (read-only)',
            meta={'root': 'папка|из настроек'})
    api.add('clean', h_clean, doc='уборка логов (WRITE: нужен apply; mode=trash|delete)',
            read=False, meta={'root': 'папка|из настроек', 'mode': 'trash|delete',
                              'report': 'true', 'apply': 'true'})
    api.add('log_list', h_log_list, doc='журналы уборки')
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
    print('log_clean API: команд →', len(a.schema()))
    for c in a.schema():
        print('  %-14s %s%s' % (c['cmd'], c['doc'], '  [WRITE]' if c['write'] else ''))
