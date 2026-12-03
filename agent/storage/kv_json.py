import contextlib
import json
import os
import shutil
import threading
import time
from pathlib import Path

_LOCK = threading.RLock()

try:
    import msvcrt
except ImportError:
    msvcrt = None


class CorruptJsonError(Exception):
    def __init__(self, path, corrupt_copy=None):
        super().__init__(f"битый JSON: {path}")
        self.path = str(path)
        self.corrupt_copy = str(corrupt_copy) if corrupt_copy else None


def read_json(path, default=None):
    p = Path(path)
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default
    except json.JSONDecodeError as exc:
        copy = None
        if p.exists():
            copy = p.with_name(p.name + f".corrupt_{time.strftime('%Y%m%d_%H%M%S')}")
            try:
                shutil.copy2(p, copy)
            except OSError:
                copy = None
        raise CorruptJsonError(p, copy) from exc


def write_json_atomic(path, obj):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with _LOCK:
        if p.exists():
            try:
                shutil.copy2(p, p.with_name(p.name + ".bak"))
            except OSError:
                pass
        tmp = p.with_name(p.name + ".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, p)


@contextlib.contextmanager
def lock_for(path):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    lock_path = p.with_name(p.name + ".lock")
    with open(lock_path, "a+b") as f:
        acquired = False
        if msvcrt is not None:
            try:
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                acquired = True
            except OSError:
                pass
        try:
            yield acquired
        finally:
            if acquired:
                try:
                    f.seek(0)
                    msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
                except OSError:
                    pass
