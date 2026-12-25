# -*- coding: utf-8 -*-
"""postregen_clean_api.py — API-КАРКАС postregen_clean (управление без вспомогательных скриптов).

Идея: ИИ (или внешний вызов) кладёт JSON-команду в `api\\in\\<имя>.json` — программа исполняет
её СВОИМ методом (как кнопку) и кладёт ответ в `api\\out\\<имя>.json`. Никаких скриптов-обёрток.

КОПИЯ проверенного каркаса `plm_reader\\plm_api.py` (V221) — по закону дома каркас СВОЙ у каждой
программы (самодостаточность при миграции). Образец-эталон: AGENT_SETTINGS\\checks\\stand_gui_v2.py.
Регламент: D:\\AI\\repo\\CORE\\SKILL_api.md.

Переносимость: все пути — ОТНОСИТЕЛЬНО ЭТОГО ФАЙЛА (папка api\\ рядом с программой);
жёстких дисков нет (паспорт класса Р: миграция на другой ПК).
"""
import hashlib
import json
import os
import sys
import threading
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_BASE = os.path.join(HERE, 'api')   # <папка программы>\\api\\in|out


class CommandError(Exception):
    """Ошибка исполнения команды: уходит в ответ как error, но НЕ роняет цикл."""
    def __init__(self, msg, code='bad_request'):
        super().__init__(msg)
        self.code = code


