# -*- coding: utf-8 -*-
r"""
ТРАНСФОРМЕР — НАСТРОЙКИ (settings.py)
Единственный хозяин config.json. Только ресурсы, ноль поведения.
Версия Агента — единый машиночитаемый источник: константа AGENT_VERSION ниже.
"""
import json
import os
import threading
import time

from core import log, CONFIG_FILE, DATA_DIR
from storage import kv_json

AGENT_VERSION = "v16"

_LOCK = threading.RLock()

def _atomic_write(path, obj):
    with _LOCK:
        kv_json.write_json_atomic(path, obj)

REGISTRY = [
    ("Главное", "llm_model", "Модель чата", "str", "gemma4:26b", "Какая модель думает.", True),
    ("Главное", "llm_url", "AI-роутер дома (URL)", "str", "http://127.0.0.1:11510", "Единый вход LLM (llm_router). Если роутер недоступен — безопасный фолбэк на прямую Ollama 11434.", True),
    ("Главное", "creativity", "Креатив 0-100 (когда авторежим ВЫКЛ)", "int", 40, "0-34 строго, 35-66 нейтрально, 67-100 свободно. Значение хранится отдельно: переключение авторежима его НЕ сбрасывает.", True),
    ("Главное", "auto_temperature", "Температура при АВТОРЕЖИМЕ 0-100", "int", 10, "10 = 0.10 — инженерная строгость. Хранится отдельно от креатива.", True),
    ("Главное", "top_p", "Top-p", "float", 0.9, "Разнообразие.", True),
    ("Главное", "num_ctx", "Окно контекста (цифрой)", "int", 131072, "Впиши цифру. 0 = как в модели (агент сам подставит её окно; без этого Ollama по умолчанию даёт всего 4096!).", True),
    ("Главное", "num_predict", "Длина ответа (токенов)", "int", 4096, "0 = авто (8192). «Без ограничения» не ставим: зациклившаяся модель молотит часы.", True),
    ("Главное", "admin_password", "Пароль обучения", "str", "", "Для админ-действий.", True),
    ("Главное", "read_roots", "Корни чтения файлов", "str", "D:\\AI", "read_file читает только внутри этих корней (список через ;).", True),
    ("Главное", "auto_mode", "Авторежим", "bool", True, "Вкл: берётся «Температура при АВТОРЕЖИМЕ». Выкл: берётся «Креатив». Твои значения не сбрасываются.", True),
    ("Главное", "stream_tokens", "Стриминг токенов", "bool", True, "Печатать ответ по токенам по мере генерации.", True),
    ("Главное", "think_in_log", "Строки THINK в ходе работы", "bool", True, "Печатать ответ по токенам по мере генерации.", True),
    ("Главное", "show_steps", "Ход работы в ответах", "bool", True, "Печатать ответ по токенам по мере генерации.", True),
    ("Флот", "fleet_autocommit", "Авто-коммит решений", "bool", False, "Коммитить новые скиллы/кейсы в creo-repo автоматически.", True),
    ("Расписание", "night_enable", "Ночной прогон", "bool", True, "Автопрогон тяжёлых задач ночью.", True),
    ("Расписание", "night_hour", "Час прогона", "int", 2, "0-23.", True),
    ("Расписание", "night_minute", "Минута прогона", "int", 0, "0-59.", True),
    ("Расписание", "night_tasks", "Задачи ночи", "str", "scan,index,usage,backup,drafts,archive", "scan/index/usage/backup/drafts/check/archive через запятую.", True),
    ("Главное", "parallel_tools", "Параллельные инструменты", "bool", False, "Несколько [TOOL] за ход — в потоках.", True),
    ("Главное", "stream_ui", "Стриминг в веб", "bool", False, "Токены в чат по мере генерации.", True),
    ("Главное", "log_mode", "Режим логов 0-3", "int", 1, "0 авто / 1 авто+токены / 2 отладка / 3 полный.", True),
# 04.10.2026 (аудит настроек): ui_layout — ПЕРСОНАЛЬНАЯ настройка (PersonalKeys, settings.py:180):
    # её читает get_for(login, "ui_layout") в http_handlers.py:129, а НЕ config.json.
    # Значит правка здесь общую не меняет, а меняет вид окна у конкретного человека. Помечено честно.
    ("Главное", "ui_layout", "Вид окна агента", "str", "v2", "Личный вид окна (по логину!): v1 вкладки сверху / v2 боковое меню / v3 пульт.", True),
    ("Разум", "log_days", "Дней хранить лог", "int", 14, "Автоочистка логов. Ведёт уборщик: log_clean\\settings\\settings.json (ключ days) — здесь для справки.", True),
    ("Разум", "log_keep_days", "Хранить логи, дней", "int", 5, "Единый журнал D:\\AI\\tmp\\log\\home: срок хранения (5 по умолчанию), синхронизирует retention.json и сразу чистит просроченные.", True),
    ("Разум", "verbose_trace", "Подробный trace", "bool", False, "Сырые JSON в trace-файл.", False),
    ("Разум", "think_mode", "Глубина рассуждений 0-2", "int", 2, "0=выкл, 1=кратко, 2=полно (блок [THINK] по-русски).", True),
    ("Разум", "llm_timeout", "Таймаут ответа модели, сек", "int", 240, "Предел времени на один ответ. Защита от зацикливания (GPU не жжём впустую).", True),
    ("Разум", "think_lines_max", "Размер размышлений, строк", "int", 8, "Сколько строк мыслей просить в блоке [THINK].", True),
    ("Память", "hist_q_chars", "История диалога: вопрос, знаков", "int", 1000, "Сколько знаков вопроса помнить в контексте.", True),
    ("Память", "hist_a_chars", "История диалога: ответ, знаков", "int", 1500, "Сколько знаков ответа помнить в контексте.", True),
    ("Разум", "think_native", "Служебный канал размышлений (англ.)", "bool", False, "Выкл (рекомендуется): думает только в [THINK] по-русски. Вкл: добавляется английский канал Ollama.", True),
    ("Поиск", "repo_boost", "Буст репозитория", "float", 1.2, "Умножение схожести для repo.", True),
    ("Поиск", "repo_boost_min_sim", "Порог буста", "float", 0.2, "Мин схожесть для буста.", True),
    ("Поиск", "top_chunks", "Топ чанков", "int", 4, "Сколько фрагментов видит модель.", True),
    ("Поиск", "chunk_chars", "Символов в чанке", "int", 900, "Длина фрагмента.", True),
    # 04.10.2026 (аудит настроек): chunk_size/chunk_overlap ПОДКЛЮЧЕНЫ к index_repo (нарезка
    # чанков), но оставались скрытыми (ui=False) — то есть работали, а человек их не видел.
    # Класс «настройка не там, где кажется». Теперь видны в панели.
    ("Поиск", "chunk_size", "Размер чанка", "int", 1500, "Нарезка при индексе.", True),
    ("Поиск", "chunk_overlap", "Перекрытие", "int", 200, "Зона перекрытия.", True),
    ("Визия", "vision_backend", "Бэкенд визии", "str", "ollama", "ollama / llamacpp.", True),
    ("Визия", "vision_url", "URL llamacpp", "str", "http://127.0.0.1:8081", "Адрес llama-server.", True),
    # vision_model — запасной ключ, перекрыт ролью model_vision (vision_tools.py:76), поэтому скрыт.
    ("Визия", "vision_model", "Модель визии", "str", "qwen2-vl:7b", "Vision-модель Ollama (запасная; перекрыта ролью model_vision).", False),
    # vision_gpu подключён 04.10 (слои на GPU для llama.cpp) — открыт в панель.
    ("Визия", "vision_gpu", "GPU-слоёв", "int", 0, "Слоёв на GPU (для vision_backend=llamacpp).", True),
    ("Визия", "image_days", "Хранить скрины дней", "int", 7, "Срок хранения.", True),
    ("Creo", "creo_allow_start", "Разрешить агенту стартовать Creo", "bool", False, "Выкл: Creo поднимает только человек (CREO-START.bat). Вкл (админ): агент может поднять Creo — появится его синий сплеш.", True),
    ("Creo", "audit_limit", "Лимит аудита", "int", 20, "Моделей за аудит.", True),
    ("Creo", "audit_params", "Параметры аудита", "list", ["ОБОЗНАЧЕНИЕ", "НАИМЕНОВАНИЕ", "MASS"], "Что требуем от модели.", True),
    # 04.10.2026: history_days/client_days ПОДКЛЮЧЕНЫ к уборке (backup_tools.py), были скрыты.
    ("Память", "history_days", "Дней хранить историю", "int", 365, "Автоочистка истории.", True),
    ("Память", "client_days", "Дней хранить сессии", "int", 365, "Сколько дней хранить отзывы (feedback) клиентов.", True),
    ("Сканер", "max_file_mb", "Макс файл МБ", "int", 4, "Крупнее — не индексируем.", True),
    ("Сканер", "retention", "Глубина бэкапов", "int", 7, "Копий базы храним.", True),
    ("Web", "web_quick_links", "Бегло: ссылочных страниц", "int", 10, "Беглый проход: сколько ссылок читать.", True),
    ("Web", "web_deep_pages", "Глубоко: страниц", "int", 50, "Глубокий проход: предел страниц.", True),
    ("Web", "web_jina_key", "Ключ r.jina.ai", "str", "", "Если есть ключ — прокси оживает.", True),
    ("Web", "web_render", "Рендер браузером (Playwright)", "bool", False, "Вкл: при сбое fetch — headless Chrome.", True),
    ("Web", "web_test_url", "URL для diag_web", "str", "https://ya.ru", "Внешняя цель для diag_web.", True),
    ("Пути", "creoson_url", "URL CREOSON", "str", "http://127.0.0.1:8080/creoson", "Мост Creo.", True),
    ("Пути", "creoson_dir", "Папка CREOSON", "str", r"D:\PTC\CREO-LOCAL-SETUP\creoson", "Где creoson_run.bat. Дефолт обязан совпадать с ctl.py:40 — иначе при пересоздании config.json агент стартует несуществующий путь (живая находка 03.10.2026).", True),
    ("Пути", "pdf_out", "Папка PDF", "str", "", "Пусто = рядом с чертежом.", True),
    ("Пути", "backup_dir", "Папка бэкапов", "str", "", "Пусто = agent/data/backups.", True),
    ("Пути", "trail_dirs", "Папки трейлов", "list", [], "Пусто = trail_dir из Creo + локальная папка Creo.", True),
    # 23.11.2026 (слово владельца «нужно как в Cline, чтобы правила добавлялись к промту»):
    # .clinerules теперь ЧИТАЕТСЯ агентом и подмешивается в системный промт (loop.load_rules).
    ("Правила", "rules_files", "Файлы правил (как .clinerules)", "list", [r"D:\AI\.clinerules"],
     "Какие файлы подмешивать в системный промт. Порядок = приоритет; отсутствующие пропускаются.", True),
    ("Правила", "rules_max_chars", "Лимит правил, символов", "int", 24000,
     "Обрезка правил, чтобы не съедать контекст модели (.clinerules ≈ 18 000 симв.).", True),
    ("Правила", "prompt_manifest", "Манифест в промт", "bool", False,
     "МАНИФЕСТ дублирует .clinerules — по умолчанию выключен: один источник правил.", True),
    ("Creo", "bom_sections", "Порядок разделов спецы", "list", ["Документация", "Комплексы", "Сборочные единицы", "Детали", "Стандартные изделия", "Прочие изделия", "Материалы", "Комплекты"], "Порядок ГОСТ-разделов.", True),
    ("Главное", "steps_max", "steps_max", "int", 6, "Из config.json (авто-регистрация).", True),
    ("Сканер", "scan_roots", "scan_roots", "list", ["D:\\AI\\repo"], "Из config.json (авто-регистрация).", True),
    ("Сканер", "scan_exclude", "scan_exclude", "list", [".git\\", "__pycache__\\", "node_modules\\", "venv\\", ".venv\\", "backup\\", "old\\", "temp\\", "tmp\\", "cache\\", ".idea\\", ".vscode\\", "Thumbs.db", "desktop.ini", "*.tmp", "*.bak", "*~", "*.log", "*.sqlite", "*.db", "*.exe", "*.dll", "*.so", "*.o", "*.obj", "*.pyc", ".DS_Store"], "Из config.json (авто-регистрация).", True),
    ("ИИ-роли", "ollama_keep_alive", "Держать модель в памяти", "str", "1h", "keep_alive Ollama: 1h/30m/-1 (всегда). Дом: одна модель на агент и Cline.", True),
    ("ИИ-роли", "ollama_max_models", "Моделей в памяти, максимум", "int", 1, "1 = только одна модель в памяти (не роняем машину).", True),
    ("ИИ-роли", "model_index", "Модель индексации", "str", "nomic-embed-text:latest", "Эмбеддинги, без чата.", True),
    ("ИИ-роли", "model_chat", "Модель чата", "str", "", "Пусто = llm_model.", True),
    # 04.10.2026 (аудит настроек, ПРОВЕРЕНО grep по всему коду): реально вызываются только
# роли `chat` (http_handlers.py:120, loop.py:326/452/628) и `trail` (trail_tools.py:201),
# плюс `vision` (vision_tools.py:74) и `index` (core.py:embed — подключено в эту же волну).
# Роли fast/creo/spec/web/audit НИКОГДА не вызывались: model_for(role) для них в коде нет.
# Оставлять их в панели было обещанием впустую — скрыты и помечены честно.
    ("ИИ-роли", "model_fast", "Модель рутины", "str", "", "НЕ ПОДКЛЮЧЕНА: роль не вызывается кодом.", False),
    ("ИИ-роли", "model_creo", "Модель Creo", "str", "", "НЕ ПОДКЛЮЧЕНА: роль не вызывается кодом.", False),
    ("ИИ-роли", "model_spec", "Модель спец", "str", "", "НЕ ПОДКЛЮЧЕНА: роль не вызывается кодом.", False),
    ("ИИ-роли", "model_trail", "Модель трейлов", "str", "", "Диагностика трейлов.", True),
    ("ИИ-роли", "model_web", "Модель веб", "str", "", "НЕ ПОДКЛЮЧЕНА: роль не вызывается кодом.", False),
    ("ИИ-роли", "model_audit", "Модель аудита", "str", "", "НЕ ПОДКЛЮЧЕНА: роль не вызывается кодом.", False),
    ("ИИ-роли", "model_vision", "Модель визии", "str", "qwen2-vl:7b", "Vision-модель Ollama.", True),

]

