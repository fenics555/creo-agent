# -*- coding: utf-8 -*-
r"""copy_server_api_adapter.py — АДАПТЕР API для copy_server (тонкий, честный).

Факт (tool.json:9–12): папка — дубль-контракт на ..\copy\ (движок и окно живут в copy).
Решение о дубле — у владельца; адаптер ничего не дублирует и не зовёт чужие внутренние
модули — только статус по объявлению tool.json. Исполнение операций — через каркас copy.
"""
import json
import os

from copy_server_api import AgentApi, CommandError

HERE = os.path.dirname(os.path.abspath(__file__))


def _tool():
    with open(os.path.join(HERE, 'tool.json'), encoding='utf-8') as fh:
        return json.load(fh)


# ---------- A: жизнь ----------
def h_status(cmd, api):
    t = _tool()
    return {'ok': True, 'name': 'copy_server', 'declared_engine': t.get('engine'),
            'note': 'дубль-контракт: движок в папке copy (tool.json); исполняет каркас copy',
            'settings_declared': t.get('settings') or ''}


# ---------- B: настройки ----------
def h_settings_get(cmd, api):
    t = _tool()
    if not (t.get('settings') or '').strip():
        return {'ok': True, 'settings_declared': '', 'settings': None,
                'note': 'settings="" — файл не требуется (по инварианту п.4)'}
    return {'ok': True, 'settings': None, 'note': 'настройки — у программы copy'}


# ---------- C: база ----------
def h_db_info(cmd, api):
    raise CommandError('локальной БД в папке copy_server нет', code='no_db')


# ---------- D: логи ----------
def h_log_list(cmd, api):
    raise CommandError('журналов в папке copy_server нет — журнал у copy', code='no_logs')


# ---------- E: операции ----------
def h_preview(cmd, api):
    return {'ok': True, 'preview': 'движок в ..\\copy — исполнение только через каркас copy'}


def h_execute(cmd, api):
    raise CommandError('в этой папке нет движка —write-операции исполняет каркас copy',
                       code='no_engine')


def build_api(base_dir=None, log=None):
    api = AgentApi(name='copy_server', version='v1', base_dir=base_dir, log=log)
    api.add('status', h_status, doc='статус по объявлению tool.json (дубль-контракт)')
    api.add('settings_get', h_settings_get, doc='настройки (заявлены пустые)')
    api.add('db_info', h_db_info, doc='локальная БД (нет — честный ответ)')
    api.add('log_list', h_log_list, doc='журналы (нет — честный ответ)')
    api.add('preview', h_preview, doc='read: что исполняет этот каркас')
    api.add('execute', h_execute, doc='write — отказ: движок у copy', read=False,
            meta={'apply': 'true'})
    return api


if __name__ == '__main__':
    a = build_api()
    print('copy_server API: команд →', len(a.schema()))
    for c in a.schema():
        print('  %-14s %s%s' % (c['cmd'], c['doc'], '  [WRITE]' if c['write'] else ''))
