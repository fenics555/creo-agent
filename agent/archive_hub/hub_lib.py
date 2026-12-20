# -*- coding: utf-8 -*-
"""archive_hub — ЯДРО (hub_lib.py) V1.

Дедуп по SHA-256, манифест на каждый снимок, GFS-ротация, verify, restore, export.
Правила дома: один лок, один лог, одни настройки; `gc` удаляет только refcount==0
и только по `--do` (по умолчанию dry-run, `.clinerules` §4.1); `restore` пишет
только в изолированную папку restore_root.
"""
import fnmatch
import hashlib
import json
import os
import sqlite3
import time
import zlib
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
SETTINGS_FILE = os.path.join(HERE, 'settings', 'archive_hub_settings.json')
SETTINGS_VERSION = 1
COLS = ('id', 'stamp', 'profile', 'root', 'manifest', 'files', 'logical',
        'new_blobs', 'new_bytes', 'tier', 'created_at')


def load_settings():
    s = json.loads(open(SETTINGS_FILE, 'r', encoding='utf-8').read())
    if int(s.get('settings_version') or 0) < SETTINGS_VERSION:
        s.setdefault('gfs', {'recent': 10, 'daily': 14, 'weekly': 8, 'monthly': 6})
        s['settings_version'] = SETTINGS_VERSION
    return s


def log_line(text, settings):
    d = settings.get('log_dir') or os.path.join(HERE, 'log')
    os.makedirs(d, exist_ok=True)
    fn = os.path.join(d, 'archive_hub.log')
    with open(fn, 'a', encoding='utf-8') as f:
        f.write('%s | %s\n' % (datetime.now().strftime('%Y-%m-%d %H:%M:%S'), text))
    return fn


def db(store):
    idx = os.path.join(store, 'index')
    os.makedirs(idx, exist_ok=True)
    c = sqlite3.connect(os.path.join(idx, 'archive_hub.sqlite'))
    c.execute('CREATE TABLE IF NOT EXISTS blobs(sha TEXT PRIMARY KEY, size INTEGER, '
              'zsize INTEGER, comp INTEGER, refcount INTEGER DEFAULT 0, stored_at TEXT)')
    c.execute('CREATE TABLE IF NOT EXISTS snapshots(id INTEGER PRIMARY KEY, stamp TEXT UNIQUE, '
              'profile TEXT, root TEXT, manifest TEXT, files INTEGER, logical INTEGER, '
              'new_blobs INTEGER, new_bytes INTEGER, tier TEXT, created_at TEXT)')
    return c


def acquire_lock(store):
    os.makedirs(store, exist_ok=True)
    p = os.path.join(store, '.write.lock')
    for _ in range(60):
        try:
            fd = os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode())
            return p, fd
        except FileExistsError:
            time.sleep(0.2)
    raise RuntimeError('lock busy: ' + p)


def release_lock(p, fd):
    try:
        os.close(fd)
    except OSError:
        pass
    try:
        os.remove(p)
    except OSError:
        pass


