/* PLM Navigator P0 — vanilla JS, no external libraries. */
(function () {
  'use strict';
  var TK = localStorage.getItem('agent_token') || '';
  var $ = function (id) { return document.getElementById(id); };
  var S = { mode: 'tops', selected: null, roots: [], items: [], filters: {} };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c];
    });
  }
  function toast(t) {
    var el = $('toast'); el.textContent = t; el.classList.add('show');
    setTimeout(function () { el.classList.remove('show'); }, 2600);
  }
  function authneeded() {
    $('authmsg').classList.remove('hidden');
  }
  function api(path, opts) {
    opts = opts || {};
    var h = { 'X-Token': TK };
    var init = { method: opts.method || 'GET', headers: h };
    if (opts.body !== undefined) {
      h['Content-Type'] = 'application/json';
      init.body = JSON.stringify(opts.body);
    }
    return fetch(path, init).then(function (r) {
      if (r.status === 401) { authneeded(); throw new Error('нужен вход'); }
      return r.json().then(function (d) {
        if (!r.ok || (d && d.ok === false)) throw new Error((d && d.error) || ('HTTP ' + r.status));
        return d;
      });
    });
  }

  function channels() {
    return Array.prototype.slice.call(document.querySelectorAll('.ch:checked')).map(function (x) { return x.value; });
  }
  function kinds() {
    return Array.prototype.slice.call(document.querySelectorAll('.kd:checked')).map(function (x) { return x.value; });
  }
  function filters(extra) {
    var f = {
      depth: parseInt($('f-depth').value || '3', 10),
      sort: $('f-sort').value,
      hide_service: $('f-hide_service').checked ? 1 : 0,
      hide_mentions: $('f-hide_mentions').checked ? 1 : 0,
      hide_built: $('f-hide_built').checked ? 1 : 0,
      hide_fasteners: $('f-hide_fasteners').checked ? 1 : 0,
      hide_singles: $('f-hide_singles').checked ? 1 : 0,
      hide_duplicates: $('f-hide_duplicates').checked ? 1 : 0,
      channels: channels().join(','),
      kinds: kinds().join(',')
    };
    if (extra) Object.keys(extra).forEach(function (k) { f[k] = extra[k]; });
    S.filters = f;
    return f;
  }
  function qs(obj) {
    return Object.keys(obj).filter(function (k) { return obj[k] !== '' && obj[k] != null; })
      .map(function (k) { return encodeURIComponent(k) + '=' + encodeURIComponent(obj[k]); }).join('&');
  }
  function crumb(t) { $('crumb').textContent = t; }
  function setState(t) { $('state').innerHTML = t; }

  function preview(model, img) {
    if (!img || img.dataset.loaded || !model) return;
    img.dataset.loaded = '1';
    fetch('/api/plm/preview/' + encodeURIComponent(model), { headers: { 'X-Token': TK } })
      .then(function (r) { if (!r.ok) throw new Error('404'); return r.blob(); })
      .then(function (b) { img.src = URL.createObjectURL(b); img.onload = function () { URL.revokeObjectURL(img.src); }; })
      .catch(function () { img.replaceWith(Object.assign(document.createElement('span'), { textContent: 'превью нет' })); });
  }
  function observePreviews(root) {
    var imgs = root.querySelectorAll('img[data-model]');
    if (!window.IntersectionObserver) { imgs.forEach(function (i) { preview(i.dataset.model, i); }); return; }
    var io = new IntersectionObserver(function (es) {
      es.forEach(function (e) { if (e.isIntersecting) { preview(e.target.dataset.model, e.target); io.unobserve(e.target); } });
    }, { rootMargin: '120px' });
    imgs.forEach(function (i) { io.observe(i); });
  }

  function cardItem(i) {
    var m = i.model || '';
    return '<div class="tcard" data-model="' + esc(m) + '">' +
      '<div class="thumb">' + (i.has_media ? '<img data-model="' + esc(m) + '" alt="превью ' + esc(m) + '">' : '<span>превью нет</span>') + '</div>' +
      '<div class="des">' + esc(i.designation || m) + '</div>' +
      '<div class="nm" title="' + esc(i.name) + '">' + esc(i.name || m) + '</div>' +
      '<div class="meta"><span class="badge">' + esc(i.kind || '—') + '</span>' +
      '<span class="badge">детей ' + (i.n_down || 0) + '</span>' +
      (i.rev ? '<span class="badge">рев ' + esc(i.rev) + '</span>' : '') +
      (i.has_drawing ? '<span class="badge ok">чертёж</span>' : '<span class="badge warn">нет чертежа</span>') +
      '</div></div>';
  }
  function wireCards(root) {
    root.querySelectorAll('.tcard').forEach(function (el) {
      el.addEventListener('click', function () { select(el.dataset.model); });
      el.addEventListener('dblclick', function () { select(el.dataset.model); setMode('tree'); });
    });
    observePreviews(root);
  }
  function showCards(items, note) {
    var c = $('content');
    if (!items || !items.length) { c.innerHTML = '<div class="empty">' + esc(note || 'Ничего не найдено') + '</div>'; return; }
    c.innerHTML = '<div class="cards">' + items.map(cardItem).join('') + '</div>';
    wireCards(c);
  }

  function select(model) {
    S.selected = model;
    api('/api/plm/node/' + encodeURIComponent(model)).then(function (d) {
      renderCard(d.item || {});
    }).catch(function (e) { toast('карточка: ' + e.message); });
    if (S.mode === 'tree') loadTree();
    if (S.mode === 'graph') loadGraph();
    if (S.mode === 'where') loadWhere();
    if (S.mode === 'bom') loadBom();
  }

  function renderCard(i) {
    var c = $('card'); c.classList.remove('empty');
    var m = i.model || '';
    c.innerHTML = '<h2>' + esc(i.designation || m) + '</h2>' +
      '<div class="sub mono">' + esc(m) + '</div>' +
      '<div class="preview" id="card-preview">' + (i.has_media ? '<img data-model="' + esc(m) + '" alt="превью">' : 'превью нет') + '</div>' +
      '<dl class="kv">' +
      '<dt>Наименование</dt><dd>' + esc(i.name || '—') + '</dd>' +
      '<dt>Тип / роль</dt><dd>' + esc(i.kind || '—') + ' · ' + esc(i.role || '—') + '</dd>' +
      '<dt>Ревизия</dt><dd>' + esc(i.rev || '—') + '</dd>' +
      '<dt>Материал</dt><dd>' + esc(i.material || '—') + '</dd>' +
      '<dt>Объём</dt><dd>' + esc(i.volume || 0) + '</dd>' +
      '<dt>Чертёж</dt><dd>' + (i.has_drawing ? esc(i.sheet_size || 'есть') : 'нет') + '</dd>' +
      '<dt>Папка</dt><dd class="mono" style="font-size:11px;word-break:break-all">' + esc(i.folder || i.path || '—') + '</dd>' +
      '</dl>' +
      '<div class="rel"><div class="relbox"><b>' + (i.n_down || 0) + '</b><span>детей вниз</span></div>' +
      '<div class="relbox"><b>' + (i.n_up || 0) + '</b><span>родителей вверх</span></div></div>' +
      '<div class="btnrow"><button class="btn primary" id="c-tree">Дерево вниз</button>' +
      '<button class="btn" id="c-where">Где применяется</button>' +
      '<button class="btn" id="c-bom">Сводный BOM</button>' +
      '<button class="btn" id="c-chat">В чат Агенту</button></div>';
    observePreviews(c);
    $('c-tree').onclick = function () { setMode('tree'); };
    $('c-where').onclick = function () { setMode('where'); };
    $('c-bom').onclick = function () { setMode('bom'); };
    $('c-chat').onclick = function () {
      var text = 'PLM: ' + (i.designation || m) + ' — ' + (i.name || '') +
        ' (модель ' + m + ', рев ' + (i.rev || '—') + ', материал ' + (i.material || '—') +
        ', детей ' + (i.n_down || 0) + ', родителей ' + (i.n_up || 0) + ')';
      if (navigator.clipboard) navigator.clipboard.writeText(text).then(function () { toast('скопировано для чата'); });
      else { toast(text); }
    };
  }

  function loadTops() {
    crumb('Топ-сборки · локальная база PLM');
    var f = filters({ limit: 60 });
    api('/api/plm/tops?' + qs(f)).then(function (d) {
      S.roots = d.items || [];
      showCards(d.items, 'Верхних сборок нет: локальная база пуста или фильтры слишком строгие');
      setState('топов: <b>' + (d.total || 0) + '</b> · показано ' + (d.shown || 0));
    }).catch(function (e) { $('content').innerHTML = '<div class="empty">' + esc(e.message) + '</div>'; });
  }

  function loadSearch(q) {
    if (!q) return;
    crumb('Поиск: ' + q);
    api('/api/plm/search?q=' + encodeURIComponent(q) + '&limit=60').then(function (d) {
      showCards(d.items, 'Ничего не найдено');
      setState('найдено: <b>' + (d.total || 0) + '</b>');
    }).catch(function (e) { $('content').innerHTML = '<div class="empty">' + esc(e.message) + '</div>'; });
  }

  function loadTree() {
    var model = S.selected || (S.roots[0] && S.roots[0].model);
    if (!model) { $('content').innerHTML = '<div class="empty">Сначала выберите верхнюю сборку</div>'; return; }
    S.selected = model;
    crumb('Дерево · ' + model);
    var f = filters({ model: model, direction: 'down' });
    api('/api/plm/children?' + qs(f)).then(function (d) {
      renderTree(d, model);
    }).catch(function (e) { $('content').innerHTML = '<div class="empty">' + esc(e.message) + '</div>'; });
  }
  function renderTree(d, rootModel) {
    var nodes = {}; (d.items || []).forEach(function (n) { nodes[n.model.toUpperCase()] = n; });
    var adj = {};
    (d.edges || []).forEach(function (e) {
      var a = (e.from || '').toUpperCase(), b = (e.to || '').toUpperCase();
      if (!a || !b) return;
      (adj[a] = adj[a] || []).push({ key: b, e: e });
    });
    var html = [];
    function walk(key, level, seen) {
      if (level > 6 || seen.indexOf(key) >= 0) return;
      seen = seen.concat([key]);
      var n = nodes[key] || { model: key, designation: '', name: '', kind: '', n_down: 0, n_up: 0 };
      var kids = (adj[key] || []).filter(function (x) { return !seen.includes(x.key); });
      html.push('<div class="tnode' + (key === rootModel.toUpperCase() ? ' sel' : '') + '" data-model="' + esc(n.model) + '" style="margin-left:' + (level * 18) + 'px">' +
        '<span class="tw">' + (kids.length ? '▸' : '·') + '</span>' +
        '<span class="tv">' + esc(n.designation || n.model) + '</span>' +
        '<span class="tm">' + esc((n.name || '').slice(0, 60)) + '</span>' +
        '<span class="badge">' + esc(n.kind || '') + '</span>' +
        '<span class="badge">×' + (kids.length || 0) + '</span></div>');
      kids.forEach(function (x) { walk(x.key, level + 1, seen); });
    }
    walk(rootModel.toUpperCase(), 0, []);
    var c = $('content');
    c.innerHTML = '<div class="tree">' + (html.join('') || '<div class="empty">Состав пуст</div>') + '</div>';
    c.querySelectorAll('.tnode').forEach(function (el) {
      el.onclick = function () { select(el.dataset.model); };
    });
  }

  function loadWhere() {
    var model = S.selected || (S.roots[0] && S.roots[0].model);
    if (!model) { $('content').innerHTML = '<div class="empty">Выберите объект</div>'; return; }
    crumb('Где применяется · ' + model);
    var f = filters({ model: model, direction: 'up' });
    api('/api/plm/parents?' + qs(f)).then(function (d) {
      var items = d.items || [];
      if (!items.length) { $('content').innerHTML = '<div class="empty">Вверх связей нет</div>'; return; }
      $('content').innerHTML = '<div class="tree">' + items.map(function (n) {
        return '<div class="tnode" data-model="' + esc(n.model) + '"><span class="tw">↑</span>' +
          '<span class="tv">' + esc(n.designation || n.model) + '</span>' +
          '<span class="tm">' + esc(n.name || '') + '</span><span class="badge">' + esc(n.kind || '') + '</span></div>';
      }).join('') + '</div>';
      $('content').querySelectorAll('.tnode').forEach(function (el) { el.onclick = function () { select(el.dataset.model); }; });
      setState('родителей: <b>' + items.length + '</b>');
    }).catch(function (e) { $('content').innerHTML = '<div class="empty">' + esc(e.message) + '</div>'; });
  }

  function loadBom() {
    var model = S.selected || (S.roots[0] && S.roots[0].model);
    if (!model) { $('content').innerHTML = '<div class="empty">Выберите верхнюю сборку</div>'; return; }
    S.selected = model;
    crumb('Сводный BOM · ' + model);
    var f = filters({ model: model, depth: parseInt($('f-depth').value, 10) });
    api('/api/plm/bom/consolidated?' + qs(f)).then(function (d) {
      if (!d.items || !d.items.length) { $('content').innerHTML = '<div class="empty">Состав пуст</div>'; return; }
      var rows = d.items.map(function (i) {
        return '<tr><td>' + esc(i.designation || i.model) + '</td><td>' + esc(i.name || '') + '</td>' +
          '<td>' + esc(i.rev || '') + '</td><td>' + esc(i.material || '') + '</td>' +
          '<td>' + (i.qty || 0) + '</td><td>' + (i.lvl || 0) + '</td><td>' + esc(i.kind || '') + '</td></tr>';
      }).join('');
      $('content').innerHTML = '<div class="btnrow" style="margin:0 0 10px"><button class="btn primary" id="bom-csv">Экспорт CSV</button>' +
        '<button class="btn" id="bom-html">Экспорт HTML</button><span class="badge">позиций ' + d.total + ' · qty ' + d.qty_sum + '</span></div>' +
        '<div class="tablewrap"><table><thead><tr><th>Обозначение</th><th>Наименование</th><th>Рев</th><th>Материал</th><th>Кол-во</th><th>Ур.</th><th>Тип</th></tr></thead><tbody>' + rows + '</tbody></table></div>';
      $('bom-csv').onclick = function () { downloadBom(model, 'csv'); };
      $('bom-html').onclick = function () { downloadBom(model, 'html'); };
      setState('BOM: <b>' + d.total + '</b> позиций');
    }).catch(function (e) { $('content').innerHTML = '<div class="empty">' + esc(e.message) + '</div>'; });
  }
  function downloadBom(model, fmt) {
    var f = filters({ model: model, depth: parseInt($('f-depth').value, 10), format: fmt });
    fetch('/api/plm/bom/consolidated?' + qs(f), { headers: { 'X-Token': TK } })
      .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.blob(); })
      .then(function (b) {
        var a = document.createElement('a');
        a.href = URL.createObjectURL(b);
        a.download = 'bom_' + model + '.' + (fmt === 'csv' ? 'csv' : 'html');
        document.body.appendChild(a); a.click(); a.remove();
        setTimeout(function () { URL.revokeObjectURL(a.href); }, 2000);
      }).catch(function (e) { toast('экспорт: ' + e.message); });
  }

  function loadGraph() {
    var model = S.selected || (S.roots[0] && S.roots[0].model);
    if (!model) { $('content').innerHTML = '<div class="empty">Выберите верхнюю сборку</div>'; return; }
    S.selected = model;
    crumb('Граф · ' + model);
    $('legend').classList.remove('hidden');
    $('legend').innerHTML = '<span><i style="border-color:#4da3ff"></i>structure</span>' +
      '<span><i style="border-color:#a78bfa"></i>inherit</span>' +
      '<span><i style="border-color:#d29922"></i>dwg</span>' +
      '<span><i style="border-color:#f0883e"></i>mfg</span>' +
      '<span><i style="border-color:#3fb950"></i>family</span>' +
      '<span><i style="border-color:#6e7681;border-top-style:dashed"></i>built/прочее</span>';
    var f = filters({ model: model, direction: 'down' });
    api('/api/plm/children?' + qs(f)).then(function (d) {
      renderGraph(d, model);
    }).catch(function (e) { $('content').innerHTML = '<div class="empty">' + esc(e.message) + '</div>'; });
  }
  function renderGraph(d, rootModel) {
    var nodes = {}; (d.items || []).forEach(function (n) { nodes[n.model.toUpperCase()] = n; });
    var rk = rootModel.toUpperCase();
    if (!nodes[rk]) nodes[rk] = { model: rootModel, designation: rootModel, name: '', kind: 'ASM', n_down: (d.edges || []).length, n_up: 0, has_media: false };
    var edges = d.edges || [];
    var levels = {}; levels[rootModel.toUpperCase()] = 0;
    var adj = {};
    edges.forEach(function (e) {
      var a = (e.from || '').toUpperCase(), b = (e.to || '').toUpperCase();
      if (!a || !b) return;
      (adj[a] = adj[a] || []).push({ b: b, e: e });
    });
    var q = [rootModel.toUpperCase()], seen = {};
    while (q.length) {
      var cur = q.shift(); if (seen[cur]) continue; seen[cur] = 1;
      (adj[cur] || []).forEach(function (x) { if (!(x.b in levels)) levels[x.b] = (levels[cur] || 0) + 1; q.push(x.b); });
    }
    var byLevel = {};
    Object.keys(nodes).forEach(function (k) { var l = levels[k] || 0; (byLevel[l] = byLevel[l] || []).push(k); });
    var W = 1200, H = Math.max(460, (Object.keys(nodes).length > 12 ? 700 : 500));
    var pos = {};
    Object.keys(byLevel).forEach(function (l) {
      byLevel[l].forEach(function (k, i) {
        pos[k] = { x: 90 + (+l * 210), y: 60 + i * 54 };
      });
    });
    var svg = '<svg class="graph" viewBox="0 0 ' + W + ' ' + H + '" preserveAspectRatio="xMidYMin meet">' +
      '<defs><marker id="ar" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="#6e7681"/></marker></defs>';
    edges.forEach(function (e) {
      var a = pos[(e.from || '').toUpperCase()], b = pos[(e.to || '').toUpperCase()];
      if (!a || !b) return;
      var col = e.channel === 'inherit' || e.kind === 'inherit' ? '#a78bfa' :
        e.channel === 'dwg' ? '#d29922' : e.channel === 'mfg' ? '#f0883e' :
        e.kind === 'variant' ? '#3fb950' : e.origin === 'built' ? '#6e7681' : '#4da3ff';
      var dash = e.origin === 'built' ? ' stroke-dasharray="4 3"' : '';
      svg += '<line x1="' + a.x + '" y1="' + a.y + '" x2="' + b.x + '" y2="' + b.y + '" stroke="' + col + '" stroke-width="' + Math.min(4, 1 + Math.log((e.qty || 1) + 1)) + '"' + dash + ' marker-end="url(#ar)" opacity=".85"/>';
    });
    Object.keys(nodes).forEach(function (k) {
      var n = nodes[k], p = pos[k] || { x: 80, y: 60 };
      svg += '<g><rect x="' + (p.x - 80) + '" y="' + (p.y - 18) + '" width="176" height="36" rx="7" fill="#1b2430" stroke="' + (k === rootModel.toUpperCase() ? '#4da3ff' : '#263041') + '"/>' +
        '<text x="' + (p.x - 72) + '" y="' + (p.y - 3) + '" fill="#e6edf3" font-size="11">' + esc((n.designation || n.model || '').slice(0, 26)) + '</text>' +
        '<text x="' + (p.x - 72) + '" y="' + (p.y + 10) + '" fill="#8b98a9" font-size="9.5">' + esc((n.kind || '') + ' · детей ' + (n.n_down || 0)) + '</text></g>';
    });
    svg += '</svg>';
    $('content').innerHTML = svg;
    $('content').querySelectorAll('text').forEach(function () { });
  }

  function loadAdmin() {
    crumb('Админ · локальная база PLM');
    api('/api/plm/scan/status').then(function (d) {
      var c = d.counts || {};
      $('content').innerHTML = '<div class="admin"><div class="panel"><h3>Состояние базы</h3>' +
        '<dl class="kv"><dt>База</dt><dd class="mono" style="font-size:11px">' + esc(d.db) + '</dd>' +
        '<dt>Файл</dt><dd>' + (d.db_exists ? 'есть' : 'нет') + ' · ' + (d.db_size || 0) + ' Б</dd>' +
        '<dt>Скан</dt><dd>' + (d.scan_running ? 'идёт' : 'свободен') + '</dd>' +
        '<dt>Worker</dt><dd>' + (d.worker_running ? 'идёт' : 'свободен') + '</dd>' +
        '<dt>Snapshots</dt><dd>' + (c.snapshots || 0) + '</dd>' +
        '<dt>Узлы / рёбра</dt><dd>' + (c.graph_nodes || 0) + ' / ' + (c.graph_edges || 0) + '</dd>' +
        '<dt>Media BLOB</dt><dd>' + (c.media_blob || 0) + '</dd></dl>' +
        '<div class="btnrow"><button class="btn" id="adm-diag">Диагностика worker</button>' +
        '<button class="btn" id="adm-worker">Worker (A1/A2/B, apply)</button>' +
        '<button class="btn" id="adm-scan">Скан локальной папки…</button></div>' +
        '<pre id="adm-out">—</pre></div>' +
        '<div class="panel"><h3>Правила безопасности</h3><p class="badge warn">Z:\\ и UNC запрещены</p>' +
        '<p style="color:var(--muted);font-size:12px">Чтение — mode=ro. Запись — только worker/scan с apply=true и только в локальную базу.</p>' +
        '<pre>' + esc(JSON.stringify(d.scan || {}, null, 2)) + '</pre></div></div>';
      $('adm-diag').onclick = function () {
        api('/api/plm/worker/diagnose').then(function (x) { $('adm-out').textContent = JSON.stringify(x.data, null, 2); })
          .catch(function (e) { $('adm-out').textContent = 'ошибка: ' + e.message; });
      };
      $('adm-worker').onclick = function () {
        if (!confirm('Запустить db_worker с apply=true на локальной базе?')) return;
        api('/api/plm/worker/run', { method: 'POST', body: { apply: true } })
          .then(function (x) { $('adm-out').textContent = x.msg || 'запущено'; })
          .catch(function (e) { $('adm-out').textContent = 'ошибка: ' + e.message; });
      };
      $('adm-scan').onclick = function () {
        var roots = prompt('Локальные корни D:\\... (через ;)', 'D:\\AI\\tools\\agent\\plm_reader\\db');
        if (!roots) return;
        api('/api/plm/scan/start', { method: 'POST', body: { apply: true, roots: roots.split(';') } })
          .then(function (x) { $('adm-out').textContent = x.msg || 'запущено'; })
          .catch(function (e) { $('adm-out').textContent = 'ошибка: ' + e.message; });
      };
    }).catch(function (e) { $('content').innerHTML = '<div class="empty">' + esc(e.message) + '</div>'; });
  }

  function setMode(m) {
    S.mode = m;
    document.querySelectorAll('.mode').forEach(function (b) { b.classList.toggle('active', b.dataset.mode === m); });
    $('legend').classList.add('hidden');
    if (m === 'tops') loadTops();
    else if (m === 'tree') loadTree();
    else if (m === 'graph') loadGraph();
    else if (m === 'bom') loadBom();
    else if (m === 'where') loadWhere();
    else if (m === 'admin') loadAdmin();
  }

  function preset(name) {
    if (name === 'composition') {
      setChecks({ db: true, inherit: false, mfg: false, dwg: false, family: false, mentions: false });
      setNoise({ service: true, mentions: true, built: true, fasteners: false, singles: false });
      $('f-depth').value = 3; setMode('tree');
    } else if (name === 'technology') {
      setChecks({ db: true, inherit: true, mfg: true, dwg: false, family: false, mentions: false });
      setNoise({ service: true, mentions: true, built: true, fasteners: false, singles: false });
      $('f-depth').value = 5; setMode('tree');
    } else if (name === 'where') {
      setChecks({ db: true, inherit: false, mfg: false, dwg: false, family: false, mentions: false });
      setNoise({ service: true, mentions: true, built: true, fasteners: false, singles: false });
      $('f-depth').value = 4; setMode('where');
    } else if (name === 'bom') {
      setChecks({ db: true, inherit: false, mfg: false, dwg: false, family: false, mentions: false });
      setNoise({ service: true, mentions: true, built: true, fasteners: false, singles: false });
      $('f-depth').value = 8; setMode('bom');
    } else if (name === 'noise') {
      setNoise({ service: true, mentions: true, built: true, fasteners: true, singles: true });
      $('f-hide_duplicates').checked = true;
      setMode(S.mode === 'admin' ? 'tops' : S.mode);
    }
    updateDepth();
  }
  function setChecks(map) {
    document.querySelectorAll('.ch').forEach(function (c) { c.checked = !!map[c.value]; });
    document.querySelectorAll('.kd').forEach(function (c) { c.checked = !!map[c.value]; });
    if (!document.querySelector('.kd:checked')) document.querySelectorAll('.kd').forEach(function (c) { c.checked = true; });
  }
  function setNoise(o) {
    $('f-hide_service').checked = !!o.service; $('f-hide_mentions').checked = !!o.mentions;
    $('f-hide_built').checked = !!o.built; $('f-hide_fasteners').checked = !!o.fasteners;
    $('f-hide_singles').checked = !!o.singles;
  }
  function updateDepth() { $('f-depth-v').textContent = $('f-depth').value; }
  function resetFilters() {
    setNoise({ service: true, mentions: true, built: true, fasteners: false, singles: false });
    $('f-hide_duplicates').checked = false;
    setChecks({ db: true, inherit: false, mfg: false, dwg: false, family: false, mentions: false });
    document.querySelectorAll('.kd').forEach(function (c) { c.checked = true; });
    $('f-depth').value = 3; updateDepth(); setMode(S.mode === 'admin' ? 'tops' : S.mode);
  }

  document.addEventListener('DOMContentLoaded', function () {
    if (!TK) { authneeded(); return; }
    document.querySelectorAll('.mode').forEach(function (b) {
      b.onclick = function () { setMode(b.dataset.mode); };
    });
    document.querySelectorAll('[data-preset]').forEach(function (b) {
      b.onclick = function () { preset(b.dataset.preset); };
    });
    $('filters-reset').onclick = resetFilters;
    $('f-depth').oninput = updateDepth;
    document.querySelectorAll('#filters input[type=checkbox], #f-sort').forEach(function (el) {
      el.addEventListener('change', function () {
        if (el.id === 'f-sort' && S.mode === 'tops') loadTops();
      });
    });
    var timer = null;
    $('search').addEventListener('input', function () {
      clearTimeout(timer);
      var q = this.value.trim();
      $('search-hint').style.display = q ? 'block' : 'none';
      $('search-hint').textContent = q ? 'ищу…' : '';
      timer = setTimeout(function () {
        if (q.length >= 2) loadSearch(q); else if (S.mode === 'tops') loadTops();
      }, 200);
    });
    updateDepth();
    api('/api/plm/scan/status').then(function (d) {
      setState('БД: <b>' + (d.db_exists ? 'локальная' : 'нет') + '</b> · узлов ' + ((d.counts || {}).graph_nodes || 0) +
        ' · media ' + ((d.counts || {}).media_blob || 0));
    }).catch(function () { setState('БД: проверка не удалась'); });
    setMode('tops');
  });
})();
