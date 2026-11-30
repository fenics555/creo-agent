# -*- coding: utf-8 -*-
"""АГЕНТ v15 — БАЗЫ ДАННЫХ (db_tools.py): полное состояние хранилищ + три индексации."""

# ─── ОБЕРТКА (устарела): готовится на удаление ────────────────────────────────
# Этот блок дублирует API-слой программы. Управление — через api_call (см. api_tools.py):
#   api_call(program="<id>", cmd="<команда>", params={...})
# Список команд: api_schema("<id>"). Регламент: repo\CORE\SKILL_api.md.
# ──────────────────────────────────────────────────────────────────────────────

import os, sys, datetime, subprocess, json
import core

AGENT_DIR = os.path.dirname(os.path.abspath(__file__))


def _q(c, sql):
    try:
        return c.execute(sql).fetchall()
    except Exception:
        return []


def _fmt_ts(ts):
    if not ts:
        return "никогда"
    d = datetime.datetime.fromtimestamp(ts)
    days = (datetime.datetime.now() - d).days
    return d.strftime("%m-%d %H:%M") + (" (сегодня)" if days == 0 else " (%d дн.)" % days)


def _count_dir(path):
    try:
        return len([f for f in os.listdir(path) if os.path.isfile(os.path.join(path, f))])
    except Exception:
        return 0


def db_state(verbose=0):
    c = core.db()
    f = (_q(c, "SELECT COUNT(*), MAX(mtime) FROM svod.files") or [(0, None)])[0]
    chunks_n = (_q(c, "SELECT COUNT(*) FROM svod.fts_index") or [(0,)])[0][0]
    # 03.10.2026: `usage`/`usage_meta` удалены из agent.sqlite — ПЛМ ведёт PLM-READER.
    # Показываем ЖИВЫЕ цифры новой базы, а не остатки старой `bom` агента.
    plm_note = "ПЛМ-READER: н/д"
    try:
        import plm_reader_tools as PRT
        s = PRT.engine().summary()
        plm_note = ("ПЛМ (ПЛМ-READER): %s изделий, %s связей, %s изменений, база %s"
                    % (s.get("models"), s.get("links"), s.get("changes"),
                       os.path.basename(PRT._where_db())))
    except Exception as e:
        plm_note = "ПЛМ (ПЛМ-READER): не прочитан (%s)" % e
    links_n = 0
    names_n = 0
    roots_n = 0
    roots_list = []
    hist_n = (_q(c, "SELECT COUNT(*) FROM history") or [(0,)])[0][0]
    fb_n = (_q(c, "SELECT COUNT(*) FROM feedback") or [(0,)])[0][0]
    roots_list = []          # 03.10.2026: было чтение `usage` — таблицы больше нет
    c.close()
    files_n, files_ts = f[0], f[1]
    bak_n = _count_dir(os.path.join(AGENT_DIR, "data", "backups"))
    pdf_n = _count_dir(os.path.join(AGENT_DIR, "data", "pdfcache"))
    jlines = 0
    try:
        jf = core.REPO / "Трейлы" / "TRAIL_JOURNAL.md"
        if jf.exists():
            jlines = len(jf.read_text(encoding="utf-8", errors="ignore").splitlines())
    except Exception:
        pass
    stale = bool(files_ts) and (datetime.datetime.now() - datetime.datetime.fromtimestamp(files_ts)).days > 3
    v_files = "пусто, наполни сканом" if not files_n else ("устарело, обнови скан" if stale else "актуально")
    v_chunks = "пусто, переиндексируй" if not chunks_n else "актуально"
    v_links = "пересбор не нужен — связи ведёт ПЛМ-READER"
    v_trails = "пусто, никто не работал" if not jlines else "актуально"
    out = ["🗄 СОСТОЯНИЕ БАЗ ДАННЫХ (полное):"]
    out.append("1. Файловый индекс: %d строк; скан %s → %s" % (files_n, _fmt_ts(files_ts), v_files))
    out.append("2. База знаний: %d фрагментов → %s" % (chunks_n, v_chunks))
    out.append("3. %s" % plm_note)
    out.append("4. Трейлы: журнал %d строк → %s" % (jlines, v_trails))
    out.append("5. История диалогов: %d; feedback: %d → ОК" % (hist_n, fb_n))
    out.append("6. Бэкапы sqlite: %d; pdf-кэш: %d → ОК" % (bak_n, pdf_n))
    bad = [l for l in out[1:] if not l.endswith("актуально")]
    out.append("Все базы актуальны." if not bad else "Требуют внимания: " + "; ".join(bad) + " — нажми кнопку индексации этого пункта.")
    out.append("7. НОВАЯ ПАМЯТЬ (harvest.db):")
    h_path = r"D:\AI\log\harvest\last_harvest.json"
    if os.path.exists(h_path):
        try:
            with open(h_path, 'r', encoding='utf-8') as f:
                h_data = json.load(f)
            t = h_data.get("tables", {})
            f_cnt = t.get("models_raw", 0)
            p_cnt = t.get("pairs", 0)
            ts_str = h_data.get("ts", "unknown")
            sec = h_data.get("seconds", 0)
            bench = h_data.get("bench_top", [])
            bench_str = ", ".join([f"{b['name']}({b['score']})" for b in bench[:3]]) if bench else "нет"
            out.append("   files: %d; pairs: %d; ts: %s; sec: %.1f; bench: %s" % (f_cnt, p_cnt, ts_str, sec, bench_str))
        except Exception:
            out.append("   харвест спит")
    else:
        out.append("   харвест спит")

    if verbose:
        out.append("")
        out.append("ПОЛНАЯ ВЫГРУЗКА:")
        out.append("база sqlite: %s (%.1f МБ)" % (os.path.join(AGENT_DIR, "data", "agent.sqlite"),
                                                 os.path.getsize(os.path.join(AGENT_DIR, "data", "agent.sqlite")) / 1048576.0))
        out.append("корни деревьев (первые 10): %s" % (", ".join(roots_list) or "нет"))
        out.append("pdfcache: %d файлов; backups: %d копий" % (pdf_n, bak_n))
        return "\n".join(out)
    out.append("[DETAILS:dbfull]полная выгрузка по хранилищам[/DETAILS]")
    return "\n".join(out)


