# -*- coding: utf-8 -*-
"""archive_hub — веб-пульт (рука 3) V1. Порт из настроек; одна библиотека, один лог.

Кнопка «Создать архив сейчас», таблица точек восстановления, проверка целостности,
восстановление в изолированную папку. Read-only к транспорту не применяется: run/restore
выполняют команду СВОИМ методом библиотеки.
"""
import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer

import hub_lib as H

V = 'V1'

PAGE = """<!doctype html><html lang="ru"><head><meta charset="utf-8">
<title>archive_hub V1</title><style>
body{font-family:system-ui;margin:18px;background:#111;color:#eee}
button{padding:6px 12px;margin:4px 8px 4px 0;background:#2b6;background:#2b6;color:#fff;border:0}
table{border-collapse:collapse;margin-top:12px}td,th{padding:4px 8px;border-bottom:1px solid #333;text-align:left}
input,select{padding:5px}#msg{margin-top:10px;color:#8fc}</style></head><body>
<h3>archive_hub V1 — умный архив дома</h3>
<div>профиль <select id="profile"><option>code</option><option>settings</option><option>folder</option></select>
корень (для folder) <input id="root" size="34">
<button onclick="run()">Создать архив сейчас</button>
<button onclick="call('verify')">Проверить целостность</button>
<button onclick="call('restore')">Восстановить в PROBA</button>
<button onclick="call('export')">Экспорт zip</button>
<button onclick="call('gc')">GC (dry-run)</button>
<button onclick="readme()">README</button></div>
<div id="msg"></div><table id="t"></table>
<script>
async function api(path, body){
  const r = await fetch(path, body ? {method:'POST', body:JSON.stringify(body)} : undefined);
  return r.json();
}
async function show(){
  const rows = await api('/api/snapshots');
  let h = '<tr><th>снимок</th><th>профиль</th><th>файлов</th><th>логический</th><th>хранится (новая часть)</th><th>слой GFS</th></tr>';
  for (const s of rows) h += '<tr><td>' + s.stamp + '</td><td>' + s.profile + '</td><td>' + s.files +
    '</td><td>' + (s.logical/1048576).toFixed(1) + ' MB</td><td>' + (s.new_bytes/1048576).toFixed(1) + ' MB</td><td>' + s.tier + '</td></tr>';
  document.getElementById('t').innerHTML = h;
  const st = await api('/api/status');
  document.getElementById('msg').textContent = 'уникальных blob: ' + st.blobs + ' · хранилище ' + st.store_mb + ' MB · ' + st.pult;
}
async function run(){ const r = await api('/api/run', {profile: document.getElementById('profile').value, root: document.getElementById('root').value}); document.getElementById('msg').textContent = 'создан: ' + r.stamp + ' (новая часть ' + r.new_mb + ' MB)'; show(); }
async function call(a){ const r = await api('/api/' + a); document.getElementById('msg').textContent = JSON.stringify(r); }
async function readme(){ const r = await fetch('/api/readme'); document.getElementById('msg').textContent = await r.text(); }
show();
</script></body></html>"""


def stats():
    s = H.load_settings()
    c = H.db(s['store_root'])
    blobs = c.execute('SELECT COUNT(*) FROM blobs').fetchone()[0]
    snaps = c.execute('SELECT COUNT(*) FROM snapshots').fetchone()[0]
    logical = c.execute('SELECT COALESCE(SUM(logical),0) FROM snapshots').fetchone()[0]
    return {'blobs': blobs, 'snapshots': snaps,
            'store_mb': round(H.store_bytes(s['store_root']) / 1048576.0, 1),
            'logical_mb': round(logical / 1048576.0, 1),
            'gfs': s.get('gfs'), 'pult': 'V1', 'port': s.get('pult_port')}


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype='application/json; charset=utf-8'):
        data = body.encode('utf-8') if isinstance(body, str) else json.dumps(body, ensure_ascii=False).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = self.path.split('?')[0]
        if path in ('/', '/index.html'):
            self._send(200, PAGE, 'text/html; charset=utf-8')
        elif path == '/api/readme':
            self._send(200, open(os.path.join(H.HERE, 'README.md'), encoding='utf-8').read(), 'text/plain; charset=utf-8')
        elif path == '/api/snapshots':
            self._send(200, H.list_snapshots(H.load_settings()['store_root']))
        elif path == '/api/status':
            self._send(200, stats())
        else:
            self._send(404, {'error': 'not found'})

    def do_POST(self):
        n = int(self.headers.get('Content-Length') or 0)
        body = json.loads(self.rfile.read(n).decode('utf-8') or '{}') if n else {}
        s = H.load_settings()
        path = self.path.split('?')[0]
        try:
            if path == '/api/run':
                self._send(200, H.run(body.get('profile') or 'code', s, root=body.get('root') or None))
            elif path == '/api/verify':
                self._send(200, H.verify(s['store_root']))
            elif path == '/api/restore':
                self._send(200, H.restore(s['store_root'], body.get('stamp'), s))
            elif path == '/api/export':
                self._send(200, H.export(s['store_root'], body.get('stamp'), s))
            elif path == '/api/gc':
                self._send(200, H.gc(s['store_root'], dry=not body.get('do')))
            else:
                self._send(404, {'error': 'not found'})
        except Exception as e:
            self._send(500, {'error': str(e)})

    def log_message(self, fmt, *a):
        H.log_line('pult ' + (fmt % a), H.load_settings())


def main():
    s = H.load_settings()
    port = int(s.get('pult_port') or 11530)
    print('archive_hub pult V1 http://127.0.0.1:%d' % port)
    HTTPServer(('127.0.0.1', port), Handler).serve_forever()


if __name__ == '__main__':
    main()
