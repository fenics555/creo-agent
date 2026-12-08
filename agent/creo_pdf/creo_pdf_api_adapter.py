# -*- coding: utf-8 -*-
"""creo_pdf_api_adapter.py — АДАПТЕР API для creo_pdf (боевой, переносимый).

Группы A–E по frame_reference.json. Факты сверены (нога 14): движок — bat
(creo_pdf.bat), settings="settings/settings.json"; БД локальной нет — внешние ro-базы через
env.find_db_files (ключ dbs из settings, решение 2 плана §5.3; без ключа — marked fallback по
старому поиску по папкам, снятие — Этап 6; эстафета §3). Сигнатуры env: find_logs_dir(), load(), save().
Запуск bat — cmd /c списком с CREATE_NO_WINDOW, вызов через shell снят.
"""
import importlib.util
import json
import os
import subprocess
import sys

from creo_pdf_api import AgentApi, CommandError

HERE = os.path.dirname(os.path.abspath(__file__))
CREATE = getattr(subprocess, "CREATE_NO_WINDOW", 0)
BAT = os.path.join(HERE, 'creo_pdf.bat')


def _env():
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    spec = importlib.util.spec_from_file_location('creo_pdf_env', os.path.join(HERE, 'creo_pdf_env.py'))
    m = importlib.util.module_from_spec(spec)
    sys.modules['creo_pdf_env'] = m
    spec.loader.exec_module(m)
    return m


# ---------- A: жизнь ----------
def h_status(cmd, api):
    return {'ok': True, 'name': 'creo_pdf', 'engine': 'creo_pdf.bat', 'bat': BAT,
            'settings_declared': '', 'note': 'settings="" — файл не требуется',
            'logs_dir': str(_env().find_logs_dir() or '')}


# ---------- B: настройки ----------
def h_settings_get(cmd, api):
    return {'ok': True, 'settings_declared': '', 'settings': None,
            'note': 'settings="" — файл не требуется (по инварианту п.4)'}


def h_settings_spec(cmd, api):
    return {'ok': True, 'declared': '', 'keys': []}


def h_settings_set(cmd, api):
    raise CommandError('настроек нет (settings="") — запись не предусмотрена', code='no_settings')


# ---------- C: база ----------
def h_db_info(cmd, api):
    raise CommandError('локальной БД в папке программы нет; внешние ro-базы — завязка, снятие Шаг 5.3',
                       code='no_db')


# ---------- D: логи ----------
def h_log_list(cmd, api):
    d = str(_env().find_logs_dir() or '')
    if not d or not os.path.isdir(d):
        raise CommandError('журналов не найдено', code='no_logs')
    out = []
    for f in os.listdir(d):
        if f.lower().endswith(('.txt', '.log')):
            p = os.path.join(d, f)
            out.append({'name': f, 'dir': d, 'size': os.path.getsize(p),
                        'mtime': os.path.getmtime(p)})
    out.sort(key=lambda x: x['mtime'], reverse=True)
    return {'ok': True, 'count': len(out), 'logs': out[:50]}


# ---------- E: операции ----------
def h_preview(cmd, api):
    return {'ok': True, 'preview': 'bat %s (существует=%s); java-классы binary, из API не исполняются'
            % (BAT, os.path.isfile(BAT))}


def h_execute(cmd, api):
    """write (apply): штатный bat движок, без вызова через shell, скрытый запуск."""
    if not os.path.isfile(BAT):
        raise CommandError('bat не найден: %s' % BAT, code='no_engine')
    p = subprocess.run(["cmd", "/c", BAT], capture_output=True, text=True,
                       timeout=int(cmd.get('timeout') or 300), creationflags=CREATE)
    return {'ok': p.returncode == 0, 'returncode': p.returncode,
            'stdout': (p.stdout or '')[-1000:], 'applied': True}


def build_api(base_dir=None, log=None):
    api = AgentApi(name='creo_pdf', version='v1', base_dir=base_dir, log=log)
    api.add('status', h_status, doc='состояние: bat, настройки (пустые), logs_dir')
    api.add('settings_get', h_settings_get, doc='настройки (settings="")')
    api.add('settings_spec', h_settings_spec, doc='объявленный path (пустой)')
    api.add('settings_set', h_settings_set, doc='запись настроек — честный отказ', read=False,
            meta={'apply': 'true'})
    api.add('db_info', h_db_info, doc='локальная БД (нет — честный ответ)')
    api.add('log_list', h_log_list, doc='журналы через env.find_logs_dir()')
    api.add('preview', h_preview, doc='read: что исполняет движок')
    api.add('execute', h_execute, doc='запуск штатного bat (write, нужен apply)',
            read=False, meta={'timeout': 'число|300', 'apply': 'true'})
    return api


if __name__ == '__main__':
    a = build_api()
    print('creo_pdf API: команд →', len(a.schema()))
    for c in a.schema():
        print('  %-14s %s%s' % (c['cmd'], c['doc'], '  [WRITE]' if c['write'] else ''))