def db_index_models():
    subprocess.Popen([sys.executable, "-c", "import scanner; scanner.scan_models()"], cwd=AGENT_DIR)
    return {"msg": "скан 3D-моделей запущен в фоне; состояние — db_state или models_stats"}


def db_index_kb():
    subprocess.Popen([sys.executable, "-c", "import scanner; scanner.index_all()"], cwd=AGENT_DIR)
    return {"msg": "переиндексация базы знаний запущена в фоне; состояние — db_state или index_state"}


def db_index_links():
    """03.10.2026: индекс `usage` мёртв (пуст с 27.09), связи теперь ведёт ПЛМ-READER.
    Пересбор базы связей = скан ПЛМ-READER (`plm_scan`), он пишет свою базу, не таблицу агента."""
    return {"msg": "пересбор связей перенесён в ПЛМ-READER: вызови plm_scan apply=1 "
                   "(новая база в plm_reader\\db). Таблица usage агента больше не используется."}


TOOLS = [
    {"name": "db_state", "desc": "Полное состояние всех баз: файлы, чанки, связи, трейлы, история, бэкапы", "params": {"verbose": "0 кратко / 1 полная выгрузка"}, "fn": db_state},
    {"name": "db_index_models", "desc": "Запустить скан 3D-моделей в фоне (файловый индекс)", "params": {}, "fn": db_index_models},
    {"name": "db_index_kb", "desc": "Запустить переиндексацию базы знаний в фоне", "params": {}, "fn": db_index_kb},
    {"name": "db_index_links", "desc": "Запустить пересбор базы связей в фоне (тяжёлый, ночью)", "params": {}, "fn": db_index_links},
]

# ОБЕРТКА: помечаем инструменты как устаревшие (замена — api_call).
for _t in TOOLS:
    _t.setdefault("deprecated", True)
    _t.setdefault("note", "обёртка; заменяется на api_call (api_tools.py)")
