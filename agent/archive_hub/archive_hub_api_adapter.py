# -*- coding: utf-8 -*-
r"""archive_hub_api_adapter.py — АДАПТЕР API для archive_hub (боевой, переносимый).

Команды tool.json (A–E) в нотации API:
  A: status                       — состояние (store, GFS, число blob)
  B: settings_get / settings_set  (write, apply)
  E: run, restore, export, gc     — write: снимают/пишут, нужен apply
     list, verify, readme         — read
Правила дома: пути от файла адаптера; `gc` — dry-run по умолчанию (удаление только по
слову владельца); restore — только restore_root. Регламент: CORE\SKILL_api.md.
"""
import json
import os
import time

from archive_hub_api import AgentApi, CommandError
import hub_lib as H

HERE = os.path.dirname(os.path.abspath(__file__))


def _settings():
    return H.load_settings()


def h_status(cmd, api):
    s = _settings()
    c = H.db(s['store_root'])
    return {'ok': True, 'name': 'archive_hub', 'version': api.version,
            'store_root': s['store_root'], 'restore_root': s['restore_root'],
            'gfs': s.get('gfs'), 'port': s.get('pult_port'),
            'blobs': c.execute('SELECT COUNT(*) FROM blobs').fetchone()[0],
            'snapshots': c.execute('SELECT COUNT(*) FROM snapshots').fetchone()[0],
            'store_mb': round(H.store_bytes(s['store_root']) / 1048576.0, 1),
            'log_dir': s.get('log_dir')}


def h_settings_get(cmd, api):
    return {'ok': True, 'settings': _settings()}


def h_settings_set(cmd, api):
    key = cmd.get('key')
    if not key:
        raise CommandError('нет key')
    s = _settings()
    bdir = os.path.join(HERE, 'settings', 'backup_settings')
    os.makedirs(bdir, exist_ok=True)
    old = os.path.join(HERE, 'settings', 'archive_hub_settings.json')
    stamp = time.strftime('%Y%m%d_%H%M%S')
    os.replace(old, os.path.join(bdir, 'pre_' + stamp + '_archive_hub_settings.json'))
    s[key] = cmd.get('value')
    with open(old, 'w', encoding='utf-8') as f:
        json.dump(s, f, ensure_ascii=False, indent=2)
    return {'ok': True, 'settings_version': s.get('settings_version'), 'key': key, 'backup': stamp}


def h_run(cmd, api):
    s = _settings()
    r = H.run(cmd.get('profile') or 'code', s, root=cmd.get('root') or None)
    return {'ok': True, 'result': r}


def h_list(cmd, api):
    return {'ok': True, 'snapshots': H.list_snapshots(_settings()['store_root'])}


def h_verify(cmd, api):
    s = _settings()
    v = H.verify(s['store_root'])
    m = H.verify_manifest(s['store_root'], cmd.get('stamp')) if cmd.get('stamp') else None
    return {'ok': v['bad'] == 0 and v['missing'] == 0, 'verify': v, 'manifest': m}


def h_restore(cmd, api):
    s = _settings()
    return {'ok': True, 'result': H.restore(s['store_root'], cmd.get('stamp'), s)}


def h_export(cmd, api):
    s = _settings()
    return {'ok': True, 'result': H.export(s['store_root'], cmd.get('stamp'), s)}


def h_gc(cmd, api):
    s = _settings()
    dry = not cmd.get('do')
    if not dry:
        raise CommandError('удаление blob только со словом владельца в текущей задаче', code='needs_owner_word')
    return {'ok': True, 'gc': H.gc(s['store_root'], dry=True)}


def h_readme(cmd, api):
    return {'ok': True, 'readme': open(os.path.join(HERE, 'README.md'), encoding='utf-8').read()}


def build_api(base_dir=None, log=None):
    """Собрать API archive_hub (класс Р: write-команды с apply, gc — dry-run)."""
    api = AgentApi(name='archive_hub', version='V1', base_dir=base_dir, log=log)
    api.add('status', h_status, doc='состояние: store, GFS, число blob')
    api.add('settings_get', h_settings_get, doc='настройки archive_hub')
    api.add('settings_set', h_settings_set, doc='записать настройку (apply)',
            read=False, meta={'key': 'строка', 'value': 'значение', 'apply': 'true'})
    api.add('run', h_run, doc='снимок по профилю (write, apply)', read=False,
            meta={'profile': 'code|settings|folder', 'root': 'путь для folder', 'apply': 'true'})
    api.add('list', h_list, doc='точки восстановления')
    api.add('verify', h_verify, doc='пересчёт SHA-256 blob + сверка манифеста')
    api.add('restore', h_restore, doc='восстановление только в restore_root (write)',
            read=False, meta={'stamp': 'штамп снимка', 'apply': 'true'})
    api.add('export', h_export, doc='переносимый zip (write)', read=False, meta={'stamp': 'штамп', 'apply': 'true'})
    api.add('gc', h_gc, doc='dry-run по умолчанию; удаление — только по слову владельца',
            read=False, meta={'dry': 'true (по умолчанию)', 'apply': 'true'})
    api.add('readme', h_readme, doc='README инструмента')
    return api


if __name__ == '__main__':
    a = build_api()
    print('archive_hub API V1: команд →', len(a.schema()))
    for c in a.schema():
        print('  %-14s %s%s' % (c['cmd'], c['doc'], '  [WRITE]' if c['write'] else ''))
