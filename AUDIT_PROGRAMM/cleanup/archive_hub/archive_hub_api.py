# -*- coding: utf-8 -*-
r"""archive_hub_api.py — API-каркас archive_hub (V1).

Команды кладутся JSON-ом в `api\\in\\<имя>.json`, ответ — в `api\\out\\<имя>.json`.
Write-команды требуют apply=true. Пути — относительно этого файла.
Регламент: CORE\SKILL_api.md; каркас свой у каждой программы.
"""
import inspect
import json
import os
import sys
import threading
import time
import uuid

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
        self.keep_out = 200
        self.max_age = 600
        self._journal = os.path.join(self.base_dir, 'out', '_api_journal.log')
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
        fn = c['fn']
        try:
            arity = len(inspect.signature(fn).parameters)
        except (ValueError, TypeError):
            arity = 2
        if arity >= 2:
            return fn(args or {}, self)
        return fn(args or {})

    def _log(self, text, kind='info'):
        line = '%s %s' % (time.strftime('%H:%M:%S'), text)
        try:  # noqa: S110
            with open(self._journal, 'a', encoding='utf-8') as f:
                f.write(line + '\n')
        except OSError as exc:
            print('archive_hub ERROR journal_write: %s' % exc, file=sys.stderr)
            pass
        if self.log:
            try:
                self.log(line)
            except Exception:  # noqa: BLE001, S110
                pass

    def _unlink(self, path):
        try:
            os.remove(path)
        except OSError:
            pass

    def _rotate_out(self):
        """Писарь: в out держим последние keep_out=200 ответов (*.json), журнал не трогаем."""
        outd = os.path.join(self.base_dir, 'out')
        try:
            files = sorted((f for f in os.listdir(outd) if f.endswith('.json')),
                           key=lambda f: os.path.getmtime(os.path.join(outd, f)),
                           reverse=True)
            for old in files[self.keep_out:]:
                self._unlink(os.path.join(outd, old))
        except OSError:
            pass

    def _purge_stale_in(self, max_age=600):
        """Писарь: осиротевшее in старше max_age секунд (.json/.tmp/.busy/.bad) — след
        мёртвого запуска, не работа."""
        inbox = os.path.join(self.base_dir, 'in')
        try:
            now = time.time()
            for f in os.listdir(inbox):
                p = os.path.join(inbox, f)
                if not f.endswith(('.json', '.tmp', '.busy', '.bad')):
                    continue
                if now - os.path.getmtime(p) > max_age:
                    self._unlink(p)
        except OSError:
            pass

    def pump(self):
        inbox = os.path.join(self.base_dir, 'in')
        try:
            names = sorted(os.listdir(inbox))
        except OSError:
            return
        for fn in names:
            if not fn.endswith('.json'):
                continue  # маска *.json: .busy/.bad/.tmp не перечитываем — их чистит purge
            p = os.path.join(inbox, fn)
            busy = p + '.busy'
            # ЗАХВАТ ДО ИСПОЛНЕНИЯ (контракт Писаря plm_api.py:146, :157-170): на NTFS rename
            # атомарен — исполняет только тот, кому переименование удалось; гонка — пропуск.
            try:
                os.rename(p, busy)
            except OSError:
                continue
            try:
                with open(busy, 'r', encoding='utf-8') as f:
                    req = json.load(f)
            except Exception as e:  # noqa: BLE001
                self._log('битый JSON %s: %s' % (fn, e), 'err')
                try:
                    os.rename(busy, p + '.bad')  # карантин: вне маски, не зациклит
                except OSError:
                    pass
                continue
            if not isinstance(req, dict):
                self._log('битый запрос %s: не объект' % fn, 'err')
                try:
                    os.rename(busy, p + '.bad')  # карантин: вне маски, не зациклит
                except OSError:
                    pass
                continue
            cmd = req.get('cmd') or req.get('command')
            params = req.get('params')
            if params is None:
                params = req.get('args')
            trace_id = uuid.uuid4().hex[:12]
            resp = {'id': fn, 'cmd': cmd, 'trace_id': trace_id, 'ok': False}
            try:
                if cmd == 'schema':
                    data = self.schema()
                elif cmd == 'ping':
                    data = {'alive': True, 'name': self.name, 'version': self.version}
                else:
                    data = self.execute(cmd, params, bool(req.get('apply')))
                resp['data'] = data
                resp['result'] = data
                resp['ok'] = True
            except Exception as e:  # noqa: BLE001
                resp['error'] = str(e)
            outp = os.path.join(self.base_dir, 'out', fn)
            tmp = outp + '.tmp'
            try:
                with open(tmp, 'w', encoding='utf-8') as f:
                    json.dump(resp, f, ensure_ascii=False, indent=1)
                os.replace(tmp, outp)
            except OSError as e:
                self._log('ответ %s: %s' % (fn, e), 'err')
            self._log('[API] %-14s -> %s' % (cmd or '-',
                      'OK' if resp['ok'] else resp.get('error')),
                      'ok' if resp['ok'] else 'err')
            self._unlink(busy)  # команда отработана — убрать захваченный файл (контракт Писаря)
        self._rotate_out()
        self._purge_stale_in(self.max_age)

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
