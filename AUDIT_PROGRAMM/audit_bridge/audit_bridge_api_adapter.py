# -*- coding: utf-8 -*-
"""audit_bridge_api_adapter.py — тонкая обвязка каркаса audit_bridge.

Контракт гейта (check\bridge_check.py 53–86): адаптер импортируется, `build_api(base_dir=...)`
возвращает каркас, `schema()` — список записей с ключом `cmd`, ровно 4:
status, gates, bridges_health, diff. Самостоятельный запуск печатает маркер `@@SCHEMA@@`
+ JSON-список. Ничего не исполняет и не пишет: только регистрация.
"""
import json
import os
import sys

import audit_bridge_api as engine
from audit_bridge_api import AgentApi

HERE = os.path.dirname(os.path.abspath(__file__))

_COMMANDS = {}

# Док-подписи 4 команд (совпадают с cli-описаниями tool.json — один источник формулировок).
_DOCS = {'status': 'сводка по 4 командам и каналам + тренд прогонов в log_dir',
         'gates': 'прогон check\\run_all_gates.py, RC движка 0/1/2 сквозной',
         'bridges_health': 'живой опрос каналов: TCP + GET, timeout ≤3 с на канал',
         'diff': 'check\\run_all_gates.py --diff'}


def register(cmd, handler, read=True):
    """Регистрация команды по эталону bridge_api_adapter.py:42–43."""
    _COMMANDS[cmd] = (handler, read)
    return cmd


for _cmd, _handler in engine.HANDLERS.items():
    register(_cmd, _handler)


def build_api(base_dir=None):
    api = AgentApi(name=engine.TOOL_ID, version=engine.APP_VERSION,
                   base_dir=base_dir or HERE)
    for cmd, (handler, read) in _COMMANDS.items():
        api.add(cmd, handler, read=read, doc=_DOCS.get(cmd, ''))
    return api


def main(argv=None):
    try:
        api = build_api()
    except (OSError, ValueError) as exc:
        print('@@ERR@@%s' % exc, file=sys.stderr)
        return 2
    print('@@SCHEMA@@' + json.dumps(list(api.schema()), ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
