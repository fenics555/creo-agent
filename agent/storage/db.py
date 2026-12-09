import contextlib
import sqlite3
from pathlib import Path

BUSY_TIMEOUT_MS = 10000


@contextlib.contextmanager
def connect(db_path, readonly=False, timeout=10.0):
    conn = raw_connection(db_path, readonly=readonly, timeout=timeout)
    try:
        with contextlib.closing(conn) as c:
            yield c
    except Exception:
        conn.close()
        raise


def raw_connection(db_path, readonly=False, timeout=10.0):
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=timeout)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")
    if readonly:
        conn.execute("PRAGMA query_only=TRUE")
    return conn


def attach(conn, name, db_path, readonly=True):
    conn.execute("PRAGMA busy_timeout=%d" % BUSY_TIMEOUT_MS)
    conn.execute(
        "ATTACH DATABASE ? AS " + name,
        (str(Path(db_path)),),
    )
    # 09.12.2026: НЕ ставим `PRAGMA <schema>.query_only` — у SQLite нет per-schema
    # query_only: такая команда переводит ВЕСЬ коннект в read-only и ломает запись
    # в основную БД (ошибка "attempt to write a readonly database"). Чтение свода
    # идёт как раньше; запись в основную БД сохранена.


@contextlib.contextmanager
def cursor(conn):
    with contextlib.closing(conn.cursor()) as c:
        yield c
