# -*- coding: utf-8 -*-
"""dup_scan_api_adapter.py — АДАПТЕР API для dup_scan (боевой, переносимый).

Команды (по tool.json: settings:get/set, run, status, result) в нотации API — A–E:
  A: status                 — состояние (roots, ext, min_mb, mode)
  B: settings_get/settings_set (write, apply)
  E: run                    — поиск двойников (read по умолчанию; write-режим move — с apply)
  D: log_tail/log_list      — журналы прогонов

ПРАВИЛА ДОМА (SKILL_api.md): пути от __file__; чужие файлы не меняем без apply; _trash_dup рядом с файлом.
"""
import importlib.util
import json
import os
import sys

from dup_scan_api import AgentApi, CommandError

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
    """Папка логов: из настроек (относительная — от HERE), иначе <HERE>\\log."""
    st = _load_settings()
    d = st.get('log_dir') or 'log'
    return d if os.path.isabs(d) else os.path.join(HERE, d)


# ---------- A: состояние ----------
def h_status(cmd, api):
    st = _load_settings()
    return {'ok': True, 'name': 'dup_scan', 'settings_file': _settings_path(),
            'roots': st.get('roots', []), 'ext': st.get('ext'),
            'min_mb': st.get('min_mb'), 'mode': st.get('mode'), 'log_dir': _log_dir()}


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
    with open(_settings_path(), 'w', encoding='utf-8') as fh:
        json.dump(st, fh, ensure_ascii=False, indent=1)
    return {'ok': True, 'key': key, 'new': st[key], 'applied': True}


# ---------- E: прогон (поиск двойников) ----------
def _as_roots(cmd):
    r = cmd.get('roots')
    if r:
        return r if isinstance(r, list) else [x.strip() for x in str(r).split(';') if x.strip()]
    return _load_settings().get('roots') or []


def h_run(cmd, api):
    """Поиск двойников. mode='move' (write) — перенос лишнего в _trash_dup, только с apply."""
    d = _mod(api, 'dup_scan')
    st = _load_settings()
    roots = _as_roots(cmd)
    if not roots:
        raise CommandError('нет roots (ни в команде, ни в настройках)', code='no_roots')
    exts = cmd.get('ext') or st.get('ext') or 'prt,asm,drw,pdf'
    if isinstance(exts, str):
        exts = [x.strip() for x in exts.split(',') if x.strip()]
    min_mb = float(cmd.get('min_mb', st.get('min_mb') or 0))
    min_bytes = int(min_mb * 1024 * 1024)
    groups = d.find_dups(roots, exts=exts, min_bytes=min_bytes)
    summary = []
    for items in groups:
        summary.append([os.path.basename(p) for p in items])
    mode = cmd.get('mode') or st.get('mode') or 'report'
    moved = None
    if mode == 'move' and cmd.get('apply'):
        moved = d.move_extras(groups)
    return {'ok': True, 'groups': len(groups), 'dups': summary[:200],
            'mode': mode, 'moved': moved, 'moved_note': 'apply не задан — только отчёт' if mode == 'move' and not cmd.get('apply') else ''}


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
    """Собрать API dup_scan (класс Р: поиск read-only; перенос — write с apply)."""
    api = AgentApi(name='dup_scan', version='v1', base_dir=base_dir, log=log)
    api.add('status', h_status, doc='состояние: roots/ext/min_mb/mode')
    api.add('settings_get', h_settings_get, doc='настройки dup_scan')
    api.add('settings_set', h_settings_set, doc='записать настройку (apply)',
            read=False, meta={'key': 'строка', 'value': 'значение', 'apply': 'true'})
    api.add('run', h_run, doc='поиск двойников (mode=move + apply = перенос в _trash_dup)',
            read=False, meta={'roots': 'список|из настроек', 'ext': 'через запятую',
                              'min_mb': 'число', 'mode': 'report|move', 'apply': 'true'})
    api.add('log_list', h_log_list, doc='журналы прогонов')
    api.add('log_tail', h_log_tail, doc='последние строки журнала',
            meta={'name': 'файл|свежий', 'lines': 'число'})
    return api


if __name__ == '__main__':
    a = build_api()
    print('dup_scan API: команд →', len(a.schema()))
    for c in a.schema():
        print('  %-14s %s%s' % (c['cmd'], c['doc'], '  [WRITE]' if c['write'] else ''))

