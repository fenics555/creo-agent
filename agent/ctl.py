# -*- coding: utf-8 -*-
"""АГЕНТ — ctl.py: единый пуск/стоп/сторож стека (Ollama, CREOSON, агент).
up [--browser] — идемпотентный пуск: поднимает ТОЛЬКО недостающее.
down — явный стоп. restart — down+up. status — таблица портов. --watch — сторож 60 сек.
diag/checks/reports/selfcheck [--fast] — data-команды через чистый контракт реестра (UP-011);
граница: up/down/status остаются сервисным слоем портов/pid, данные — только HTTP-ручками."""
import os, sys, time, socket, subprocess, datetime, shutil, webbrowser

# ==== СКРЫТИЕ КОНСОЛЬНЫХ ОКОН (живая находка 24.09.2026 — «моргает синим») ====
# Сторож дома (AI-WATCH -> pythonw ctl.py --watch) каждые 60 с вызывал _kill_stray_agents(),
# а тот запускал PowerShell БЕЗ CREATE_NO_WINDOW: на экране раз в минуту вспыхивало окно PowerShell.
# Патчим subprocess в СВОЁМ процессе: любой запуск из ctl.py идёт без окна.
if not getattr(subprocess, "_nw_patched", False) and hasattr(subprocess, "CREATE_NO_WINDOW"):
  _CNW = subprocess.CREATE_NO_WINDOW
  _P0, _R0 = subprocess.Popen, subprocess.run

  def _P_nw(*a, **kw):
    kw.setdefault("creationflags", _CNW)
    return _P0(*a, **kw)

  def _R_nw(*a, **kw):
    kw.setdefault("creationflags", _CNW)
    return _R0(*a, **kw)

  subprocess.Popen, subprocess.run = _P_nw, _R_nw
  subprocess._nw_patched = True


TOOLS = r"D:\AI\tools"
AG = TOOLS + r"\agent"
import plm_bridge as _BR          # V242 (Этап 2): plm_reader — самостоятельный проект, путь даёт резолвер


def _cfg(key, defl):
  # Единый источник config.json — резолвер settings.py (REGISTRY + дефолты); своего чтения файла нет.
  try:
    import settings
    return settings.get(key, defl)
  except Exception:
    return defl

def _panel_port():
  # П1.4: единый источник порта панели — settings/config.json (panel_port), хардкода нет.
  return int(_cfg("panel_port", 8765))

def _plm_http_port():
  # 13.12.2026 (V236): штатный слот веб-бэкенда PLM — plm_http. Без него витрина (8765)
  # отвечает 404 на /api/plm/* (прокси plm_nav_api -> 127.0.0.1:8767).
  return int(_cfg("plm_http_port", 8767))

PLM_HTTP_PID = AG + r"\plm_http.pid"


CREOSON_DIR = _cfg("creoson_dir", r"D:\PTC\CREO-LOCAL-SETUP\creoson")
LOG = TOOLS + r"\startup.log"
LOG_ERRS = 0

# ==== БЕЗОКОННЫЙ ЗАПУСК (23.11.2026 — слово владельца «моргают окна PowerShell, надоело») ====
# Причина моргания: up() поднимал процессы через `powershell Start-Process ... -WindowStyle Hidden`
# и `cmd /c start`. Окно консоли при таком пути всё равно создаётся и мигает.
# МЕТОД ЗАМЕНЁН: pythonw.exe (окна не создаёт вовсе) + DETACHED_PROCESS + CREATE_NO_WINDOW,
# вывод пишется в файлы data\tmp\<имя>_out.txt / _err.txt. PowerShell и окна из пути убраны.
_PYW = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
if not os.path.exists(_PYW):
  _PYW = sys.executable
_NW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
_DET = getattr(subprocess, "DETACHED_PROCESS", 0x00000008)


def _spawn(argv, cwd, name, env=None, flags=None):
  r"""Запуск БЕЗ окна: своя сессия, потоки в файл D:\AI\tmp\log\agent (культура дома)."""
  tmp = os.path.join(os.path.dirname(TOOLS), "tmp", "log", "agent")
  os.makedirs(tmp, exist_ok=True)
  out = open(os.path.join(tmp, name + "_out.txt"), "ab")
  err = open(os.path.join(tmp, name + "_err.txt"), "ab")
  try:
    return subprocess.Popen(argv, cwd=cwd, stdin=subprocess.DEVNULL,
                stdout=out, stderr=err, env=env,
                creationflags=(flags if flags is not None else (_NW | _DET)),
                close_fds=True)
  finally:
    out.close()
    err.close()


