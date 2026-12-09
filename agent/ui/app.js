/* app.js — витрина АГЕНТ v16 (Этап 3): чат, живой мост к роутеру (через /api/omni/router), реестр
   подпрограмм, инспектор БД (графики), логи/отчёты/диагностика. Единый стиль llm_router. */
window.__AGENT_UI = 1;
(function uiVersionGuard() {
  try {
    var meta = document.querySelector('meta[name="ui-ver"]');
    var ver = meta ? meta.getAttribute('content') : '0';
    var seen = localStorage.getItem('ui_ver');
    localStorage.setItem('ui_ver', ver);
    if (seen && seen !== ver) {
      var be = document.getElementById('boot-error');
      if (be) {
        be.style.display = 'block';
        be.textContent = 'Витрина обновлена (версия ' + ver + '). Нажмите Ctrl+F5, чтобы увидеть новую.';
        setTimeout(function () { be.style.display = 'none'; }, 8000);
      }
    }
  } catch (e) { /* приватный режим — не мешаем */ }
})();
var TK = localStorage.getItem('agent_token') || '';
var ME = null;
var BASE = '';
var TOOLS = [];
var CUR_TOOL = null;
var CUR_TOOL_ABORT = null;
var CHAT_BUSY = false;
var STREAM_CTRL = null;
var DEFAULT_DISPLAY = 'display:none';
var TRI = '\u25B8';
var DETAILS_RE = /guide topic=([^\s]+)/;

function $(id) { return document.getElementById(id); }
function esc(s) {
  return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
    .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}
function logOut(txt, cls) {
  var el = $('tool-result');
  if (!el) return;
  el.textContent = txt;
  el.style.color = cls === 'err' ? 'var(--err)' : 'var(--text)';
}
function api(path, body, cb, errCb) {
  var opts = { method: body ? 'POST' : 'GET', headers: { 'X-Token': TK } };
  if (body) { opts.headers['Content-Type'] = 'application/json'; opts.body = JSON.stringify(body); }
  fetch(BASE + path, opts).then(function (r) {
    return r.text().then(function (t) {
      var d;
      try { d = JSON.parse(t); } catch (e) { d = { raw: t, status: r.status }; }
      if (!r.ok) { d.error = d.error || ('HTTP ' + r.status); if (errCb) errCb(d); return null; }
      return d;
    });
  }).then(function (d) { if (d && cb) cb(d); }).catch(function (e) { if (errCb) errCb({ error: e.message }); });
}
/* J — вызов ручки дома с телом (нужен для DETAILS-порта /ask). */
function J(path, body, cb) {
  var opts = { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body || {}) };
  if (TK) opts.headers['X-Token'] = TK;
  fetch(BASE + path, opts).then(function (r) { return r.json(); })
    .then(function (d) { if (cb) cb(d); }).catch(function () {});
}
function hasToken() { return !!(TK && TK.length); }

/* ---------- DETAILS-порт: дедуп one-button-per-topic + fold ---------- */
var render = {};
render._dseen = {};
function renderDetails(text) {
  var key = (DETAILS_RE.exec(text) || [])[1] || '';
  if (!key) return '';
  if (render._dseen[key]) return '';            // дедуп: одна кнопка на тему
  render._dseen[key] = true;
  return '<button class="btn sm ghost" data-act="details-toggle" data-val="' + esc(key) +
    '" style="display:none">подробнее</button>';
}
function dispatch(el) {
  var a = el.getAttribute('data-act');
  if (a == 'fold') { el.textContent = el.textContent.replace(TRI, '\u25BE'); }
  else if(a=='details-toggle'){var k=el.getAttribute('data-val');J('/ask',{token:TK,q:'guide topic='+k})}
}

function cleanAnswer(t) {
  var s = String(t == null ? '' : t);
  s = s.replace(/\[\/?ANSWER\]/gi, '');
  s = s.replace(/\[THINK\][\s\S]*?\[\/THINK\]/gi, '');
  s = s.replace(/\[TOOL:[^\]]*\]/gi, '');
  s = s.replace(/\n{3,}/g, '\n\n');
  return s.trim();
}

/* ---------- модели ---------- */
function loadModels() {
  api('/api/models', null, function (d) {
    var sel = $('model-select');
    if (!sel) return;
    var cur = d.current || '';
    sel.innerHTML = '';
    (d.models || []).forEach(function (m) {
      var o = document.createElement('option');
      o.value = m; o.textContent = m;
      if (m === cur) o.selected = true;
      sel.appendChild(o);
    });
    if (!(d.models || []).length) {
      var o2 = document.createElement('option');
      o2.value = cur; o2.textContent = cur || 'модели не найдены';
      sel.appendChild(o2);
    }
    var admin = !!(ME && ME.role === 'Администратор');
    sel.disabled = !admin;
  }, function () {});
}
function modelChanged() {
  var sel = $('model-select');
  if (!sel || !sel.value) return;
  var pick = sel.closest('.model-pick');
  sel.setAttribute('data-hold', '1');
  api('/setmodel', { model: sel.value }, function () {
    if (pick) { pick.classList.add('pulse'); setTimeout(function () { pick.classList.remove('pulse'); }, 1300); }
    var st = $('st-model'); if (st) st.textContent = sel.value;
    loadStatus();
    sel.removeAttribute('data-hold');
  }, function (e) {
    alert('модель не сменена: ' + (e.error || 'нет прав'));
    sel.removeAttribute('data-hold');
    loadStatus();
  });
}
function modeChanged() {
  var sel = $('chat-mode');
  if (!sel) return;
  api('/setcfg', { key: 'chat_mode', value: parseInt(sel.value, 10) }, function () {
    chatAdd(sel.value === '2' ? 'Режим «Обычный».' : 'Режим «Агент».', false);
  }, function (e) { alert('режим не сменён: ' + (e.error || '')); });
}

/* ---------- инфографика ---------- */
var PALETTE = ['#3d8bfd', '#4ec9b0', '#e2c08d', '#c586c0', '#f48771', '#7ee0c9', '#9cdcfe', '#d7ba7d'];
function renderDonut(groups) {
  groups = groups || [];
  var svg = $('donut');
  if (!svg) return;
  var total = groups.reduce(function (s, g) { return s + g.n; }, 0);
  var dt = $('donut-total'); if (dt) dt.textContent = total || '—';
  var R = 48, C = 2 * Math.PI * R, off = 0, parts = [];
  groups.forEach(function (g, i) {
    var len = total ? C * (g.n / total) : 0;
    parts.push('<circle cx="60" cy="60" r="' + R + '" fill="none" stroke="' +
      PALETTE[i % PALETTE.length] + '" stroke-width="14" stroke-dasharray="' +
      len.toFixed(2) + ' ' + (C - len).toFixed(2) + '" stroke-dashoffset="' + (-off).toFixed(2) + '"/>');
    off += len;
  });
  svg.innerHTML = parts.join('') || '';
  var legend = $('donut-legend');
  if (legend) legend.innerHTML = groups.map(function (g, i) {
    return '<div class="legend-item"><i style="background:' + PALETTE[i % PALETTE.length] + '"></i>' +
      '<span>' + esc(g.id) + '</span><span class="spacer"></span><b>' + g.n + '</b></div>';
  }).join('');
  renderBars(groups);
}
function renderBars(groups) {
  var box = $('bars');
  if (!box) return;
  groups = (groups || []).slice(0, 8);
  var max = groups.reduce(function (m, g) { return Math.max(m, g.n); }, 1);
  box.innerHTML = groups.map(function (g) {
    return '<div class="bar-row"><span>' + esc(g.id) + '</span>' +
      '<span class="bar-track"><i class="bar-fill" style="width:' +
      Math.round(100 * g.n / max) + '%"></i></span><span class="n">' + g.n + '</span></div>';
  }).join('') || '<div class="empty">нет данных</div>';
}
function sparkPush(sec) {
  var arr = [];
  try { arr = JSON.parse(localStorage.getItem('agent_rt') || '[]'); } catch (e) { arr = []; }
  arr.push(Number(sec) || 0);
  if (arr.length > 20) arr = arr.slice(-20);
  localStorage.setItem('agent_rt', JSON.stringify(arr));
  renderSpark(arr);
}
function renderSpark(arr) {
  var svg = $('spark');
  if (!svg) return;
  if (!arr || !arr.length) { svg.innerHTML = ''; return; }
  var max = Math.max.apply(null, arr) || 1, W = 300, H = 60;
  var step = arr.length > 1 ? W / (arr.length - 1) : W;
  var pts = arr.map(function (v, i) {
    return (i * step).toFixed(1) + ',' + (H - 6 - (v / max) * (H - 12)).toFixed(1);
  });
  svg.innerHTML = '<polyline points="' + pts.join(' ') + '"></polyline>' +
    arr.map(function (v, i) {
      return '<circle cx="' + (i * step).toFixed(1) + '" cy="' +
        (H - 6 - (v / max) * (H - 12)).toFixed(1) + '" r="2"></circle>';
    }).join('');
}
function refreshSpark() {
  var arr = [];
  try { arr = JSON.parse(localStorage.getItem('agent_rt') || '[]'); } catch (e) { arr = []; }
  renderSpark(arr);
}

