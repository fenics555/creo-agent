# -*- coding: utf-8 -*-
"""hub_daily.py — тихий ежедневный снимок (планировщик дома: night_tasks -> archive).

Без окна: только лог. Профили code + settings, один лок, один лог, одни настройки.
Выход: 0 — оба снимка созданы, 1 — была ошибка.
"""
import hub_lib as H


def main():
    s = H.load_settings()
    rows = []
    for profile in ('code', 'settings'):
        try:
            r = H.run(profile, s, quiet=True)
            rows.append('%s %s files=%d logical=%sMB new=%sMB' %
                        (r['profile'], r['stamp'], r['files'], r['logical_mb'], r['new_mb']))
        except Exception as e:
            rows.append('%s ERROR %s' % (profile, e))
    H.log_line('daily ' + ' | '.join(rows), s)
    return 0 if 'ERROR' not in ' '.join(rows) else 1


if __name__ == '__main__':
    raise SystemExit(main())