def log(line):
  try:
    with open(LOG, "a", encoding="utf-8") as f:
      f.write("%s %s\n" % (datetime.datetime.now().strftime("%H:%M:%S"), line))
  except Exception as exc:                     # журнал о самом себе -> печать, однократно
    global LOG_ERRS
    LOG_ERRS += 1
    if LOG_ERRS == 1:
      print("ctl ERROR log_write: %s" % exc)
  print(line)


def alive(port):
  try:
    s = socket.create_connection(("127.0.0.1", port), timeout=1); s.close(); return True
  except Exception:
    return False


def wait_port(port, sec):
  t = 0
  while t < sec:
    if alive(port): return True
    time.sleep(2); t += 2
  return False


def kill_pid(pidf):
  try:
    pid = open(pidf).read().strip()
    if pid: subprocess.run(["taskkill", "/PID", pid, "/F"], capture_output=True)
  except Exception:
    pass
  try: os.remove(pidf)
  except Exception: pass


def _read_pid(pidf):
  try:
    return int(open(pidf).read().strip() or 0)
  except Exception:
    return 0


def port_holders(port):
  """Все PID, которые слушают порт. На Windows дубли могут держать один порт
  одновременно, поэтому «держатель» надо брать списком, а не первой строкой netstat."""
  out = []
  try:
    for _p in subprocess.run(["netstat", "-ano"], capture_output=True, text=True,
                 errors="replace", timeout=20).stdout.splitlines():
      if (":%d" % port) in _p and "LISTENING" in _p:
        pid = _p.split()[-1]
        if pid.isdigit() and int(pid) not in out:
          out.append(int(pid))
  except Exception:
    pass
  return out


def port_holder(port):
  """PID процесса, который держит порт. Эталон жизни — ПОРТ, не pid-файл (§66c Q3)."""
  try:
    for _p in subprocess.run(["netstat", "-ano"], capture_output=True, text=True,
                 errors="replace", timeout=20).stdout.splitlines():
      if (":%d" % port) in _p and "LISTENING" in _p:
        return int(_p.split()[-1])
  except Exception:
    return 0
  return 0


def _sync_pid(pidf, port):
  """pid-файл подтягивается к держателю порта; процессы не убиваются (защита от дублей PID).
  14.12.2026: если PID из pid-файла сам среди слушающих порт — файл уже верен,
  его не переписываем (иначе он скачет между дублями при каждом прогоне)."""
  holders = port_holders(port)
  cur = _read_pid(pidf)
  if not holders or cur in holders:
    return
  try:
    with open(pidf, "w", encoding="utf-8") as f:
      f.write(str(holders[0]))
    log("%s подтянут к держателю порта %d: %s" % (os.path.basename(pidf), port, holders[0]))
  except Exception as e:
    log("%s не обновлён: %s" % (os.path.basename(pidf), e))


def start_ollama():
  # ОДНА МОДЕЛЬ НА ДОМ (24.09.2026): держим веса в памяти, вторую модель не грузим.
  os.environ.setdefault("OLLAMA_KEEP_ALIVE", "1h")
  os.environ.setdefault("OLLAMA_MAX_LOADED_MODELS", "1")
  # 23.11.2026: без окна — ollama.exe напрямую (прежний `cmd /c start` создавал консоль).
  exe = shutil.which("ollama") or r"C:\Users\User\AppData\Local\Programs\Ollama\ollama.exe"
  _spawn([exe, "serve"], TOOLS, "ollama")


