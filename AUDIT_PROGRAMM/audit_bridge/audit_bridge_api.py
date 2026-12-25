# -*- coding: utf-8 -*-
r"""audit_bridge_api.py — API-КАРКАС и CLI-движок подпрограммы audit_bridge (класс «Р»).

Канон (CORE\SKILL_core_api.md): каркас живёт в папке программы (17–23), транспорт
`api\in|out`, Закон Писаря держит сам каркас (29–31: `_rotate_out` keep_out=200,
`_purge_stale_in` max_age=600), README-блок «🔌 API» (51–54). Ни одного литерала
`D:\...`: корни — от `__file__`; порты — из настроек (канон — `scan\services_live.py`).

Команды (ровно 4 == tool.json == schema()): `status`, `gates`, `bridges_health`, `diff`.
RC движка: 0 — чисто · 1 — находки (мёртвый канал, RC гейта 1) · 2 — ошибка вызова.
"""
import argparse
import http.client
import json
import os
import socket
import subprocess
import sys
import threading
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
AUDIT_DIR = os.path.dirname(HERE)                              # tools\AUDIT_PROGRAMM
TOOLS_DIR = os.path.dirname(AUDIT_DIR)                         # tools
AI_ROOT = os.path.dirname(TOOLS_DIR)                           # корень дома (не литерал)
DEFAULT_BASE = os.path.join(HERE, 'api')
CHECK_DIR = os.path.join(AUDIT_DIR, 'check')
GATE_RUNNER = os.path.join(CHECK_DIR, 'run_all_gates.py')
LOG_DIR = os.path.join(AI_ROOT, 'tmp', 'log', 'audit_bridge')
SETTINGS_PATH = os.path.join(HERE, 'settings', 'settings.json')
CANON_SETTINGS = os.path.join(AUDIT_DIR, 'scan', 'services_live', 'settings', 'settings.json')
CHROME_CONFIG = os.path.join(TOOLS_DIR, 'chrome_kilo_bridge', 'config.json')

TOOL_ID = 'audit_bridge'
APP_VERSION = '1'

for _stream in ('stdout', 'stderr'):
    try:
        getattr(sys, _stream).reconfigure(encoding='utf-8', errors='replace')
    except (AttributeError, ValueError, OSError) as exc:
        print('reconfigure %s: %s' % (_stream, exc), file=sys.stderr)


class CommandError(Exception):
    """Ошибка исполнения команды: уходит в ответ как error, но НЕ роняет цикл."""

    def __init__(self, msg, code='bad_request'):
        super().__init__(msg)
        self.code = code


def err(msg):
    """Ошибки — в stderr (тихих except нет по правилу дома)."""
    print('%s: %s' % (TOOL_ID, msg), file=sys.stderr)


def settings():
    try:
        if os.path.isfile(SETTINGS_PATH):
            with open(SETTINGS_PATH, encoding='utf-8') as fh:
                return json.load(fh)
    except (OSError, ValueError) as exc:
        err('settings %s: %s' % (SETTINGS_PATH, exc))
    return {}


def _canon_services():
    """Канон портов/health дома — настройки services_live (не дублируем числа в коде)."""
    try:
        with open(CANON_SETTINGS, encoding='utf-8') as fh:
            return json.load(fh).get('services') or []
    except (OSError, ValueError) as exc:
        err('canon settings %s: %s' % (CANON_SETTINGS, exc))
    return []


def _chrome_ui_port():
    try:
        with open(CHROME_CONFIG, encoding='utf-8') as fh:
            return json.load(fh).get('ui_port')
    except (OSError, ValueError) as exc:
        err('chrome config %s: %s' % (CHROME_CONFIG, exc))
    return None


