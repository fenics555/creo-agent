# -*- coding: utf-8 -*-
r"""ЕДИНЫЙ ФАЙЛ НАСТРОЕК ИНСТРУМЕНТА CREO PDF (V3).

Один источник правды для путей. Раньше они были зашиты в трёх местах
(creo_pdf.bat, CreoPdf.java, окно) — смена установки Creo означала правку кода.

  --dump              строки  set "CREO_COMMON=..."  (их читает creo_pdf.bat)
  --show              настройки и откуда взят каждый путь
  --set КЛЮЧ=ЗНАЧ    записать значение
  --find-creo         найти установку Creo (реестр → Program Files → папки PTC)
  --find-java         найти javac/java

КЛЮЧИ: creo_install (корень Parametric с parametric.exe), creo_common (…\Common Files),
java_bin, pfcasync_jar, config_pro, work_dir, pdf_out.
"""
import json
import os
import re
import subprocess
CREATE = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # Python\SKILL_python_hidden_run.md §3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CFG_DIR = os.path.join(HERE, "settings")
CFG = os.path.join(CFG_DIR, "settings.json")          # канон имя (решение 2 плана §5.3)
AGENT_DIR = os.path.dirname(HERE)                     # tools\agent
# Старый файл настроек перенесён В settings\backup_settings (02.10.2026): в корне инструмента
# лежит только код. Здесь — поиск легаси в обоих местах, чтобы старые копии инструмента
# и перенесённые машины читали настройки одинаково.
LEGACY = os.path.join(HERE, "gui_settings.json")
LEGACY_BACKUP = os.path.join(CFG_DIR, "backup_settings", "gui_settings_legacy_2026-10-02.json")
SETTINGS_VERSION = 3

ENV_KEYS = {
    "creo_install": "CREO_INSTALL",
    "creo_common": "CREO_COMMON",
    "java_bin": "JAVA_BIN",
    "pfcasync_jar": "PFCA_SYNC",
    "config_pro": "CONFIG_PRO",
    "work_dir": "WORK_DIR",
    "pdf_out": "PDF_OUT",
    "logs_dir": "LOGS_DIR",
    "names_index": "NAMES_INDEX",
}