def start_creoson():
  # 09.12.2026: запускаем java НАПРЯМУЮ с CREATE_NO_WINDOW (без cmd/батника).
  # Причина: cmd+java при DETACHED_PROCESS открывали видимое консольное окно.
  env = dict(os.environ)
  bat = os.path.join(CREOSON_DIR, "setvars.bat")
  try:
    with open(bat, "r", encoding="utf-8", errors="ignore") as f:
      for line in f:
        s = line.strip()
        if s.lower().startswith("set ") and "=" in s:
          k, v = s[4:].split("=", 1)
          env[k.strip()] = v.strip()
  except Exception as e:
    log("creoson setvars err: %s" % e)
  java = os.path.join(env.get("JAVA_HOME", ""), "bin", "java.exe")
  jars = [os.path.join(CREOSON_DIR, x) for x in os.listdir(CREOSON_DIR)
          if x.lower().endswith(".jar")]
  cp = ";".join(["."] + jars)
  pc, pe = env.get("PROE_COMMON", ""), env.get("PROE_ENV", "")
  if pc and pe:
    cp += ";" + os.path.join(pc, "text", "java", "pfcasync.jar")
    env["PRO_COMM_MSG_EXE"] = os.path.join(pc, pe, "obj", "pro_comm_msg.exe")
    env["PATH"] = (os.path.join(pc, pe, "lib") + ";" + os.path.join(pc, pe, "obj")
                   + ";" + env.get("PATH", ""))
  port = env.get("JSON_PORT") or "8080"
  argv = [java, "-classpath", cp, "-Dsli.jlink.timeout=200",
          "-Dsli.socket.port=%s" % port, "com.simplifiedlogic.nitro.jshell.MainServer"]
  _spawn(argv, CREOSON_DIR, "creoson", env=env, flags=_NW)


def start_copyserver():
  _spawn([_PYW, os.path.join("copy", "copy_server.py")], AG, "copy")


def start_plm_http():
  # plm_http — веб-бэкенд PLM: витрина (8765) проксирует /api/plm/* на 127.0.0.1:8767.
  # --nobrowser: штатный пуск не открывает браузер; PID пишется в plm_http.pid.
  env = dict(os.environ)
  env["PLM_PREVIEW_PORT"] = str(_plm_http_port())
  p = _spawn([_PYW, os.path.join(str(_BR.program_dir()), "plm_http.py"), "--nobrowser"], AG, "plm_http", env=env)
  try:
    with open(PLM_HTTP_PID, "w", encoding="utf-8") as f:
      f.write(str(p.pid))
  except Exception as e:
    log("plm_http.pid не записан: %s" % e)
  return p


def start_agent():
  # 23.11.2026: агент ВСЕГДА без окна (pythonw) — окна консоли больше не открываются.
  # Состояние смотреть: `python ctl.py status` и data\tmp\agent_err.txt.
  _spawn([_PYW, "agent.py"], AG, "agent")


def start_loop_watch():
  # 09.12.2026 (владелец): автозапуск сторожа петель вместе с домом.
  # Дубли отсекает встроенный acquire_lock сторожа (log\urn\cline\loop_watch.lock),
  # поэтому повторный `ctl.py up`/`restart` не плодит экземпляры.
  bat = AG + r"\loop_watch\loop_watch_hide.bat"
  if not os.path.exists(bat):
    log("сторож петель: loop_watch_hide.bat не найден — пропуск")
    return
  _spawn(["cmd", "/c", bat], AG, "loop_watch")
  log("сторож петель: запуск loop_watch_hide.bat (второй экземпляр выйдет по lock)")


def verify_agent():
  """Приёмка подъёма агента (живая проверка 02.10.2026). Долг Б10 из отчёта
  «после ctl up порт пропадал» НЕ воспроизводится (2 прогона подряд — порт держится),
  поэтому вместо правки вслепую добавлена проверка: если агент не поднялся,
  ctl.py сам печатает ПРИЧИНУ из stderr агента, а не молчит."""
  pid = 0
  try:
    pid = int(open(AG + r"\agent.pid").read().strip() or 0)
  except Exception:
    pass
  if not alive(_panel_port()):
    return False, "порт %d не слушается (agent.pid=%s)" % (_panel_port(), pid)
  if not pid:
    return False, "порт слушается, но agent.pid пуст — нечем управлять"
  # PID из файла должен быть среди процессов, которые держат порт (§66c Q3, 14.12.2026:
  # список держателей, а не первая строка netstat — иначе приёмка падает на дублях)
  holders = port_holders(_panel_port())
  if holders and pid not in holders:
    return False, "порт держат %s, а в agent.pid %s — не совпадают" % (
        ", ".join(str(x) for x in holders), pid)
  return True, "порт %d держит PID %s (совпадает с agent.pid)" % (_panel_port(), pid)


