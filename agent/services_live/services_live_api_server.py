# -*- coding: utf-8 -*-
"""services_live_api_server.py — запуск API-потока services_live БЕЗ окна (класс B).

У services_live нет gui.py — API-поток держит этот скрипт (демон-поток + ожидание).
Запуск: services_live_api.bat  (или python services_live_api_server.py).
"""
import time

import services_live_api_adapter as A

if __name__ == '__main__':
    api = A.build_api()
    api.start()
    print('services_live API запущен. Команды: api\\in\\*.json -> api\\out\\*.json')
    print('Закройте окно (или Ctrl+C), чтобы остановить.')
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        api.stop()
        print('\nAPI остановлен.')
