# -*- coding: utf-8 -*-
"""api_tools.py — инструменты агента: вызов подпрограмм дома через ИХ API-слой.

Смысл: у 19 подпрограмм дома есть свой файловый API (`<программа>\\api\\in|out`).
Агент кладёт JSON-команду, читает ответ и СРАЗУ УДАЛЯЕТ файл ответа — мусор не копится.
Это замена старым обёрткам `*_tools.py` (они помечены «ОБЕРТКА» и готовятся на удаление).

Регламент: `D:\\AI\\repo\\CORE\\SKILL_api.md`.
"""
import json
import os
import time
from pathlib import Path

import tool_contract as TC          # V242: папка программы — единый резолвер реестра

AGENT = Path(__file__).resolve().parent

# Носители API: id -> папка (относительно папки агента).
# Класс B (нет окна) поднимается батником-сервером — его нужно ЗАПУСТИТЬ отдельно.
PROGRAMS = {
    "plm_reader": "plm_reader",
    "config_audit": "config_audit",
    "dup_scan": "dup_scan",
    "cmnm_scan": "cmnm_scan",
    "orphan_scan": "orphan_scan",
    "hol_check": "hol_check",
    "drawing_audit": "drawing_audit",
    "log_clean": "log_clean",
    "archive_hub": "archive_hub",
    "make_lst": "make_lst",
    "purge_versions": "purge_versions",
    "navigator": "navigator",
    "rules": "rules",
    "checks": "checks",
    "excel": "excel",
    "db_profile": "db_profile",
    "services_live": "services_live",
    "batch_params": "batch_params",
    "plan_run": "plan_run",
    "postregen_clean": "postregen_clean",
}

# Класс B — нет окна, API-поток поднимается батником-сервером (его надо запустить вручную).
CLASS_B = {"db_profile", "services_live"}

# Имя файла каркаса, если оно не совпадает с id (особый случай: у PLM — plm_api.py).
API_FILE = {"plm_reader": "plm_api.py"}

_SEQ = [0]


def _prog_dir(program):
    """Папка программы по id. Возвращает (путь, ошибка|None)."""
    pid = str(program or "").strip()
    if pid not in PROGRAMS:
        return None, "неизвестная программа «%s». Есть: %s" % (pid, ", ".join(sorted(PROGRAMS)))
    return TC.program_dir(pid), None


def _api_dirs(prog_dir):
    return prog_dir / "api" / "in", prog_dir / "api" / "out"


def api_call(program="", cmd="", params=None, timeout=120, **kw):
    """Вызвать команду подпрограммы через её API-слой. Возвращает ответ (dict) или строку-ошибку.

    program — id (напр. 'dup_scan'); cmd — команда (напр. 'run'/'schema'/'status');
    params — словарь параметров команды (JSON-совместимый).
    Файл ответа УДАЛЯЕТСЯ после чтения — папки api не растут.

    ВНИМАНИЕ: write-команды требуют params={'apply': True}; без apply программа откажет.
    """
    prog_dir, err = _prog_dir(program)
    if err:
        return err
    if not cmd:
        return "не указана команда (cmd). Подсказка: api_call(program='dup_scan', cmd='schema')"
    din, dout = _api_dirs(prog_dir)
    try:
        din.mkdir(parents=True, exist_ok=True)
        dout.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        return "не создать папки api: %s" % e

    _SEQ[0] += 1
    # Имя с префиксом процесса — снимает коллизию при параллельных клиентах (у каждого свой PID).
    fn = "agent_p%d_%06d.json" % (os.getpid(), _SEQ[0])
    payload = {"cmd": cmd}
    if isinstance(params, dict):
        payload.update(params)
    elif params:
        return "params должен быть словарём (dict), а не %s" % type(params).__name__
    # АТОМАРНАЯ ЗАПИСЬ (гонка в обе стороны): пишем во временное имя .tmp (вне маски *.json),
    # затем os.replace с повтором. Читатель видит ЛИБО старый, ЛИБО целый новый файл — не полу-записанный.
    tmp = str(din / (fn + ".tmp"))
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False)
    except OSError as e:
        return "не записать команду: %s" % e
    ok, err = _replace_retry(tmp, str(din / fn))
    if not ok:
        _safe_unlink(tmp)
        return "не поставить команду (os.replace): %s" % err

    out = dout / fn
    t0 = time.time()
    while time.time() - t0 < float(timeout or 120):
        if out.exists():
            try:
                with open(out, encoding="utf-8") as fh:
                    res = json.load(fh)
            except (OSError, ValueError):
                time.sleep(0.01)
                continue
            _safe_unlink(out)          # ЧИСТКА: ответ прочитан -> файл не нужен
            return res
        time.sleep(0.01)              # турбо-ожидание: каркас ловит команду за ~20 мс

    # Таймаут: подсказка по классу B и по запущенному окну/серверу.
    hint = ""
    if str(program) in CLASS_B:
        hint = " Класс B: запусти сервер %s_api.bat (у программы нет окна)." % program
    else:
        hint = " Программа должна быть запущена (её окно) — API-поток живёт вместе с окном."
    return "нет ответа за %s с.%s" % (timeout, hint)