def resolve_channels():
    """Каналы: настройки программы, где можно — сверяем с канонным источником дома."""
    canon = {}
    for item in _canon_services():
        canon[str(item.get('name') or '')] = item
    chrome_port = _chrome_ui_port()
    out = []
    for ch in settings().get('channels') or []:
        port = ch.get('port')
        source = 'settings/settings.json'
        key = str(ch.get('canon') or '')
        if key in canon and canon[key].get('port') is not None:
            port = canon[key].get('port')
            source = 'scan\\services_live\\settings\\settings.json'
        elif key == 'chrome_ui_port' and chrome_port is not None:
            port = chrome_port
            source = 'chrome_kilo_bridge\\config.json'
        try:
            port = int(port)
        except (TypeError, ValueError) as exc:
            err('порт канала %s: %s' % (ch.get('name'), exc))
            port = None
        out.append({'name': str(ch.get('name') or ''),
                    'port': port,
                    'health': str(ch.get('health') or ''),
                    'http': bool(ch.get('http')),
                    'source': source})
    return out


def tcp_probe(port, timeout):
    try:
        sock = socket.create_connection(('127.0.0.1', port), timeout=timeout)
        sock.close()
        return True, ''
    except (OSError, ValueError) as exc:
        return False, str(exc)


def http_get(port, path, timeout):
    """GET по фиксированной схеме http:// и хосту 127.0.0.1 (без urlopen — без S310)."""
    if not port or not path:
        return False, 'нет порта или пути'
    try:
        conn = http.client.HTTPConnection('127.0.0.1', int(port), timeout=timeout)
    except (OSError, ValueError) as exc:
        return False, str(exc)
    try:
        conn.request('GET', path)
        resp = conn.getresponse()
        body = resp.read(4096).decode('utf-8', errors='replace')
        return True, 'HTTP %s · %s' % (resp.status, body.strip()[:120])
    except (OSError, ValueError, http.client.HTTPException) as exc:
        return False, str(exc)
    finally:
        try:
            conn.close()
        except OSError as exc:
            err('close conn %s: %s' % (port, exc))


def _log_dir():
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
    except OSError as exc:
        err('log_dir %s: %s' % (LOG_DIR, exc))
    return LOG_DIR


def _runs_path():
    return os.path.join(_log_dir(), 'runs.json')


def read_trend():
    path = _runs_path()
    if not os.path.isfile(path):
        return {'runs': 0, 'last_cmd': '', 'last_run': '', 'trend': []}
    try:
        with open(path, encoding='utf-8') as fh:
            data = json.load(fh)
    except (OSError, ValueError) as exc:
        err('trend %s: %s' % (path, exc))
        return {'runs': 0, 'last_cmd': '', 'last_run': '', 'trend': []}
    trend = data.get('trend') or []
    return {'runs': int(data.get('runs') or 0),
            'last_cmd': str(data.get('last_cmd') or ''),
            'last_run': str(data.get('last_run') or ''),
            'trend': list(trend)[-10:]}


def record_run(cmd, rc):
    d = _log_dir()
    path = os.path.join(d, 'runs.json')
    data = read_trend()
    data['runs'] = int(data.get('runs') or 0) + 1
    data['last_cmd'] = cmd
    stamp = time.strftime('%Y-%m-%d %H:%M:%S')
    data['last_run'] = stamp
    data['trend'] = list(data.get('trend') or [])[-10:] + ['%s rc=%s' % (stamp, rc)]
    try:
        with open(path, 'w', encoding='utf-8', newline='') as fh:
            json.dump(data, fh, ensure_ascii=False, indent=1)
            fh.write('\n')
    except OSError as exc:
        err('trend write %s: %s' % (path, exc))
    line = '%s %s cmd=%s rc=%s' % (time.strftime('%Y-%m-%d %H:%M:%S'), TOOL_ID, cmd, rc)
    try:
        with open(os.path.join(d, '%s.log' % TOOL_ID), 'a', encoding='utf-8', newline='') as fh:
            fh.write(line + '\n')
    except OSError as exc:
        err('log write: %s' % exc)
    return line


def run_gates(mode, timeout):
    """Прогон оркестратора гейтов; RC движка (0/1/2) — сквозной."""
    if not os.path.isfile(GATE_RUNNER):
        raise CommandError('нет гейт-оркестратора: %s' % GATE_RUNNER, 'not_found')
    argv = [sys.executable, GATE_RUNNER, '--' + mode]
    try:
        proc = subprocess.run(argv, capture_output=True, text=True,
                              encoding='utf-8', errors='replace', timeout=timeout)
    except subprocess.TimeoutExpired:
        err('гейты: таймаут %s с' % timeout)
        return {'rc': 2, 'error': 'гейты: таймаут %s с' % timeout, 'argv': argv}
    except OSError as exc:
        return {'rc': 2, 'error': 'не удалось запустить гейты: %s' % exc, 'argv': argv}
    rc = int(proc.returncode)
    return {'rc': rc, 'ok': rc == 0, 'mode': mode, 'argv': argv,
            'stdout': (proc.stdout or '').strip(),
            'stderr': (proc.stderr or '').strip()}


