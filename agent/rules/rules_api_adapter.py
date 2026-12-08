# -*- coding: utf-8 -*-
"""rules_api_adapter.py — АДАПТЕР API для rules (боевой, переносимый).

Команды (8) — класс Р: редактор правил дома (данные в rules.json):
  A: status                  — состояние (файл правил, сводка)
  B: settings_get/settings_set (write, apply)
  E: rules_get               — прочитать документ правил (read)
  E: rules_stats             — сводка правил (read)
  E: rules_text              — все правила текстом (read)
  E: rules_check             — прогнать правила по объектам (read)
  D: log_list/log_tail       — журналы окна

СИГНАТУРЫ ДВИЖКА (сверены 29.11.2026 по rules_engine.py — НЕ угаданы):
  load(path=None) -> (doc, error|None); save(doc, path=None) -> путь (validate перед записью);
  run(objects, doc=None, only=None) -> {error, rules, objects, hits}; stats(doc=None) -> сводка;
  all_text(doc=None) -> текст.
ОСОБЕННОСТЬ: движок лежит ВНЕ папки (`..\\rules_engine.py`) — adapter грузит его из родительской папки.
ПРАВИЛА ДОМА (SKILL_api.md): пути от __file__; write только с apply.
"""
import importlib.util
import json
import os
import sys

from rules_api import AgentApi, CommandError

HERE = os.path.dirname(os.path.abspath(__file__))
PARENT = os.path.dirname(HERE)


def _load(name, folder):
    if folder not in sys.path:
        sys.path.insert(0, folder)
    path = os.path.join(folder, name + '.py')
    spec = importlib.util.spec_from_file_location(name + '_api', path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name + '_api'] = mod
    spec.loader.exec_module(mod)
    return mod


def _mods(api):
    if not hasattr(api, '_mods'):
        api._mods = {}
    return api._mods


def _engine(api):
    """Движок rules_engine лежит в РОДИТЕЛЬСКОЙ папке (см. tool.json engine=..\\rules_engine.py)."""
    m = _mods(api)
    if 'rules_engine' not in m:
        m['rules_engine'] = _load('rules_engine', PARENT)
    return m['rules_engine']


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
    d = _engine(api)
    doc, err = d.load()
    return {'ok': True, 'name': 'rules', 'settings_file': _settings_path(),
            'rules_file': str(getattr(d, 'RULES_FILE', '')), 'error': err,
            'stats': d.stats(doc), 'log_dir': _log_dir()}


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


# ---------- E: правила (read) ----------
def h_rules_get(cmd, api):
    d = _engine(api)
    doc, err = d.load()
    rules = (doc or {}).get('rules') or []
    return {'ok': True, 'error': err, 'count': len(rules),
            'rules': [{'id': r.get('id'), 'label': r.get('label'),
                       'enabled': r.get('enabled', True)} for r in rules[:500]]}


def h_rules_stats(cmd, api):
    d = _engine(api)
    doc, err = d.load()
    return {'ok': True, 'error': err, 'stats': d.stats(doc)}


def h_rules_text(cmd, api):
    d = _engine(api)
    text = d.all_text()
    lines = text.splitlines()
    return {'ok': True, 'lines': len(lines),
            'preview': lines[:60] if cmd.get('preview') else None,
            'text': text if cmd.get('full') else None}


def h_rules_check(cmd, api):
    d = _engine(api)
    objects = cmd.get('objects') or []
    if not isinstance(objects, list):
        raise CommandError('objects должен быть списком', code='bad_request')
    only = cmd.get('only')
    res = d.run(objects, only=only)
    return {'ok': True, 'error': res.get('error'), 'rules': res.get('rules'),
            'objects': res.get('objects'), 'hits': res.get('hits', [])[:200]}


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
    """Собрать API rules (класс Р: правила читаются/проверяются, read-only)."""
    api = AgentApi(name='rules', version='v1', base_dir=base_dir, log=log)
    api.add('status', h_status, doc='состояние: файл правил + сводка')
    api.add('settings_get', h_settings_get, doc='настройки rules')
    api.add('settings_set', h_settings_set, doc='записать настройку (apply)',
            read=False, meta={'key': 'строка', 'value': 'значение', 'apply': 'true'})
    api.add('rules_get', h_rules_get, doc='документ правил (read-only)')
    api.add('rules_stats', h_rules_stats, doc='сводка правил (read-only)')
    api.add('rules_text', h_rules_text, doc='все правила текстом (read-only)',
            meta={'preview': 'true = первые строки', 'full': 'true = весь текст'})
    api.add('rules_check', h_rules_check, doc='прогнать правила по объектам (read-only)',
            meta={'objects': 'список объектов', 'only': 'список id правил'})
    api.add('log_list', h_log_list, doc='журналы окна')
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
    print('rules API: команд →', len(a.schema()))
    for c in a.schema():
        print('  %-14s %s%s' % (c['cmd'], c['doc'], '  [WRITE]' if c['write'] else ''))