/* ---------- правила ---------- */
var RULES = { files: [], limit: 12000 };
function loadRules() {
  api('/api/rules', null, function (d) {
    RULES.files = (d.files || []).map(function (f) { return f.path; });
    RULES.limit = d.limit || 12000;
    var box = $('rules-files');
    if (box) {
      box.innerHTML = (d.files || []).map(function (f) {
        var st = f.exists ? '<span class="badge ok">' + f.lines + ' строк</span>'
          : '<span class="badge err">нет файла</span>';
        return '<div class="item"><div class="grow"><div class="name">' + esc(f.path) +
          '</div></div>' + st +
          '<button class="btn sm ghost" data-rule-del="' + esc(f.path) + '">Убрать</button></div>';
      }).join('') || '<div class="empty">файлов правил нет</div>';
      box.querySelectorAll('[data-rule-del]').forEach(function (b) {
        b.addEventListener('click', function () { ruleRemove(b.getAttribute('data-rule-del')); });
      });
    }
    var lim = $('rules-limit'); if (lim) lim.value = RULES.limit;
    var pv = $('rules-preview'); if (pv) pv.textContent = d.preview || '(пусто)';
    var stt = $('rules-status');
    if (stt) stt.textContent = 'в промт идёт ' + (d.chars || 0) + ' из ' + RULES.limit + ' симв.';
  }, function (e) {
    var stt = $('rules-status'); if (stt) stt.textContent = 'ошибка: ' + (e.error || '');
  });
}
function rulesSave(files) {
  var lim = $('rules-limit');
  api('/setrules', { files: files || RULES.files, max_chars: lim ? parseInt(lim.value, 10) : 0 },
    function () { loadRules(); },
    function (e) { alert('правила не сохранены: ' + (e.error || 'нет прав')); });
}
function ruleAdd() {
  var inp = $('rule-new-path');
  var v = ((inp && inp.value) || '').trim();
  if (!v) return;
  var files = RULES.files.slice();
  if (files.indexOf(v) < 0) files.push(v);
  if (inp) inp.value = '';
  rulesSave(files);
}
function ruleRemove(path) { rulesSave(RULES.files.filter(function (x) { return x !== path; })); }

/* ---------- сессия ---------- */
function newSession() {
  if (!confirm('Очистить историю диалога?')) return;
  api('/history/clear', {}, function () {
    chatClear();
    chatAdd('Новая сессия: история диалога очищена.', false);
    loadStatus();
  }, function (e) { alert('не очищено: ' + (e.error || '')); });
}
function handover() {
  api('/session/handover', {}, function (d) { alert(d.msg || ('эстафета: ' + d.path)); },
    function (e) { alert('эстафета не записана: ' + (e.error || '')); });
}
function maintRun(tool, args, label) {
  var out = $('maint-out') || $('diag-out');
  if (!out) return;
  out.style.color = 'var(--muted)';
  out.textContent = label + ' …';
  api('/tool', { name: tool, args: args || {} }, function (d) {
    out.style.color = 'var(--text)';
    out.textContent = d.result || '(пусто)';
  }, function (e) {
    out.style.color = 'var(--err)';
    out.textContent = 'ОТКАЗ: ' + (e.error || 'нет прав');
  });
}
function setTab(tabId) {
  document.querySelectorAll('.sb-item').forEach(function (i) {
    i.classList.toggle('active', i.getAttribute('data-tab') === tabId);
  });
  document.querySelectorAll('.screen').forEach(function (s) { s.classList.remove('active'); });
  var scr = $('screen-' + tabId);
  if (scr) scr.classList.add('active');
  if (tabId === 'overview') { loadStatus(); loadPrograms(true); loadTools(); refreshSpark(); }
  if (tabId === 'tools') loadTools();
  if (tabId === 'programs') loadPrograms();
  if (tabId === 'people') loadPeople();
  if (tabId === 'settings') loadSettings();
  if (tabId === 'rules') loadRules();
  if (tabId === 'router') loadRouter();
  if (tabId === 'db') loadDb();
  if (tabId === 'diag') loadDiag();
  if (tabId === 'chat') { var ci = $('chat-input'); if (ci) ci.focus(); }
}
function togglePanel(id) {
  var el = $(id);
  if (!el) return;
  el.style.display = (el.style.display === 'none' || !el.style.display) ? 'flex' : 'none';
}
function showModal(title, text) {
  var m = $('modal');
  if (!m) return;
  $('modal-title').textContent = title || '';
  $('modal-body').textContent = text || '';
  m.style.display = 'flex';
}
function closeModal() { var m = $('modal'); if (m) m.style.display = 'none'; }

/* ---------- статус ---------- */
var BASE_MODEL = '—';
var LLM_URL = '';
var ROUTER = {};
function routerPort() {
  var m = String(LLM_URL).match(/:(\d+)/);
  return m ? m[1] : '';
}
function fillRouterPort() {
  var p = routerPort();
  var els = document.querySelectorAll('.rport');
  for (var i = 0; i < els.length; i++) els[i].textContent = p || '—';
}
function paintModelPill() {
  var pill = $('pill-model');
  if (!pill) return;
  var t = (ROUTER.model || ROUTER.provider)
    ? 'роутер ' + (routerPort() || '—') + ' · ' + (ROUTER.provider || 'default') + ' · ' + (ROUTER.model || BASE_MODEL || '—')
    : BASE_MODEL;
  pill.style.display = 'inline-flex';
  pill.innerHTML = 'модель: <b>' + esc(t) + '</b>';
}
function updateStatus(d) {
  if (!d) return;
  ME = d.user || ME;
  var model = d.model || '—';
  BASE_MODEL = model;
  var ctx = d.model_ctx || d.ctx_requested || 0;
  paintModelPill();
  var cm = $('chat-model'); if (cm) cm.textContent = model;
  var pt = $('pill-tools'); if (pt) pt.innerHTML = 'инструментов: <b>' + (d.tools || 0) + '</b>';
  var kpiModel = $('kpi-model'); if (kpiModel) kpiModel.textContent = model;
  var kpiTools = $('kpi-tools'); if (kpiTools) kpiTools.textContent = d.tools || 0;
  var stModel = $('st-model'); if (stModel) stModel.textContent = model;
  var stCtx = $('st-ctx'); if (stCtx) stCtx.textContent = ctx ? (ctx / 1024).toFixed(0) + 'k' : '—';
  var stTools = $('st-tools'); if (stTools) stTools.textContent = d.tools || 0;
  var stBlocks = $('st-blocks'); if (stBlocks) stBlocks.textContent = d.blocks || 0;
  var want = d.ctx_requested || d.model_ctx || 0;
  var used_tok = Math.round(((d.prompt_chars || 0) + (d.hist_chars || 0)) / 3.5);
  var pct = want ? Math.min(100, Math.round(100 * used_tok / want)) : 0;
  var cbar = $('ctx-bar'); if (cbar) cbar.style.width = pct + '%';
  var ccbar = $('chat-ctx-bar'); if (ccbar) ccbar.style.width = pct + '%';
  var ccpct = $('chat-ctx-pct'); if (ccpct) ccpct.textContent = want ? (pct + '% контекста') : 'контекст —';
  var warn = $('ctx-warn');
  if (warn) {
    if (pct >= 80) { warn.style.display = 'block'; warn.className = 'ctx-warn danger'; warn.textContent = '⚠ Контекст ' + pct + '% — нужна «Эстафета».'; }
    else if (pct >= 70) { warn.style.display = 'block'; warn.className = 'ctx-warn'; warn.textContent = 'Контекст ' + pct + '%.'; }
    else { warn.style.display = 'none'; }
  }
  var sel = $('model-select');
  if (sel && d.model && sel.value !== d.model && !sel.getAttribute('data-hold')) sel.value = d.model;
  ['ollama', 'creoson', 'agent'].forEach(function (k) {
    var el = $('ind-' + k); if (!el) return;
    var on = k === 'agent' ? !!d.up_agent : (k === 'ollama' ? d.up_ollama : d.up_creoson);
    el.classList.toggle('up', on); el.classList.toggle('down', !on);
  });
  var svc = (d.up_ollama ? 1 : 0) + (d.up_creoson ? 1 : 0) + (d.up_agent ? 1 : 0);
  var svcEl = $('kpi-services'); if (svcEl) svcEl.textContent = svc + ' / 3';
  if (d.user) {
    $('user-block').style.display = 'flex';
    $('user-name').textContent = d.user.display_name || d.user.login;
    var av = $('user-avatar'); if (av) av.textContent = (d.user.display_name || d.user.login || '?').slice(0, 1).toUpperCase();
    var stU = $('st-user'); if (stU) stU.textContent = d.user.login;
    var stR = $('st-role'); if (stR) stR.textContent = d.user.role || '—';
    $('chat-attach-btn').style.display = 'inline-flex';
    var selR = $('rt-role');
    if (selR && !selR.options.length && d.user.role) {
      var o = document.createElement('option'); o.value = d.user.role; o.textContent = d.user.role; selR.appendChild(o);
    }
  }
  var ov = $('ov-updated'); if (ov) ov.textContent = 'обновлено ' + new Date().toLocaleTimeString('ru-RU');
}
function loadStatus() { api('/status', null, function (d) { updateStatus(d); }); }