def _reg_query():
    """Единый reg-query Creo (UP-017.13, нога 14): один запрос вместо дубля (было :49/:75)."""
    try:
        p = subprocess.run(["reg", "query", r"HKLM\SOFTWARE\PTC\PTC Creo Parametric", "/s"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=25, creationflags=CREATE)
    except Exception:
        return ""
    return p.stdout or ""


def _reg_install_dir():
    """InstallDir из реестра Windows."""
    for line in _reg_query().splitlines():
        if "REG_SZ" in line and "InstallDir" in line:
            m = re.search(r"REG_SZ\s+(\S.*)$", line)
            if m:
                return m.group(1).strip()
    return ""


def _common_from_install(install):
    r"""…\<install>\Parametric → …\<install>\Common Files (уровнем выше)."""
    if not install:
        return ""
    d = os.path.dirname(os.path.normpath(install))
    return os.path.join(d, "Common Files") if d else ""


def _reg_installs():
    """ВСЕ установки из реестра. Ключ ветки = версия (12.4.2.0, 13.4.1.0 …).
    Раньше бралась только первая ветка — при двух установках второй Creo не находился."""
    out = []
    ver, rec = None, {}
    for line in _reg_query().splitlines():
        line = line.strip()
        if line.startswith("HKEY_"):
            if rec.get("install") or rec.get("installdir"):
                out.append(_rec_entry(ver, rec))
            m = re.search(r"PTC Creo Parametric\\([\d.]+)\s*$", line)
            ver = m.group(1) if m else None
            rec = {}
            continue
        m = re.match(r"(\w+)\s+REG_SZ\s+(\S.*)$", line)
        if m:
            rec[m.group(1).lower()] = m.group(2).strip()   # ключи реестра в разном регистре
    if rec.get("install") or rec.get("installdir"):
        out.append(_rec_entry(ver, rec))
    return out


def _rec_entry(ver, rec):
    ins = rec.get("install") or rec.get("installdir") or rec.get("installlocation") or ""
    common = rec.get("commonfileslocation") or _common_from_install(ins)
    return {"version": ver or "", "install": ins, "common": common,
            "source": "реестр", "ok": _valid_common(common)}


def local_drives():
    """ВСЕ локальные диски этой машины: C, D, E… (буква проверяется существованием).
    Список зашитых путей вроде D:\\PTC не годится: Creo может стоять на любом диске."""
    out = []
    for c in "CDEFGHIJKLMNOPQRSTUVWXYZAB":
        d = c + ":\\"
        if os.path.isdir(d):
            out.append(d)
    return out


def _find_parametric_recursive(root, max_depth=5):
    """Ищет <любая_папка>\\Parametric\\bin\\parametric.exe вглубь от корня.
    Именно признак 'Parametric\\bin\\parametric.exe', а не зашитый путь: программа
    устанавливает столько папок, сколько сочтёт нужным (у нас \\PTC\\CREO12\\Creo 12.4.2.0\\Parametric\\bin)."""
    out = []
    root_depth = root.rstrip("\\").count("\\")

    def walk(path, depth):
        if depth - root_depth > max_depth or len(out) > 40:
            return
        try:
            entries = list(os.scandir(path))
        except Exception:
            return
        # сначала проверяем сам путь: не является ли он искомым
        for e in entries:
            if not e.is_dir(follow_symlinks=False):
                continue
            # \...\Parametric\bin\parametric.exe ?
            if e.name.lower() == "parametric":
                binx = os.path.join(e.path, "bin", "parametric.exe")
                if os.path.isfile(binx):
                    out.append(e.path)
                    continue
            low = e.name.lower()
            if low in ("system", "$recycle.bin", "windows", "temp", "tmp", "windows.old",
                       "system volume information", "$recycle"):
                continue
            walk(e.path, depth + 1)

    if os.path.isdir(root):
        walk(root, root_depth)
    return out


def _scan_drives():
    """Установки Creo на ВСЕХ локальных дисках. Признак — сам исполнитель parametric.exe,
    путь до него не зашит: \\PTC\\CREO13\\…\\Parametric\\bin\\parametric.exe."""
    found = []
    for d in local_drives():
        for root in (os.path.join(d, "PTC"), os.path.join(d, "Program Files", "PTC"),
                     os.path.join(d, "Program Files (x86)", "PTC")):
            if os.path.isdir(root):
                found.extend(_find_parametric_recursive(root))
    # установка прямо в корне диска (D:\Parametric\bin\parametric.exe) — только прямой проверки,
    # рекурсия по всему диску слишком долгая (обход диска занимает минуты)
    for d in local_drives():
        p = os.path.join(d, "Parametric")
        if os.path.isfile(os.path.join(p, "bin", "parametric.exe")):
            found.append(p)
    return found


def find_all_creo():
    """ВСЕ найденные установки Creo: реестр (все версии) + скан дисков. Без дублей."""
    out, seen = [], set()
    for e in _reg_installs():
        if e["install"] and e["install"] not in seen:
            seen.add(e["install"])
            out.append(e)
    for ins in _scan_drives():
        if ins in seen:
            continue
        seen.add(ins)
        common = _common_from_install(ins)
        out.append({"version": "", "install": ins, "common": common,
                    "source": "скан дисков", "ok": _valid_common(common)})
    return out


def find_creo():
    """Возвращает (install_dir, common_files, источник) — первая годная установка.

    02.10.2026: ПЕРВЫМ источником стал общий поиск дома `agent\\creo_path`
    (бат запуска → реестр PTC → диск → настройки). Живая находка: реестр PTC на этой
    машине указывает на CREO12, а бат запуска — на CREO13 (дом работает на 13), поэтому
    лаунчер должен быть первым. Прежний поиск инструмента (реестр/Program Files/диск)
    сохранён как запасной — если общий модуль ничего не дал, работает как раньше.
    """
    try:
        import sys as _sys
        _shared_dir = os.path.dirname(HERE)          # корень агента: там лежит creo_path.py
        if _shared_dir not in _sys.path:
            _sys.path.insert(0, _shared_dir)
        import creo_path as _shared
        com, par, why = _shared.find()
        if com:
            install = par or os.path.join(os.path.dirname(com), "Parametric")
            return install, com, ("общий поиск дома: %s" % why)
    except Exception as e:
        print("WARN: общий поиск Creo не сработал (%s) — ищу сам" % e)
    cands = find_all_creo()
    for e in cands:
        if e["ok"]:
            return e["install"], e["common"], (e["source"] + (" " + e["version"] if e["version"] else ""))
    if cands:
        e = cands[0]
        return e["install"], e["common"], e["source"] + " (но JLINK-библиотека не найдена)"
    return "", "", "не найдено"


def local_home():
    """Корень, где может лежать инструмент: папка с .bat вверх до корня диска.
    Нужен, чтобы логи и базы искались рядом с инструментом, а не по зашитому D:\\AI."""
    return HERE


def find_logs_dir():
    """Папка логов инструмента: настройка → <инструмент>\\logs → %LOCALAPPDATA%\\creo_pdf\\logs.
    Порядок именно такой: переносить инструмент на другой диск должно быть достаточно."""
    d = load().get("logs_dir") or ""
    cands = [d,
             os.path.join(HERE, "logs"),
             os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "creo_pdf", "logs")]
    for c in cands:
        if c and os.path.isdir(c):
            return c
    # ничего нет — создаём рядом с инструментом
    c = os.path.join(HERE, "logs")
    try:
        os.makedirs(c, exist_ok=True)
    except Exception:
        pass
    return c