def agent_stderr_tail(n=8):
  """Хвост stderr агента — чтобы отказ был виден, а не загадочен."""
  return stderr_tail("agent", n)


def stderr_tail(name, n=8):
  """Хвост stderr/вывода сервиса, поднятого через _spawn (общая часть для слотов ctl.py)."""
  for f in (AG + r"\data\tmp\%s_err.txt" % name, AG + r"\data\tmp\%s_out.txt" % name):
    try:
      txt = open(f, encoding="utf-8", errors="replace").read().strip().splitlines()
      if txt:
        return "%s: %s" % (os.path.basename(f), " / ".join(txt[-n:]))
    except Exception:
      continue
  return "stderr %s пуст" % name


def verify_plm_http():
  """Приёмка plm_http: порт 8767 жив + pid-файл сходится с держателем порта."""
  port = _plm_http_port()
  pid = _read_pid(PLM_HTTP_PID)
  if not alive(port):
    return False, "порт %d не слушается (plm_http.pid=%s)" % (port, pid)
  holders = port_holders(port)
  if pid and holders and pid not in holders:
    return False, "порт держат %s, а в plm_http.pid %s — не совпадают" % (
        ", ".join(str(x) for x in holders), pid)
  return True, "порт %d держит PID %s" % (port, pid or (holders[0] if holders else 0))


def up(browser=False):
  log("== ctl up ==")
  if alive(11434): log("Ollama уже на 11434")
  else:
    log("поднимаю Ollama..."); start_ollama()
    log("Ollama на 11434" if wait_port(11434, 60) else "ВНИМАНИЕ: Ollama не поднялась за 60 сек")
  # CREOSON убран из автозапуска 23.09.2026: он нужен только блокам на creo_call,
  # и поднимается по требованию (_ensure_creoson в creo_tools).
  if alive(8080):
    log("CREOSON уже на 8080")
  if alive(8000): log("copy-server уже на 8000")
  else:
    log("поднимаю copy-server..."); start_copyserver()
    log("copy-server на 8000" if wait_port(8000, 30) else "ВНИМАНИЕ: copy-server не поднялся")
  pport = _plm_http_port()
  if alive(pport): log("plm_http уже на %d" % pport)
  else:
    kill_pid(PLM_HTTP_PID)
    log("поднимаю plm_http..."); start_plm_http()
    if wait_port(pport, 30):
      ok, why = verify_plm_http()
      log("plm_http на %d — %s" % (pport, why) if ok else "ВНИМАНИЕ: %s" % why)
    else:
      log("ВНИМАНИЕ: plm_http не поднялся за 30 сек")
      log("хвост вывода plm_http: %s" % stderr_tail("plm_http"))
  if alive(_panel_port()): log("агент уже на %d" % _panel_port())
  else:
    kill_pid(AG + r"\agent.pid")
    log("поднимаю агента..."); start_agent()
    if wait_port(_panel_port(), 60):
      ok, why = verify_agent()
      log("агент на %d — %s" % (_panel_port(), why) if ok else "ВНИМАНИЕ: %s" % why)
      if not ok:
        log("хвост вывода агента: %s" % agent_stderr_tail())
    else:
      log("ВНИМАНИЕ: агент не поднялся за 60 сек")
      log("хвост вывода агента: %s" % agent_stderr_tail())
  start_loop_watch()
  if browser:
    webbrowser.open("http://127.0.0.1:%d" % _panel_port())


def down():
  log("== ctl down ==")
  kill_pid(AG + r"\agent.pid")
  kill_pid(TOOLS + r"\ollama_wd.pid")
  kill_pid(PLM_HTTP_PID)
  # 23.11.2026: без PowerShell — PID CREOSON ищем по порту 8080 и снимаем taskkill (без окна).
  try:
    for _l in subprocess.run(["netstat", "-ano"], capture_output=True, text=True,
                 errors="replace", timeout=20).stdout.splitlines():
      if ":8080" in _l and "LISTENING" in _l:
        _pid = _l.split()[-1]
        subprocess.run(["taskkill", "/PID", _pid, "/F"], capture_output=True)
        log("CREOSON снят по PID %s" % _pid)
        break
  except Exception as e:
    log("down: CREOSON не снят (%s)" % e)
  log("стоп завершён")