/* ---------- чат ---------- */
function chatAdd(text, mine, meta) {
  var box = $('chat-msgs');
  var div = document.createElement('div');
  div.className = 'msg' + (mine ? ' me' : '');
  div.textContent = text;
  var port = renderDetails(text);
  if (port) div.innerHTML += port;
  if (meta) { var m = document.createElement('span'); m.className = 'meta'; m.textContent = meta; div.appendChild(m); }
  box.appendChild(div);
  box.scrollTop = box.scrollHeight;
  return div;
}
function chatSend() {
  var inp = $('chat-input');
  var text = (inp.value || '').trim();
  if (!text || !hasToken()) return;
  if (CHAT_BUSY) { chatAdd('Дождитесь ответа или нажмите ■ СТОП (Esc).', false); return; }
  var attach = ($('chat-attach-name') || {}).textContent || '';
  if (attach) text = text + ' [файл: ' + attach + ']';
  CHAT_BUSY = true;
  var sbtn = $('btn-send'); if (sbtn) { sbtn.disabled = true; sbtn.textContent = 'Ждём…'; }
  inp.value = '';
  chatAdd(text, true);
  var wait = chatAdd('', false);
  wait.classList.add('typing');
  var t0 = Date.now(), toks = '', steps = [];
  var finished = false;
  var ctrl = new AbortController();
  STREAM_CTRL = ctrl;
  fetch('/ask_stream', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Token': TK },
    body: JSON.stringify({ q: text, mode: parseInt(($('chat-mode') || {}).value || '1', 10) }),
    signal: ctrl.signal
  }).then(function (r) {
    if (!r.ok) throw new Error('HTTP ' + r.status);
    var reader = r.body.getReader(), dec = new TextDecoder('utf-8'), buf = '';
    function pump() {
      return reader.read().then(function (res) {
        if (res.done) { finish(d0(), false); return; }
        buf += dec.decode(res.value, { stream: true });
        var idx;
        while ((idx = buf.indexOf('\n\n')) >= 0) {
          var chunk = buf.slice(0, idx); buf = buf.slice(idx + 2);
          chunk.split('\n').forEach(function (line) {
            if (line.indexOf('data: ') !== 0) return;
            var d = null;
            try { d = JSON.parse(line.slice(6)); } catch (e) { return; }
            if (d.tok) toks += Array.isArray(d.tok) ? d.tok.join('') : String(d.tok);
            if (d.step) { steps.push(d.step); pushStep(d.step); }
            if (d.done) finish(d.done, false);
          });
        }
        return pump();
      });
    }
    return pump();
  }).catch(function (e) { if (e.name === 'AbortError') finish(null, true); else finish(null, false); });
  function d0() { return null; }
  function finish(done, stopped) {
    if (finished) return;
    finished = true;
    CHAT_BUSY = false;
    var sb = $('btn-send'); if (sb) { sb.disabled = false; sb.textContent = 'Отправить'; }
    var secs = (Date.now() - t0) / 1000;
    wait.classList.remove('typing');
    var ans = cleanAnswer((done && done.answer) || toks || (stopped ? 'остановлено' : '(пусто)'));
    wait.textContent = ans;
    var meta = [];
    if (done && done.steps) meta.push('шагов: ' + done.steps);
    meta.push(secs.toFixed(1) + ' с');
    var m = document.createElement('span'); m.className = 'meta'; m.textContent = meta.join(' · ');
    wait.appendChild(m);
    var lt = $('st-last-time'); if (lt) lt.textContent = secs.toFixed(1) + ' с';
    sparkPush(secs);
    STREAM_CTRL = null;
  }
}
function chatStop() {
  if (STREAM_CTRL) { try { STREAM_CTRL.abort(); } catch (e) {} }
  api('/ask_cancel', {}, function () {}, function () {});
}
function chatClear() {
  var box = $('chat-msgs');
  if (!box) return;
  box.innerHTML = '';
  chatAdd('Лента очищена. Спросите агента.', false);
}
var LIVE_LAST = 0;
function pushStep(step) {
  var feed = $('livefeed');
  if (!feed) return;
  var d = document.createElement('div');
  d.className = 'step';
  d.textContent = String(step).slice(0, 140);
  feed.appendChild(d);
  feed.scrollTop = feed.scrollHeight;
}
function pollSteps() {
  if (!hasToken()) return;
  api('/livesteps?last=' + LIVE_LAST, null, function (d) {
    var lines = d.lines || [];
    lines.forEach(function (ln) { pushStep(ln); });
    LIVE_LAST = d.last || LIVE_LAST;
  }, function () {});
}

