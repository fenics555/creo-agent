# -*- coding: utf-8 -*-
"""navigator_api_adapter.py — АДАПТЕР API для navigator (боевой, переносимый).

Команды (9) — класс Р: навигация по базам дома (поиск, деталировка, пути, PDF):
  A: status                  — состояние (agent_db, harvest_db, preview_w)
  B: settings_get/settings_set (write, apply)
  E: find                    — поиск по имени/пути в базах (read-only)
  E: find_words              — поиск «по словам» (read-only)
  E: bom                     — деталировка сборки (read-only)
  E: path                    — путь модели (read-only)
  D: log_list/log_tail       — журналы

СИГНАТУРЫ ДВИЖКА (сверены 29.11.2026 по navigator.py — НЕ угаданы):
  find(query, limit=300, only_asm=False) -> список {name,base,path,folder,kind,source,ext};
  find_words(query, limit=300, only_asm=False) -> список; bom(model, depth=2, limit=2000) -> список;
  path_of(name) -> путь|None; load_settings()/save_settings(d).
ПРАВИЛА ДОМА (SKILL_api.md): пути от __file__; write только с apply; базы — ТОЛЬКО чтение.
ВНИМАНИЕ: LOG_DIR в движке — жёсткий (D:\\AI\\log\\navigator) — дом-исключение для лога.
"""
import importlib.util
import json
import os
import sys

from navigator_api import AgentApi, CommandError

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
    d = os.path.join('D:', os.sep, 'AI', 'log', 'navigator')
    return d if os.path.isdir(os.path.dirname(d)) else os.path.join(HERE, 'log')


# ---------- A: состояние ----------
def h_status(cmd, api):
    d = _mod(api, 'navigator')
    st = d.load_settings()
    return {'ok': True, 'name': 'navigator', 'settings_file': _settings_path(),
            'agent_db': st.get('agent_db'), 'harvest_db': st.get('harvest_db'),
            'preview_w': st.get('preview_w'), 'max_zoom': st.get('max_zoom'),
            'log_dir': _log_dir()}


# ---------- B: настройки ----------
def h_settings_get(cmd, api):
    d = _mod(api, 'navigator')
    return {'ok': True, 'settings': d.load_settings()}


def h_settings_set(cmd, api):
    key = cmd.get('key')
    if not key:
        raise CommandError('нет key')
    d = _mod(api, 'navigator')
    st = d.load_settings()
    if key not in st:
        raise CommandError('нет настройки «%s» (есть: %s)' % (key, ', '.join(st)), code='not_found')
    st[key] = cmd.get('value')
    d.save_settings(st)
    # save_settings пишет indent=1 без финального \n — приводим к стилю файла.
    p = _settings_path()
    try:
        with open(p, encoding='utf-8') as fh:
            txt = fh.read()
        if not txt.endswith('\n'):
            with open(p, 'a', encoding='utf-8', newline='') as fh:
                fh.write('\n')
    except OSError:
        pass
    return {'ok': True, 'key': key, 'new': st[key], 'applied': True}


# ---------- E: поиск/деталировка (read) ----------
def h_find(cmd, api):
    d = _mod(api, 'navigator')
    q = cmd.get('query') or cmd.get('q')
    if not q:
        raise CommandError('нет query', code='bad_request')
    limit = int(cmd.get('limit') or 300)
    only_asm = bool(cmd.get('only_asm'))
    rows = d.find(q, limit=limit, only_asm=only_asm)
    return {'ok': True, 'query': q, 'count': len(rows), 'found': rows[:200]}


def h_find_words(cmd, api):
    d = _mod(api, 'navigator')
    q = cmd.get('query') or cmd.get('q')
    if not q:
        raise CommandError('нет query', code='bad_request')
    limit = int(cmd.get('limit') or 300)
    rows = d.find_words(q, limit=limit, only_asm=bool(cmd.get('only_asm')))
    return {'ok': True, 'query': q, 'count': len(rows), 'found': rows[:200]}


def h_bom(cmd, api):
    d = _mod(api, 'navigator')
    model = cmd.get('model')
    if not model:
        raise CommandError('нет model', code='bad_request')
    depth = int(cmd.get('depth') or 2)
    limit = int(cmd.get('limit') or 2000)
    rows = d.bom(model, depth=depth, limit=limit)
    return {'ok': True, 'model': model, 'count': len(rows), 'items': rows[:500]}


def h_path(cmd, api):
    d = _mod(api, 'navigator')
    name = cmd.get('model') or cmd.get('name')
    if not name:
        raise CommandError('нет model', code='bad_request')
    return {'ok': True, 'model': name, 'path': d.path_of(name)}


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


def build_api(base_dir=None, log=None):
    """Собрать API navigator (класс Р: поиск/деталировка read-only)."""
    api = AgentApi(name='navigator', version='v1', base_dir=base_dir, log=log)
    api.add('status', h_status, doc='состояние: agent_db/harvest_db/preview_w')
    api.add('settings_get', h_settings_get, doc='настройки navigator')
    api.add('settings_set', h_settings_set, doc='записать настройку (apply)',
            read=False, meta={'key': 'строка', 'value': 'значение', 'apply': 'true'})
    api.add('find', h_find, doc='поиск по имени/пути в базах (read-only)',
            meta={'query': 'строка', 'limit': 'число', 'only_asm': 'true|false'})
    api.add('find_words', h_find_words, doc='поиск «по словам» (read-only)',
            meta={'query': 'строка', 'limit': 'число', 'only_asm': 'true|false'})
    api.add('bom', h_bom, doc='деталировка сборки (read-only)',
            meta={'model': 'имя сборки', 'depth': 'число', 'limit': 'число'})
    api.add('path', h_path, doc='путь модели (read-only)', meta={'model': 'имя'})
    api.add('log_list', h_log_list, doc='журналы прогонов')
    api.add('log_tail', h_log_tail, doc='последние строки журнала',
            meta={'name': 'файл|свежий', 'lines': 'число'})
    return api


if __name__ == '__main__':
    a = build_api()
    print('navigator API: команд →', len(a.schema()))
    for c in a.schema():
        print('  %-14s %s%s' % (c['cmd'], c['doc'], '  [WRITE]' if c['write'] else ''))