def status():
  for name, port in (("Ollama", 11434), ("CREOSON", 8080), ("агент", _panel_port()), ("copy", 8000),
                     ("plm_http", _plm_http_port())):
    print("%-8s %-6d %s" % (name, port, "жив" if alive(port) else "МЁРТВ"))
  ok, why = verify_agent()
  print("приёмка агента: %s — %s" % ("OK" if ok else "ПРОВАЛ", why))
  if not ok:
    print("хвост вывода агента: %s" % agent_stderr_tail())
  ok, why = verify_plm_http()
  print("приёмка plm_http: %s — %s" % ("OK" if ok else "ПРОВАЛ", why))
  if not ok:
    print("хвост вывода plm_http: %s" % stderr_tail("plm_http"))

  if not ok:
    print("хвост вывода агента: %s" % agent_stderr_tail())


def _kill_stray_agents():
  """66c P15/Q3: python agent.py с PID != содержимого agent.pid снимаются
  детерминированно (не по «старший/младший»): приёмка рестарта всегда
  сходится с профилактикой crash_agent-duplicate-restart-race.

  ПРАВКА 05.10.2026 (слово владельца «агент не запускается»; найдено чтением кода):
  гонка была в самом правиле. Агент пишет свой `agent.pid` УЖЕ ПОСЛЕ старта, поэтому в
  первые секунды запуска pid-файл ещё старый, а новый агент — «блуждающий». Сторож (AI-WATCH,
  каждые 60 с) в это окно убивал ЖИВОЙ агент через `taskkill /F`, а у того не срабатывает
  `atexit` — поэтому в журнале не оставалось ни строки (та сама «тихая смерть» крах-скилла).
  ПРАВИЛО: эталон жизни — ПОРТ, а не pid-файл. Если 8765 держит какой-то `agent.py`, он
  ЖИВОЙ, и его не трогаем ни при каких расхождениях с pid-файлом."""
  # 23.11.2026: PowerShell и убийства убраны (мигали окнами и роняли живой агент).
  # Эталон жизни — ПОРТ: pid-файл подтягиваем к держателю 8765, чужие процессы не трогаем.
  _sync_pid(AG + r"\agent.pid", _panel_port())


def cli_call(path, body=None, tk="", port=None):
  """Контрактный вызов CLI — только ручка реестра (УР-012: body is not None — пустое {} не ложен)."""
  import json, urllib.request
  port = int(port or _panel_port())
  req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path),
                 data=json.dumps(body).encode() if body is not None else None,
                 headers={"X-Token": tk, "Content-Type": "application/json"})
  try:
    return json.loads(urllib.request.urlopen(req, timeout=20).read().decode("utf-8"))
  except Exception as e:
    return {"error": str(e)}


def cli_pre():
  """Общая часть data-команд (Шаг 3, Этап 4): порт жив + токен штатным POST /login.
  Граница UP-011: up/down/status остаются сервисным слоем портов/pid; данные — только контракт."""
  import json
  port = _panel_port()
  if not alive(port):
    log("CLI контракт: порт %d не отвечает — сервисный слой не поднят" % port)
    return None, ""
  tk = os.environ.get("AGENT_TOKEN") or ""
  if not tk:
    try:
      d = json.load(open(AG + r"\login.json", encoding="utf-8"))
      tk = (cli_call("/login", {"login": d.get("login") or "", "password": d.get("password") or ""}, "", port) or {}).get("token") or ""
    except Exception as e:
      log("CLI контракт: login.json не читается: %s" % e)
  if not tk:
    log("CLI контракт: токен не получен (нет AGENT_TOKEN, вход не прошёл)")
  return port, tk