def _ensure():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not CONFIG_FILE.exists():
        d = {k: defl for _, k, _, _, defl, _, _ in REGISTRY}
        _atomic_write(CONFIG_FILE, d)
        log("settings: сейф создан %s" % CONFIG_FILE)
_ensure()

def _raw():
    with _LOCK:
        try:
            return kv_json.read_json(CONFIG_FILE)
        except kv_json.CorruptJsonError as e:
            log("settings: БИТЫЙ JSON, копия сохранена: %s" % e.corrupt_copy)
            raise ValueError("config.json повреждён, копия: %s" % e.corrupt_copy) from e

def get(key, default=None):
    d = _raw()
    if key in d: return d[key]
    for _, k, _, _, defl, _, _ in REGISTRY:
        if k == key: return defl
    return default

def set_val(key, value):
    with _LOCK, kv_json.lock_for(CONFIG_FILE):
        return _set_val_inner(key, value)


def _set_val_inner(key, value):
    d = _raw()
    # ЖИВАЯ НАХОДКА 24.09.2026: здесь была сдвинутая распаковка — вместо типа настройки бралось её
    # НАЗВАНИЕ, поэтому приведение типов (int/float/bool/list) никогда не срабатывало и в config.json
    # попадали строки ("202752" вместо 202752). Порядок полей: (пространство, ключ, название, тип, ...).
    for _, k, _nm, typ, _dfl, _desc, _ui in REGISTRY:
        if k == key:
            try:
                if typ == "bool": value = str(value).lower() in ("1", "true", "yes", "on", "да")
                elif typ == "int": value = int(value)
                elif typ == "float": value = float(value)
                elif typ == "list" and isinstance(value, str): value = [x.strip() for x in value.split(",") if x.strip()]
            except Exception: pass
            d[key] = value
            # ЖИВАЯ НАХОДКА 24.09.2026 (жалоба хозяина «ставлю галку — всё встаёт в умолчания»):
            # здесь при включении авторежима ПРИНУДИТЕЛЬНО переписывались creativity / auto_temperature /
            # top_p / steps_max на значения по умолчанию. Из-за этого терялись настроенные человеком числа.
            # Авторежим лишь ВЫБИРАЕТ, какое значение применить — ничего не сбрасываем.
            break
    _atomic_write(CONFIG_FILE, d)
    if key == "log_keep_days":
        try:
            import home_log as _hl
            _hl.set_keep_days(value)
        except ImportError:
            pass
        except Exception:
            pass
    return True

