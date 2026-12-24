# -*- coding: utf-8 -*-
"""config_audit_api_adapter.py — АДАПТЕР API для config_audit (боевой, переносимый).

Собирает API из каркаса `config_audit_api.py` и регистрирует команды config_audit (класс Р, только чтение):
  A: status
  B: settings_get
  C: vars_get / install_get     (Creo-переменные и установка)
  E: audit / audit_protk        (аудит config.pro и плагинов)
  D: report_list / log_tail     (отчёты и журнал)

ПРАВИЛА ДОМА (SKILL_api.md): read-only; пути — от __file__; Creo не требуется; чужие файлы не меняем.
Запуск (внутри процесса окна):  api = build_api(); api.start()
"""
import importlib.util
import os
import sys

from config_audit_api import AgentApi, CommandError

HERE = os.path.dirname(os.path.abspath(__file__))   # папка config_audit


def _load(name):
    """Загрузить модуль config_audit из папки программы."""
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    path = os.path.join(HERE, name + '.py')
    spec = importlib.util.spec_from_file_location(name + '_api', path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name + '_api'] = mod
    spec.loader.exec_module(mod)
    return mod


def _mods(api):
    if not hasattr(api, '_mods'):
        api._mods = {}
    return api._mods


def _mod(api, name):
    m = _mods(api)
    if name not in m:
        m[name] = _load(name)
    return m[name]


def _settings_path():
    return os.path.join(HERE, 'settings', 'settings.json')


def _log_dir():
    """Папка логов дома: D:\\AI\\tmp\\log\\config_audit, иначе рядом (переносимость)."""
    home = os.path.join('D:', os.sep, 'AI', 'log', 'config_audit')
    if os.path.isdir(os.path.join('D:', os.sep, 'AI', 'log')):
        return home
    return os.path.join(HERE, 'log')


# ---------- A: жизнь ----------
def h_status(cmd, api):
    ca = _mod(api, 'config_audit')
    par, com, why = ca.find_install()
    return {'ok': True, 'name': 'config_audit',
            'settings_file': _settings_path(),
            'creo_parametric': par or '', 'creo_common': com or '', 'creo_source': why or ''}


# ---------- B: настройки ----------
def h_settings_get(cmd, api):
    import json
    p = _settings_path()
    if not os.path.isfile(p):
        return {'ok': True, 'settings': {}}
    with open(p, encoding='utf-8') as fh:
        return {'ok': True, 'settings': json.load(fh)}


# ---------- C: переменные / установка ----------
def h_vars_get(cmd, api):
    return {'ok': True, 'vars': _mod(api, 'config_audit').load_vars()}


def h_install_get(cmd, api):
    par, com, why = _mod(api, 'config_audit').find_install()
    return {'ok': True, 'parametric': par, 'common_files': com, 'source': why}


# ---------- E: аудит ----------
def h_audit(cmd, api):
    """Аудит config.pro: все пути на диске. path берётся из команды или last_config."""
    ca = _mod(api, 'config_audit')
    path = cmd.get('path')
    if not path:
        try:
            import json
            with open(_settings_path(), encoding='utf-8') as fh:
                path = (json.load(fh) or {}).get('last_config')
        except Exception:  # noqa: BLE001
            path = None
    if not path:
        raise CommandError('нет path и нет last_config в настройках', code='no_path')
    if not os.path.isfile(path):
        raise CommandError('нет файла config.pro: %s' % path, code='no_file')
    res = ca.audit(path)
    return {'ok': True, 'path': path, 'total': res.get('total'),
            'missing': res.get('missing'), 'problems': res.get('problems', [])[:200]}


def h_audit_protk(cmd, api):
    """Аудит плагинов (protkdat) против карты dev\\PLUGINS.md."""
    ca = _mod(api, 'config_audit')
    path = cmd.get('path')
    if not path:
        raise CommandError('нет path', code='no_path')
    if not os.path.isfile(path):
        raise CommandError('нет файла config.pro: %s' % path, code='no_file')
    return {'ok': True, 'path': path, 'result': ca.audit_protk(path)}


# ---------- D: отчёты / логи ----------
def h_report_list(cmd, api):
    rep = os.path.join('D:', os.sep, 'AI', 'log', 'reports')
    out = []
    if os.path.isdir(rep):
        for f in os.listdir(rep):
            if f.startswith('REPORT_config_audit') and f.endswith('.md'):
                p = os.path.join(rep, f)
                out.append({'name': f, 'size': os.path.getsize(p),
                            'mtime': os.path.getmtime(p)})
    out.sort(key=lambda x: x['mtime'], reverse=True)
    return {'ok': True, 'count': len(out), 'reports': out[:50]}


def h_log_tail(cmd, api):
    n = max(1, min(int(cmd.get('lines') or 50), 2000))
    d = _log_dir()
    name = cmd.get('name')
    if not name:
        cands = []
        if os.path.isdir(d):
            cands = [f for f in os.listdir(d) if f.lower().endswith(('.txt', '.log'))]
        if not cands:
            raise CommandError('логов не найдено в %s' % d, code='no_logs')
        name = sorted(cands)[-1]
    path = os.path.join(d, name)
    if not os.path.isfile(path):
        raise CommandError('лог не найден: %s' % path, code='no_log')
    with open(path, encoding='utf-8', errors='replace') as fh:
        lines = fh.readlines()
    return {'ok': True, 'file': path, 'total_lines': len(lines),
            'returned': min(n, len(lines)), 'lines': [x.rstrip('\n') for x in lines[-n:]]}



def _h_db_no(cmd, api):
    raise CommandError('локальной БД в папке программы нет — группа C по эталону «при потребности» (frame_reference.json)', code='no_db')

def build_api(base_dir=None, log=None):
    """Собрать API config_audit (read-only, класс Р)."""
    api = AgentApi(name='config_audit', version='v1', base_dir=base_dir, log=log)
    api.add('status', h_status, doc='состояние: настройки + установка Creo')
    api.add('settings_get', h_settings_get, doc='настройки config_audit')
    api.add('vars_get', h_vars_get, doc='Creo-переменные (подстановки)')
    api.add('install_get', h_install_get, doc='установка Creo (parametric/common)')
    api.add('audit', h_audit, doc='аудит путей config.pro',
            meta={'path': 'файл|из настроек'})
    api.add('audit_protk', h_audit_protk, doc='аудит плагинов protkdat',
            meta={'path': 'файл config.pro'})
    api.add('report_list', h_report_list, doc='отчёты config_audit в log\\reports')
    api.add('log_tail', h_log_tail, doc='последние строки лога',
            meta={'name': 'файл|свежий', 'lines': 'число'})
    api.add('db_info', _h_db_no, doc='локальная БД — честный отказ (нет)')
    api.add('db_stats', _h_db_no, doc='локальная БД — честный отказ (нет)')
    api.add('db_view', _h_db_no, doc='локальная БД — честный отказ (нет)')
    api.add('db_query', _h_db_no, doc='локальная БД — честный отказ (нет)')
    api.add('db_export', _h_db_no, doc='локальная БД — честный отказ (нет)', read=False, meta={'apply': 'true'})
    api.add('db_backup', _h_db_no, doc='локальная БД — честный отказ (нет)', read=False, meta={'apply': 'true'})
    api.add('db_doctor', _h_db_no, doc='локальная БД — честный отказ (нет)', read=False, meta={'apply': 'true'})
    return api


if __name__ == '__main__':
    a = build_api()
    print('config_audit API: команд →', len(a.schema()))
    for c in a.schema():
        print('  %-14s %s%s' % (c['cmd'], c['doc'], '  [WRITE]' if c['write'] else ''))

