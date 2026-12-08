# -*- coding: utf-8 -*-
r"""creo_comb_api_adapter.py — АДАПТЕР API для creo_comb (боевой, переносимый).

Группы A–E по frame_reference.json. Факты сверены (нога 14): движок — bat+java
(creo_comb.bat -> CreoComb.class, binary, из API не парсится по SKILL_api);
settings по объявлению tool.json (settings/settings.json).
Запуск bat — только через cmd /c списком аргументов с CREATE_NO_WINDOW
(Python\SKILL_python_hidden_run.md §3), вызов через shell снят.
"""
import json
import os
import shutil
import subprocess

from creo_comb_api import AgentApi, CommandError

HERE = os.path.dirname(os.path.abspath(__file__))
CREATE = getattr(subprocess, "CREATE_NO_WINDOW", 0)
SETTINGS = os.path.join(HERE, 'settings', 'settings.json')
BAT = os.path.join(HERE, 'creo_comb.bat')


def _settings():
    if not os.path.isfile(SETTINGS):
        return {}
    with open(SETTINGS, encoding='utf-8') as fh:
        return json.load(fh)


# ---------- A: жизнь ----------
def h_status(cmd, api):
    return {'ok': True, 'name': 'creo_comb', 'engine': 'creo_comb.bat', 'bat': BAT,
            'settings_declared': 'settings/settings.json', 'settings_file': SETTINGS}


# ---------- B: настройки ----------
def h_settings_get(cmd, api):
    return {'ok': True, 'settings': _settings()}


def h_settings_spec(cmd, api):
    return {'ok': True, 'declared': 'settings/settings.json', 'keys': sorted(_settings())}


def h_settings_set(cmd, api):
    key = cmd.get('key')
    if not key:
        raise CommandError('нет key', code='bad_request')
    if not os.path.isfile(SETTINGS):
        raise CommandError('файл настроек не найден: %s' % SETTINGS, code='no_settings')
    st = _settings()
    try:
        shutil.copyfile(SETTINGS, SETTINGS + '.pre_')   # бэкап перед записью (SKILL_api)
    except OSError:
        pass
    st[key] = cmd.get('value')
    with open(SETTINGS, 'w', encoding='utf-8', newline='') as fh:
        json.dump(st, fh, ensure_ascii=False, indent=1)
    return {'ok': True, 'key': key, 'new': st[key], 'applied': True, 'backup': SETTINGS + '.pre_'}


# ---------- C: база ----------
def h_db_info(cmd, api):
    raise CommandError('локальной БД в папке программы нет — группа C по эталону «при потребности»',
                       code='no_db')


# ---------- D: логи ----------
def h_log_list(cmd, api):
    raise CommandError('журналов в папке creo_comb нет', code='no_logs')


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
    api = AgentApi(name='creo_comb', version='v1', base_dir=base_dir, log=log)
    api.add('status', h_status, doc='состояние: bat, настройки')
    api.add('settings_get', h_settings_get, doc='настройки creo_comb')
    api.add('settings_spec', h_settings_spec, doc='объявленный path + ключи')
    api.add('settings_set', h_settings_set, doc='записать настройку (apply)',
            read=False, meta={'key': 'строка', 'value': 'значение', 'apply': 'true'})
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
    print('creo_comb API: команд →', len(a.schema()))
    for c in a.schema():
        print('  %-14s %s%s' % (c['cmd'], c['doc'], '  [WRITE]' if c['write'] else ''))