def show_all():
    d = _raw()
    out = []
    for space, k, name, typ, defl, desc, ui in REGISTRY:
        out.append("• [%s] %s = %s — %s" % (space, k, "••••••" if "password" in str(k) else d.get(k, defl), desc))
    return "\n".join(out)

def list_ui():
    d = _raw()
    B = {"log_mode": (0, 3, 1), "night_hour": (0, 23, 1), "night_minute": (0, 59, 1),
         "creativity": (0, 100, 1), "auto_temperature": (0, 100, 1), "top_p": (0, 1, 0.05),
         "log_days": (1, 365, 1), "image_days": (1, 60, 1), "history_days": (1, 365, 1),
         "client_days": (1, 365, 1), "top_chunks": (1, 12, 1), "chunk_chars": (200, 2000, 100),
         "chunk_size": (500, 4000, 250), "chunk_overlap": (0, 1000, 50),
         "repo_boost": (0.5, 3, 0.1), "repo_boost_min_sim": (0, 1, 0.05),
         "vision_gpu": (0, 64, 1), "max_file_mb": (1, 100, 1), "retention": (1, 30, 1),
         "audit_limit": (1, 100, 1), "steps_max": (1, 16, 1), "think_mode": (0, 2, 1), "think_lines_max": (2, 30, 1), "ollama_max_models": (1, 4, 1), "hist_q_chars": (200, 4000, 100), "hist_a_chars": (200, 8000, 100),
         "web_quick_links": (0, 100, 1), "web_deep_pages": (0, 200, 5)}
    out = []
    for space, k, name, typ, defl, desc, ui in REGISTRY:
        if not ui:
            continue
        v = d.get(k, defl)
        if "password" in str(k):
            v = "••••••"
        e = {"space": space, "key": k, "name": name, "type": typ, "value": v, "default": defl, "desc": desc}
        try:
            e["used"] = (k in used_keys())
        except Exception:
            e["used"] = True
        if typ in ("int", "float") and k in B:
            lo, hi, st = B[k]
            e["min"], e["max"], e["step"] = lo, hi, st
            e["kind"] = "range"
        elif typ == "bool":
            e["kind"] = "check"
        else:
            e["kind"] = "text"
        out.append(e)
    return out