def h_status(_cmd, api):
    s = settings()
    chans = resolve_channels()
    trend = read_trend()
    findings = []
    if not chans:
        findings.append('каналы не объявлены (settings.json: channels)')
    if not os.path.isfile(GATE_RUNNER):
        findings.append('нет гейт-оркестратора: %s' % GATE_RUNNER)
    res = {'commands': [row['cmd'] for row in api.schema()],
           'channels': chans,
           'gate_runner': GATE_RUNNER,
           'gate_mode': str(s.get('gate_mode') or 'fast'),
           'timeout_sec': int(s.get('timeout_sec') or 3),
           'log_dir': LOG_DIR,
           'trend': trend,
           'findings': findings}
    res['rc'] = 1 if findings else 0
    res['ok'] = res['rc'] == 0
    return res


def h_gates(cmd, _api):
    mode = str(cmd.get('mode') or settings().get('gate_mode') or 'fast')
    if mode not in ('fast', 'full', 'diff'):
        raise CommandError('--mode должен быть fast|full|diff', 'bad_request')
    timeout = int(settings().get('gate_timeout_sec') or 120)
    res = run_gates(mode, timeout)
    res['ok'] = res.get('rc') == 0
    return res


def h_bridges_health(cmd, _api):
    timeout = float(cmd.get('timeout') or settings().get('timeout_sec') or 3)
    timeout = min(timeout, 3.0)
    rows = []
    dead = 0
    for ch in resolve_channels():
        if ch['port'] is None:
            rows.append({'name': ch['name'], 'port': None, 'alive': False,
                         'why': 'порт не объявлен', 'source': ch['source']})
            dead += 1
            continue
        alive, why = tcp_probe(ch['port'], timeout)
        row = {'name': ch['name'], 'port': ch['port'], 'alive': alive,
               'why': why, 'source': ch['source'], 'health': ch['health']}
        if ch['http']:
            hak, hwhy = http_get(ch['port'], ch['health'], timeout)
            row['http'] = {'alive': hak, 'why': hwhy}
            alive = alive or hak
            row['alive'] = alive
        if not alive:
            dead += 1
        rows.append(row)
    res = {'channels': rows, 'dead': dead, 'timeout_sec': timeout}
    res['rc'] = 1 if dead else 0
    res['ok'] = res['rc'] == 0
    return res


def h_diff(_cmd, _api):
    timeout = int(settings().get('gate_timeout_sec') or 120)
    res = run_gates('diff', timeout)
    res['ok'] = res.get('rc') == 0
    return res


HANDLERS = {'status': h_status, 'gates': h_gates,
            'bridges_health': h_bridges_health, 'diff': h_diff}