/* ---------- инструменты ---------- */
function loadTools() {
  api('/api/tools', null, function (d) {
    TOOLS = d.tools || [];
    var cnt = $('tools-count');
    if (cnt) cnt.textContent = 'всего ' + TOOLS.length;
    renderTools();
    renderDonut(d.groups || []);
  }, function (e) { var l = $('tools-list'); if (l) l.innerHTML = '<div class="empty">' + esc(e.error) + '</div>'; });
}
function renderTools() {
  var q = ((($('tool-search') || {}).value) || '').toLowerCase().trim();
  var g = (($('tool-group') || {}).value) || '';
  var list = $('tools-list');
  if (!list) return;
  var rows = TOOLS.filter(function (t) {
    if (g && t.group !== g) return false;
    if (!q) return true;
    return (t.name + ' ' + (t.desc || '') + ' ' + (t.group || '')).toLowerCase().indexOf(q) >= 0;
  });
  if (!rows.length) { list.innerHTML = '<div class="empty">Ничего не найдено</div>'; return; }
  list.innerHTML = rows.map(function (t) {
    var badges = '';
    if (t.approval) badges += '<span class="badge warn">согласование</span>';
    if (t.kind) badges += '<span class="badge">' + esc(t.kind) + '</span>';
    return '<div class="item" data-tool="' + esc(t.name) + '" style="cursor:pointer">' +
      '<div class="grow"><div class="name">' + esc(t.name) + '</div>' +
      '<div class="d">' + esc((t.desc || '').slice(0, 120)) + '</div></div>' +
      '<div class="row" style="gap:5px">' + badges + '</div></div>';
  }).join('');
  list.querySelectorAll('[data-tool]').forEach(function (el) {
    el.addEventListener('click', function () { selectTool(el.getAttribute('data-tool')); });
  });
}
function fieldKind(k, desc) {
  var d = String(desc || '').toLowerCase();
  if (k === 'apply' || d.indexOf('apply') >= 0 || d.indexOf('флаг') >= 0) return 'check';
  if (k === 'timeout' || k === 'limit' || d.indexOf('числ') >= 0 || d.indexOf('кол-во') >= 0 ||
      d.indexOf('сколько') >= 0 || d.indexOf('number') >= 0) return 'number';
  return 'text';
}
function isWriteTool(t) {
  return t.kind === 'act' || t.approval || (t.params && Object.keys(t.params).indexOf('apply') >= 0);
}
function parseMaybe(s) {
  if (s && typeof s === 'object') return s;
  if (typeof s !== 'string') return null;
  try { return JSON.parse(s); } catch (e) { /* не JSON */ }
  try { return JSON.parse(s.replace(/'/g, '"')); } catch (e) { return null; }
}
function renderResult(el, val) {
  if (!el) return;
  el.style.color = 'var(--text)';
  var d = parseMaybe(val);
  if (d && typeof d === 'object') {
    if (Array.isArray(d)) { el.innerHTML = '<pre>' + esc(JSON.stringify(d, null, 2)) + '</pre>'; return; }
    el.innerHTML = '<table class="kv"><tbody>' + Object.keys(d).map(function (k) {
      var v = d[k];
      var cell = (v && typeof v === 'object') ? '<pre>' + esc(JSON.stringify(v, null, 2)) + '</pre>'
        : esc(v == null ? '' : String(v));
      return '<tr><td class="mono">' + esc(k) + '</td><td>' + cell + '</td></tr>';
    }).join('') + '</tbody></table>';
    return;
  }
  el.textContent = (val == null || val === '') ? '(пусто)' : String(val);
}
function fieldsHtml(pd, prefix) {
  var keys = Object.keys(pd || {});
  if (!keys.length) return '';
  return keys.map(function (k) {
    var kind = fieldKind(k, pd[k]);
    var input = kind === 'check'
      ? '<input type="checkbox" id="' + prefix + esc(k) + '">'
      : '<input type="' + kind + '" id="' + prefix + esc(k) + '" placeholder="' + esc(pd[k] || k) + '">';
    return '<div class="field"><label>' + esc(k) + ' — ' + esc(pd[k] || 'параметр') + '</label>' + input + '</div>';
  }).join('');
}
function selectTool(name) {
  var t = TOOLS.filter(function (x) { return x.name === name; })[0];
  if (!t) return;
  CUR_TOOL = t;
  $('tool-run-title').textContent = t.name;
  var descEl = $('tool-desc'); if (descEl) descEl.textContent = t.desc || '';
  var args = $('tool-args');
  var pd = t.params || {};
  var keys = Object.keys(pd);
  var write = isWriteTool(t);
  var warn = $('tool-warn');
  if (warn) {
    warn.style.display = write ? 'block' : 'none';
    warn.textContent = write ? 'write-инструмент: без флажка apply дом не выполнит' : '';
  }
  var badge = $('tool-run-badge'); if (badge) badge.textContent = t.kind || '—';
  var meta = '<div class="d">kind: <b>' + esc(t.kind || '—') + '</b> · группа: ' + esc(t.group || '—') +
    ' · источник: ' + esc(t.source || '—') + ' · ' + (t.approval ? 'нужно согласование' : 'без согласования') + '</div>';
  args.innerHTML = meta + ((keys.length ? fieldsHtml(pd, 'arg-')
    : '<span style="color:var(--muted)">параметров нет</span>') +
    (write && keys.indexOf('apply') < 0
      ? '<div class="field"><label>apply — обязательный флажок write</label>' +
        '<input type="checkbox" id="arg-apply"></div>' : ''));
  var b = $('tool-run-btn'); b.disabled = false; b.textContent = 'Запустить ' + t.name;
  $('tool-result').textContent = 'Готов к запуску.';
}
function runTool() {
  if (!CUR_TOOL) return;
  if (CUR_TOOL.approval && !confirm('«' + CUR_TOOL.name + '» меняет дом. Подтвердить?')) return;
  var pd = CUR_TOOL.params || {};
  var write = isWriteTool(CUR_TOOL);
  var args = {};
  Object.keys(pd).forEach(function (p) {
    var el = $('arg-' + p); if (!el) return;
    if (el.type === 'checkbox') { args[p] = el.checked; return; }
    var v = (el.value || '').trim();
    if (!v) return;
    args[p] = fieldKind(p, pd[p]) === 'number' ? Number(v) : v;
  });
  if (write) {
    var ap = $('arg-apply');
    if (!(ap && ap.checked)) { logOut('нужен флажок apply (write-инструмент)', 'err'); return; }
    args.apply = true;
  }
  var b = $('tool-run-btn'), out = $('tool-result');
  b.disabled = true;
  api('/tool', { name: CUR_TOOL.name, args: args }, function (d) {
    b.disabled = false;
    renderResult(out, d.result);
  }, function (e) { b.disabled = false; logOut('ОТКАЗ: ' + (e.error || 'нет прав'), 'err'); });
}

/* ---------- подпрограммы (самообновляемый реестр) ---------- */
var WINDOWS = [];
var PROGS = [];
var CUR_PROG = null;
var PANEL = null;
var CLASS_B = ['db_profile', 'services_live'];
function loadWindows(cb) {
  if (WINDOWS.length) { if (cb) cb(); return; }
  api('/wiz_run_gui', { list: 'true' }, function (d) {
    WINDOWS = d.programs || [];
    if (cb) cb();
  }, function () { if (cb) cb(); });
}
function loadPrograms(brief) {
  api('/api/programs', null, function (d) {
    var list = d.data || d.programs || [];
    PROGS = list;
    var cnt = $('programs-count');
    if (cnt) cnt.textContent = 'всего ' + list.length;
    var pill = $('pill-programs'); if (pill) pill.innerHTML = 'программ: <b>' + list.length + '</b>';
    var kpi = $('kpi-programs'); if (kpi) kpi.textContent = list.length;
    if (brief) {
      var box = $('ov-programs');
      if (box) box.innerHTML = list.slice(0, 8).map(function (p) {
        return '<div class="item"><div class="grow"><div class="t">' + esc(p.title) +
          '</div><div class="d">' + esc(p.engine || '') + '</div></div>' +
          (p.pid ? '<span class="badge ok">работает</span>' : '<span class="badge">готова</span>') + '</div>';
      }).join('') || '<div class="empty">список пуст</div>';
      return;
    }
    loadWindows(function () { renderPrograms(list); });
  });
}
function renderPrograms(list) {
  var q = ((($('programs-search') || {}).value) || '').toLowerCase().trim();
  var box = $('programs-list');
  if (!box) return;
  var rows = list.filter(function (p) {
    if (!q) return true;
    return (p.title + ' ' + p.id + ' ' + (p.group || '')).toLowerCase().indexOf(q) >= 0;
  });
  if (!rows.length) { box.innerHTML = '<div class="empty">Ничего не найдено</div>'; return; }
  box.innerHTML = rows.map(function (p) {
    var canWin = WINDOWS.indexOf(p.id) >= 0;
    var st = p.pid ? '<span class="badge ok">PID ' + p.pid + '</span>' : '<span class="badge">готова</span>';
    return '<div class="item"><div class="grow"><div class="t">' + esc(p.title) + '</div>' +
      '<div class="d">id: <span class="mono">' + esc(p.id) + '</span> · ' + esc(p.group || '') + '</div></div>' + st +
      '<div class="row" style="gap:6px">' +
      (canWin ? '<button class="btn sm" data-win="' + esc(p.id) + '">Открыть окно</button>' : '') +
      '<button class="btn sm" data-run="' + esc(p.id) + '">Запустить</button>' +
      '<button class="btn sm ghost" data-panel="' + esc(p.id) + '">Панель</button>' +
      '<button class="btn sm ghost" data-settings="' + esc(p.id) + '">Настройки</button>' +
      '<button class="btn sm ghost" data-db="' + esc(p.id) + '">БД</button>' +
      '</div></div>';
  }).join('');
  box.querySelectorAll('[data-win]').forEach(function (b) {
    b.addEventListener('click', function () { openProgramWindow(b.getAttribute('data-win')); });
  });
  box.querySelectorAll('[data-run]').forEach(function (b) {
    b.addEventListener('click', function () { runProgram(b.getAttribute('data-run')); });
  });
  box.querySelectorAll('[data-settings]').forEach(function (b) {
    b.addEventListener('click', function () { showProgramSettings(b.getAttribute('data-settings')); });
  });
  box.querySelectorAll('[data-db]').forEach(function (b) {
    b.addEventListener('click', function () { setTab('db'); });
  });
  box.querySelectorAll('[data-panel]').forEach(function (b) {
    b.addEventListener('click', function () { showProgramPanel(b.getAttribute('data-panel')); });
  });
}
function openProgramWindow(id) {
  api('/wiz_run_gui', { program: id }, function (d) { alert(d.msg || ('окно ' + id + ' запущено')); },
    function (e) { alert('не открылось: ' + (e.error || 'нет окна')); });
}
function runProgram(id) {
  api('/prog_run', { prog_id: id, args: '' }, function (d) { alert((d.text || 'запущено').slice(0, 600)); },
    function (e) { alert('отказ: ' + (e.error || 'нет прав')); });
}
function showProgramSettings(id) {
  showModal('Настройки · ' + id, 'Читаю…');
  api('/api/omni/settings?prog=' + encodeURIComponent(id), null, function (d) {
    showModal('Настройки · ' + id, d.ok ? JSON.stringify(d.data, null, 2) : ('ошибка: ' + (d.error || '')));
  }, function (e) { showModal('Настройки · ' + id, 'ошибка: ' + (e.error || '')); });
}
function showProgramPanel(id) {
  var p = PROGS.filter(function (x) { return x.id === id; })[0];
  if (!p) return;
  CUR_PROG = p;
  var scr = $('screen-programs'); if (!scr) return;
  var host = $('prog-panel');
  if (!host) {
    host = document.createElement('div');
    host.id = 'prog-panel';
    host.className = 'card';
    host.style.cssText = 'margin-top:10px;display:flex;flex-direction:column;gap:8px';
    scr.appendChild(host);
  }
  var noWindow = CLASS_B.indexOf(id) >= 0;
  var canWin = WINDOWS.indexOf(id) >= 0 && !noWindow;
  PANEL = { host: host, cmds: [] };
  host.innerHTML = '<h3>Панель · ' + esc(p.title || id) + '</h3>' +
    '<div class="d">id <span class="mono">' + esc(id) + '</span> · ' + esc(p.group || '—') + ' · ' +
    (noWindow ? 'класс B — окна нет' : 'оконная') + ' · ' + (p.pid ? ('PID ' + p.pid) : 'готова') + '</div>' +
    '<div class="row"><select id="prog-cmd"><option value="">— команда —</option></select>' +
    '<input type="number" id="prog-timeout" value="120" style="width:70px">' +
    '<button class="btn sm primary" id="prog-cmd-run">Выполнить команду</button></div>' +
    '<div id="prog-cmd-args"></div>' +
    '<pre class="out" id="prog-out" style="max-height:30vh">—</pre>' +
    '<div class="d">settings.json (правится здесь, сохраняется по изменённым ключам)</div>' +
    '<textarea id="prog-settings" style="min-height:150px" spellcheck="false"></textarea>' +
    '<div class="row"><button class="btn sm" id="prog-settings-save">Сохранить настройки</button></div>' +
    '<div class="d">лог (последние 40 строк)</div>' +
    '<pre class="out" id="prog-log" style="max-height:24vh">—</pre>' +
    '<div class="d">свежие отчёты</div>' +
    '<div class="list" id="prog-reports"></div>' +
    '<div class="row"><button class="btn sm" id="prog-gui"' + (canWin ? '' : ' disabled') + '>Открыть GUI-окно</button>' +
    '<button class="btn sm ghost" id="prog-run">Запустить</button></div>';
  PANEL.cmd = host.querySelector('#prog-cmd');
  PANEL.argsBox = host.querySelector('#prog-cmd-args');
  PANEL.out = host.querySelector('#prog-out');
  PANEL.settings = host.querySelector('#prog-settings');
  PANEL.log = host.querySelector('#prog-log');
  PANEL.reports = host.querySelector('#prog-reports');
  PANEL.timeout = host.querySelector('#prog-timeout');
  PANEL.cmd.addEventListener('change', renderCommandFields);
  host.querySelector('#prog-cmd-run').addEventListener('click', runPanelCommand);
  host.querySelector('#prog-settings-save').addEventListener('click', savePanelSettings);
  host.querySelector('#prog-run').addEventListener('click', function () { runProgram(CUR_PROG.id); });
  host.querySelector('#prog-gui').addEventListener('click', function () { openProgramWindow(CUR_PROG.id); });
  loadProgramCommands(id);
  loadPanelSettings(id);
  loadPanelLog(id);
  loadPanelReports(id);
}
function parseSchemaText(s) {
  return String(s || '').split('\n').filter(function (ln) {
    return ln.trim() && /^\s+\S/.test(ln);
  }).map(function (ln) {
    var m = /^\s+([A-Za-z_][A-Za-z0-9_]*)\s+(.*)$/.exec(ln);
    if (!m) return null;
    return { cmd: m[1], doc: String(m[2]).replace(/\s*\[WRITE\]$/i, ''), write: /\[WRITE\]/i.test(ln), params: null };
  }).filter(Boolean);
}
function renderCommandFields() {
  if (!PANEL) return;
  var c = (PANEL.cmds || []).filter(function (x) { return x.cmd === PANEL.cmd.value; })[0];
  PANEL.curCmd = c || null;
  if (!c) { PANEL.argsBox.innerHTML = ''; return; }
  var pd = (c.params && typeof c.params === 'object' && !Array.isArray(c.params)) ? c.params : null;
  var html = fieldsHtml(pd, 'pc-');
  if (!html) html = '<div class="field"><label>params — объект (строку дом отвергнет)</label>' +
    '<textarea id="pc-json" style="min-height:60px" spellcheck="false">{}</textarea></div>';
  if (c.write) html += '<div class="field"><label>apply — обязателен для write-команды</label>' +
    '<input type="checkbox" id="pc-apply"></div>';
  PANEL.argsBox.innerHTML = html;
}
function loadProgramCommands(id) {
  api('/tool', { name: 'api_call', args: { program: id, cmd: 'schema', timeout: 15 } }, function (d) {
    if (!PANEL) return;
    var parsed = parseMaybe(d.result);
    var cmds = (parsed && parsed.commands) ? parsed.commands.map(function (c) {
      return { cmd: c.cmd || c.name || '', doc: c.doc || '', write: !!c.write, params: c.params || null };
    }) : parseSchemaText(d.result);
    PANEL.cmds = cmds;
    PANEL.cmd.innerHTML = '<option value="">— команда —</option>' + cmds.map(function (c) {
      return '<option value="' + esc(c.cmd) + '">' + esc(c.cmd) + (c.write ? ' [WRITE]' : '') + '</option>';
    }).join('');
    renderCommandFields();
    renderResult(PANEL.out, d.result);
  }, function (e) {
    if (!PANEL) return;
    PANEL.cmds = [];
    renderResult(PANEL.out, 'схема: ' + (e.error || 'нет ответа'));
  });
}
function runPanelCommand() {
  if (!PANEL || !CUR_PROG) return;
  var c = PANEL.curCmd;
  if (!c) { renderResult(PANEL.out, 'выберите команду'); return; }
  var pd = c.params || {};
  var params = {};
  Object.keys(pd).forEach(function (k) {
    var el = PANEL.argsBox.querySelector('#pc-' + k); if (!el) return;
    if (el.type === 'checkbox') { if (el.checked) params[k] = true; return; }
    var v = (el.value || '').trim(); if (!v) return;
    params[k] = fieldKind(k, pd[k]) === 'number' ? Number(v) : v;
  });
  if (!Object.keys(pd).length) {
    var box = PANEL.argsBox.querySelector('#pc-json');
    var obj;
    try { obj = JSON.parse((box && box.value) || '{}'); } catch (e) {
      renderResult(PANEL.out, 'params должен быть словарём (объектом)'); return;
    }
    if (!obj || typeof obj !== 'object' || Array.isArray(obj)) {
      renderResult(PANEL.out, 'params должен быть словарём (объектом)'); return;
    }
    params = obj;
  }
  if (c.write) {
    var ap = PANEL.argsBox.querySelector('#pc-apply');
    if (!(ap && ap.checked)) { renderResult(PANEL.out, 'write-команда: нужен флажок apply'); return; }
    params.apply = true;
  }
  api('/tool', { name: 'api_call', args: { program: CUR_PROG.id, cmd: c.cmd, params: params,
    timeout: parseInt(PANEL.timeout.value || '120', 10) } }, function (d) {
    if (PANEL) renderResult(PANEL.out, d.result);
  }, function (e) { if (PANEL) renderResult(PANEL.out, 'отказ: ' + (e.error || 'нет прав')); });
}
function loadPanelSettings(id) {
  api('/api/omni/settings?prog=' + encodeURIComponent(id), null, function (d) {
    if (!PANEL) return;
    if (!d.ok) { PANEL.orig = {}; PANEL.settings.value = ''; renderResult(PANEL.out, 'settings: ' + (d.error || 'настроек нет')); return; }
    PANEL.orig = d.data || {};
    PANEL.settings.value = JSON.stringify(PANEL.orig, null, 2);
  }, function (e) { if (PANEL) renderResult(PANEL.out, 'settings: ' + (e.error || '')); });
}
function savePanelSettings() {
  if (!PANEL || !CUR_PROG) return;
  var d;
  try { d = JSON.parse(PANEL.settings.value || '{}'); } catch (e) {
    renderResult(PANEL.out, 'settings: битый JSON — ' + e.message); return;
  }
  if (!d || typeof d !== 'object' || Array.isArray(d)) { renderResult(PANEL.out, 'settings: нужен объект'); return; }
  var orig = PANEL.orig || {};
  var changed = Object.keys(d).filter(function (k) { return JSON.stringify(d[k]) !== JSON.stringify(orig[k]); });
  if (!changed.length) { renderResult(PANEL.out, 'изменений нет'); return; }
  var ok = 0, bad = 0, msg = [];
  changed.forEach(function (k) {
    api('/api/omni/settings', { prog: CUR_PROG.id, key: k, value: d[k] }, function (r) {
      if (r && r.ok) { ok++; msg.push(k + (r.data && r.data.backup ? ' · бэкап ' + r.data.backup : '')); }
      else { bad++; msg.push(k + ': ' + ((r && r.error) || '')); }
      if (ok + bad === changed.length) renderResult(PANEL.out, 'сохранено ' + ok + (bad ? ' · отказ ' + bad : '') + '\n' + msg.join('\n'));
    }, function (e) {
      bad++; msg.push(k + ': ' + (e.error || ''));
      if (ok + bad === changed.length) renderResult(PANEL.out, 'сохранено ' + ok + ' · отказ ' + bad + '\n' + msg.join('\n'));
    });
  });
}
function loadPanelLog(id) {
  api('/api/omni/logs?prog=' + encodeURIComponent(id) + '&tail=40', null, function (d) {
    if (!PANEL) return;
    if (!d.ok) { PANEL.log.textContent = 'логов нет: ' + (d.error || id); return; }
    var data = d.data || {};
    var m = data.matches || [];
    PANEL.log.textContent = m.length ? m.join('\n') : (data.tail || []).join('\n');
  }, function (e) { if (PANEL) PANEL.log.textContent = 'лог: ' + (e.error || ''); });
}
function loadPanelReports(id) {
  api('/api/omni/reports?prog=' + encodeURIComponent(id) + '&limit=10', null, function (d) {
    if (!PANEL) return;
    var rep = d.data || [];
    PANEL.reports.innerHTML = rep.map(function (r) {
      return '<div class="item"><div class="grow"><div class="name">' + esc(r.name) + '</div>' +
        '<div class="d">' + (r.size || 0) + ' Б · ' + esc(r.mtime) + '</div></div></div>';
    }).join('') || '<div class="empty">отчётов нет</div>';
  }, function (e) { if (PANEL) PANEL.reports.innerHTML = '<div class="empty">' + esc(e.error || 'нет прав') + '</div>'; });
}

/* ---------- люди ---------- */
function loadPeople() {
  api('/admin/users', { op: 'list' }, function (d) {
    var box = $('people-list');
    var roles = d.roles || [];
    var sel = $('new-role');
    if (sel && !sel.options.length) roles.forEach(function (r) {
      var o = document.createElement('option'); o.value = r; o.textContent = r; sel.appendChild(o);
    });
    box.innerHTML = (d.users || []).map(function (u) {
      return '<div class="item"><div class="grow"><div class="t">' + esc(u.login) + '</div>' +
        '<div class="d">роль: ' + esc(u.role) + '</div></div></div>';
    }).join('') || '<div class="empty">нет пользователей</div>';
  }, function (e) { var l = $('people-list'); if (l) l.innerHTML = '<div class="empty">' + esc(e.error || 'нет прав') + '</div>'; });
}
function addUser() {
  api('/admin/users', { op: 'add', login: ($('new-login').value || '').trim(),
    pw: $('new-pw').value, role: $('new-role').value }, function (d) {
    $('people-msg').textContent = d.msg || 'готово'; loadPeople();
  }, function (e) { $('people-msg').textContent = 'отказ: ' + (e.error || ''); });
}

/* ---------- настройки (с фолдом по контракту) ---------- */
function loadSettings() {
  api('/api/models', null, function (mm) {
    var MODELS = mm.models || [];
    api('/settings', null, function (d) {
      var box = $('settings-list');
      var items = d.items || [];
      var head = '<div class="gbox" data-gkey="settings"><details class="gbox" data-gkey="settings">' +
        '<summary><span class="tri">▸</span>Группа: глобальные настройки ' +
        '<button class="btn sm ghost" data-act="fold">▸ свернуть</button></summary>' +
        '<div class="gbody" style="display:none">' + '</div></details></div>';
      var listHtml = items.map(function (it, i) {
        var isModel = (it.key === 'llm_model') || String(it.key).indexOf('model_') === 0;
        var input;
        if (isModel) {
          var cur = String(it.value == null ? '' : it.value);
          var opts = ['<option value="">— не задано —</option>'];
          MODELS.forEach(function (m) { opts.push('<option value="' + esc(m) + '"' + (m === cur ? ' selected' : '') + '>' + esc(m) + '</option>'); });
          input = '<select id="set-' + i + '">' + opts.join('') + '</select>';
        } else {
          input = '<input id="set-' + i + '" value="' + esc(it.value == null ? '' : it.value) + '">';
        }
        return '<div class="item"><div class="grow"><div class="t">' + esc(it.name || it.key) + '</div>' +
          '<div class="d">' + esc(it.key) + ' — ' + esc(it.desc || '') + '</div></div>' +
          input + '<button class="btn sm" data-set="' + i + '">Применить</button></div>';
      }).join('') || '<div class="empty">настроек нет</div>';
      box.innerHTML = head + listHtml;
      box.querySelectorAll('[data-set]').forEach(function (b) {
        b.addEventListener('click', function () {
          var i = parseInt(b.getAttribute('data-set'), 10);
          var it = items[i];
          api('/setcfg', { key: it.key, value: $('set-' + i).value }, function () {
            b.textContent = '✓';
          }, function (e) { b.textContent = 'Отказ'; b.title = e.error || ''; });
        });
      });
    }, function () { var st = $('settings-list'); if (st) st.innerHTML = '<div class="empty">не удалось</div>'; });
  }, function () { var st = $('settings-list'); if (st) st.innerHTML = '<div class="empty">нет моделей</div>'; });
}

/* ---------- живой мост к роутеру ---------- */
function rget(target, cb) {
  api('/api/omni/router?target=' + encodeURIComponent(target), null, cb, cb);
}
function setBar(barId, valId, val, max, txt) {
  var b = $(barId), v = $(valId);
  if (!b || !v) return;
  var p = max > 0 ? Math.min(100, val / max * 100) : 0;
  b.style.width = p + '%';
  b.className = p > 90 ? 'hot' : (p > 70 ? 'warm' : '');
  v.textContent = txt;
}
function applyRouterUrl() {
  var ro = $('router-open');
  if (ro) ro.href = '/router/';
  fillRouterPort();
  paintModelPill();
}
function loadRouter() {
  if (!LLM_URL) api('/api/omni/settings?prog=agent&key=llm_url', null, function (d) {
    if (d && d.ok && d.data) { LLM_URL = String(d.data); applyRouterUrl(); }
  });
  else applyRouterUrl();
  rget('status', function (s) {
    var chip = $('router-chip');
    if (chip) chip.textContent = 'статус: ' + (s.program || '—');
    var def = $('rt-default'); if (def) def.textContent = s.default || '—';
    var act = $('rt-active'); if (act) act.textContent = s.ollama_active || s.active || s.default || '—';
    ROUTER = { provider: s.default || '', model: s.ollama_active || s.active || '' };
    paintModelPill();
    var prov = $('rt-provlist');
    if (prov) prov.innerHTML = (s.providers || []).map(function (p) {
      var dot = '<span class="dot ' + (p.available ? 'on' : '') + '"></span>';
      var btn = p.cloud ? '' :
        '<button class="btn sm ghost" data-rcmd="server_start" data-rprov="' + esc(p.name) + '">Старт</button>' +
        '<button class="btn sm ghost" data-rcmd="server_stop" data-rprov="' + esc(p.name) + '">Стоп</button>' +
        '<button class="btn sm ghost" data-rcmd="memory_free" data-rcmd-target="' + esc(p.name) + '">VRAM</button>';
      return '<div class="pcard">' + dot +
        '<div class="grow"><b>' + esc(p.name) + '</b> <span class="meta">' + esc(p.type || 'cloud') +
        (p.running ? ' · движок запущен' : '') + (p.available ? ' · доступен' : ' · недоступен') + '</span></div>' +
        btn + '</div>';
    }).join('') || '<div class="empty">провайдеров нет</div>';
    var rs = $('rt-providers');
    if (rs) {
      var lm = s.loaded_models || [];
      rs.innerHTML = (s.providers || []).map(function (p) {
        return '<div class="item"><div class="grow"><div class="name">' + esc(p.name) +
          '</div><div class="d">' + esc(p.type || 'cloud') + ' · ' + (p.available ? 'доступен' : 'нет') +
          (p.running ? ' · запущен' : '') + '</div></div></div>';
      }).join('') +
      (lm.length ? '<div class="item"><div class="grow"><div class="name">в памяти: ' +
        esc(lm.join(', ')) + '</div></div></div>' : '');
    }
    if (!s.ok && s.error) { var c2 = $('router-chip'); if (c2) c2.textContent = 'роутер: ' + s.error; }
  });
  rget('hw', function (h) {
    if (!h || !h.ok) return;
    var best = (h.adapters || []).slice().sort(function (a, b) { return (b.vram_total_mib || 0) - (a.vram_total_mib || 0); })[0] || {};
    var deg = function (v) { return (v === null || v === undefined) ? '—' : (v + ' °C'); };
    var used = h.vram_used_mib, vtot = h.vram_total_mib || best.vram_total_mib || 16384;
    setBar('rt-vrambar', 'rt-vramv', used < 0 ? 0 : (used || 0), vtot, (used === null || used < 0) ? '—' : (used + ' / ' + vtot + ' MiB'));
    var ram = h.ram || {};
    var rused = (ram.total_mb > 0 && ram.avail_mb >= 0) ? (ram.total_mb - ram.avail_mb) : 0;
    setBar('rt-rambar', 'rt-ramv', ram.load_pct < 0 ? 0 : (ram.load_pct || 0), 100, ram.total_mb > 0 ? (rused + ' / ' + ram.total_mb + ' МБ') : '—');
    var cp = h.cpu_pct;
    setBar('rt-cpubar', 'rt-cpuval', cp < 0 ? 0 : (cp || 0), 100, (cp === null || cp < 0) ? '—' : (cp + ' % · ' + deg(h.temp_cpu_c)));
    var gp = (best.pct !== null && best.pct !== undefined) ? best.pct : h.gpu_pct;
    var gt = (best.temp_c !== null && best.temp_c !== undefined) ? best.temp_c : h.temp_gpu_c;
    var nm = $('rt-gpuname'); if (nm) nm.textContent = best.name || 'GPU';
    setBar('rt-gpubar', 'rt-gpuval', gp < 0 ? 0 : (gp || 0), 100, (gp === null || gp < 0) ? '—' : (gp + ' % · ' + deg(gt)));
    var eng = $('rt-engines');
    if (eng) {
      eng.innerHTML = '<tr><th>Движок</th><th>PriorityClass</th></tr>';
      (h.processes || []).forEach(function (p) {
        var tr = eng.insertRow(-1);
        tr.insertCell(0).textContent = p.ProcessName || p.process || '?';
        tr.insertCell(1).textContent = p.Priority || p.priority || '—';
      });
    }
    var mem = $('router-memchip'); if (mem) mem.textContent = 'VRAM ' + ((used === null || used < 0) ? '—' : (used + ' / ' + vtot + ' MiB'));
    var misc = $('rt-misc'); if (misc) misc.textContent = 'control-порт: ' + (h.control_port || 'нет живого');
  });
  if (!RT_ROLES_LOADED) loadRouterRoles();
  if (!RT_MODELS_LOADED) loadRouterModels();
  if (!RT_ECO_LOADED) loadRouterEconomy();
}
function routerApply() {
  var selR = $('rt-role'), model = ($('rt-model') || {}).value || '';
  if (!selR || !model) return;
  api('/api/omni/settings', { prog: 'agent', key: 'model_' + selR.value, value: model }, function (d) {
    var msg = $('rt-msg');
    if (msg) msg.textContent = d.ok ? ('применено: ' + selR.value + ' → ' + model + ' · бэкап ' + (d.data && d.data.backup)) : ('отказ: ' + (d.error || ''));
  }, function (e) { var msg = $('rt-msg'); if (msg) msg.textContent = 'отказ: ' + (e.error || 'нет прав'); });
}
var RT_ROLES_LOADED = false, RT_MODELS_LOADED = false, RT_ECO_LOADED = false;
function routerCmd(obj, cb, err) {
  api('/api/omni/router', { target: 'cmd', cmd: obj }, cb, err);
}
function loadRouterRoles() {
  api('/api/omni/settings?prog=agent', null, function (d) {
    var cfg = (d && d.data) || {};
    var roles = Object.keys(cfg).filter(function (k) { return k.indexOf('model_') === 0; });
    var sel = $('rt-role');
    if (sel) {
      sel.innerHTML = '<option value="">— роль —</option>';
      roles.forEach(function (k) {
        var r = k.slice(6);
        var o = document.createElement('option'); o.value = r; o.textContent = r; sel.appendChild(o);
      });
      sel.onchange = function () {
        var mi = $('rt-model');
        if (mi) mi.value = cfg['model_' + sel.value] || '';
      };
    }
    RT_ROLES_LOADED = true;
  }, function () {});
}
function loadRouterModels() {
  routerCmd({ cmd: 'models_list' }, function (d) {
    var dl = $('rt-models');
    var models = (d && d.models) || [];
    if (dl) dl.innerHTML = models.map(function (m) {
      return '<option value="' + esc(m.name) + '">' + esc(m.provider || '') + '</option>';
    }).join('');
    RT_MODELS_LOADED = true;
  }, function () {});
}
function loadRouterEconomy() {
  var period = ($('rt-eco-period') || {}).value || 'week';
  routerCmd({ cmd: 'economy', period: period }, function (d) {
    var box = $('rt-wallet'); if (!box) return;
    if (!d || !d.ok) { box.textContent = 'кошелёк: ' + ((d && d.error) || 'нет данных'); return; }
    var t = d.totals || {};
    var bal = (d.balance_rub === null || d.balance_rub === undefined) ? '—' : (d.balance_rub + ' ₽');
    box.innerHTML =
      'провайдер: <b>' + esc(d.provider || '—') + '</b> · период: ' + esc(d.period || '') +
      '<br>расход (облако): <b>' + (d.cost_rub || 0).toFixed(2) + ' ₽</b> · баланс: <b>' + esc(String(bal)) + '</b>' +
      '<br>экономия (локально): <b>' + (d.saved_rub || 0).toFixed(2) + ' ₽</b>' +
      '<br>итого облако: ' + (t.cloud_cost_rub || 0).toFixed(2) + ' ₽ · локальная экономия: ' + (t.local_saved_rub || 0).toFixed(2) + ' ₽';
    RT_ECO_LOADED = true;
  }, function () {});
}
function routerQuickCmd(cmd, extra, label) {
  var obj = { cmd: cmd };
  if (extra) { for (var k in extra) obj[k] = extra[k]; }
  routerCmd(obj, function (d) {
    var m = $('rt-msg2');
    if (m) m.textContent = label + ': ' + (d && d.ok ? 'ок' : 'отказ') + ' · ' + ((d && (d.action || d.error)) || '');
    loadRouter();
  }, function (d) { var m = $('rt-msg2'); if (m) m.textContent = label + ': отказ ' + ((d && d.error) || 'нет прав'); });
}

/* ---------- инспектор БД ---------- */
var DB_ROWS = [], DB_COLS = [];
function loadDb() {
  api('/api/omni/db?db=' + encodeURIComponent(($('db-select') || {}).value || 'agent.sqlite'), null, function (d) {
    var box = $('db-tables');
    if (!box) return;
    if (!d.ok) { box.innerHTML = '<div class="empty">' + esc(d.error || '') + '</div>'; return; }
    var tables = d.data && d.data.tables ? d.data.tables : {};
    box.innerHTML = Object.keys(tables).map(function (name) {
      var t = tables[name];
      return '<div class="item"><div class="grow"><div class="name">' + esc(name) + '</div>' +
        '<div class="d">' + (t.rows || 0) + ' строк · ' + (t.columns || []).length + ' колонок</div></div>' +
        '<button class="btn sm ghost" data-peek="' + esc(name) + '">SELECT * LIMIT 20</button></div>';
    }).join('') || '<div class="empty">таблиц нет</div>';
    box.querySelectorAll('[data-peek]').forEach(function (b) {
      b.addEventListener('click', function () { runDbQuery('SELECT * FROM ' + b.getAttribute('data-peek') + ' LIMIT 20'); });
    });
  });
}
function runDbQuery(sql) {
  var db = (($('db-select') || {}).value) || 'agent.sqlite';
  api('/api/omni/db', { db: db, sql: sql, limit: parseInt(($('db-limit') || {}).value || '100', 10) }, function (d) {
    var out = $('db-out');
    if (!d.ok) { if (out) out.textContent = 'запрос: ' + (d.error || ''); return; }
    DB_COLS = d.data.columns || [];
    DB_ROWS = d.data.rows || [];
    renderDbTable();
    fillChartCol();
    renderChart();
    if (out) out.textContent = 'строк: ' + (d.data.count || 0) + ' · лимит ' + (d.data.limit || 100);
  }, function (e) { var out = $('db-out'); if (out) out.textContent = 'ошибка: ' + (e.error || ''); });
}
function renderDbTable() {
  var t = $('db-results');
  if (!t) return;
  var head = '<tr><th>#</th>' + DB_COLS.map(function (c, i) {
    return '<th data-col="' + i + '">' + esc(c) + '</th>';
  }).join('') + '</tr>';
  var body = DB_ROWS.map(function (r, ri) {
    return '<tr><td>' + (ri + 1) + '</td>' + r.map(function (v) { return '<td>' + esc(v) + '</td>'; }).join('') + '</tr>';
  }).join('');
  t.innerHTML = head + body;
  t.querySelectorAll('th[data-col]').forEach(function (th) {
    th.addEventListener('click', function () { sortDb(parseInt(th.getAttribute('data-col'), 10), th); });
  });
}
function sortDb(colIdx, th) {
  DB_ROWS.sort(function (a, b) {
    var x = a[colIdx], y = b[colIdx];
    var nx = parseFloat(x), ny = parseFloat(y);
    if (!isNaN(nx) && !isNaN(ny)) return nx - ny;
    return String(x) < String(y) ? -1 : 1;
  });
  var t = $('db-results');
  if (!t) return;
  var head = t.querySelector('tr');
  t.innerHTML = head.innerHTML;
  head.querySelectorAll('th').forEach(function (h) { if (h === th) h.className = 'sorted'; });
  renderDbTable();
}
function fillChartCol() {
  var sel = $('chart-col');
  if (!sel) return;
  sel.innerHTML = '<option value="">— колонка —</option>';
  DB_COLS.forEach(function (c, i) {
    var numeric = DB_ROWS.some(function (r) { return !isNaN(parseFloat(r[i])); });
    if (numeric) { var o = document.createElement('option'); o.value = i; o.textContent = c; sel.appendChild(o); }
  });
  if (DB_COLS.length) sel.value = '0';
}
function renderChart() {
  var svg = $('chart');
  if (!svg) return;
  var sel = $('chart-col');
  var ci = sel ? parseInt(sel.value, 10) : 0;
  if (isNaN(ci) || !DB_ROWS.length) { svg.innerHTML = ''; return; }
  var data = DB_ROWS.map(function (r) { return parseFloat(r[ci]) || 0; });
  var max = Math.max.apply(null, data) || 1;
  var W = 400, H = 220, kind = ($('chart-kind') || {}).value || 'bar';
  if (kind === 'bar') {
    var n = Math.min(data.length, 20);
    var bw = W / n;
    var parts = data.slice(0, n).map(function (v, i) {
      var h = Math.round((v / max) * (H - 20));
      return '<rect x="' + (i * bw + 2) + '" y="' + (H - h - 10) + '" width="' + (bw - 4) +
        '" height="' + h + '" fill="' + PALETTE[i % PALETTE.length] + '"></rect>';
    }).join('');
    svg.innerHTML = parts;
  } else {
    var total = data.reduce(function (s, v) { return s + v; }, 0) || 1;
    var cx = 110, cy = 110, R = 90, off = -Math.PI / 2, parts = [];
    data.slice(0, 12).forEach(function (v, i) {
      var ang = (v / total) * 2 * Math.PI;
      var a0 = off, a1 = off + ang; off = a1;
      var x0 = cx + R * Math.cos(a0), y0 = cy + R * Math.sin(a0);
      var x1 = cx + R * Math.cos(a1), y1 = cy + R * Math.sin(a1);
      var large = ang > Math.PI ? 1 : 0;
      parts.push('<path d="M' + cx + ',' + cy + ' L' + x0.toFixed(1) + ',' + y0.toFixed(1) +
        ' A' + R + ',' + R + ' 0 ' + large + ' 1 ' + x1.toFixed(1) + ',' + y1.toFixed(1) + ' Z" fill="' +
        PALETTE[i % PALETTE.length] + '"></path>');
    });
    svg.innerHTML = parts;
    var legend = $('chart-legend');
    if (legend) legend.innerHTML = 'сумма: <b>' + total + '</b>';
  }
}

/* ---------- диагностика ---------- */
var DIAG_PROG = '';
function loadDiag() {
  api('/api/health', null, function (d) {
    var w = d.watchdog || {};
    var st = $('watch-state'); if (st) st.textContent = w.alive ? 'жив' : 'не найден';
    var pid = $('watch-pid'); if (pid) pid.textContent = w.pid || '—';
    var start = $('watch-started'); if (start) start.textContent = w.started || '—';
    var hr = $('health-router'); if (hr) hr.textContent = d.router ? 'жив (' + (routerPort() || '—') + ')' : 'нет';
    var ho = $('health-ollama'); if (ho) ho.textContent = d.ollama ? 'жив (11434)' : 'нет';
    var up = $('diag-updated'); if (up) up.textContent = 'обновлено ' + (d.stamp || '—');
  });
  var sel = $('diag-prog');
  if (sel && sel.options.length <= 1) {
    api('/api/subprograms', null, function (d) {
      if (d && d.subprograms) d.subprograms.forEach(function (p) {
        var o = document.createElement('option'); o.value = p.id; o.textContent = p.title || p.id; sel.appendChild(o);
      });
    });
  }
  api('/api/omni/reports', null, function (d) {
    var box = $('diag-reports');
    if (!box) return;
    var rep = d.data || [];
    box.innerHTML = rep.map(function (r) {
      return '<div class="item"><div class="grow"><div class="name">' + esc(r.name) + '</div>' +
        '<div class="d">' + (r.size || 0) + ' Б · ' + esc(r.mtime) + '</div></div></div>';
    }).join('') || '<div class="empty">отчётов нет</div>';
  });
  loadDiagLog();
  loadSelfDiag();
}
function loadDiagLog() {
  var prog = DIAG_PROG || 'agent';
  api('/api/omni/logs', { prog: prog, tail: 40, search: ($('diag-search') || {}).value || '' }, function (d) {
    var el = $('diag-log');
    if (!el) return;
    if (!d.ok) { el.textContent = 'логов нет: ' + prog; return; }
    var tail = (d.data && d.data.tail) ? d.data.tail : [];
    var m = (d.data && d.data.matches) ? d.data.matches : [];
    el.textContent = (m.length ? m.join('\n') : tail.join('\n'));
  });
}

/* ---------- самодиагностика витрины: ручки контракта реестра (UP-009) ---------- */
var SELF_PORTS = ['ollama', 'router', 'creoson'];
var SELF_GET = ['/health', '/api/contract', '/api/checks', '/api/checks/reports'];
var SELF_POST = ['/api/checks/run'];
function noteSelf(txt) {
  var el = $('diag-out');
  if (el) el.textContent = 'Самодиагностика: ' + txt;
}
function isSelfPath(p) { return SELF_GET.indexOf(p) >= 0 || SELF_POST.indexOf(p) >= 0; }
function renderContract(d) {
  var el = $('diag-contract');
  if (!el) return;
  var rows = [];
  Object.keys(d.levels_get || {}).forEach(function (p) { rows.push(['GET', p, d.levels_get[p]]); });
  Object.keys(d.levels_post || {}).forEach(function (p) { rows.push(['POST', p, d.levels_post[p]]); });
  Object.keys(d.aliases_get || {}).forEach(function (p) { rows.push(['GET', p, 'алиас → ' + d.aliases_get[p]]); });
  el.innerHTML = rows.map(function (r) {
    return '<div class="item"><div class="grow"><div class="name" style="color:' +
      (isSelfPath(r[1]) ? 'var(--text)' : 'var(--muted)') + '">' + esc(r[0] + ' ' + r[1] + ' → ' + r[2]) +
      '</div></div></div>';
  }).join('') || '<div class="empty">реестр пуст</div>';
}
function renderSelfChecks(d) {
  var el = $('diag-selfchecks');
  if (!el) return;
  var list = d.checks || [];
  el.innerHTML = list.map(function (c) {
    return '<div class="item"><div class="grow"><div class="name">' + esc(c.id) + '</div>' +
      '<div class="d">' + esc(c.title) + ' · область ' + esc(c.scope) + ' · важность ' + esc(c.severity) + '</div></div></div>';
  }).join('') || '<div class="empty">проверок нет</div>';
}
function loadSelfDiag() {
  if (!hasToken()) { noteSelf('нужен токен'); return; }
  api('/api/contract', null, renderContract, function (e) { noteSelf('контракт: ' + (e.error || 'отказ')); });
  api('/api/checks', null, renderSelfChecks, function (e) { noteSelf('проверки: ' + (e.error || 'отказ')); });
  api('/health', null, function (d) {
    if (d.error) { noteSelf('health: ' + d.error); return; }
    var ports = [];
    Object.keys(d).forEach(function (k) { if (SELF_PORTS.indexOf(k) >= 0) ports.push(k + '=' + (d[k] ? 'жив' : 'нет')); });
    noteSelf('health жив' + (ports.length ? ' · ' + ports.join(' ') : ''));
  }, function (e) { noteSelf('health: ' + (e.error || 'отказ')); });
}
function runChecksContract() {
  if (!hasToken()) { noteSelf('нужен токен'); return; }
  noteSelf('прогон: POST /api/checks/run …');
  api('/api/checks/run', { report: true }, function (d) {
    if (d.error) { noteSelf('ОТКАЗ: ' + d.error); return; }
    var bad = (d.rows || []).filter(function (r) { return !r.ok; }).map(function (r) { return r.id; });
    noteSelf('прогон ' + d.passed + '/' + d.checks + ' (' + (d.percent == null ? '—' : d.percent.toFixed(0) + ' %') +
      ')' + (bad.length ? ' · провалы: ' + bad.join(', ') : '') + ' · отчёт: ' + (d.report || 'не писан'));
  }, function (e) { noteSelf('ОТКАЗ: ' + (e.error || 'нет прав')); });
}

/* ---------- вход ---------- */
function showApp() {
  var ls = $('login-screen'); if (ls) ls.style.display = 'none';
  var app = $('app'); if (app) app.style.display = 'flex';
  loadStatus();
  loadPrograms(true);
  loadModels();
  refreshSpark();
  setTab('chat');
  var ci = $('chat-input'); if (ci) ci.focus();
  if (!$('chat-msgs').children.length) chatAdd('Здравствуйте. Спросите агента.', false);
}
function login() {
  var lg = ($('login-login').value || '').trim();
  var pw = $('login-pw').value || '';
  $('login-err').style.display = 'none';
  api('/login', { login: lg, pw: pw }, function (d) {
    if (!d.ok) { $('login-err').style.display = 'block'; return; }
    TK = d.token; localStorage.setItem('agent_token', TK); ME = d; showApp();
  }, function () { $('login-err').style.display = 'block'; });
}
function register() {
  var lg = ($('login-login').value || '').trim();
  var pw = $('login-pw').value || '';
  api('/register', { login: lg, pw: pw }, function (d) { alert(d.msg || 'готово'); },
    function (e) { alert('регистрация: ' + (e.error || 'только админ')); });
}
function logout() {
  TK = ''; ME = null; localStorage.removeItem('agent_token');
  var app = $('app'); if (app) app.style.display = 'none';
  var ls = $('login-screen'); if (ls) ls.style.display = 'flex';
  var box = $('chat-msgs'); if (box) box.innerHTML = '';
}

/* ---------- инициализация ---------- */
window.addEventListener('DOMContentLoaded', function () {
  document.querySelectorAll('.sb-item').forEach(function (i) {
    i.addEventListener('click', function () { setTab(i.getAttribute('data-tab')); });
  });
  document.querySelectorAll('[data-tab-jump]').forEach(function (b) {
    b.addEventListener('click', function () { setTab(b.getAttribute('data-tab-jump')); });
  });
  var sbtn = $('sb-collapse');
  if (sbtn) sbtn.addEventListener('click', function () { $('sidebar').classList.toggle('collapsed'); });
  document.addEventListener('click', function (e) {
    var el = e.target.closest('[data-act]');
    if (el) dispatch(el);
  });
  $('btn-do-login').addEventListener('click', login);
  $('btn-do-reg').addEventListener('click', register);
  $('btn-logout').addEventListener('click', logout);
  $('login-pw').addEventListener('keydown', function (e) { if (e.key === 'Enter') login(); });
  $('btn-send').addEventListener('click', chatSend);
  $('btn-stop').addEventListener('click', chatStop);
  $('btn-clear-output').addEventListener('click', chatClear);
  $('chat-attach-btn').addEventListener('click', function () { $('chat-attach').click(); });
  $('chat-attach').addEventListener('change', function (e) {
    var f = e.target.files && e.target.files[0];
    $('chat-attach-name').textContent = f ? f.name : '';
  });
  $('btn-refresh').addEventListener('click', function () { loadStatus(); loadPrograms(true); });
  $('tool-search').addEventListener('input', renderTools);
  $('tool-group').addEventListener('change', renderTools);
  $('tool-run-btn').addEventListener('click', runTool);
  $('programs-search').addEventListener('input', function () { loadPrograms(); });
  $('people-refresh').addEventListener('click', loadPeople);
  $('btn-add-user').addEventListener('click', addUser);
  $('settings-refresh').addEventListener('click', loadSettings);
  var msel = $('model-select'); if (msel) msel.addEventListener('change', modelChanged);
  var cms = $('chat-mode'); if (cms) cms.addEventListener('change', modeChanged);
  var run = $('run-checks'); if (run) run.addEventListener('click', runChecksContract);
  var cl = $('btn-checks-list'); if (cl) cl.addEventListener('click', function () { maintRun('checks_list', {}, 'Список проверок'); });
  var gs = $('btn-git-status'); if (gs) gs.addEventListener('click', function () { maintRun('git_status', {}, 'Git-статус'); });
  var gp = $('btn-git-pull'); if (gp) gp.addEventListener('click', function () { maintRun('git_pull', {}, 'Обновление (git pull)'); });
  var mr = $('maint-refresh'); if (mr) mr.addEventListener('click', function () { maintRun('git_status', {}, 'Git-статус'); });
  var rr = $('rules-refresh'); if (rr) rr.addEventListener('click', loadRules);
  var ra = $('rule-add'); if (ra) ra.addEventListener('click', ruleAdd);
  var rs = $('rules-save'); if (rs) rs.addEventListener('click', function () { rulesSave(); });
  var ns = $('btn-new-session'); if (ns) ns.addEventListener('click', newSession);
  var ho = $('btn-handover'); if (ho) ho.addEventListener('click', handover);
  var mc = $('modal-close'); if (mc) mc.addEventListener('click', closeModal);
  var md = $('modal'); if (md) md.addEventListener('click', function (e) { if (e.target === md) closeModal(); });
  var rt = $('rt-apply'); if (rt) rt.addEventListener('click', routerApply);
  document.addEventListener('click', function (e) {
    var t = e.target; if (!t || !t.getAttribute) return;
    var c = t.getAttribute('data-rcmd'); if (!c) return;
    var prov = t.getAttribute('data-rprov') || '';
    var tgt = t.getAttribute('data-rcmd-target') || prov;
    if (c === 'server_start' || c === 'server_stop') routerQuickCmd(c, { provider: prov }, c);
    else if (c === 'memory_free') routerQuickCmd(c, { target: tgt }, c);
  });
  var vf = $('rt-vram-free'); if (vf) vf.addEventListener('click', function () { routerQuickCmd('memory_free', { target: 'strata' }, 'VRAM'); });
  var un = $('rt-unload'); if (un) un.addEventListener('click', function () {
    var model = ($('rt-model') || {}).value || (ROUTER && ROUTER.model) || '';
    if (!model) { var m = $('rt-msg2'); if (m) m.textContent = 'укажите модель'; return; }
    routerQuickCmd('model_unload', { model: model }, 'unload');
  });
  var er = $('rt-eco-refresh'); if (er) er.addEventListener('click', loadRouterEconomy);
  var ep = $('rt-eco-period'); if (ep) ep.addEventListener('change', loadRouterEconomy);
  var db = $('db-run'); if (db) db.addEventListener('click', function () { runDbQuery(($('db-sql').value || '').trim()); });
  $('db-refresh').addEventListener('click', loadDb);
  $('chart-kind').addEventListener('change', renderChart);
  $('chart-col').addEventListener('change', renderChart);
  $('diag-refresh').addEventListener('click', loadDiag);
  var ds = $('diag-selfdiag-btn'); if (ds) ds.addEventListener('click', loadSelfDiag);
  $('diag-log-run').addEventListener('click', loadDiagLog);
  $('db-select').addEventListener('change', loadDb);
  $('diag-prog').addEventListener('change', function (e) { DIAG_PROG = e.target.value; loadDiagLog(); });
  document.addEventListener('keydown', function (e) {
    if (e.ctrlKey && e.key.toLowerCase() === 'k') { e.preventDefault(); setTab('tools'); var f = $('tool-search'); if (f) f.focus(); }
    if (e.ctrlKey && e.key === 'Enter') { e.preventDefault(); chatSend(); }
    if (e.key === 'Escape') {
      if ($('modal') && $('modal').style.display === 'flex') { closeModal(); return; }
      if (STREAM_CTRL) chatStop();
    }
  });
  if (hasToken()) showApp(); else { var ls = $('login-screen'); if (ls) ls.style.display = 'flex'; }
  setInterval(pollSteps, 2000);
  setInterval(function () { var scr = $('screen-router'); if (hasToken() && scr && scr.classList.contains('active')) loadRouter(); }, 6000);
});
