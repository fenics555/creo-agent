# -*- coding: utf-8 -*-
"""АГЕНТ — agent.py (тонкий вход; версия — settings.AGENT_VERSION)
Хост: HTTP-сервер + потоки планировщика и сторожа.
Вся логика: loop.py (ходовый цикл), http_handlers.py (маршруты), sched.py (ночь/сторож).
"""
import os, socket, threading
import core
from core import log
import settings
import pdf_tools
import loop
import agent_sched
from http_handlers import Hd

HOST, PORT = "0.0.0.0", int(settings.get("panel_port", 8765))
UI_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui", "index.html")


def read_kb_roots():
    """Чтение kb_roots.txt: одна папка в строке, '#' — комментарий."""
    roots = []
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "kb_roots.txt")
    try:
        with open(p, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#"):
                    roots.append(line)
    except Exception as e:
        log("kb_roots read err: %s" % e)
    return roots


if __name__ == "__main__":
    import atexit
    import sys as _sys
    try:
        import home_log as _home_log
        _home_log.install_hooks()
    except Exception:
        pass
    _PID = os.getpid()
    log("=== старт АГЕНТ %s на %s ===" % (settings.AGENT_VERSION, socket.gethostname()))
    import users as _users
    _users.ensure_role_policy()   # дефолт: админские инструменты и настройки — только админу
    try:
        import loop as _lp
        _rs = _lp.rules_state()
        _rt = _lp.load_rules()
        log("правила в промт: файлов %d, символов %d%s" % (
            sum(1 for r in _rs if r["exists"]), len(_rt),
            " (.clinerules обрезан лимитом!)" if "правила обрезаны" in _rt else ""))
    except Exception as _re:
        log("правила: не прочитаны (%s)" % _re)
    # ДИАГНОСТИКА ТИХОЙ СМЕРТИ (04.10.2026, крах agent_silent-death_noport-8765): агент умер
    # без единой строки в журнале, и по нему нельзя было понять — сам упал или убит снаружи.
    # Три факта теперь пишутся всегда: PID старта, PID завершения, код возврата.
    log("ДИАГНОСТИКА: старт, PID %d, python %s" % (_PID, _sys.version.split()[0]))
    _roots = read_kb_roots()
    log("kb_roots: %d папок" % len(_roots))
    pidfile = core.BASE / "agent" / "agent.pid"

    def _bye():
        # Сработает и при исключении, и при нормальном выходе. НЕ сработает при `taskkill /F`
        # и жёстком убийстве процесса — именно это и отличает «упал» от «убили снаружи».
        log("ДИАГНОСТИКА: завершение, PID %d, код %s" % (_PID, str(_bye.code)))

    _bye.code = 0
    # 14.12.2026 (аудит контура 2): дубль агента не имеет права перезаписывать agent.pid —
    # из-за этого pid-файл скакал между экземплярами, а приёмка ctl.py падала. Эталон жизни — порт.
    _wrote_pid = False
    try:
        _s = socket.create_connection(("127.0.0.1", PORT), timeout=1)
        _s.close()
        log("ДИАГНОСТИКА: дубль — порт %d уже держит другой процесс, agent.pid не перезаписываем" % PORT)
    except OSError:
        pidfile.write_text(str(_PID), encoding="ascii")
        _wrote_pid = True
    atexit.register(lambda: pidfile.unlink(missing_ok=True) if _wrote_pid else None)
    atexit.register(_bye)
    threading.Thread(target=agent_sched._scheduler, daemon=True).start()
    threading.Thread(target=agent_sched._watchdog, daemon=True).start()
    try:
        import diag_report as _dr
        _dr.start_scheduler()
    except Exception as _e:
        log("ДИАГНОСТИКА: автозапуск отчёта не стартовал: %s" % _e)
    try:
        _plm_dir = str(core.BASE / "tools" / "plm_reader")
        if _plm_dir not in _sys.path:
            _sys.path.insert(0, _plm_dir)
        import plm_scheduler as _ps
        _ps.start_ticker()
    except Exception as _e:
        log("PLM: тикер расписания не стартовал: %s" % _e)
    try:
        from http.server import ThreadingHTTPServer
        ThreadingHTTPServer((HOST, PORT), Hd).serve_forever()
    except BaseException as e:
        _bye.code = 1
        log("ДИАГНОСТИКА: АГЕНТ УПАЛ, PID %d, %s: %s"
            % (_PID, type(e).__name__, e))
        raise
    finally:
        log("ДИАГНОСТИКА: сервер остановлен, PID %d, код %s" % (_PID, str(_bye.code)))
        if _wrote_pid:
            try: pidfile.unlink(missing_ok=True)
            except Exception: pass