def api_schema(program="", **kw):
    """Список команд программы с параметрами (самодокумент). Читаемо для модели."""
    res = api_call(program=program, cmd="schema", timeout=15)
    if not isinstance(res, dict):
        return res
    cmds = res.get("commands") or []
    lines = ["%s v%s — команд: %d" % (res.get("name"), res.get("version"), len(cmds))]
    for c in cmds:
        mark = " [WRITE]" if c.get("write") else ""
        lines.append("  %-16s %s%s" % (c.get("cmd"), c.get("doc"), mark))
    return "\n".join(lines)


def api_programs(**kw):
    """Список программ с API-слоем (что можно дёрнуть через api_call)."""
    lines = ["ПРОГРАММЫ С API (%d):" % len(PROGRAMS)]
    for pid in sorted(PROGRAMS):
        prog_dir = AGENT / PROGRAMS[pid]
        api_name = API_FILE.get(pid, pid + "_api.py")
        has_api = (prog_dir / api_name).exists()
        cls = "B (батник-сервер)" if pid in CLASS_B else "окно"
        lines.append("  %-18s %s  %s" % (pid, cls, "есть" if has_api else "нет файла API"))
    return "\n".join(lines)


def _safe_unlink(path):
    try:
        os.remove(str(path))
    except OSError:
        pass


def _replace_retry(src, dst, tries=8, pause=0.05):
    """os.replace с коротким повтором. На Windows замена может отказать (файл открыт,
    антивирус, SMB) — отказ из-за совместного доступа проходит за десятки мс, повторяем.
    Возвращает (True, '') или (False, ошибка). При исчерпании попыток src НЕ удаляем."""
    last = ''
    for i in range(int(tries)):
        try:
            os.replace(src, dst)
            return True, ''
        except OSError as e:
            last = str(e)
            time.sleep(pause)
    return False, last


TOOLS = [
    {"name": "api_call",
     "desc": "Вызвать подпрограмму дома через её API: JSON-команда -> ответ (файл ответа удаляется). "
             "write-команды требуют params={'apply': True}. Список программ — api_programs.",
     "params": {"program": "id программы (напр. dup_scan)", "cmd": "команда (run/schema/status/...)",
                "params": "словарь параметров команды", "timeout": "секунд ожидания (по умолч. 120)"},
     "fn": api_call, "kind": "act", "group": "ИИ", "source": "api_tools"},
    {"name": "api_schema",
     "desc": "Список команд подпрограммы с параметрами (самодокумент API).",
     "params": {"program": "id программы"}, "fn": api_schema,
     "kind": "check", "group": "ИИ", "source": "api_tools"},
    {"name": "api_programs",
     "desc": "Список подпрограмм дома с API-слоем (что можно дёрнуть через api_call).",
     "params": {}, "fn": api_programs, "kind": "check", "group": "ИИ", "source": "api_tools"},
]
