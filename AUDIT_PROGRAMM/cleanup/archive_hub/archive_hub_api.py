# -*- coding: utf-8 -*-
r"""archive_hub_api.py — API-каркас archive_hub (V1).

Команды кладутся JSON-ом в `api\\in\\<имя>.json`, ответ — в `api\\out\\<имя>.json`.
Write-команды требуют apply=true. Пути — относительно этого файла.
Регламент: CORE\SKILL_api.md; каркас свой у каждой программы.
"""
import json
import os
import threading
import time

import hub_lib as H

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.join(HERE, 'api')
APP_VERSION = 'V1'


class CommandError(Exception):
    def __init__(self, msg, code='bad_request'):
        super().__init__(msg)
        self.code = code


class AgentApi:
    def __init__(self, name='archive_hub', version=APP_VERSION, base_dir=None, log=None):
        self.name = name
        self.version = version
        self.cmds = {}
        self.base_dir = base_dir or BASE
        self.log = log
        os.makedirs(os.path.join(self.base_dir, 'in'), exist_ok=True)
        os.makedirs(os.path.join(self.base_dir, 'out'), exist_ok=True)

    def add(self, name, fn, doc='', read=True, meta=None):
        self.cmds[name] = {'fn': fn, 'doc': doc, 'read': read, 'meta': meta or {}}

    def _json_type(self, hint):
        """Type-hint из meta -> JSON Schema type; не распознал -> string."""
        h = str(hint or '').lower()
        for kw, t in (('число', 'integer'), ('int', 'integer'),
                      ('number', 'number'), ('float', 'number'),
                      ('bool', 'boolean'), ('true', 'boolean'), ('false', 'boolean'),
                      ('список', 'array'), ('array', 'array'), ('list', 'array'),
                      ('объект', 'object'), ('object', 'object'), ('dict', 'object'),
                      ('план', 'object')):
            if kw in h:
                return t
        return 'string'

    def _json_params(self, meta):
        """JSON Schema из строковых подсказок meta (additionalProperties=false)."""
        props = {k: {'type': self._json_type(v)} for k, v in (meta or {}).items()}
        return {'type': 'object', 'properties': props, 'additionalProperties': False}

    def schema(self):
        """Самодокумент — ЕДИНЫЙ машиночитаемый источник (ЭТАЛОН V3 §2):
        name/summary/write/params (JSON Schema). Ключи cmd/doc/meta сохранены
        для прежних потребителей; транспорт (command/args) не трогается."""
        out = []
        for k in sorted(self.cmds):
            e = self.cmds[k]
            out.append({'cmd': k, 'name': k, 'doc': e['doc'], 'summary': e['doc'],
                        'write': not e['read'],
                        'params': self._json_params(e['meta']),
                        'meta': e['meta']})
        return out

    def execute(self, name, args=None, apply=False):
        c = self.cmds.get(name)
        if not c:
            raise CommandError('unknown command: ' + name)
        if not c['read'] and not apply:
            raise CommandError('write command needs apply=true: ' + name)
        return c['fn'](args or {})

    def pump(self):
        inbox = os.path.join(self.base_dir, 'in')
        for fn in sorted(os.listdir(inbox)):
            p = os.path.join(inbox, fn)
            try:
                req = json.load(open(p, 'r', encoding='utf-8'))
            except Exception:
                continue
            resp = {'id': fn, 'ok': False}
            try:
                resp['data'] = self.execute(req.get('command'), req.get('args'), bool(req.get('apply')))
                resp['ok'] = True
            except Exception as e:
                resp['error'] = str(e)
            outp = os.path.join(self.base_dir, 'out', fn)
            tmp = outp + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(resp, f, ensure_ascii=False, indent=1)
            os.replace(tmp, outp)
            try:
                os.remove(p)
            except OSError:
                pass

    def start(self, interval=1.0):
        self._stop = False
        def loop():
            while not self._stop:
                self.pump()
                time.sleep(interval)
        self._th = threading.Thread(target=loop, daemon=True)
        self._th.start()

    def stop(self):
        self._stop = True


def build():
    api = AgentApi()
    api.add('status', lambda a: {'version': APP_VERSION, 'store': H.load_settings()['store_root'],
                                 'gfs': H.load_settings().get('gfs'),
                                 'blobs': H.db(H.load_settings()['store_root']).execute(
                                     'SELECT COUNT(*) FROM blobs').fetchone()[0]}, doc='состояние')
    api.add('settings_get', lambda a: H.load_settings(), doc='настройки')

    def settings_set(a):
        s = H.load_settings()
        bdir = os.path.join(HERE, 'settings', 'backup_settings')
        os.makedirs(bdir, exist_ok=True)
        old = os.path.join(HERE, 'settings', 'archive_hub_settings.json')
        stamp = time.strftime('%Y%m%d_%H%M%S')
        os.replace(old, os.path.join(bdir, 'pre_' + stamp + '_archive_hub_settings.json'))
        s[a.get('key')] = a.get('value')
        with open(old, 'w', encoding='utf-8') as f:
            json.dump(s, f, ensure_ascii=False, indent=2)
        return {'settings_version': s.get('settings_version'), 'key': a.get('key'), 'backup': stamp}
    api.add('settings_set', settings_set, doc='ключ + значение (нужен apply)', read=False)
    api.add('run', lambda a: H.run(a.get('profile') or 'code', H.load_settings(), root=a.get('root') or None),
            doc='снимок по профилю', read=False)
    api.add('list', lambda a: H.list_snapshots(H.load_settings()['store_root']), doc='точки восстановления')
    api.add('verify', lambda a: H.verify(H.load_settings()['store_root']), doc='пересчёт SHA-256 blob')
    api.add('restore', lambda a: H.restore(H.load_settings()['store_root'], a.get('stamp'), H.load_settings()),
            doc='восстановление в PROBA', read=False)
    api.add('export', lambda a: H.export(H.load_settings()['store_root'], a.get('stamp'), H.load_settings()),
            doc='переносимый zip', read=False)
    api.add('gc', lambda a: H.gc(H.load_settings()['store_root'], dry=not a.get('do')),
            doc='dry-run по умолчанию', read=False)
    api.add('readme', lambda a: open(os.path.join(HERE, 'README.md'), encoding='utf-8').read(), doc='README')
    return api


if __name__ == '__main__':
    api = build()
    api.start()
    print('archive_hub api V1 pump:', BASE)
    while True:
        time.sleep(1)