class AgentApi:
    """API-сервер подпрограммы: реестр команд + файловый транспорт + поток.

    api = AgentApi(name='config_audit', version=APP_VERSION)
    api.add('ping', fn, doc='...')          # read по умолчанию
    api.add('settings_set', fn, doc='...', read=False)   # write (нужен apply)
    api.start(); ...; api.stop()
    """

    def __init__(self, name='program', version='0.0', base_dir=None,
                 poll=0.02, log=None, keep_out=200, idle_max=0.5):
        self.name = name
        self.version = version
        self.base = base_dir or DEFAULT_BASE
        self.din = os.path.join(self.base, 'in')
        self.dout = os.path.join(self.base, 'out')
        self.poll = float(poll)
        self.idle_max = float(idle_max)
        self._log_fn = log
        self._cmds = {}
        self._stop = False
        self._thread = None
        self._seq = 0
        self._journal_errs = 0
        self._lock = threading.Lock()
        with self._lock:
            self._idem = {}
        self.idem_ttl = 86400.0
        self._journal = os.path.join(self.dout, '_api_journal.log')
        # РОТОР ОТВЕТОВ: out не растёт — держим последние keep_out.
        self.keep_out = int(keep_out) if keep_out else 200
        self._ensure_dirs()

    def _ensure_dirs(self):
        try:
            os.makedirs(self.din, exist_ok=True)
            os.makedirs(self.dout, exist_ok=True)
        except OSError:
            pass

    def _log(self, text, kind='info'):
        line = '%s %s' % (time.strftime('%H:%M:%S'), text)
        try:
            with open(self._journal, 'a', encoding='utf-8') as fh:
                fh.write(line + '\n')
        except OSError as exc:                     # журнал не может писать о себе -> stderr, однократно
            self._journal_errs += 1
            if self._journal_errs == 1:
                try:
                    sys.stderr.write('postregen_clean_api ERROR journal_write: %s\n' % exc)
                except Exception:  # noqa: BLE001
                    pass
        if self._log_fn:
            try:
                self._log_fn(line)
            except Exception:  # noqa: BLE001
                pass

    def add(self, cmd, fn, doc='', read=True, meta=None):
        """Зарегистрировать команду. read=False => write (нужен флаг apply)."""
        self._cmds[str(cmd)] = {'fn': fn, 'doc': doc, 'read': bool(read),
                                'meta': meta or {}}
        return self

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
        self._thread = threading.Thread(target=self._loop, name='prc_api', daemon=True)
        self._thread.start()
        self._log('api start: %s %s (in=%s)' % (self.name, self.version, self.din))
        return self

    def stop(self):
        self._stop = True
        self._log('api stop: %s' % self.name)

    def _loop(self):
        """АДАПТИВНЫЙ ОПРОС: после работы — короткая пауза (poll), в простое — до idle_max.
        Так первый файл ловится за ~22 мс, а простаивающий поток не жжёт CPU."""
        idle = self.poll
        while not self._stop:
            try:
                got = self.poll_once()
            except Exception as exc:  # noqa: BLE001  (цикл не падает)
                self._log('LOOP ERR %s: %s' % (type(exc).__name__, exc), 'err')
                got = []
            if got:
                idle = self.poll
            else:
                idle = min(self.idle_max, idle * 1.5) if idle > self.poll else self.poll
            time.sleep(idle)

    # ---------------- транспорт ----------------
    def poll_once(self):
        """Обработать JSON-команды из in. Возвращает список ответов.

        ЗАХВАТ ДО ИСПОЛНЕНИЯ: файл уводится переименованием в `<имя>.busy` (вне маски *.json) —
        исполняет только тот, кому переименование удалось. Это снимает ДВОЙНОЕ исполнение при
        параллельных процессах на одной папке (штатный режим дома: несколько ног на проверку).
        Терпимое чтение: битый JSON -> карантин (переименование в `<имя>.bad`), не зацикливаем опрос."""
        results = []
        try:
            files = sorted(f for f in os.listdir(self.din) if f.endswith('.json'))
        except OSError:
            return results
        for f in files:
            src = os.path.join(self.din, f)
            busy = src + '.busy'
            if not self._replace_retry(src, busy)[0]:
                continue                       # захватить не удалось — попробуем на след. цикле
            try:
                with open(busy, encoding='utf-8') as fh:
                    cmd = json.load(fh)
            except Exception as exc:  # noqa: BLE001
                self._answer(f, {'ok': False, 'cmd': None, 'error': 'json: %s' % exc})
                self._replace_retry(busy, src + '.bad')   # карантин: вне маски, не зациклит
                continue
            res = self.exec(cmd)
            self._answer(f, res)
            results.append(res)
            self._unlink(busy)                 # команда отработана — убрать захваченный файл
        return results

    def exec(self, cmd):
        """Исполнить команду. Ошибки -> ответ ok=False (не исключение наружу)."""
        act = str((cmd or {}).get('cmd') or '').lower()
        if not act:
            return {'ok': False, 'cmd': act, 'error': 'нет поля cmd'}
        if act == 'schema':
            return {'ok': True, 'cmd': act, 'name': self.name,
                    'version': self.version, 'commands': self.schema()}
        if act == 'ping':
            return {'ok': True, 'cmd': act, 'name': self.name,
                    'version': self.version, 'alive': True}
        idem_key = cmd.get('idem_key') if isinstance(cmd, dict) else None
        spec = self._cmds.get(act)
        if spec is None:
            return {'ok': False, 'cmd': act, 'error': 'неизвестная команда: %s' % act}
        if not spec['read'] and not bool(cmd.get('apply')):
            return {'ok': False, 'cmd': act, 'dry_run': True,
                    'error': 'write-команда: нужен флаг "apply": true'}
        if idem_key:
            state, cached = self._idem_begin(idem_key, cmd)
            if state == 'hit':
                replay = dict(cached or {})
                replay['idempotent_replay'] = True
                return replay
            if state == 'failed':
                return {'ok': False, 'cmd': act, 'error': cached,
                        'code': 1003, 'idempotent_replay': True}
            if state == 1003:
                return {'ok': False, 'cmd': act, 'error': cached, 'code': 1003}
        try:
            res = spec['fn'](cmd, self)
            if not isinstance(res, dict):
                res = {'result': res}
            res.setdefault('ok', True)
            res.setdefault('cmd', act)
            if idem_key:
                self._idem_finish(idem_key, ok=True, result=res)
            return res
        except CommandError as exc:
            if idem_key:
                self._idem_finish(idem_key, ok=False, error=str(exc))
            return {'ok': False, 'cmd': act, 'error': str(exc), 'code': exc.code}
        except Exception as exc:  # noqa: BLE001
            if idem_key:
                self._idem_finish(idem_key, ok=False,
                                  error='%s: %s' % (type(exc).__name__, exc))
            self._log('EXEC ERR %s: %s' % (act, exc), 'err')
            return {'ok': False, 'cmd': act,
                    'error': '%s: %s' % (type(exc).__name__, exc),
                    'trace': traceback.format_exc(limit=3)}

    def _answer(self, name, res):
        """Записать ответ в out и журнал. Никогда не бросать наружу."""
        path = os.path.join(self.dout, name)
        tmp = path + '.tmp'
        try:
            with open(tmp, 'w', encoding='utf-8') as fh:
                json.dump(res, fh, ensure_ascii=False, indent=2)
            self._replace_retry(tmp, path)
        except OSError as exc:                     # сбой сохранения ответа -> ERROR через журнал
            self._log('SAVE ERROR answer %s: %s' % (name, exc), 'err')
        ok = res.get('ok')
        self._log('[API] %-14s -> %s' % (res.get('cmd'),
                  'OK' if ok else res.get('error')), 'ok' if ok else 'err')
        self._rotate_out()

    def _rotate_out(self):
        """Держим в out только последние keep_out ответов (*.json), журнал не трогаем.
        Пишущий инструмент (каркас) сам следит за чистотой — работает на любой машине."""
        try:
            files = sorted((f for f in os.listdir(self.dout) if f.endswith('.json')),
                           key=lambda f: os.path.getmtime(os.path.join(self.dout, f)),
                           reverse=True)
            for old in files[self.keep_out:]:
                self._unlink(os.path.join(self.dout, old))
        except OSError:
            pass

    def _purge_stale_in(self, max_age=600):
        """Убирает «осиротевшие» файлы в in старше max_age секунд: команды клиента,
        упавшего до чтения (`.json`), остатки захвата (`.busy`), карантин (`.bad`),
        недописанные `.tmp`. Всё это — следы мёртвого запуска, не работа."""
        try:
            now = time.time()
            for f in os.listdir(self.din):
                p = os.path.join(self.din, f)
                if not f.endswith(('.json', '.busy', '.bad', '.tmp')):
                    continue
                if now - os.path.getmtime(p) > max_age:
                    self._unlink(p)
        except OSError:
            pass

    def _unlink(self, path):
        try:
            os.remove(path)
        except OSError:
            pass

    def _replace_retry(self, src, dst, tries=8, pause=0.05):
        """os.replace с коротким повтором. На Windows замена может отказать (файл открыт,
        антивирус, SMB) — отказ из-за совместного доступа проходит за десятки мс, повторяем.
        ОДИН примитив на три нужды: запись ответа, захват команды, карантин.
        Возвращает (True, '') или (False, ошибка). При исчерпании попыток src НЕ удаляем."""
        last = ''
        for _ in range(int(tries)):
            try:
                os.replace(src, dst)
                return True, ''
            except OSError as e:
                last = str(e)
                time.sleep(pause)
        return False, last

    # ---------------- удобство (клиент) ----------------
    @staticmethod
    def _params_hash(params):
        """sha256 нормализованных params (sort_keys, без idem_key) — сверка повтора по ключу."""
        body = {k: v for k, v in (params or {}).items() if k != 'idem_key'}
        raw = json.dumps(body, sort_keys=True, default=str)
        return hashlib.sha256(raw.encode('utf-8')).hexdigest()

    def _idem_begin(self, idem_key, params):
        """Класс Ж (эталон V3 §5): узнать повтор или пометить in_flight — под self._lock.

        Возвращает (state, payload):
          (None, None)      — записи нет, помечено in_flight -> исполняем;
          (1003, сообщение) — in_flight конфликт или params mismatch;
          ('hit', result)   — done -> вернуть сохранённый ответ, не исполнять;
          ('failed', error) — вернуть сохранённую ошибку, не исполнять молча.
        Просроченные (age > idem_ttl) удаляются здесь же, под тем же Lock."""
        h = self._params_hash(params)
        now = time.time()
        with self._lock:
            stale = [k for k, v in self._idem.items()
                     if now - v.get('start', now) > self.idem_ttl]
            for k in stale:
                self._idem.pop(k, None)
            ent = self._idem.get(idem_key)
            if ent is None:
                self._idem[idem_key] = {'state': 'in_flight', 'params_hash': h,
                                        'result': None, 'error': None,
                                        'start': now, 'end': None}
                return (None, None)
            if ent.get('params_hash') != h:
                return (1003, 'idem params mismatch')
            state = ent.get('state')
            if state == 'in_flight':
                return (1003, 'idem in-flight conflict')
            if state == 'done':
                return ('hit', ent.get('result'))
            return ('failed', ent.get('error'))

    def _idem_finish(self, idem_key, ok, result=None, error=None):
        """Закрыть запись идемпотентности: in_flight -> done | failed, под self._lock."""
        now = time.time()
        with self._lock:
            ent = self._idem.get(idem_key)
            if ent is None:
                return
            ent['state'] = 'done' if ok else 'failed'
            ent['result'] = dict(result) if isinstance(result, dict) else result
            ent['error'] = None if ok else str(error)
            ent['end'] = now

    def send(self, cmd, **params):
        """Положить команду в in с монотонным именем. Возвращает имя файла."""
        with self._lock:
            self._seq += 1
            name = 'c%06d.json' % self._seq
        payload = {'cmd': cmd}
        payload.update(params)
        with open(os.path.join(self.din, name), 'w', encoding='utf-8') as fh:
            json.dump(payload, fh, ensure_ascii=False)
        return name

    def receive(self, name, timeout=10.0):
        """Дождаться ответа по имени. None — таймаут."""
        path = os.path.join(self.dout, name)
        t0 = time.time()
        while time.time() - t0 < timeout:
            if os.path.exists(path):
                try:
                    with open(path, encoding='utf-8') as fh:
                        return json.load(fh)
                except (OSError, ValueError):
                    pass
            time.sleep(0.1)
        return None


if __name__ == '__main__':
    print('postregen_clean_api: каркас API postregen_clean. См. postregen_clean_api_adapter.py')