def model_for(role):
    v = get("model_" + role)
    return v or get("llm_model")


_USED_CACHE = {"ts": 0.0, "keys": None}


def used_keys():
    """Ключи настройки, которые РЕАЛЬНО встречаются в коде агента (грубый, но честный скан).

    23.11.2026 (слово владельца «настройки вроде не подцепляются»): панель показывает по каждому
    ключу пометку «не влияет», если он объявлен, но нигде не читается. Скан кэшируется на 10 минут.
    """
    import time as _t
    if _USED_CACHE["keys"] is not None and (_t.time() - _USED_CACHE["ts"]) < 600:
        return _USED_CACHE["keys"]
    here = __import__("pathlib").Path(__file__).resolve().parent
    skip = {"__pycache__", "data", "dev", "TEST", "work", "ui", "_disabled"}
    blob = []
    for p in here.rglob("*.py"):
        if any(x in p.parts for x in skip) or p.name == "settings.py":
            continue
        try:
            blob.append(p.read_text(encoding="utf-8", errors="replace"))
        except Exception:
            pass
    text = "\n".join(blob)
    keys = set()
    for _sp, k, _nm, _tp, _dl, _ds, _ui in REGISTRY:
        if ('"%s"' % k) in text or ("'%s'" % k) in text:
            keys.add(k)
        elif k.startswith("model_"):
            role = k[len("model_"):]
            if ('model_for("%s")' % role) in text or ("model_for('%s')" % role) in text:
                keys.add(k)
    _USED_CACHE["keys"] = keys
    _USED_CACHE["ts"] = _t.time()
    return keys


PERSONAL_KEYS = ["chat_mode", "ui_layout"]
PREF_FILE = DATA_DIR / "user_prefs.json"
def _prefs():
    return kv_json.read_json(PREF_FILE, {})
def get_for(login, key, default=None):
    return _prefs().get(login or "", {}).get(key, default)

def set_for(login, key, value):
    with _LOCK, kv_json.lock_for(PREF_FILE):
        d = kv_json.read_json(PREF_FILE, {})
        u = d.setdefault(login or "", {})
        u[key] = value
        kv_json.write_json_atomic(PREF_FILE, d)
    return True
