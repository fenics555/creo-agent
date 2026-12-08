# -*- coding: utf-8 -*-
"""qa_api_adapter.py — АДАПТЕР API для qa (боевой, переносимый).

Группы A–E по frame_reference.json. Сигнатуры движка сверены (нога 14, qa_run.py):
  run() — прогон проверок; kind=check => read-команда; write-операций нет — честный отказ.
Костыль движка (hardcoded BASE 8765, qa_run.py:6; жёсткий токен mission_test.py:5)
зафиксирован в эстафете §3 — адаптер его не повторяет и не обходит.
"""
import importlib.util
import json
import os
import sys

from qa_api import AgentApi, CommandError

HERE = os.path.dirname(os.path.abspath(__file__))


def _mod():
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    spec = importlib.util.spec_from_file_location('qa_run', os.path.join(HERE, 'qa_run.py'))
    m = importlib.util.module_from_spec(spec)
    sys.modules['qa_run'] = m
    spec.loader.exec_module(m)
    return m


# ---------- A: жизнь ----------
def h_status(cmd, api):
    return {'ok': True, 'name': 'qa', 'kind': 'check', 'engine': 'qa_run.py',
            'settings_declared': '', 'note': 'settings="" — файл не требуется',
            'report': os.path.join(HERE, 'qa_results.json')}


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
    raise CommandError('журналов в папке qa нет (отчёт — qa_results.json)', code='no_logs')


# ---------- E: операции ----------
def h_run(cmd, api):
    """read: штатный прогон проверок СВОИМ методом программы (HTTP к агенту)."""
    res = _mod().run()
    return {'ok': True, 'result': res}


def h_execute(cmd, api):
    raise CommandError('у qa (kind=check) write-операций нет', code='no_engine')



def _h_db_no(cmd, api):
    raise CommandError('локальной БД в папке программы нет — группа C по эталону «при потребности» (frame_reference.json)', code='no_db')

def build_api(base_dir=None, log=None):
    api = AgentApi(name='qa', version='v1', base_dir=base_dir, log=log)
    api.add('status', h_status, doc='статус по tool.json')
    api.add('settings_get', h_settings_get, doc='настройки (settings="")')
    api.add('settings_spec', h_settings_spec, doc='объявленный path (пустой)')
    api.add('settings_set', h_settings_set, doc='запись настроек — честный отказ', read=False,
            meta={'apply': 'true'})
    api.add('db_info', h_db_info, doc='локальная БД (нет — честный ответ)')
    api.add('log_list', h_log_list, doc='журналы (нет — честный ответ)')
    api.add('run', h_run, doc='прогон проверок (read, свой метод run())')
    api.add('execute', h_execute, doc='write — честный отказ (kind=check)', read=False,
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
    print('qa API: команд →', len(a.schema()))
    for c in a.schema():
        print('  %-14s %s%s' % (c['cmd'], c['doc'], '  [WRITE]' if c['write'] else ''))