def sha_file(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def blob_path(store, sha):
    return os.path.join(store, 'blobs', sha[:2], sha)


def ensure_blob(c, store, path, sha, settings):
    cp = blob_path(store, sha)
    if os.path.exists(cp):
        return False
    with open(path, 'rb') as f:
        raw = f.read()
    z = zlib.compress(raw, int(settings.get('compress_level') or 6))
    comp = 1 if len(z) < len(raw) else 0
    data = z if comp else raw
    os.makedirs(os.path.dirname(cp), exist_ok=True)
    tmp = cp + '.tmp'
    with open(tmp, 'wb') as f:
        f.write(data)
    os.replace(tmp, cp)
    c.execute('INSERT INTO blobs(sha, size, zsize, comp, refcount, stored_at) '
              'VALUES(?,?,?,?,0,?)',
              (sha, len(raw), len(data), comp, datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
    return True


def excluded(name, patterns):
    n = name.lower()
    for p in patterns:
        if fnmatch.fnmatch(n, p.lower()):
            return True
    return False


def keep_file(full, root, patterns, only_ext, max_mb):
    rel = os.path.relpath(full, root)
    for seg in rel.split(os.sep):
        if excluded(seg, patterns):
            return False
    ext = os.path.splitext(rel)[1].lower()
    if only_ext and ext not in only_ext:
        return False
    try:
        size = os.path.getsize(full)
    except OSError:
        return False
    if max_mb and size > max_mb * 1024 * 1024:
        return False
    return True


def run(profile, settings=None, root=None, store=None, quiet=False):
    settings = settings or load_settings()
    store = store or settings['store_root']
    prof = (settings.get('profiles') or {}).get(profile) or {}
    roots = [root] if root else list(prof.get('roots') or [])
    patterns = list(settings.get('exclude') or []) + list(prof.get('extra_exclude') or [])
    only_ext = [e.lower() for e in (prof.get('only_ext') or [])]
    max_mb = float(prof.get('max_file_mb') or settings.get('max_file_mb') or 0)
    p, fd = acquire_lock(store)
    try:
        c = db(store)
        base = datetime.now().strftime('%Y%m%d_%H%M%S')
        stamp, bump = base, 1
        while c.execute('SELECT 1 FROM snapshots WHERE stamp=?', (stamp,)).fetchone():
            stamp = '%s_%d' % (base, bump)
            bump += 1
        entries, files, logical, new_b, new_z = [], 0, 0, 0, 0
        for r in roots:
            label = os.path.basename(r.rstrip('/\\')) or r
            for dirpath, _dn, filenames in os.walk(r):
                for fn in filenames:
                    full = os.path.join(dirpath, fn)
                    if not keep_file(full, r, patterns, only_ext, max_mb):
                        continue
                    sha = sha_file(full)
                    size = os.path.getsize(full)
                    if ensure_blob(c, store, full, sha, settings):
                        new_b += 1
                        new_z += os.path.getsize(blob_path(store, sha))
                    c.execute('UPDATE blobs SET refcount=refcount+1 WHERE sha=?', (sha,))
                    files += 1
                    logical += size
                    entries.append({'rel': label + '/' + os.path.relpath(full, r).replace(os.sep, '/'),
                                    'size': size, 'sha': sha,
                                    'mtime': int(os.path.getmtime(full))})
        for f in (prof.get('files') or []):
            if os.path.isfile(f) and keep_file(f, os.path.dirname(f), patterns, only_ext, max_mb):
                sha = sha_file(f)
                if ensure_blob(c, store, f, sha, settings):
                    new_b += 1
                    new_z += os.path.getsize(blob_path(store, sha))
                c.execute('UPDATE blobs SET refcount=refcount+1 WHERE sha=?', (sha,))
                files += 1
                logical += os.path.getsize(f)
                entries.append({'rel': 'files/' + os.path.basename(f), 'size': os.path.getsize(f),
                                'sha': sha, 'mtime': int(os.path.getmtime(f))})
        mdir = os.path.join(store, 'manifests')
        os.makedirs(mdir, exist_ok=True)
        mfile = os.path.join(mdir, stamp + '.json')
        body = {'stamp': stamp, 'profile': profile, 'roots': roots, 'entries': entries}
        raw = json.dumps(body, ensure_ascii=False, sort_keys=True)
        mhash = hashlib.sha256(raw.encode('utf-8')).hexdigest()
        body['manifest_sha256'] = mhash
        with open(mfile, 'w', encoding='utf-8') as f:
            f.write(json.dumps(body, ensure_ascii=False, indent=1))
        c.execute('INSERT INTO snapshots(stamp, profile, root, manifest, files, logical, '
                  'new_blobs, new_bytes, tier, created_at) VALUES(?,?,?,?,?,?,?,?,?,?)',
                  (stamp, profile, '|'.join(roots), mfile, files, logical, new_b, new_z,
                   'recent', datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
        c.commit()
        removed = rotate(store, settings, c)
        freed = gc(store, dry=True, c=c)
        summary = {'stamp': stamp, 'profile': profile, 'files': files, 'logical_mb': round(logical / 1048576.0, 1),
                   'new_blobs': new_b, 'new_mb': round(new_z / 1048576.0, 1),
                   'store_mb': round(store_bytes(store) / 1048576.0, 1),
                   'manifest_sha256': mhash, 'gfs_removed': removed, 'gc_dry': freed}
        c.close()
        if not quiet:
            log_line('run %s %s files=%d logical=%.1fMB new=%d/%.1fMB' %
                     (profile, stamp, files, logical / 1048576.0, new_b, new_z / 1048576.0), settings)
        return summary
    finally:
        release_lock(p, fd)


def store_bytes(store):
    total = 0
    for _d, _s, fns in os.walk(os.path.join(store, 'blobs')):
        for fn in fns:
            try:
                total += os.path.getsize(os.path.join(_d, fn))
            except OSError:
                pass
    return total


def rotate(store, settings, c=None):
    c = c or db(store)
    g = settings.get('gfs') or {}
    rows = [dict(zip(COLS, r)) for r in c.execute('SELECT %s FROM snapshots ORDER BY stamp DESC' % ','.join(COLS))]
    keep = {}
    seen = {'day': set(), 'week': set(), 'month': set()}
    for i, s in enumerate(rows):
        d, w, m = s['stamp'][:8], _iso_week(s['stamp']), s['stamp'][:6]
        tier = 'recent' if i < int(g.get('recent') or 10) else None
        if d not in seen['day'] and len(seen['day']) < int(g.get('daily') or 14):
            seen['day'].add(d); tier = tier or 'daily'
        if w not in seen['week'] and len(seen['week']) < int(g.get('weekly') or 8):
            seen['week'].add(w); tier = tier or 'weekly'
        if m not in seen['month'] and len(seen['month']) < int(g.get('monthly') or 6):
            seen['month'].add(m); tier = tier or 'monthly'
        if tier:
            keep[s['id']] = tier
        else:
            for e in json.load(open(s['manifest'], 'r', encoding='utf-8'))['entries']:
                c.execute('UPDATE blobs SET refcount=refcount-1 WHERE sha=? AND refcount>0', (e['sha'],))
            try:
                os.remove(s['manifest'])
            except OSError:
                pass
            c.execute('DELETE FROM snapshots WHERE id=?', (s['id'],))
    for sid, tier in keep.items():
        c.execute('UPDATE snapshots SET tier=? WHERE id=?', (tier, sid))
    c.commit()
    return len(rows) - len(keep)


def _iso_week(stamp):
    return stamp[:4] + '-W%02d' % int(stamp[4:6])


def gc(store, dry=True, c=None):
    c = c or db(store)
    rows = list(c.execute('SELECT sha FROM blobs WHERE refcount<=0'))
    freed = 0
    for (sha,) in rows:
        cp = blob_path(store, sha)
        try:
            freed += os.path.getsize(cp)
        except OSError:
            pass
        if not dry:
            try:
                os.remove(cp)
            except OSError:
                pass
            c.execute('DELETE FROM blobs WHERE sha=?', (sha,))
            c.commit()
    return {'blobs': len(rows), 'mb': round(freed / 1048576.0, 1), 'dry': dry}


def verify(store, c=None):
    c = c or db(store)
    ok, bad, missing = 0, 0, 0
    for sha, comp in c.execute('SELECT sha, comp FROM blobs'):
        cp = blob_path(store, sha)
        if not os.path.exists(cp):
            missing += 1
            continue
        with open(cp, 'rb') as f:
            data = f.read()
        if comp:
            try:
                data = zlib.decompress(data)
            except zlib.error:
                bad += 1
                continue
        if hashlib.sha256(data).hexdigest() == sha:
            ok += 1
        else:
            bad += 1
    return {'checked': ok + bad + missing, 'ok': ok, 'bad': bad, 'missing': missing}


def restore(store, stamp, settings=None, to=None):
    settings = settings or load_settings()
    store = store or settings['store_root']
    c = db(store)
    stamp = stamp or (list_snapshots(store, c) or [{}])[0].get('stamp')
    row = c.execute('SELECT manifest FROM snapshots WHERE stamp=?', (stamp,)).fetchone()
    if not row:
        raise RuntimeError('snapshot not found: ' + stamp)
    manifest = json.load(open(row[0], 'r', encoding='utf-8'))
    out = to or os.path.join(settings['restore_root'], stamp)
    root = os.path.abspath(settings['restore_root'])
    if not os.path.abspath(out).startswith(root):
        raise RuntimeError('restore only under restore_root: ' + root)
    os.makedirs(out, exist_ok=True)
    n = 0
    for e in manifest['entries']:
        cp = blob_path(store, e['sha'])
        comp = c.execute('SELECT comp FROM blobs WHERE sha=?', (e['sha'],)).fetchone()[0]
        with open(cp, 'rb') as f:
            data = f.read()
        if comp:
            data = zlib.decompress(data)
        dest = os.path.join(out, e['rel'])
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with open(dest, 'wb') as f:
            f.write(data)
        n += 1
    c.close()
    return {'out': out, 'files': n}


def export(store, stamp, settings=None, out_dir=None):
    import zipfile
    settings = settings or load_settings()
    store = store or settings['store_root']
    c = db(store)
    stamp = stamp or (list_snapshots(store, c) or [{}])[0].get('stamp')
    row = c.execute('SELECT manifest FROM snapshots WHERE stamp=?', (stamp,)).fetchone()
    if not row:
        raise RuntimeError('snapshot not found: ' + stamp)
    manifest = json.load(open(row[0], 'r', encoding='utf-8'))
    od = out_dir or os.path.join(settings['restore_root'], stamp + '_export')
    os.makedirs(od, exist_ok=True)
    zp = os.path.join(od, stamp + '.zip')
    with zipfile.ZipFile(zp, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('manifest.json', json.dumps(manifest, ensure_ascii=False, indent=1))
        for e in manifest['entries']:
            cp = blob_path(store, e['sha'])
            if not os.path.exists(cp):
                continue
            comp = c.execute('SELECT comp FROM blobs WHERE sha=?', (e['sha'],)).fetchone()[0]
            with open(cp, 'rb') as f:
                data = f.read()
            if comp:
                data = zlib.decompress(data)
            z.writestr(e['rel'], data)
    c.close()
    return {'zip': zp, 'bytes': os.path.getsize(zp), 'files': len(manifest['entries'])}


def list_snapshots(store, c=None):
    c = c or db(store)
    return [dict(zip(COLS, r)) for r in c.execute('SELECT %s FROM snapshots ORDER BY stamp DESC' % ','.join(COLS))]


def verify_manifest(store, stamp, c=None):
    """Сверка хэша манифеста с его содержимым (без поля manifest_sha256)."""
    c = c or db(store)
    row = c.execute('SELECT manifest FROM snapshots WHERE stamp=?', (stamp,)).fetchone()
    if not row:
        return {'ok': False, 'why': 'snapshot not found'}
    m = json.load(open(row[0], 'r', encoding='utf-8'))
    saved = m.get('manifest_sha256')
    body = {k: v for k, v in m.items() if k != 'manifest_sha256'}
    raw = json.dumps(body, ensure_ascii=False, sort_keys=True)
    return {'ok': hashlib.sha256(raw.encode('utf-8')).hexdigest() == saved, 'stamp': stamp,
          'entries': len(m['entries'])}
