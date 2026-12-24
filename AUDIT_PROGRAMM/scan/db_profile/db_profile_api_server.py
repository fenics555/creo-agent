# -*- coding: utf-8 -*-
"""db_profile_api_server.py — запуск API-потока db_profile БЕЗ окна (класс B).

У db_profile нет gui.py, поэтому API-поток некуда поднять при старте окна.
Этот скрипт держит API живым (демон-поток + ожидание в главном потоке).
Запуск: db_profile_api.bat  (или python db_profile_api_server.py).
"""
import time

import db_profile_api_adapter as A

if __name__ == '__main__':
    api = A.build_api()
    api.start()
    print('db_profile API запущен. Команды: api\\in\\*.json -> api\\out\\*.json')
    print('Закройте окно (или Ctrl+C), чтобы остановить.')
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        api.stop()
        print('\nAPI остановлен.')
