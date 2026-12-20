# -*- coding: utf-8 -*-
"""archive_hub — CLI (рука 2) V1: run / list / verify / restore / export / gc.

Вывод в окно — короткая сводка (<= 15 строк); полный журнал — log_dir.
"""
import argparse
import hub_lib as H

V = 'V1'


def main(argv=None):
    s = H.load_settings()
    ap = argparse.ArgumentParser(prog='archive_hub ' + V)
    sub = ap.add_subparsers(dest='cmd')
    p = sub.add_parser('run')
    p.add_argument('--profile', default='code')
    p.add_argument('--root')
    p.add_argument('--store')
    for name in ('list', 'verify', 'restore', 'export', 'gc'):
        q = sub.add_parser(name)
        q.add_argument('--store')
        q.add_argument('--stamp')
        if name == 'restore':
            q.add_argument('--to')
        if name == 'export':
            q.add_argument('--out')
        if name == 'gc':
            q.add_argument('--do', action='store_true')
    a = ap.parse_args(argv)
    if not a.cmd:
        ap.print_help()
        return 0
    store = a.store or s['store_root']
    if a.cmd == 'run':
        r = H.run(a.profile, s, root=a.root, store=store)
        print('run profile=%s stamp=%s' % (r['profile'], r['stamp']))
        print('files=%d logical=%sMB new_blobs=%d new=%sMB' %
              (r['files'], r['logical_mb'], r['new_blobs'], r['new_mb']))
        print('store_total=%sMB gfs_removed=%d gc_refcount0=%d (%sMB, dry)' %
              (r['store_mb'], r['gfs_removed'], r['gc_dry']['blobs'], r['gc_dry']['mb']))
    elif a.cmd == 'list':
        for r in H.list_snapshots(store, None):
            print('%s %s files=%d logical=%sMB new=%sMB tier=%s' %
                  (r['stamp'], r['profile'], r['files'],
                   round(r['logical'] / 1048576.0, 1), round(r['new_bytes'] / 1048576.0, 1), r['tier']))
    elif a.cmd == 'verify':
        v = H.verify(store)
        print('verify blobs: checked=%d ok=%d bad=%d missing=%d' % (v['checked'], v['ok'], v['bad'], v['missing']))
        if a.stamp:
            m = H.verify_manifest(store, a.stamp)
            print('manifest %s: %s entries=%d' % (m.get('stamp', a.stamp), 'OK' if m['ok'] else 'BAD', m.get('entries', 0)))
    elif a.cmd == 'restore':
        stamp = a.stamp or (H.list_snapshots(store) or [{}])[0].get('stamp')
        r = H.restore(store, stamp, s, to=a.to)
        print('restore files=%d -> %s' % (r['files'], r['out']))
    elif a.cmd == 'export':
        stamp = a.stamp or (H.list_snapshots(store) or [{}])[0].get('stamp')
        r = H.export(store, stamp, s, out_dir=a.out)
        print('export zip=%s bytes=%d files=%d' % (r['zip'], r['bytes'], r['files']))
    elif a.cmd == 'gc':
        g = H.gc(store, dry=not a.do)
        print('gc refcount0 blobs=%d (%sMB) mode=%s' % (g['blobs'], g['mb'], 'dry' if g['dry'] else 'DO'))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