def quick_diag():
  """Быстрая диагностика CLI по контракту: health, уровни, проверки, отчёты — без полного прогона."""
  port, tk = cli_pre()
  if not tk:
    return
  print("== CLI быстрая диагностика (контракт) ==")
  h = cli_call("/health", None, tk, port)
  print("GET /health → " + (h.get("error") or ("жив · " + " ".join("%s=%s" % (k, "жив" if h.get(k) else "нет") for k in ("ollama", "router", "creoson")))))
  c = cli_call("/api/contract", None, tk, port)
  if c.get("error"):
    print("GET /api/contract → " + c["error"])
  else:
    lvl = dict(c.get("levels_get") or {})
    lvl.update(c.get("levels_post") or {})
    for p in ("/health", "/api/contract", "/api/checks", "/api/checks/reports", "/api/checks/run"):
      print("контракт: %s → %s" % (p, lvl.get(p) or "нет в реестре"))
  r = cli_call("/api/checks", None, tk, port)
  print("GET /api/checks → " + (r.get("error") or "%d проверок" % len(r.get("checks") or [])))
  print("GET /api/checks/reports → %d отчётов" % len(cli_call("/api/checks/reports", None, tk, port).get("reports") or []))


def data_checks(only=""):
  """Data-команда через контракт: список проверок, или одиночный прогон по only."""
  port, tk = cli_pre()
  if not tk:
    return
  if only:
    r = cli_call("/api/checks/run", {"only": only}, tk, port)
    if r.get("error"):
      print("checks: POST /api/checks/run → ОТКАЗ: " + r["error"])
      return
    bad = [x["id"] for x in (r.get("rows") or []) if not x.get("ok")]
    print("checks: прогон only=%s → %s/%s · %.0f%% · провалы: %s" % (only, r.get("passed"), r.get("checks"), r.get("percent") or 0, ", ".join(bad) or "нет"))
  else:
    print("checks: GET /api/checks → %d проверок" % len(cli_call("/api/checks", None, tk, port).get("checks") or []))


def data_reports():
  """Data-команда через контракт: отчётный каталог движка (единый источник — checks.REPORT_DIR)."""
  port, tk = cli_pre()
  if not tk:
    return
  rp = cli_call("/api/checks/reports", None, tk, port)
  last = (rp.get("reports") or [])[-1:]
  print("reports: GET /api/checks/reports → " + (rp.get("error") or ("%d отчётов" % len(rp.get("reports") or [])) +
     (" (последний: %s)" % last[0].rsplit("\\", 1)[-1] if last else "")))


def data_subprograms(cmd, ident="", body=""):
  """CLI-мост подпрограмм (UP-017.3): все data-команды ТОЛЬКО через cli_call (только HTTP-контракт),
  прямых вызовов *_tools.py — 0; новых записей в реестр не добавляю. UR-012: пустое тело POST —
  честный отказ до обработчика. run: сервер сам отвечает 404 «нет в реестре» (ручку не выдумываю).
  Граница UP-011: up/down/status — сервисный слой, здесь не тронут."""
  import json
  port, tk = cli_pre()
  if not tk:
    return
  if cmd in ("status", "list"):
    r = cli_call("/api/subprograms", None, tk, port)
    print("sub: GET /api/subprograms → " + (r.get("error") or "%d карт · %s" % (r.get("count") or 0,
       ", ".join(str(c.get("id") or c.get("name") or "?") for c in (r.get("subprograms") or [])))))
    return
  if not ident:
    print("sub %s: нужен id подпрограммы" % cmd)
    return
  p = "/api/subprograms/%s/%s" % (ident, "reports" if cmd == "logs" else cmd)
  if cmd in ("settings", "db", "logs"):
    r = cli_call(p, None, tk, port)
    print("sub: GET %s → %s" % (p, r.get("error") or json.dumps(r, ensure_ascii=False)))
    return
  if cmd in ("export", "run"):
    if not body:
      print("sub: POST %s → UR-012: пустое тело — честный отказ до обработчика" % p)
      return
    try:
        b = json.loads(body) if body.strip().startswith("{") else {"by": body}
    except Exception as e:
        print("sub: битое JSON-тело: %s (П1.7)" % e)
        return
    r = cli_call(p, b, tk, port)
    print("sub: POST %s → %s" % (p, r.get("error") or json.dumps(r, ensure_ascii=False)))
    return
  print("sub: подкоманда не из списка: %s (status/list/settings/db/logs/export/run)" % cmd)