def dbs_from_settings():
    """Базы из settings\settings.json (ключ dbs, образец db_profile.py:53)."""
    out = []
    dbs = load().get("dbs") or {}
    for role, table in (("agent", "models"), ("harvest", "models_raw")):
        v = str(dbs.get(role) or "")
        if not v:
            continue
        p = v if os.path.isabs(v) else os.path.join(AGENT_DIR, v.replace("/", os.sep))
        if os.path.isfile(p):
            out.append((p, table))
    return out


def find_db_files():
    """Базы имён моделей: сначала ключ dbs из settings, если его нет — старый поиск по папкам.
    Возвращает список существующих (путь, таблица). Если баз нет — инструмент работает без них
    (сироты просто не распознаются), это не поломка."""
    res = dbs_from_settings()
    if res:
        return res
    # Старый механизм — требует правки: поиск баз по папке (fallback на data\) при отсутствии
    # ключа dbs в settings.json, до Этапа 6; файл:строка creo_pdf\creo_pdf_env.py:263; связь:
    # решения 1–4 плана §5.3 и §3 эстафеты; критерий снятия: dbs прописан в settings и код
    # читает путь только из settings.
    out = []
    roots = [HERE, os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "data")]
    names = (("harvest.db", "models_raw"), ("agent.sqlite", "models"))
    for r in roots:
        for fn, tbl in names:
            p = os.path.join(r, "data", fn) if not r.endswith("data") else os.path.join(r, fn)
            if os.path.isfile(p) and (p, tbl) not in out:
                out.append((p, tbl))
        p = os.path.join(r, "harvest.db")
        if os.path.isfile(p) and (p, "models_raw") not in out:
            out.append((p, "models_raw"))
        p = os.path.join(r, "agent.sqlite")
        if os.path.isfile(p) and (p, "models") not in out:
            out.append((p, "models"))
    return out


