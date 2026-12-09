# -*- coding: utf-8 -*-
"""excel_api_adapter.py — АДАПТЕР API для excel (боевой, переносимый).

Команды (5) — класс Р: спецификации XLSX (чтение и сборка):
  A: status                  — состояние (last_path)
  B: settings_get/settings_set (write, apply)
  E: read                    — прочитать XLSX-спецификацию (read-only)
  E: build                   — собрать XLSX (WRITE: нужен apply; данные из JSON-команды)
  D: log_list/log_tail       — журналы (у excel журнала нет — вернёт честный no_logs)

СИГНАТУРЫ ДВИЖКА (сверены 29.11.2026 — НЕ угаданы):
  excel_import.read_specification_xlsx(content: bytes) -> (sections, rows) — content = БАЙТЫ файла;
  excel_export.create_xlsx(directory, designation, sections=None, rows=None, images=None, assembly_model_name=None)
        -> (output_path, rows_count, images_count);
  excel_export.create_report_xlsx(directory, assembly_name, columns=None, rows=None, images=None,
        model_names=None, image_column=None) -> (output_path, rows_count, images_count).
ПРАВИЛА ДОМА (SKILL_api.md): пути от __file__; write только с apply; чужие файлы не меняем.
"""
import importlib.util
import json
import os
import sys

from excel_api import AgentApi, CommandError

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
    st = _load_settings()
    return {'ok': True, 'name': 'excel', 'settings_file': _settings_path(),
            'last_path': st.get('last_path'), 'log_dir': _log_dir()}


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


# ---------- E: read (чтение XLSX, read) ----------
def h_read(cmd, api):
    """Прочитать XLSX-спецификацию. Read-only. content = байты файла (движок ждёт bytes)."""
    d = _mod(api, 'excel_import')
    path = cmd.get('path')
    if not path:
        raise CommandError('нет path', code='bad_request')
    if not os.path.isfile(path):
        raise CommandError('файл не найден: %s' % path, code='not_found')
    with open(path, 'rb') as fh:
        content = fh.read()
    try:
        sections, rows = d.read_specification_xlsx(content)
    except ValueError as e:
        raise CommandError('не прочитать XLSX: %s' % e, code='bad_xlsx')
    return {'ok': True, 'path': path, 'sections': sections, 'count': len(rows),
            'rows': rows[:500]}


# ---------- E: build (сборка XLSX, WRITE) ----------
def h_build(cmd, api):
    """Собрать XLSX-спецификацию из данных команды. WRITE: каркас требует apply=true."""
    d = _mod(api, 'excel_export')
    directory = cmd.get('directory')
    if not directory:
        raise CommandError('нет directory', code='bad_request')
    kind = cmd.get('kind') or 'spec'      # spec | report
    if kind == 'report':
        assembly = cmd.get('assembly_name') or cmd.get('designation')
        if not assembly:
            raise CommandError('нет assembly_name', code='bad_request')
        res = d.create_report_xlsx(
            directory, assembly,
            columns=cmd.get('columns'), rows=cmd.get('rows'), images=cmd.get('images'),
            model_names=cmd.get('model_names'), image_column=cmd.get('image_column'))
    else:
        designation = cmd.get('designation')
        if not designation:
            raise CommandError('нет designation', code='bad_request')
        res = d.create_xlsx(
            directory, designation, sections=cmd.get('sections'), rows=cmd.get('rows'),
            images=cmd.get('images'), assembly_model_name=cmd.get('assembly_model_name'))
    out_path, rows_count, images_count = res
    return {'ok': True, 'kind': kind, 'output': str(out_path),
            'rows': rows_count, 'images': images_count, 'exists': os.path.exists(str(out_path))}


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
    st = _load_settings()
    n = max(1, min(int(cmd.get('lines') or st.get('lines_default', 50)), int(st.get('max_lines', 2000))))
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
    """Собрать API excel (класс Р: read read; build write — только с apply)."""
    api = AgentApi(name='excel', version='v1', base_dir=base_dir, log=log)
    api.add('status', h_status, doc='состояние: last_path')
    api.add('settings_get', h_settings_get, doc='настройки excel')
    api.add('settings_set', h_settings_set, doc='записать настройку (apply)',
            read=False, meta={'key': 'строка', 'value': 'значение', 'apply': 'true'})
    api.add('read', h_read, doc='прочитать XLSX-спецификацию (read-only)', meta={'path': 'файл .xlsx'})
    api.add('build', h_build, doc='собрать XLSX (WRITE: нужен apply; данные в команде)',
            read=False, meta={'directory': 'папка', 'designation': 'обозначение', 'kind': 'spec|report',
                              'rows': 'список строк', 'apply': 'true'})
    api.add('log_list', h_log_list, doc='журналы')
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
    print('excel API: команд →', len(a.schema()))
    for c in a.schema():
        print('  %-14s %s%s' % (c['cmd'], c['doc'], '  [WRITE]' if c['write'] else ''))
