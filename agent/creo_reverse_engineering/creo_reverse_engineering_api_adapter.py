# -*- coding: utf-8 -*-
"""creo_reverse_engineering_api_adapter.py — АДАПТЕР API для CRE (тонкий, честный).

Факты сверены (нога 14): без окна, движок — ручной скрипт creo_orchestrator.py; subprocess
в папке нет; settings=""; Z:-пути зашиты в скриптах (tool.json сам маркирует как кандидат
на вынос — UPGRADE, снятие без слова владельца не делается). write-операций движок из API
не имеет — честный отказ; read — статус по объявлению tool.json.
"""
import json
import os

from creo_reverse_engineering_api import AgentApi, CommandError

HERE = os.path.dirname(os.path.abspath(__file__))


def _tool():
    with open(os.path.join(HERE, 'tool.json'), encoding='utf-8') as fh:
        return json.load(fh)


# ---------- A: жизнь ----------
def h_status(cmd, api):
    t = _tool()
    return {'ok': True, 'name': 'creo_reverse_engineering', 'declared_engine': t.get('engine'),
            'settings_declared': t.get('settings') or '',
            'note': 'класс B без окна; ручной движок — исполнение из API не определено'}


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
    raise CommandError('журналов в папке CRE нет', code='no_logs')


# ---------- E: операции ----------
def h_preview(cmd, api):
    t = _tool()
    return {'ok': True, 'preview': 'ручной движок %s; write-точка из API не определена' % t.get('engine')}


def h_execute(cmd, api):
    raise CommandError('write-операций у CRE из API нет — только ручные скрипты', code='no_engine')



def _h_db_no(cmd, api):
    raise CommandError('локальной БД в папке программы нет — группа C по эталону «при потребности» (frame_reference.json)', code='no_db')

def build_api(base_dir=None, log=None):
    api = AgentApi(name='creo_reverse_engineering', version='v1', base_dir=base_dir, log=log)
    api.add('status', h_status, doc='статус по объявлению tool.json')
    api.add('settings_get', h_settings_get, doc='настройки (settings="")')
    api.add('settings_spec', h_settings_spec, doc='объявленный path (пустой)')
    api.add('settings_set', h_settings_set, doc='запись настроек — честный отказ', read=False,
            meta={'apply': 'true'})
    api.add('db_info', h_db_info, doc='локальная БД (нет — честный ответ)')
    api.add('log_list', h_log_list, doc='журналы (нет — честный ответ)')
    api.add('preview', h_preview, doc='read: что исполняет движок')
    api.add('execute', h_execute, doc='write — честный отказ (нет write-точки)', read=False,
            meta={'apply': 'true'})
    api.add('db_stats', _h_db_no, doc='локальная БД — честный отказ (нет)')
    api.add('db_view', _h_db_no, doc='локальная БД — честный отказ (нет)')
    api.add('db_query', _h_db_no, doc='локальная БД — честный отказ (нет)')
    api.add('db_export', _h_db_no, doc='локальная БД — честный отказ (нет)', read=False, meta={'apply': 'true'})
    api.add('db_backup', _h_db_no, doc='локальная БД — честный отказ (нет)', read=False, meta={'apply': 'true'})
    api.add('db_doctor', _h_db_no, doc='локальная БД — честный отказ (нет)', read=False, meta={'apply': 'true'})
    return api


if __name__ == '__main__':
    a = build_api()
    print('CRE API: команд →', len(a.schema()))
    for c in a.schema():
        print('  %-14s %s%s' % (c['cmd'], c['doc'], '  [WRITE]' if c['write'] else ''))