def find_java():
    """Папка с javac.exe: настройка → JAVA_HOME/JDK_HOME → where javac → типовые папки всех дисков."""
    for env in ("JAVA_HOME", "JDK_HOME"):
        v = os.environ.get(env)
        if v and os.path.isfile(os.path.join(v, "bin", "javac.exe")):
            return os.path.join(v, "bin"), "%s=%s" % (env, v)
    try:
        w = subprocess.run(["where", "javac.exe"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=15, creationflags=CREATE)
        for line in (w.stdout or "").splitlines():
            line = line.strip()
            if line and os.path.isfile(line):
                return os.path.dirname(line), "where javac"
    except Exception:
        pass
    for d in local_drives():
        for rel in ("AI\\Java\\bin", "Java\\bin", "JDK\\bin",
                    "Program Files\\Java\\jdk-25\\bin", "Program Files\\Eclipse Adoptium\\jdk-25\\bin",
                    "Program Files\\Java", "tools\\Java\\bin"):
            cand = os.path.join(d, rel)
            if os.path.isfile(os.path.join(cand, "javac.exe")):
                return cand, "скан дисков (%s)" % d
    return "", "не найдено"


def load():
    for path in (CFG, LEGACY, LEGACY_BACKUP):
        if not os.path.isfile(path):
            continue
        try:
            with open(path, encoding="utf-8") as f:
                d = json.load(f)
            if isinstance(d, dict) and d:
                return d
        except Exception:
            continue
    return {}


def save(data):
    os.makedirs(CFG_DIR, exist_ok=True)
    with open(CFG, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)


def _valid_common(p):
    r"""Common Files годен, если в нём есть библиотека JLINK x86e_win64\lib\pfcasyncmt.dll."""
    return bool(p) and os.path.isfile(os.path.join(p, "x86e_win64", "lib", "pfcasyncmt.dll"))


def resolve(d):
    """Настройки → фактические пути; пустые ключи достраиваются поиском.
    Указанный вручную путь проверяется: если он негоден, ищем заново и предупреждаем —
    иначе инструмент просто перестал бы работать после смены версии Creo."""
    out = {}
    warnings = []
    ins, common, src = find_creo()
    want_ins = d.get("creo_install") or ""
    want_common = d.get("creo_common") or ""
    if want_ins and _valid_common(_common_from_install(want_ins)):
        out["creo_install"] = want_ins
        out["creo_common"] = _common_from_install(want_ins)
    else:
        if want_ins:
            warnings.append("указанная установка Creo не найдена или не годна: %s — ищу автоматически"
                            % want_ins)
        if want_common and not _valid_common(want_common):
            warnings.append("указанный Common Files не годен: %s — ищу автоматически" % want_common)
        out["creo_install"] = ins
        out["creo_common"] = common
    jb, jsrc = find_java()
    out["java_bin"] = d.get("java_bin") or jb
    local_jar = os.path.join(HERE, "pfcasync.jar")
    out["pfcasync_jar"] = d.get("pfcasync_jar") or (
        local_jar if os.path.isfile(local_jar)
        else os.path.join(out["creo_common"], "text", "java", "pfcasync.jar"))
    out["config_pro"] = d.get("config_pro") or ""
    out["work_dir"] = d.get("work_dir") or ""
    out["pdf_out"] = d.get("pdf_out") or ""
    out["logs_dir"] = find_logs_dir()
    out["names_index"] = d.get("names_index") or os.path.join(out["logs_dir"], "model_names.txt")
    out["_src"] = {"creo": ("из настроек" if want_ins and not warnings and src else src),
                   "java": jsrc if not d.get("java_bin") else "из настроек"}
    out["_src"]["logs"] = "из настроек" if d.get("logs_dir") else "рядом с инструментом"
    out["_src"]["dbs"] = ", ".join(p for p, _t in find_db_files()) or "не найдены"
    out["_warnings"] = warnings
    return out


def main(argv):
    d = load()
    r = resolve(d)
    if not argv or argv[0] == "--dump":
        # BAT читает эти строки: имя переменной = значение.
        # ВАЖНО: предупреждения НЕ идут через `rem` — bat исполнит `rem` как команду и упадёт
        # на пробелах в тексте. Для bat отдельный режим --warnings, для --show они в вывод.
        for k, var in ENV_KEYS.items():
            print('set "%s=%s"' % (var, r.get(k, "")))
        return 0
    if argv[0] == "--warnings":
        for w in r.get("_warnings", []):
            print("ВНИМАНИЕ: " + w)
        return 0
    if argv[0] == "--show":
        print("файл настроек: " + (CFG if os.path.isfile(CFG) else "(создастся при первом сохранении)"))
        for w in r.get("_warnings", []):
            print("  ! " + w)
        for k, var in ENV_KEYS.items():
            v = r.get(k, "")
            print("  %-14s %-13s = %s" % (k, var, v if v else "(пусто)"))
        print("  источник Creo : " + r["_src"]["creo"])
        print("  источник Java : " + r["_src"]["java"])
        print("  логи          : " + r.get("logs_dir", "") + " (" + r["_src"].get("logs", "") + ")")
        print("  индекс имён   : " + r.get("names_index", ""))
        print("  базы моделей  : " + r["_src"].get("dbs", ""))
        return 0
    if argv[0] == "--set" and len(argv) >= 2:
        kv = argv[1].split("=", 1)
        if len(kv) != 2:
            print("ERR: нужно КЛЮЧ=ЗНАЧ")
            return 1
        key, val = kv[0].strip(), kv[1].strip()
        if key not in ENV_KEYS and key not in ("folder", "limit", "open_pdf", "dup_near",
                                               "del_dups", "del_nomodel"):
            print("ERR: неизвестный ключ %s. Допустимые: %s" % (key, ", ".join(sorted(ENV_KEYS))))
            return 1
        if "\n" in val or "\r" in val:
            print("ERR: значение содержит перенос строки — так путь портится. Укажи в кавычках один путь.")
            return 1
        d["settings_version"] = SETTINGS_VERSION
        d[key] = val
        save(d)
        print("%s = %s  (записано в %s)" % (key, val, CFG))
        return 0
    if argv[0] == "--find-all":
        cands = find_all_creo()
        print("НАЙДЕНО УСТАНОВОК CREO: %d" % len(cands))
        for i, e in enumerate(cands, 1):
            tag = "ГОДЕН" if e["ok"] else "НЕ ГОДЕН (нет x86e_win64\\lib\\pfcasyncmt.dll)"
            print("%d) Creo %-10s %s" % (i, e["version"] or "?", e["install"]))
            print("   Common Files: %s" % e["common"])
            print("   источник    : %s · %s" % (e["source"], tag))
        if cands:
            cur = (d.get("creo_install") or "").lower()
            for i, e in enumerate(cands, 1):
                if e["install"].lower() == cur:
                    print("в настройках сейчас: пункт %d" % i)
        return 0 if cands else 1
    if argv[0] == "--find-creo":
        ins, common, src = find_creo()
        print("установка Creo: " + (ins if ins else "НЕ НАЙДЕНА"))
        print("Common Files : " + (common if common else "-"))
        print("источник    : " + src)
        if ins:
            exe = os.path.join(ins, "bin", "parametric.exe")
            print("parametric.exe: %s (%s)" % (exe, "есть" if os.path.isfile(exe) else "НЕТ"))
            jar = os.path.join(common, "text", "java", "pfcasync.jar") if common else ""
            if jar:
                print("pfcasync.jar : %s (%s)" % (jar, "есть" if os.path.isfile(jar) else "нет"))
        return 0 if ins else 1
    if argv[0] == "--install-only":
        # ТОЛЬКО путь установки, одной строкой — безопасно класть в настройки и в bat.
        ins, _common, _src = find_creo()
        print(ins)
        return 0 if ins else 1
    if argv[0] == "--find-java":
        jb, src = find_java()
        print("javac.exe в папке: " + (jb if jb else "НЕ НАЙДЕН"))
        print("источник: " + src)
        return 0 if jb else 1
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))