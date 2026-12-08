# -*- coding: utf-8 -*-
"""creo_export_api_adapter.py — АДАПТЕР API для creo_export (боевой, переносимый).

Группы A–E по frame_reference.json. Факты сверены (нога 14): движок — bat+java
(creo_export.bat), settings="" (файл не требуется по инварианту п.4); в папке 14
мусорных probe-файлов (замусоривание — UPGRADE, не трогать без слова владельца).
Запуск bat — списком аргументов cmd /c с CREATE_NO_WINDOW, вызов через shell снят.
"""
import json
import os
import subprocess

from creo_export_api import AgentApi, CommandError

HERE = os.path.dirname(os.path.abspath(__file__))
CREATE = getattr(subprocess, "CREATE_NO_WINDOW", 0)
BAT = os.path.join(HERE, 'creo_export.bat')


# ---------- A: жизнь ----------
def h_status(cmd, api):
    return {'ok': True, 'name': 'creo_export', 'engine': 'creo_export.bat', 'bat': BAT,
            'settings_declared': '', 'note': 'settings="" — файл не требуется'}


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
    raise CommandError('локальной БД в папке программы нет — группа C по эталону «при потребности»',
                       code='no_db')


# ---------- D: логи ----------
def h_log_list(cmd, api):
    raise CommandError('журналов в папке creo_export нет', code='no_logs')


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



def _h_db_no(cmd, api):
    raise CommandError('локальной БД в папке программы нет — группа C по эталону «при потребности» (frame_reference.json)', code='no_db')

def build_api(base_dir=None, log=None):
    api = AgentApi(name='creo_export', version='v1', base_dir=base_dir, log=log)
    api.add('status', h_status, doc='состояние: bat, настройки (пустые)')
    api.add('settings_get', h_settings_get, doc='настройки (settings="")')
    api.add('settings_spec', h_settings_spec, doc='объявленный path (пустой)')
    api.add('settings_set', h_settings_set, doc='запись настроек — честный отказ', read=False,
            meta={'apply': 'true'})
    api.add('db_info', h_db_info, doc='локальная БД (нет — честный ответ)')
    api.add('log_list', h_log_list, doc='журналы (нет — честный ответ)')
    api.add('preview', h_preview, doc='read: что исполняет движок')
    api.add('execute', h_execute, doc='запуск штатного bat (write, нужен apply)',
            read=False, meta={'timeout': 'число|300', 'apply': 'true'})
    api.add('db_stats', _h_db_no, doc='локальная БД — честный отказ (нет)')
    api.add('db_view', _h_db_no, doc='локальная БД — честный отказ (нет)')
    api.add('db_query', _h_db_no, doc='локальная БД — честный отказ (нет)')
    api.add('db_export', _h_db_no, doc='локальная БД — честный отказ (нет)', read=False, meta={'apply': 'true'})
    api.add('db_backup', _h_db_no, doc='локальная БД — честный отказ (нет)', read=False, meta={'apply': 'true'})
    api.add('db_doctor', _h_db_no, doc='локальная БД — честный отказ (нет)', read=False, meta={'apply': 'true'})
    return api


if __name__ == '__main__':
    a = build_api()
    print('creo_export API: команд →', len(a.schema()))
    for c in a.schema():
        print('  %-14s %s%s' % (c['cmd'], c['doc'], '  [WRITE]' if c['write'] else ''))