def selfcheck(fast=False):
  """Самодиагностика CLI через реестр-контракт (UP-011). Граница: up/down/status — сервисный
  слой стека (порты, pid); данные и проверки идут только HTTP-ручками контракта, не в обход.
  fast — прогон по `only` (rules), без полной батареи."""
  port, tk = cli_pre()
  if not tk:
    return
  h = cli_call("/health", None, tk, port)
  print("== CLI самодиагностика (контракт) ==")
  print("GET /health → " + ("жив" if h.get("ok") else (h.get("error") or "нет")) +
     " · " + " ".join("%s=%s" % (k, "жив" if h.get(k) else "нет") for k in ("ollama", "router", "creoson")))
  c = cli_call("/api/contract", None, tk, port)
  if c.get("error"):
    print("GET /api/contract → " + c["error"])
  else:
    lvl = dict(c.get("levels_get") or {})
    lvl.update(c.get("levels_post") or {})
    for p in ("/health", "/api/contract", "/api/checks", "/api/checks/reports", "/api/checks/run"):
      print("контракт: %s → %s" % (p, lvl.get(p) or "нет в реестре"))
  ck = cli_call("/api/checks", None, tk, port)
  print("GET /api/checks → " + (ck.get("error") or ("%d проверок" % len(ck.get("checks") or []))))
  rp = cli_call("/api/checks/reports", None, tk, port)
  last = (rp.get("reports") or [])[-1:]
  print("GET /api/checks/reports → " + (rp.get("error") or ("%d отчётов" % len(rp.get("reports") or [])) +
     (" (последний: %s)" % last[0].rsplit("\\", 1)[-1] if last else "")))
  r = cli_call("/api/checks/run", {"only": "rules"} if fast else {}, tk, port)
  if r.get("error"):
    print("POST /api/checks/run → ОТКАЗ: " + r["error"])
  else:
    bad = [x["id"] for x in (r.get("rows") or []) if not x.get("ok")]
    print("POST /api/checks/run → %s/%s · %.0f%% · провалы: %s" % (
      r.get("passed"), r.get("checks"), r.get("percent") or 0, ", ".join(bad) or "нет"))


def watch():
  log("== ctl watch старт ==")
  fails = 0
  while True:
    try:
      if not (alive(11434) and alive(_panel_port()) and alive(_plm_http_port())):  # CREOSON не обязателен: он поднимается по требованию
        time.sleep(8) # Q2 дебаунс: не махать up в окно ручного рестарта
        if not (alive(11434) and alive(_panel_port()) and alive(_plm_http_port())):
          up(browser=False)
      if alive(_panel_port()):
        fails = 0
        _kill_stray_agents() # Q3: pid-файл = держатель порта (без убийств)
        if alive(_plm_http_port()):
          _sync_pid(PLM_HTTP_PID, _plm_http_port())
      else:
        fails += 1
    except Exception as e:
      fails += 1
      log("watch err: %s" % e)
    # 23.11.2026 BACKOFF: агент падал на импорте, а сторож перезапускал его каждые ~70 с
    # (8911 записей «ctl up» в startup.log). Теперь 3 неудачи подряд = пауза 10 минут, одна строка.
    if fails >= 3:
      log("watch: %d неудач подряд — повтор через 10 минут" % fails)
      time.sleep(600)
      fails = 0
      continue
    time.sleep(60)


if __name__ == "__main__":
  a = sys.argv[1:]
  if "--watch" in a: watch()
  elif "creoson" in a:
    log("поднимаю CREOSON по команде..."); start_creoson()
    log("CREOSON на 8080" if wait_port(8080, 60) else "ВНИМАНИЕ: CREOSON не поднялся за 60 сек")
  elif "up" in a: up("--browser" in a)
  elif "down" in a: down()
  elif "restart" in a: down(); up("--browser" in a)
  elif "status" in a: status()
  elif "diag" in a: quick_diag()
  elif "checks" in a: data_checks(" ".join(x for x in a if x not in ("checks", "--fast")))
  elif "reports" in a: data_reports()
  elif "sub" in a: data_subprograms(*([x for x in a if x != "sub"] + ["", "", ""])[:3])
  elif "selfcheck" in a: selfcheck("--fast" in a)
  else: print(__doc__)