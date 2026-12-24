# -*- coding: utf-8 -*-
"""purge_versions_api_adapter.py — АДАПТЕР API для purge_versions (боевой, переносимый).

Команды (7) — класс Р: очистка старых версий Creo-файлов:
  A: status                  — состояние (root, keep, creo_mode, backup_dir)
  B: settings_get/settings_set (write, apply)
  E: preview                 — план очистки (read-only)
  E: execute                 — очистка (WRITE: нужен apply; файлы ПЕРЕНОСЯТСЯ в backup_dir)
  D: log_list/log_tail       — журналы прогонов

СИГНАТУРЫ ДВИЖКА (сверены 29.11.2026 по engine.py — НЕ угаданы):
  get_groups(root) -> (path_grps, sings) — кортеж;
  preview(root: Path, keep: int, creo_mode: bool) -> dict {'groups':[...],'singles':[...]};
  execute(root, keep, creo_mode, backup_dir) -> отчёт-словарь (файлы ПЕРЕМЕЩАЮТСЯ в backup_dir, не удаляются).
ПРАВИЛА ДОМА (SKILL_api.md): пути от __file__; write только с apply; бэкап обязателен.
ВНИМАНИЕ: LOG_DIR в движке — жёсткий (D:\\AI\\tmp\\log\\purge_versions) — дом-исключение для лога.
"""
import importlib.util
import json
import os
import sys

from purge_versions_api import AgentApi, CommandError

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
    d = os.path.join('D:', os.sep, 'AI', 'log', 'purge_versions')
    return d if os.path.isdir(os.path.dirname(d)) else os.path.join(HERE, 'log')


# ---------- A: состояние ----------
def h_status(cmd, api):
    st = _load_settings()
    return {'ok': True, 'name': 'purge_versions', 'settings_file': _settings_path(),
            'root': st.get('root'), 'keep': st.get('keep'), 'creo_mode': st.get('creo_mode'),
            'backup_dir': st.get('backup_dir'), 'log_dir': _log_dir()}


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


# ---------- E: preview (план, read) ----------
def _params(cmd):
    from pathlib import Path
    st = _load_settings()
    root = Path(cmd.get('root') or st.get('root') or '.')
    keep = int(cmd.get('keep', st.get('keep', 2)) or 2)
    creo_mode = bool(cmd.get('creo_mode', st.get('creo_mode', False)))
    return Path, st, root, keep, creo_mode


def h_preview(cmd, api):
    """План очистки: группы версий и одиночки. Read-only."""
    d = _mod(api, 'engine')
    _Path, st, root, keep, creo_mode = _params(cmd)
    res = d.preview(root, keep, creo_mode)
    return {'ok': True, 'root': str(root), 'keep': keep, 'creo_mode': creo_mode,
            'groups': len(res.get('groups', [])), 'singles': len(res.get('singles', [])),
            'plan': res.get('groups', [])[:200]}


# ---------- E: execute (очистка, WRITE) ----------
def h_execute(cmd, api):
    """Очистка: файлы ПЕРЕМЕЩАЮТСЯ в backup_dir (не удаляются). WRITE: нужен apply."""
    d = _mod(api, 'engine')
    Path, st, root, keep, creo_mode = _params(cmd)
    backup = cmd.get('backup_dir') or st.get('backup_dir')
    backup_dir = Path(backup) if backup else (root / '_trash_versions')
    rep = d.execute(root, keep, creo_mode, backup_dir)
    return {'ok': True, 'root': rep.get('root'), 'keep': rep.get('keep'),
            'было_версий': rep.get('было_версий'),
            'перенесено': len(rep.get('перенесено_парами', [])),
            'пропущено': len(rep.get('пропущено_с_причиной', [])),
            'освобождено_байт': rep.get('освобождено_байт'),
            'backup_dir': str(backup_dir), 'detail': rep.get('перенесено_парами', [])[:100]}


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
    """Собрать API purge_versions (класс Р: preview read; execute write — только с apply)."""
    api = AgentApi(name='purge_versions', version='v1', base_dir=base_dir, log=log)
    api.add('status', h_status, doc='состояние: root/keep/creo_mode/backup_dir')
    api.add('settings_get', h_settings_get, doc='настройки purge_versions')
    api.add('settings_set', h_settings_set, doc='записать настройку (apply)',
            read=False, meta={'key': 'строка', 'value': 'значение', 'apply': 'true'})
    api.add('preview', h_preview, doc='план очистки версий (read-only)',
            meta={'root': 'папка|из настроек', 'keep': 'сколько версий оставить', 'creo_mode': 'true|false'})
    api.add('execute', h_execute, doc='очистка версий (WRITE: нужен apply; перенос в backup_dir)',
            read=False, meta={'root': 'папка|из настроек', 'keep': 'число', 'creo_mode': 'true|false',
                              'backup_dir': 'папка|root/_trash_versions', 'apply': 'true'})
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
    print('purge_versions API: команд →', len(a.schema()))
    for c in a.schema():
        print('  %-14s %s%s' % (c['cmd'], c['doc'], '  [WRITE]' if c['write'] else ''))