class AgentApi:
    """API-сервер подпрограммы: реестр команд + файловый транспорт + поток."""

    def __init__(self, name=TOOL_ID, version=APP_VERSION, base_dir=None,
                 poll=0.02, log=None, keep_out=200, idle_max=0.5, max_age=600):
        self.name = name
        self.version = version
        self.base = base_dir or DEFAULT_BASE
        self.din = os.path.join(self.base, 'in')
        self.dout = os.path.join(self.base, 'out')
        self.poll = float(poll)
        self.idle_max = float(idle_max)
        self.max_age = int(max_age) if max_age else 600
        self._log_fn = log
        self._cmds = {}
        self._stop = False
        self._thread = None
        self._seq = 0
        self._lock = threading.Lock()
        self._journal = os.path.join(self.dout, '_api_journal.log')
        self.keep_out = int(keep_out) if keep_out else 200
        self._ensure_dirs()

    def _ensure_dirs(self):
        for d in (self.din, self.dout):
            try:
                os.makedirs(d, exist_ok=True)
            except OSError as exc:
                err('api dir %s: %s' % (d, exc))

    def _log(self, text, kind='info'):
        line = '%s %s' % (time.strftime('%H:%M:%S'), text)
        try:
            with open(self._journal, 'a', encoding='utf-8', newline='') as fh:
                fh.write(line + '\n')
        except OSError as exc:
            err('journal %s: %s' % (self._journal, exc))
        if self._log_fn:
            try:
                self._log_fn(line)
            except OSError as exc:
                err('log fn: %s' % exc)

    def add(self, cmd, fn, doc='', read=True, meta=None):
        """Зарегистрировать команду. read=False => write (нужен флаг apply)."""
        self._cmds[str(cmd)] = {'fn': fn, 'doc': doc, 'read': bool(read),
                                'meta': meta or {}}
        return self

    def register(self, cmd, handler, read=True):
        """Тонкая регистрация (эталон: bridge_api_adapter.py register)."""
        return self.add(cmd, handler, doc='', read=read)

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
        для прежних потребителей; tool.json и гейт строятся из schema()."""
        out = []
        for c in sorted(self._cmds):
            e = self._cmds[c]
            out.append({'cmd': c, 'name': c, 'doc': e['doc'], 'summary': e['doc'],
                        'write': not e['read'],
                        'params': self._json_params(e['meta']),
                        'meta': e['meta']})
        return out

    # ---------------- поток ----------------
    def start(self):
        if self._thread and self._thread.is_alive():
            return self
        self._ensure_dirs()
        self._stop = False
        self._thread = threading.Thread(target=self._loop, name='audit_bridge_api', daemon=True)
        self._thread.start()
        self._log('api start: %s %s (in=%s)' % (self.name, self.version, self.din))
        return self

    def stop(self):
        self._stop = True
        self._log('api stop: %s' % self.name)

    def _loop(self):
        idle = self.poll
        ticks = 0
        while not self._stop:
            try:
                got = self.poll_once()
            except OSError as exc:
                err('LOOP ERR: %s' % exc)
                got = []
            if got:
                idle = self.poll
            else:
                idle = min(self.idle_max, idle * 1.5) if idle > self.poll else self.poll
            ticks += 1
            if ticks % 100 == 0:
                self._purge_stale_in(self.max_age)
            time.sleep(idle)

    # ---------------- транспорт ----------------
    def poll_once(self):
        results = []
        try:
            files = sorted(f for f in os.listdir(self.din) if f.endswith('.json'))
        except OSError as exc:
            err('in list %s: %s' % (self.din, exc))
            return results
        for f in files:
            src = os.path.join(self.din, f)
            busy = src + '.busy'
            if not self._replace_retry(src, busy)[0]:
                continue
            try:
                with open(busy, encoding='utf-8') as fh:
                    cmd = json.load(fh)
            except (OSError, ValueError) as exc:
                self._answer(f, {'ok': False, 'cmd': None, 'error': 'json: %s' % exc, 'rc': 2})
                self._replace_retry(busy, src + '.bad')
                continue
            res = self.exec(cmd)
            self._answer(f, res)
            results.append(res)
            self._unlink(busy)
        return results

    def exec(self, cmd):
        act = str((cmd or {}).get('cmd') or '').lower()
        if not act:
            return {'ok': False, 'cmd': act, 'error': 'нет поля cmd', 'rc': 2}
        if act == 'schema':
            return {'ok': True, 'cmd': act, 'name': self.name,
                    'version': self.version, 'commands': self.schema(), 'rc': 0}
        if act == 'ping':
            return {'ok': True, 'cmd': act, 'name': self.name,
                    'version': self.version, 'alive': True, 'rc': 0}
        spec = self._cmds.get(act)
        if spec is None:
            return {'ok': False, 'cmd': act, 'error': 'неизвестная команда: %s' % act, 'rc': 2}
        if not spec['read'] and not bool(cmd.get('apply')):
            return {'ok': False, 'cmd': act, 'dry_run': True,
                    'error': 'write-команда: нужен флаг "apply": true', 'rc': 2}
        try:
            res = spec['fn'](cmd, self)
            if not isinstance(res, dict):
                res = {'result': res}
            res.setdefault('ok', True)
            res.setdefault('cmd', act)
            res.setdefault('rc', 0 if res.get('ok') else 1)
            record_run(act, res.get('rc'))
            return res
        except CommandError as exc:
            return {'ok': False, 'cmd': act, 'error': str(exc), 'code': exc.code, 'rc': 2}
        except OSError as exc:
            err('EXEC ERR %s: %s' % (act, exc))
            return {'ok': False, 'cmd': act, 'error': '%s: %s' % (type(exc).__name__, exc),
                    'trace': traceback.format_exc(limit=3), 'rc': 2}
        except ValueError as exc:
            err('EXEC ERR %s: %s' % (act, exc))
            return {'ok': False, 'cmd': act, 'error': '%s: %s' % (type(exc).__name__, exc),
                    'trace': traceback.format_exc(limit=3), 'rc': 2}

    def _answer(self, name, res):
        path = os.path.join(self.dout, name)
        tmp = path + '.tmp'
        try:
            with open(tmp, 'w', encoding='utf-8', newline='') as fh:
                json.dump(res, fh, ensure_ascii=False, indent=1)
                fh.write('\n')
            self._replace_retry(tmp, path)
        except OSError as exc:
            err('answer %s: %s' % (path, exc))
            return
        ok = res.get('ok')
        self._log('[API] %-14s -> %s' % (res.get('cmd'), 'OK' if ok else res.get('error')),
                  'ok' if ok else 'err')
        self._rotate_out()

    def _rotate_out(self):
        """Писарь out: держим последние keep_out ответов, журнал не трогаем."""
        try:
            files = sorted((f for f in os.listdir(self.dout) if f.endswith('.json')),
                           key=lambda f: os.path.getmtime(os.path.join(self.dout, f)),
                           reverse=True)
            for old in files[self.keep_out:]:
                self._unlink(os.path.join(self.dout, old))
        except OSError as exc:
            err('rotate out %s: %s' % (self.dout, exc))

    def _purge_stale_in(self, max_age=600):
        """Писарь in: убираем осиротевшее старше max_age секунд (.json/.busy/.bad/.tmp)."""
        try:
            now = time.time()
            for f in os.listdir(self.din):
                p = os.path.join(self.din, f)
                if not f.endswith(('.json', '.busy', '.bad', '.tmp')):
                    continue
                if now - os.path.getmtime(p) > max_age:
                    self._unlink(p)
        except OSError as exc:
            err('purge in %s: %s' % (self.din, exc))

    def _unlink(self, path):
        try:
            os.remove(path)
        except OSError as exc:
            err('unlink %s: %s' % (path, exc))

    def _replace_retry(self, src, dst, tries=8, pause=0.05):
        last = ''
        for _ in range(int(tries)):
            try:
                os.replace(src, dst)
                return True, ''
            except OSError as exc:
                last = str(exc)
                time.sleep(pause)
        if last:
            err('replace %s -> %s: %s' % (src, dst, last))
        return False, last


def build_api(base_dir=None):
    """Каркас с 4 командами (контракт tool.json == schema())."""
    api = AgentApi(name=TOOL_ID, version=APP_VERSION, base_dir=base_dir or HERE)
    for cmd in sorted(HANDLERS):
        api.register(cmd, HANDLERS[cmd])
    return api


def main(argv=None):
    ap = argparse.ArgumentParser(description='audit_bridge — мост аудита (RC 0/1/2)')
    ap.add_argument('cmd', choices=sorted(HANDLERS), help='команда (status/gates/bridges_health/diff)')
    ap.add_argument('--mode', choices=('fast', 'full', 'diff'), help='режим гейтов (умолчание из настроек)')
    ap.add_argument('--timeout', type=float, help='timeout на канал для bridges_health (≤3 с)')
    args = ap.parse_args(argv)
    api = build_api()
    payload = {'cmd': args.cmd}
    if args.mode:
        payload['mode'] = args.mode
    if args.timeout:
        payload['timeout'] = args.timeout
    res = api.exec(payload)
    print(json.dumps(res, ensure_ascii=False, indent=1))
    rc = res.get('rc')
    return int(rc) if rc is not None else (0 if res.get('ok') else 2)


if __name__ == '__main__':
    sys.exit(main())
