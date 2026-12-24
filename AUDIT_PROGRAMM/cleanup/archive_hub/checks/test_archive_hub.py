# -*- coding: utf-8 -*-
"""checks/test_archive_hub.py — автотесты ядра на изолированной копии (урна + PROBA).

Ничего реального не трогает: тестовый store и тестовая restore-папка.
"""
import hashlib
import json
import os
import shutil
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import hub_lib as H

TEST_STORE = r'D:\AI\tmp\log\urn\kilo\hub_test\store'
TEST_SRC = r'D:\AI\tmp\log\urn\kilo\hub_test\src'
TEST_RESTORE = r'D:\AI\PROBA\hub_test_restore'

S = {
    'settings_version': 1,
    'store_root': TEST_STORE,
    'restore_root': TEST_RESTORE,
    'log_dir': r'D:\AI\tmp\log\urn\kilo\hub_test\log',
    'compress_level': 6,
    'max_file_mb': 5,
    'gfs': {'recent': 4, 'daily': 14, 'weekly': 8, 'monthly': 6},
    'exclude': ['*.exe'],
    'profiles': {'folder': {'roots': [TEST_SRC], 'only_ext': ['.txt', '.py'], 'max_file_mb': 5}},
}

results = []


def check(name, ok, extra=''):
    results.append('%s %s %s' % ('PASS' if ok else 'FAIL', name, extra))
    return ok


def main():
    shutil.rmtree(TEST_STORE, ignore_errors=True)
    shutil.rmtree(TEST_SRC, ignore_errors=True)
    shutil.rmtree(TEST_RESTORE, ignore_errors=True)
    os.makedirs(TEST_SRC, exist_ok=True)
    os.makedirs(os.path.join(TEST_SRC, 'sub'), exist_ok=True)
    a = b'alpha content for hash test\n' * 200
    open(os.path.join(TEST_SRC, 'a.txt'), 'wb').write(a)
    open(os.path.join(TEST_SRC, 'sub', 'b.txt'), 'wb').write(a)          # дедуп: тот же контент
    open(os.path.join(TEST_SRC, 'c.py'), 'wb').write(b'print(1)\n')
    open(os.path.join(TEST_SRC, 'skipme.exe'), 'wb').write(b'MZ\x00\x00')  # исключение

    r1 = H.run('folder', S, store=TEST_STORE, quiet=True)
    check('run1 dedup', r1['files'] == 3 and r1['new_blobs'] == 2,
          'files=%d new=%d' % (r1['files'], r1['new_blobs']))
    r2 = H.run('folder', S, store=TEST_STORE, quiet=True)
    check('run2 incremental', r2['new_blobs'] == 0, 'new=%d' % r2['new_blobs'])

    v = H.verify(TEST_STORE)
    check('verify blobs', v['bad'] == 0 and v['missing'] == 0 and v['ok'] == 2, str(v))
    check('verify manifest', H.verify_manifest(TEST_STORE, r1['stamp'])['ok'], r1['stamp'])

    rr = H.restore(TEST_STORE, r1['stamp'], S)
    ok_restore = True
    for e in json.load(open(H.list_snapshots(TEST_STORE)[0]['manifest'], 'r', encoding='utf-8'))['entries']:
        src = os.path.join(TEST_SRC, e['rel'])
        dst = os.path.join(rr['out'], e['rel'])
        if hashlib.sha256(open(dst, 'rb').read()).hexdigest() != e['sha']:
            ok_restore = False
    check('restore to isolated', ok_restore and rr['out'].startswith(TEST_RESTORE), rr['out'])

    ex = H.export(TEST_STORE, r1['stamp'], S)
    zf = zipfile.ZipFile(ex['zip'])
    check('export zip', 'manifest.json' in zf.namelist() and len(zf.namelist()) >= 4, ex['zip'])

    try:
        H.restore(TEST_STORE, r1['stamp'], S, to=r'D:\AI\PROBA\not_allowed')
        check('restore guard', False, 'wrote outside restore_root')
    except RuntimeError:
        check('restore guard', True)

    r3 = H.run('folder', S, store=TEST_STORE, quiet=True)
    g1 = H.gc(TEST_STORE, dry=True)
    check('snapshots kept', len(H.list_snapshots(TEST_STORE)) == 3, 'n=%d' % len(H.list_snapshots(TEST_STORE)))
    check('gc dry default', g1['dry'] is True, str(g1))

    S2 = dict(S)
    S2['gfs'] = {'recent': 1, 'daily': 14, 'weekly': 8, 'monthly': 6}
    r4 = H.run('folder', S2, store=TEST_STORE, quiet=True)
    snaps = H.list_snapshots(TEST_STORE)
    g2 = H.gc(TEST_STORE, dry=True)
    alive = all(os.path.exists(H.blob_path(TEST_STORE, e['sha']))
                for e in json.load(open(snaps[0]['manifest'], 'r', encoding='utf-8'))['entries'])
    check('gfs rotate to 1', len(snaps) == 1 and r4['gfs_removed'] == 3, 'removed=%d' % r4['gfs_removed'])
    check('gc dry no delete', g2['dry'] and alive, 'refcount0=%d' % g2['blobs'])

    uniq_data = b'unique bytes ' * 500
    uniq_sha = hashlib.sha256(uniq_data).hexdigest()
    open(os.path.join(TEST_SRC, 'uniq.txt'), 'wb').write(uniq_data)
    r5 = H.run('folder', S2, store=TEST_STORE, quiet=True)
    os.remove(os.path.join(TEST_SRC, 'uniq.txt'))
    r6 = H.run('folder', S2, store=TEST_STORE, quiet=True)
    g3 = H.gc(TEST_STORE, dry=True)
    check('gc sees refcount0', g3['blobs'] >= 1 and os.path.exists(H.blob_path(TEST_STORE, uniq_sha)), str(g3))
    g4 = H.gc(TEST_STORE, dry=False)
    check('gc deletes refcount0', not os.path.exists(H.blob_path(TEST_STORE, uniq_sha)), str(g4))

    for line in results:
        print(line)
    return 0 if all(r.startswith('PASS') for r in results) else 1


if __name__ == '__main__':
    raise SystemExit(main())
