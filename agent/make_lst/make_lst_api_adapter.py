# -*- coding: utf-8 -*-
"""make_lst_api_adapter.py — АДАПТЕР API для make_lst (боевой, переносимый).

Команды (7) — класс Р: сборка файла ограничений list.lst для Creo:
  A: status                  — состояние (target, refs, log_dir)
  B: settings_get/settings_set (write, apply)
  E: build                   — собрать текст list.lst (read-only, без записи)
  E: write                   — записать list.lst (WRITE: нужен apply; бэкап в _pre)
  D: log_list/log_tail       — журналы прогонов

СИГНАТУРЫ ДВИЖКА (сверены 29.11.2026 по make_lst.py — НЕ угаданы):
  build() -> ТЕКСТ (строка, CRLF) — ничего не пишет;
  write_file(target, text, log=print) -> True (пишет cp1251 + бэкап в _pre + проверка чтением);
  check_against_refs(refs_path, log) -> None; _cfg() -> dict.
ПРАВИЛА ДОМА (SKILL_api.md): пути от __file__; write только с apply; запись файла — с бэкапом.
ВНИМАНИЕ: цель по умолчанию — на шаре Z: (TARGET из настроек). Запись на Z: = только с явного apply.
"""
import importlib.util
import json
import os
import sys

from make_lst_api import AgentApi, CommandError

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
    st = _load_settings()
    d = st.get('log_dir') or 'log'
    return d if os.path.isabs(d) else os.path.join(HERE, d)


# ---------- A: состояние ----------
def h_status(cmd, api):
    d = _mod(api, 'make_lst')
    st = _load_settings()
    return {'ok': True, 'name': 'make_lst', 'settings_file': _settings_path(),
            'target': st.get('target') or str(d.TARGET), 'refs': st.get('refs'),
            'log_dir': _log_dir(), 'defs': len(getattr(d, 'DEFS', []))}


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


# ---------- E: build (текст, read) ----------
def h_build(cmd, api):
    """Собрать текст list.lst (read-only, ничего не пишет). Возвращает текст (можно preview)."""
    d = _mod(api, 'make_lst')
    text = d.build()
    lines = text.splitlines()
    return {'ok': True, 'bytes': len(text.encode('cp1251', errors='replace')),
            'lines': len(lines), 'preview': lines[:40] if cmd.get('preview') else None,
            'text': text if cmd.get('full') else None}


# ---------- E: write (запись, WRITE) ----------
def h_write(cmd, api):
    """Записать list.lst. WRITE: каркас требует apply=true. Бэкап прежнего — в _pre рядом."""
    d = _mod(api, 'make_lst')
    st = _load_settings()
    target = cmd.get('target') or st.get('target') or str(d.TARGET)
    logs = []
    text = d.build()
    d.write_file(target, text, log=lambda s: logs.append(str(s)))
    return {'ok': True, 'target': target, 'exists': os.path.exists(target),
            'log': logs}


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
    """Собрать API make_lst (класс Р: build read; write write — только с apply)."""
    api = AgentApi(name='make_lst', version='v1', base_dir=base_dir, log=log)
    api.add('status', h_status, doc='состояние: target/refs + число DEFS')
    api.add('settings_get', h_settings_get, doc='настройки make_lst')
    api.add('settings_set', h_settings_set, doc='записать настройку (apply)',
            read=False, meta={'key': 'строка', 'value': 'значение', 'apply': 'true'})
    api.add('build', h_build, doc='собрать текст list.lst (read-only)',
            meta={'preview': 'true = первые строки', 'full': 'true = весь текст'})
    api.add('write', h_write, doc='записать list.lst (WRITE: нужен apply; бэкап в _pre)',
            read=False, meta={'target': 'путь|из настроек', 'apply': 'true'})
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
    print('make_lst API: команд →', len(a.schema()))
    for c in a.schema():
        print('  %-14s %s%s' % (c['cmd'], c['doc'], '  [WRITE]' if c['write'] else ''))
