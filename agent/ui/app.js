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
var q = new URLSearchParams(location.search);            // V243: ?token= — автоподстановка токена
if (q.get('token')) localStorage.setItem('agent_token', q.get('token'));
var TK = localStorage.getItem('agent_token') || '';
var ME = null;
var AUTH_DEAD = false;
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
  var ctrl = (typeof AbortController !== 'undefined') ? new AbortController() : null;
  if (ctrl) opts.signal = ctrl.signal;
  var finished = false;
  var timer = setTimeout(function () { if (ctrl) ctrl.abort(); }, 45000);
  function fin() { if (!finished) { finished = true; clearTimeout(timer); } }
  if (body) { opts.headers['Content-Type'] = 'application/json'; opts.body = JSON.stringify(body); }
  fetch(BASE + path, opts).then(function (r) {
    return r.text().then(function (t) {
      var d;
      try { d = JSON.parse(t); } catch (e) { d = { raw: t, status: r.status }; }
      if (!r.ok) {
        d.error = d.error || ('HTTP ' + r.status); fin();
        if (r.status === 401 && path.indexOf('/login') !== 0) {
          authExpired('Токен недействителен или истёк. Войдите снова.');
          return null;
        }
        if (errCb) errCb(d); return null;
      }
      return d;
    });
  }).then(function (d) { fin(); if (d && cb) cb(d); })
    .catch(function (e) {
      fin();
      if (errCb) errCb({ error: e && e.name === 'AbortError' ? 'таймаут запроса' : (e && e.message) || 'сеть' });
    });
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
else if(a=='sess-filter'){SESS_FILTER=el.getAttribute('data-val');loadSessions();}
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
function loadRulesMd() {
  api('/api/rules_md', null, function (d) {
    var sel = $('rules-md-select'); if (!sel) return;
    var files = (d && d.files) || [];
    sel.innerHTML = '<option value="">— выберите файл —</option>' + files.map(function (f) {
      return '<option value="' + esc(f) + '">' + esc(f) + '</option>';
    }).join('');
  }, function (e) { var st = $('rules-status'); if (st) st.textContent = 'md: ' + (e.error || ''); });
}
function showRulesMd() {
  var sel = $('rules-md-select'); var rel = sel ? sel.value : '';
  if (!rel) return;
  api('/api/rules_md?path=' + encodeURIComponent(rel), null, function (d) {
    var pv = $('rules-preview');
    if (pv) pv.textContent = (d && d.ok) ? (d.text || '(пусто)') : ('ошибка: ' + ((d && d.error) || ''));
    var st = $('rules-status');
    if (st && d && d.ok) st.textContent = rel + ' · ' + (d.chars || 0) + ' симв.';
  }, function (e) { var pv = $('rules-preview'); if (pv) pv.textContent = 'ошибка: ' + (e.error || ''); });
}
function ruleRemove(path) { rulesSave(RULES.files.filter(function (x) { return x !== path; })); }
function ruleAttach() {
  var sel = $('rules-md-select');
  var rel = sel ? sel.value : '';
  var st = $('rules-status');
  if (!rel) { if (st) st.textContent = 'выберите .md из D:\\AI\\repo'; return; }
  var full = 'D:\\AI\\repo\\' + rel.replace(/\//g, '\\');
  var files = RULES.files.slice();
  var has = files.some(function (x) { return String(x).toLowerCase() === full.toLowerCase(); });
  if (!has) files.push(full);
  rulesSave(files);
}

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
  if (tabId === 'overview') { loadStatus(); loadPrograms(true); loadTools(); refreshSpark(); loadSessions(); }
  if (tabId === 'tools') loadTools();
  if (tabId === 'programs') loadPrograms();
  if (tabId === 'people') loadPeople();
  if (tabId === 'settings') loadSettings();
  if (tabId === 'rules') { loadRules(); loadRulesMd(); }
  if (tabId === 'router') loadRouter();
  if (tabId === 'db') loadDb();
  if (tabId === 'diag') loadDiag();
  if (tabId === 'workers') loadWorkers();
  if (tabId === 'chat') { var ci = $('chat-input'); if (ci) ci.focus(); }
  // 17.12.2026 (слово владельца): Река/Цветок-Роза — вкладки окна PLM, в навигации пульта их нет.
  // ensureEmbed ниже не переписан: он оставался вызываемым только из пульта (setTab), вызов снят;
  // из окна PLM работает свой loadEmbed в plm.js (факт: ensureEmbed из PLM не вызывался).
}
function ensureEmbed(tabId) {
  var f = $('embed-' + tabId);
  if (f && !f.getAttribute('src') && f.getAttribute('data-src')) {
    var u = f.getAttribute('data-src');
    u += (u.indexOf('?') >= 0 ? '&' : '?') + 'v=V251&token=' + encodeURIComponent(TK || '');
    f.setAttribute('src', u);
  }
}
function loadWorkers() {
  api('/api/plm/workers', null, function (d) {
    var up = $('workers-updated'); if (up) up.textContent = d.ok ? new Date().toLocaleTimeString() : 'ошибка';
    var box = $('workers-box');
    if (box) {
      box.textContent = (d.workers || []).map(function (w) {
        var parts = [w.name, w.running ? 'работает' : 'ожидает'];
        if (w.progress) parts.push(w.progress);
        if (w.counts) parts.push('rows=' + (w.counts.models_total || w.counts.models || w.counts.row_count || '?'));
        if (w.stop_requested) parts.push('стоп-файл запрошен');
        if (w.error) parts.push('ошибка: ' + w.error);
        return parts.join(' · ');
      }).join('\n') || '—';
    }
    var z = $('workers-zone');
    if (z) {
      var b = d.bands || {};
      z.textContent = Object.keys(b).filter(function (k) { return k !== 'counter_fallback'; }).map(function (k) {
        var v = b[k];
        return k + ': зелёная ≤' + v.green_max + '%, жёлтая до ' + v.downshift + '%, красная >' + v.stop + '%';
      }).join(' | ') || 'bands нет';
    }
    var ss = $('workers-sessions');
    if (ss) {
      ss.textContent = (d.sessions || []).slice(0, 40).map(function (s) {
        return s.sid + ' ' + (s.kind || '') + ' ' + (s.status || '') + ' ' +
               (s.pct == null ? '?' : s.pct + '%') + ' — ' + (s.zone || 'UNKNOWN');
      }).join('\n') || (d.sessions_error || '—');
    }
    var sc = d.schedule;
    var sd = $('workers-schedule');
    if (sd) {
      sd.textContent = sc ? ((sc.enabled ? 'включено' : 'выключено') + ' · время ' + sc.schedule_time +
        ' · дни ' + (sc.days || []).join(',') + ' · режим ' + sc.mode +
        ' · пересчёт индексов: ' + (sc.recalc_indexes ? 'да' : 'нет') +
        ' · защита часов: ' + (sc.quiet_hours_protection ? 'да' : 'нет') +
        ' · след. ' + (sc.next_run_at || '—') + ' · последний ' + (sc.last_run_at || '—') +
        ' · ' + (sc.last_result || '—')) : (d.schedule_error || 'нет данных');
    }
    if (sc) {
      var en = $('workers-sch-enabled'); if (en) en.checked = !!sc.enabled;
      var tm = $('workers-sch-time'); if (tm) tm.value = sc.schedule_time || '';
      var dy = $('workers-sch-days'); if (dy) dy.value = (sc.days || []).join(',');
      var qt = $('workers-sch-quiet'); if (qt) qt.checked = !!sc.quiet_hours_protection;
    }
  });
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
  ['ollama', 'creoson', 'agent', 'router'].forEach(function (k) {
    var el = $('ind-' + k); if (!el) return;
    var on = k === 'agent' ? !!d.up_agent : (k === 'ollama' ? d.up_ollama :
             (k === 'router' ? d.up_router : d.up_creoson));
    el.classList.toggle('up', on); el.classList.toggle('down', !on);
  });
  var cr = $('ind-creoson');
  if (cr) { cr.style.cursor = 'pointer'; cr.title = 'Клик — запустить службу Creoson'; cr.onclick = startCreoson; }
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
  } else if (hasToken()) {
    authExpired('Сессия истекла: сервер не узнал токен. Войдите снова.');
  }
  var ov = $('ov-updated'); if (ov) ov.textContent = 'обновлено ' + new Date().toLocaleTimeString('ru-RU');
}
function loadStatus() { api('/status', null, function (d) { updateStatus(d); }); }
function startCreoson() {
  var cr = $('ind-creoson'); if (cr) cr.title = 'Creoson: запускаю…';
  api('/api/creoson/start', {}, function () {
    if (cr) cr.title = 'Клик — запустить службу Creoson';
    loadStatus();
  }, function () { if (cr) cr.title = 'Creoson не поднялся'; });
}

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
    if (CUR_PROG && PANEL) renderQuickCommands(CUR_PROG.id);
    if (!CUR_TOOL && TOOLS.length && $('screen-tools') && $('screen-tools').classList.contains('active')) {
      selectTool(TOOLS[0].name);
    }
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
    var sel = (CUR_TOOL && CUR_TOOL.name === t.name) ? ' sel' : '';
    return '<div class="item' + sel + '" data-tool="' + esc(t.name) + '" style="cursor:pointer">' +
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
  var py = s.replace(/'/g, '"').replace(/\bTrue\b/g, 'true').replace(/\bFalse\b/g, 'false')
    .replace(/\bNone\b/g, 'null');
  try { return JSON.parse(py); } catch (e) { return null; }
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
  var tl = $('tools-list');
  if (tl) tl.querySelectorAll('[data-tool]').forEach(function (el) {
    el.classList.toggle('sel', el.getAttribute('data-tool') === name);
  });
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
  var pbtn = $('tool-prog-btn');
  var parent = programForTool(t.name);
  if (pbtn) {
    pbtn.style.display = parent ? 'inline-flex' : 'none';
    pbtn.textContent = parent ? ('Настройки программы «' + parent.id + '» →') : 'Настройки родительской программы →';
    pbtn.onclick = parent ? function () { setTab('programs'); selectProgram(parent.id); } : null;
  }
  $('tool-result').textContent = 'Готов к запуску.';
}
function programForTool(name) {
  var best = null;
  (PROGS || []).forEach(function (p) {
    if (!p || !p.id) return;
    if (name === p.id || name.indexOf(p.id + '_') === 0) {
      if (!best || p.id.length > best.id.length) best = p;
    }
  });
  return best;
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
var PROG_GROUPS = [];
var CUR_PROG = null;
var PANEL = null;
var PROG_CONTRACT = null;
var PROG_SETTINGS = {};
var PROG_SETTINGS_ORIG = {};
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
    var list = d.programs || d.data || [];
    PROGS = list;
    PROG_GROUPS = d.groups || [];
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
    fillProgramGroupFilter();
    loadWindows(function () {
      renderPrograms();
      if ((!CUR_PROG || !PROGS.some(function (p) { return p.id === CUR_PROG.id; })) && list.length) {
        selectProgram(list[0].id);
      }
    });
  }, function (e) {
    var box = $('programs-list');
    if (box) box.innerHTML = '<div class="empty">' + esc(e.error || 'программы не прочитаны') + '</div>';
  });
}
var SESS_FILTER = 'active24';
function loadSessions() {
  var box = $('ov-sessions');
  if (!box) return;
  document.querySelectorAll('[data-act="sess-filter"]').forEach(function (b) {
    b.classList.toggle('ghost', b.getAttribute('data-val') !== SESS_FILTER);
  });
  api('/api/sessions?f=' + encodeURIComponent(SESS_FILTER), null, function (d) {
    var items = d.items || [];
    var cnt = $('ov-sessions-count');
    if (cnt) cnt.textContent = 'активных: ' + (d.active || 0) + ' · показаны ' + (d.shown || items.length) +
      ' из ' + (d.count || items.length) + ' (фильтр: ' + (d.filter || SESS_FILTER) + ')';
    box.innerHTML = items.map(function (s) {
      var cls = s.color === 'red' ? 'danger' : (s.color === 'yellow' ? 'warn' : '');
      var bc = s.color === 'red' ? 'err' : (s.color === 'yellow' ? 'warn' : 'ok');
      var pr = (s.steps_to_downshift === null || s.steps_to_downshift === undefined) ? '—'
        : (s.steps_to_downshift < 0 ? 'порог пройден' : s.steps_to_downshift);
      return '<div class="item"><div class="grow"><div class="name">' + esc(s.sid) +
        '</div><div class="d">' + esc(s.instance || '—') + ' · ' + esc(s.status || '—') +
        ' · до 90%: ' + pr + '</div></div>' +
        '<span class="mini-ctx ' + cls + '"><i style="width:' + Math.min(100, s.pct) + '%"></i></span>' +
        '<span class="badge ' + bc + '">' + s.pct + '%</span>' +
        '<span class="badge">защита: ' + esc(s.protection || 'нет данных') + '</span></div>';
    }).join('') || '<div class="empty">реестр пуст</div>';
  }, function (e) {
    box.innerHTML = '<div class="empty">' + esc(e.error || 'реестр не прочитан') + '</div>';
  });
}
function fillProgramGroupFilter() {
  var sel = $('programs-group'); if (!sel) return;
  var cur = sel.value;
  var opts = '<option value="">все группы (' + PROGS.length + ')</option>';
  PROG_GROUPS.forEach(function (g) {
    var n = PROGS.filter(function (p) { return p.group === g.id; }).length;
    opts += '<option value="' + esc(g.id) + '">' + esc((g.icon || '') + ' ' + g.title + ' (' + n + ')') + '</option>';
  });
  sel.innerHTML = opts;
  sel.value = cur;
}
function renderPrograms() {
  var q = ((($('programs-search') || {}).value) || '').toLowerCase().trim();
  var g = ((($('programs-group') || {}).value) || '');
  var box = $('programs-list');
  if (!box) return;
  var rows = PROGS.filter(function (p) {
    if (g && p.group !== g) return false;
    if (!q) return true;
    return (p.title + ' ' + p.id + ' ' + (p.group || '') + ' ' + (p.engine || '')).toLowerCase().indexOf(q) >= 0;
  });
  if (!rows.length) { box.innerHTML = '<div class="empty">Ничего не найдено</div>'; return; }
  box.innerHTML = rows.map(function (p) {
    var sel = (CUR_PROG && CUR_PROG.id === p.id) ? ' sel' : '';
    var st = p.pid ? '<span class="badge ok">PID ' + p.pid + '</span>' : '<span class="badge">готова</span>';
    return '<div class="item' + sel + '" data-prog="' + esc(p.id) + '"><div class="grow">' +
      '<div class="t">' + esc(p.title) + '</div>' +
      '<div class="d">id: <span class="mono">' + esc(p.id) + '</span> · ' + esc(p.group || '') + '</div></div>' + st + '</div>';
  }).join('');
  box.querySelectorAll('[data-prog]').forEach(function (el) {
    el.addEventListener('click', function () { selectProgram(el.getAttribute('data-prog')); });
  });
}
function selectProgram(id) {
  var p = PROGS.filter(function (x) { return x.id === id; })[0];
  if (!p) return;
  CUR_PROG = p;
  PROG_CONTRACT = null;
  PROG_SETTINGS = {};
  PROG_SETTINGS_ORIG = {};
  renderPrograms();
  var empty = $('prog-empty'), detail = $('prog-detail');
  if (empty) empty.style.display = 'none';
  if (detail) detail.style.display = 'block';
  $('prog-title').textContent = p.title || p.id;
  $('prog-meta').textContent = 'id ' + p.id + ' · группа ' + (p.group || '—') +
    (p.engine ? ' · ' + p.engine : '');
  var st = $('prog-status');
  if (st) { st.textContent = p.pid ? ('PID ' + p.pid) : 'готова'; st.className = 'badge' + (p.pid ? ' ok' : ''); }
  var noWindow = CLASS_B.indexOf(id) >= 0;
  var canWin = WINDOWS.indexOf(id) >= 0 && !noWindow;
  var gbtn = $('prog-gui');
  if (gbtn) { gbtn.disabled = !canWin; gbtn.title = canWin ? '' : 'у программы нет GUI-окна'; }
  PANEL = { cmd: $('prog-cmd'), argsBox: $('prog-cmd-args'), out: $('prog-out'),
    settings: $('prog-settings'), form: $('prog-settings-form'), msg: $('prog-settings-msg'),
    quick: $('prog-quick'), log: $('prog-log'), reports: $('prog-reports'),
    timeout: $('prog-timeout'), cmds: [] };
  $('prog-desc').textContent = 'Читаю README…';
  $('prog-settings-msg').textContent = '';
  var raw = $('prog-settings-raw'); if (raw) { raw.checked = false; }
  var sform = $('prog-settings-form'); if (sform) { sform.innerHTML = ''; sform.style.display = 'none'; }
  var sta = $('prog-settings'); if (sta) { sta.value = ''; sta.style.display = 'none'; }
  var qk = $('prog-quick'); if (qk) qk.innerHTML = '';
  var pcmd = $('prog-cmd'); if (pcmd) pcmd.innerHTML = '<option value="">— команда —</option>';
  var pargs = $('prog-cmd-args'); if (pargs) pargs.innerHTML = '';
  var pout = $('prog-out'); if (pout) pout.textContent = '—';
  var plog = $('prog-log'); if (plog) plog.textContent = '—';
  var prep = $('prog-reports'); if (prep) prep.innerHTML = '<div class="empty">Загрузка отчётов…</div>';
  loadProgramReadme(id);
  loadProgramContract(id);
  loadProgramCommands(id);
  loadPanelSettings(id);
  loadPanelLog(id);
  loadPanelReports(id);
}
function loadProgramReadme(id) {
  api('/api/program_readme?id=' + encodeURIComponent(id), null, function (d) {
    if (!CUR_PROG || CUR_PROG.id !== id) return;
    var t = String(d.text || '').replace(/^---[\s\S]*?---\s*/, '').trim();
    $('prog-desc').textContent = t ? t.slice(0, 900) : 'README не найден.';
  }, function (e) {
    if (CUR_PROG && CUR_PROG.id === id) $('prog-desc').textContent = 'README: ' + (e.error || 'не прочитан');
  });
}
function loadProgramContract(id) {
  api('/api/program_contract?id=' + encodeURIComponent(id), null, function (d) {
    if (!CUR_PROG || CUR_PROG.id !== id) return;
    PROG_CONTRACT = d.contract || null;
    renderSettingsForm();
    fillCommandsFromContract(id);
    renderQuickCommands(id);
  }, function () {
    if (CUR_PROG && CUR_PROG.id === id) { PROG_CONTRACT = null; renderSettingsForm(); }
  });
}
function fillCommandsFromContract(id) {
  if (!PANEL || !CUR_PROG || CUR_PROG.id !== id || !PROG_CONTRACT) return;
  if (PANEL.cmds && PANEL.cmds.length) return;
  var cmds = PROG_CONTRACT.commands || [];
  if (!cmds.length) return;
  PANEL.cmds = cmds.map(function (c) {
    return { cmd: String(c), doc: '', write: false, params: null };
  });
  PANEL.cmd.innerHTML = '<option value="">— команда —</option>' + PANEL.cmds.map(function (c) {
    return '<option value="' + esc(c.cmd) + '">' + esc(c.cmd) + '</option>';
  }).join('');
  renderQuickCommands(id);
}
function renderQuickCommands(id) {
  if (!PANEL || !CUR_PROG || CUR_PROG.id !== id) return;
  var box = $('prog-quick'); if (!box) return;
  var items = [], seen = {};
  ((PROG_CONTRACT && PROG_CONTRACT.commands) || []).forEach(function (c) {
    c = String(c || '').trim();
    if (!c || seen['c:' + c]) return;
    seen['c:' + c] = 1;
    items.push({ type: 'cmd', name: c });
  });
  (TOOLS || []).forEach(function (t) {
    if (!t || !t.name) return;
    var related = (t.name === id || t.name.indexOf(id + '_') === 0);
    if (!related || seen['t:' + t.name]) return;
    if (t.kind === 'act' || t.approval ||
        (t.params && Object.keys(t.params).indexOf('apply') >= 0)) return;
    seen['t:' + t.name] = 1;
    items.push({ type: 'tool', name: t.name });
  });
  if (!items.length) {
    box.innerHTML = '<span class="sub" style="color:var(--muted);font-size:11.5px">' +
      'Быстрых команд нет: tool.json без commands, связанных read-инструментов Агента не найдено.</span>';
    return;
  }
  box.innerHTML = '<span class="sub" style="color:var(--muted);font-size:11.5px">Быстрый запуск:</span>' +
    items.slice(0, 14).map(function (it, i) {
      return '<button class="btn sm ghost" data-qtype="' + it.type + '" data-qidx="' + i +
        '" data-qname="' + esc(it.name) + '" title="' + esc(it.type === 'cmd' ? 'API-команда из tool.json' : 'инструмент Агента') +
        '">' + (it.type === 'cmd' ? '▶ ' : '⚙ ') + esc(it.name) + '</button>';
    }).join('');
  box.querySelectorAll('[data-qtype]').forEach(function (b) {
    b.addEventListener('click', function () {
      if (!CUR_PROG || CUR_PROG.id !== id) return;
      var nm = b.getAttribute('data-qname');
      if (b.getAttribute('data-qtype') === 'cmd') quickProgramCommand(id, nm, b);
      else quickProgramTool(id, nm, b);
    });
  });
}
function quickProgramCommand(id, cmd, btn) {
  if (!PANEL || !CUR_PROG || CUR_PROG.id !== id) return;
  if (/(set|run|apply|write|delete|rename|create|start|stop|purge)/i.test(cmd) &&
      !confirm('Команда «' + cmd + '» может менять дом. Запустить?')) return;
  if (btn) btn.disabled = true;
  PANEL.out.textContent = 'выполняю ' + cmd + ' (API-мост с автостартом)…';
  api('/tool', { name: 'prog_bridge_call', args: { program: id, cmd: cmd, params: {},
    timeout: parseInt((PANEL.timeout && PANEL.timeout.value) || '120', 10), start: 1 } }, function (d) {
    if (btn) btn.disabled = false;
    if (PANEL && CUR_PROG && CUR_PROG.id === id) {
      renderResult(PANEL.out, d.result);
      loadProgramCommands(id, true);
    }
  }, function (e) {
    if (btn) btn.disabled = false;
    if (PANEL && CUR_PROG && CUR_PROG.id === id) renderResult(PANEL.out, 'отказ: ' + (e.error || ''));
  });
}
function bridgeAction(id, name) {
  if (!PANEL || !CUR_PROG || CUR_PROG.id !== id) return;
  PANEL.out.textContent = (name === 'prog_api_start' ? 'поднимаю API-мост…' : 'останавливаю API-мост…');
  api('/tool', { name: name, args: { program: id } }, function (d) {
    if (PANEL && CUR_PROG && CUR_PROG.id === id) {
      renderResult(PANEL.out, d.result);
      if (name === 'prog_api_start') loadProgramCommands(id, true);
    }
  }, function (e) {
    if (PANEL && CUR_PROG && CUR_PROG.id === id) renderResult(PANEL.out, 'мост: ' + (e.error || ''));
  });
}
function quickProgramTool(id, name, btn) {
  if (!PANEL || !CUR_PROG || CUR_PROG.id !== id) return;
  if (btn) btn.disabled = true;
  PANEL.out.textContent = 'запускаю инструмент ' + name + '…';
  api('/tool', { name: name, args: {} }, function (d) {
    if (btn) btn.disabled = false;
    if (PANEL && CUR_PROG && CUR_PROG.id === id) renderResult(PANEL.out, d.result);
  }, function (e) {
    if (btn) btn.disabled = false;
    if (PANEL && CUR_PROG && CUR_PROG.id === id) renderResult(PANEL.out, 'отказ: ' + (e.error || ''));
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
function showProgramPanel(id) { selectProgram(id); }
function settingType(key, val) {
  var map = {};
  ((PROG_CONTRACT && PROG_CONTRACT.inputs) || []).forEach(function (it) {
    if (it && it.name) map[it.name] = String(it.type || '').toLowerCase();
  });
  var hinted = map[key] || '';
  if (hinted === 'bool' || hinted === 'boolean' || typeof val === 'boolean') return 'bool';
  if (hinted === 'int' || hinted === 'number' || hinted === 'float' || typeof val === 'number') return 'number';
  if (hinted === 'paths' || hinted === 'list' || Array.isArray(val)) return 'list';
  if (val && typeof val === 'object') return 'json';
  return 'text';
}
function renderSettingsForm() {
  var box = $('prog-settings-form'); if (!box) return;
  var raw = $('prog-settings-raw');
  var ta = $('prog-settings');
  if (!CUR_PROG) { box.innerHTML = ''; return; }
  if (raw && raw.checked) {
    box.style.display = 'none'; box.innerHTML = '';
    if (ta) { ta.style.display = 'block'; ta.value = JSON.stringify(PROG_SETTINGS, null, 2); }
    return;
  }
  if (ta) ta.style.display = 'none';
  box.style.display = 'block';
  var keys = Object.keys(PROG_SETTINGS);
  if (!keys.length) {
    box.innerHTML = '<div class="empty" style="padding:8px">У программы нет settings.json — задайте ключи в «Сыром JSON».</div>';
    if (ta) { ta.style.display = 'block'; ta.value = '{}'; }
    return;
  }
  var hints = {};
  ((PROG_CONTRACT && PROG_CONTRACT.inputs) || []).forEach(function (it) {
    if (it && it.name) hints[it.name] = it.desc || it.type || '';
  });
  box.innerHTML = '<div class="settings-grid">' + keys.map(function (k) {
    var v = PROG_SETTINGS[k];
    var type = settingType(k, v);
    var id = 's-' + esc(k);
    var input;
    if (type === 'bool') input = '<input type="checkbox" id="' + id + '" data-skey="' + esc(k) + '" data-stype="bool"' + (v ? ' checked' : '') + '>';
    else if (type === 'number') input = '<input type="number" step="any" id="' + id + '" data-skey="' + esc(k) + '" data-stype="number" value="' + esc(v) + '">';
    else if (type === 'list') input = '<textarea id="' + id + '" data-skey="' + esc(k) + '" data-stype="list" style="min-height:54px" spellcheck="false">' +
      esc(Array.isArray(v) ? v.join('\n') : String(v || '')) + '</textarea>';
    else if (type === 'json') input = '<textarea id="' + id + '" data-skey="' + esc(k) + '" data-stype="json" style="min-height:54px" spellcheck="false">' +
      esc(JSON.stringify(v, null, 2)) + '</textarea>';
    else input = '<input type="text" id="' + id + '" data-skey="' + esc(k) + '" data-stype="text" value="' + esc(v == null ? '' : v) + '">';
    return '<div class="field"><label title="' + esc(hints[k] || '') + '">' + esc(k) + ' <span class="hint">(' + type + ')</span></label>' + input + '</div>';
  }).join('') + '</div>';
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
function loadProgramCommands(id, silent) {
  api('/tool', { name: 'api_call', args: { program: id, cmd: 'schema', timeout: 6 } }, function (d) {
    if (!PANEL || !CUR_PROG || CUR_PROG.id !== id) return;
    var parsed = parseMaybe(d.result);
    var cmds = (parsed && parsed.commands) ? parsed.commands.map(function (c) {
      return { cmd: c.cmd || c.name || '', doc: c.doc || '', write: !!c.write, params: c.params || null };
    }) : parseSchemaText(d.result);
    PANEL.cmds = cmds;
    PANEL.cmd.innerHTML = '<option value="">— команда —</option>' + cmds.map(function (c) {
      return '<option value="' + esc(c.cmd) + '">' + esc(c.cmd) + (c.write ? ' [WRITE]' : '') + '</option>';
    }).join('');
    renderCommandFields();
    renderQuickCommands(id);
    if (!silent) renderResult(PANEL.out, d.result);
  }, function (e) {
    if (!PANEL || !CUR_PROG || CUR_PROG.id !== id) return;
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
    if (!PANEL || !CUR_PROG || CUR_PROG.id !== id) return;
    if (!d.ok) {
      PROG_SETTINGS = {}; PROG_SETTINGS_ORIG = {};
      var m = $('prog-settings-msg'); if (m) m.textContent = 'settings: ' + (d.error || 'настроек нет');
      var ta0 = $('prog-settings');
      if (ta0) { ta0.style.display = 'block'; ta0.value = '{}'; }
      var f0 = $('prog-settings-form'); if (f0) f0.style.display = 'none';
      return;
    }
    PROG_SETTINGS = d.data || {};
    PROG_SETTINGS_ORIG = JSON.parse(JSON.stringify(PROG_SETTINGS));
    renderSettingsForm();
  }, function (e) {
    if (!PANEL || !CUR_PROG || CUR_PROG.id !== id) return;
    var m = $('prog-settings-msg'); if (m) m.textContent = 'settings: ' + (e.error || '');
  });
}
function collectSettingsForm() {
  var out = {};
  var form = $('prog-settings-form');
  if (!form) return null;
  var els = form.querySelectorAll('[data-skey]');
  for (var i = 0; i < els.length; i++) {
    var el = els[i], k = el.getAttribute('data-skey'), t = el.getAttribute('data-stype');
    if (t === 'bool') { out[k] = !!el.checked; continue; }
    if (t === 'number') { out[k] = el.value === '' ? null : Number(el.value); continue; }
    if (t === 'list') { out[k] = String(el.value || '').split('\n').map(function (x) { return x.trim(); }).filter(Boolean); continue; }
    if (t === 'json') {
      try { out[k] = JSON.parse(el.value || 'null'); } catch (err) { throw new Error(k + ': ' + err.message); }
      continue;
    }
    out[k] = el.value;
  }
  return out;
}
function savePanelSettings() {
  if (!PANEL || !CUR_PROG) return;
  var d;
  try {
    var raw = $('prog-settings-raw');
    d = (raw && raw.checked) ? JSON.parse($('prog-settings').value || '{}') : collectSettingsForm();
  } catch (e) {
    var m = $('prog-settings-msg'); if (m) m.textContent = 'settings: ' + e.message;
    return;
  }
  if (!d || typeof d !== 'object' || Array.isArray(d)) {
    var m2 = $('prog-settings-msg'); if (m2) m2.textContent = 'settings: нужен объект'; return;
  }
  var orig = PROG_SETTINGS_ORIG || {};
  var changed = Object.keys(d).filter(function (k) { return JSON.stringify(d[k]) !== JSON.stringify(orig[k]); });
  var msgEl = $('prog-settings-msg');
  if (!changed.length) { if (msgEl) msgEl.textContent = 'изменений нет'; return; }
  var ok = 0, bad = 0, msg = [];
  var pid = CUR_PROG.id;
  changed.forEach(function (k) {
    api('/api/omni/settings', { prog: pid, key: k, value: d[k] }, function (r) {
      if (r && r.ok) { ok++; msg.push(k + (r.data && r.data.backup ? ' · бэкап ' + r.data.backup : '')); }
      else { bad++; msg.push(k + ': ' + ((r && r.error) || '')); }
      if (ok + bad === changed.length) {
        if (msgEl) msgEl.textContent = 'сохранено ' + ok + (bad ? ' · отказ ' + bad : '') + ' · ' + msg.join('; ');
        if (CUR_PROG && CUR_PROG.id === pid) loadPanelSettings(pid);
      }
    }, function (e) {
      bad++; msg.push(k + ': ' + (e.error || ''));
      if (ok + bad === changed.length) {
        if (msgEl) msgEl.textContent = 'сохранено ' + ok + ' · отказ ' + bad + ' · ' + msg.join('; ');
        if (CUR_PROG && CUR_PROG.id === pid) loadPanelSettings(pid);
      }
    });
  });
}
function loadPanelLog(id) {
  api('/api/omni/logs?prog=' + encodeURIComponent(id) + '&tail=40', null, function (d) {
    if (!PANEL || !CUR_PROG || CUR_PROG.id !== id) return;
    if (!d.ok) { PANEL.log.textContent = 'логов нет: ' + (d.error || id); return; }
    var data = d.data || {};
    var m = data.matches || [];
    PANEL.log.textContent = m.length ? m.join('\n') : (data.tail || []).join('\n');
  }, function (e) { if (PANEL && CUR_PROG && CUR_PROG.id === id) PANEL.log.textContent = 'лог: ' + (e.error || ''); });
}
function loadPanelReports(id) {
  api('/api/omni/reports?prog=' + encodeURIComponent(id) + '&limit=10', null, function (d) {
    if (!PANEL || !CUR_PROG || CUR_PROG.id !== id) return;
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
      if (!box) return;
      var items = d.items || [];
      var groups = {};
      items.forEach(function (it) { var g = it.space || 'Прочее'; (groups[g] = groups[g] || []).push(it); });
      var html = Object.keys(groups).map(function (g, gi) {
        var rows = groups[g].map(function (it) {
          var idx = items.indexOf(it);
          var isModel = (it.key === 'llm_model') || String(it.key).indexOf('model_') === 0;
          var input;
          if (isModel) {
            var cur = String(it.value == null ? '' : it.value);
            var opts = ['<option value="">— не задано —</option>'];
            MODELS.forEach(function (m) { opts.push('<option value="' + esc(m) + '"' + (m === cur ? ' selected' : '') + '>' + esc(m) + '</option>'); });
            input = '<select id="set-' + idx + '">' + opts.join('') + '</select>';
          } else if (it.type === 'bool') {
            input = '<select id="set-' + idx + '"><option value="true"' + (it.value ? ' selected' : '') + '>вкл</option>' +
              '<option value="false"' + (!it.value ? ' selected' : '') + '>выкл</option></select>';
          } else {
            input = '<input id="set-' + idx + '" value="' + esc(it.value == null ? '' : it.value) + '">';
          }
          return '<div class="item"><div class="grow"><div class="t">' + esc(it.name || it.key) + '</div>' +
            '<div class="d">' + esc(it.key) + ' — ' + esc(it.desc || '') + '</div></div>' +
            '<span class="dirty-dot" id="dot-' + idx + '" title="изменено от исходного">○</span>' + input +
            '<button class="btn sm ghost" data-def="' + idx + '" title="вернуть значение по умолчанию">По умолчанию</button>' +
            '<button class="btn sm ghost" data-und="' + idx + '" title="отменить правку">Отменить</button>' +
            '<button class="btn sm" data-set="' + idx + '">Применить</button></div>';
        }).join('');
        return '<details class="gbox" data-gkey="' + esc(g) + '"' + (gi === 0 ? ' open' : '') + '>' +
          '<summary><span class="tri">▸</span>Группа: ' + esc(g) +
          ' <span class="badge">' + groups[g].length + '</span>' +
          ' <button class="btn sm ghost" data-act="fold">▸ свернуть</button></summary>' +
          '<div class="gbody">' + rows + '</div></details>';
      }).join('') || '<div class="empty">настроек нет</div>';
      box.innerHTML = html;
      box.querySelectorAll('[data-set]').forEach(function (b) {
        b.addEventListener('click', function () {
          var idx = parseInt(b.getAttribute('data-set'), 10);
          var it = items[idx];
          api('/setcfg', { key: it.key, value: $('set-' + idx).value }, function () {
            b.textContent = '✓';
          }, function (e) { b.textContent = 'Отказ'; b.title = e.error || ''; });
        });
      });
      function syncDirty(idx) {
        var it = items[idx], el = $('set-' + idx), dot = $('dot-' + idx);
        if (!el || !dot) return;
        var cur = String(el.value), orig = String(it.value == null ? '' : it.value);
        var changed = cur !== orig;
        dot.textContent = changed ? '●' : '○';
        dot.className = 'dirty-dot' + (changed ? ' on' : '');
      }
      items.forEach(function (it, idx) {
        var el = $('set-' + idx);
        if (el) { el.addEventListener('change', function () { syncDirty(idx); }); el.addEventListener('input', function () { syncDirty(idx); }); }
      });
      box.querySelectorAll('[data-def]').forEach(function (b) {
        b.addEventListener('click', function () {
          var idx = parseInt(b.getAttribute('data-def'), 10), it = items[idx], el = $('set-' + idx);
          if (el && it.default !== undefined && it.default !== null) {
            var dv = it.default;
            if (it.type === 'bool') dv = dv ? 'true' : 'false';
            el.value = String(dv);
            syncDirty(idx);
          }
        });
      });
      box.querySelectorAll('[data-und]').forEach(function (b) {
        b.addEventListener('click', function () {
          var idx = parseInt(b.getAttribute('data-und'), 10), it = items[idx], el = $('set-' + idx);
          if (el) { el.value = it.type === 'bool' ? (it.value ? 'true' : 'false') : String(it.value == null ? '' : it.value); syncDirty(idx); }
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
function _diagQ(o) {
  return Object.keys(o).filter(function (k) { return o[k] !== '' && o[k] != null; })
    .map(function (k) { return encodeURIComponent(k) + '=' + encodeURIComponent(o[k]); }).join('&');
}
function loadHomeLogs() {
  var o = {
    layer: ($('diag-layer') || {}).value || '',
    level: ($('diag-level') || {}).value || '',
    err_kind: ($('diag-errkind') || {}).value || '',
    program: ($('diag-hprogram') || {}).value || '',
    run_id: ($('diag-run') || {}).value || '',
    q: ($('diag-hsearch') || {}).value || '',
    limit: 300
  };
  api('/api/diag/logs?' + _diagQ(o), null, function (d) {
    var tb = $('diag-home-table').querySelector('tbody');
    var sum = $('diag-home-summary');
    var rows = d.items || [];
    var stats = d.stats || {};
    if (sum) sum.textContent = 'записей ' + rows.length + ' · home ' + (stats.bytes || 0) + ' Б · дней ' + (stats.days || 5) +
      ' · cap ' + (stats.cap_mb || 500) + ' МБ';
    tb.innerHTML = rows.length ? rows.map(function (r, i) {
      var cls = r.level === 'ERROR' ? 'err' : r.level === 'WARN' ? 'warn' : r.level === 'ACTION' ? 'action' : '';
      var detail = JSON.stringify(r, null, 2);
      return '<tr class="home-row" data-h="' + i + '"><td class="mono">' + esc((r.ts || '').slice(11)) + '</td>' +
        '<td>' + esc(r.layer) + '</td><td><span class="badge ' + cls + '">' + esc(r.level) + '</span></td>' +
        '<td>' + esc(r.err_kind || '') + '</td><td>' + esc(r.program) + '</td><td class="mono">' + esc((r.run_id || '').slice(0, 18)) + '</td>' +
        '<td>' + esc((r.event || '') + ' · ' + (r.msg || '')).slice(0, 180) + '</td></tr>' +
        '<tr class="home-detail" style="display:none"><td colspan="7"><pre class="out" style="max-height:18vh">' + esc(detail) + '</pre></td></tr>';
    }).join('') : '<tr><td colspan="7" class="empty">записей нет</td></tr>';
    tb.querySelectorAll('.home-row').forEach(function (tr) {
      tr.onclick = function () { var n = tr.nextElementSibling; if (n) n.style.display = n.style.display === 'none' ? 'table-row' : 'none'; };
    });
  }, function (e) { if ($('diag-home-summary')) $('diag-home-summary').textContent = 'журнал: ' + (e.error || ''); });
}
function loadLogKeep() {
  api('/settings', null, function (d) {
    var it = (d.items || []).filter(function (x) { return x.key === 'log_keep_days'; })[0];
    if (it && $('diag-keep')) $('diag-keep').value = it.value != null ? it.value : 5;
  });
}
function applyLogKeep() {
  var v = parseInt(($('diag-keep') || {}).value || '5', 10);
  if (!(v >= 1 && v <= 365)) { alert('1..365'); return; }
  api('/setcfg', { key: 'log_keep_days', value: v }, function () {
    $('diag-home-summary').textContent = 'Хранить логи: ' + v + ' дней; очистка применена';
  }, function (e) { alert('настройка: ' + (e.error || 'отказ')); });
}
function runDiagReport() {
  var out = $('diag-report-out'); if (out) out.textContent = 'сводный отчёт выполняется…';
  api('/api/diag/report', {}, function (d) {
    if (!d.ok) { if (out) out.textContent = 'ошибка: ' + (d.error || ''); return; }
    var lines = ['Итог: ' + d.overall, 'Время: ' + d.ts, 'Отчёт: ' + (d.report_md || '—'), ''];
    (d.checks || []).forEach(function (c) { lines.push(c.status + ' · ' + c.name + ' · ' + c.detail); });
    if (out) out.textContent = lines.join('\n');
  }, function (e) { if (out) out.textContent = 'ошибка: ' + (e.error || ''); });
}

function loadDiag() {
  loadHomeLogs(); loadLogKeep();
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
  var br = $('bridges-refresh-btn'); if (br) br.onclick = loadBridgesHealth;
  if (!bridgesHealthTimer) bridgesHealthTimer = setInterval(function () { loadBridgesHealth(); }, 45000);
  loadBridgesHealth();
}
var bridgesHealthTimer = null;
function renderBridgesHealth(d) {
  var host = $('bridges-health');
  if (!host) return;
  var rows = d.rows || [];
  var items = (rows[0] && rows[0].items) || [];
  if (!items.length) { host.innerHTML = '<div class="empty">нет узлов — пропуск (модуль недоступен)</div>'; return; }
  var html = '';
  items.forEach(function (it) {
    var cls = it.status === 'pass' ? 'ok' : (it.status === 'warn' ? 'warn' : 'err');
    html += '<div class="item"><div class="grow"><div class="name">' + esc(it.node) +
      ' · порт ' + esc(it.port == null ? '—' : it.port) + '</div><div class="d">' +
      esc(it.detail || '') + '</div></div><span class="badge ' + cls + '">' + esc(it.status) + '</span></div>';
  });
  host.innerHTML = html;
}
function loadBridgesHealth() {
  var host = $('bridges-health');
  if (!host) return;
  if (!hasToken()) {
    host.innerHTML = '<div class="item"><div class="grow"><div class="name">мосты</div><div class="d">нужен вход: без X-Token ручка /api/checks/run не отвечает</div></div><span class="badge warn">Требуется X-Token</span></div>';
    return;
  }
  host.innerHTML = '<div class="empty">запрос POST /api/checks/run only=bridges_health …</div>';
  api('/api/checks/run', { only: 'bridges_health' }, function (d) {
    if (d.error) { host.innerHTML = '<div class="empty">отказ: ' + esc(d.error) + '</div>'; return; }
    renderBridgesHealth(d);
  }, function (e) {
    host.innerHTML = '<div class="empty">отказ: ' + esc(e.error || 'нет прав') + '</div>';
  });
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
function renderChecksRun(d) {
  var el = $('diag-selfchecks'); if (!el) return;
  var rows = d.rows || [];
  var groups = {};
  rows.forEach(function (r) { (groups[r.scope || 'все'] = groups[r.scope || 'все'] || []).push(r); });
  var html = '<div class="row" style="margin-bottom:6px"><span class="badge ' +
    (d.failed_checks ? 'err' : 'ok') + '">соответствие ' + (d.percent == null ? '—' : Math.round(d.percent)) +
    '%</span><span class="badge">' + d.passed + '/' + d.checks + '</span>' +
    '<span class="badge">провалов ' + d.failed_checks + '</span></div>';
  Object.keys(groups).forEach(function (g, gi) {
    html += '<details class="gbox" ' + (gi === 0 ? 'open' : '') + '><summary>Область: ' + esc(g) +
      ' <span class="badge">' + groups[g].length + '</span></summary><div class="gbody">';
    groups[g].forEach(function (r) {
      var st = !r.ok ? 'ERROR' : (r.warned ? 'WARN' : 'OK');
      var cls = st === 'ERROR' ? 'err' : st === 'WARN' ? 'warn' : 'ok';
      html += '<div class="item"><div class="grow"><div class="name">' + esc(r.title) + '</div>' +
        '<div class="d">' + esc(r.id) + ' · ' + esc(r.detail || '') + '</div></div>' +
        '<span class="badge ' + cls + '">' + st + '</span>' +
        (r.fixable ? '<button class="btn sm" data-check-fix="' + esc(r.id) + '">Исправить (Apply)</button>' : '') +
        '</div>';
    });
    html += '</div></details>';
  });
  el.innerHTML = html || '<div class="empty">проверок нет</div>';
  el.querySelectorAll('[data-check-fix]').forEach(function (b) {
    b.onclick = function () {
      if (!confirm('Применить автоисправление проверки ' + b.dataset.checkFix + '?')) return;
      api('/api/checks/apply', { id: b.dataset.checkFix }, function (r) {
        noteSelf(r.ok ? 'исправлено: ' + r.id : ('отказ: ' + (r.error || '')));
        runChecksContract();
      }, function (e) { noteSelf('Apply: ' + (e.error || 'отказ')); });
    };
  });
}
function runChecksContract() {
  if (!hasToken()) { noteSelf('нужен токен'); return; }
  noteSelf('прогон: POST /api/checks/run …');
  api('/api/checks/run', { report: true }, function (d) {
    if (d.error) { noteSelf('ОТКАЗ: ' + d.error); return; }
    renderChecksRun(d);
    var bad = (d.rows || []).filter(function (r) { return !r.ok; }).map(function (r) { return r.id; });
    noteSelf('прогон ' + d.passed + '/' + d.checks + ' (' + (d.percent == null ? '—' : d.percent.toFixed(0) + ' %') +
      ')' + (bad.length ? ' · провалы: ' + bad.join(', ') : '') + ' · отчёт: ' + (d.report || 'не писан'));
  }, function (e) { noteSelf('ОТКАЗ: ' + (e.error || 'нет прав')); });
}

/* ---------- вход ---------- */
function loginNote(text) {
  var n = $('login-note');
  if (n) { n.textContent = text || ''; n.style.display = text ? 'block' : 'none'; }
}
function authExpired(note) {
  TK = ''; ME = null; AUTH_DEAD = true;
  localStorage.removeItem('agent_token');
  var app = $('app'); if (app) app.style.display = 'none';
  updateAuthUI();
  loginNote(note || 'Требуется вход: токен недействителен или истёк.');
  var ls = $('login-screen'); if (ls) ls.style.display = 'flex';
  var lg = $('login-login'); if (lg) setTimeout(function () { try { lg.focus(); } catch (e) {} }, 60);
}
function showLoginOnly(note) {
  var app = $('app'); if (app) app.style.display = 'none';
  loginNote(note || 'Требуется вход.');
  var ls = $('login-screen'); if (ls) ls.style.display = 'flex';
}
function initSession() {
  if (!hasToken()) { authExpired('Требуется вход: введите логин и пароль.'); return; }
  api('/status', null, function (d) {
    if (!d || !d.user) { authExpired('Сессия не подтверждена сервером. Войдите снова.'); return; }
    ME = { login: d.user.login, display_name: d.user.display_name || d.user.login, role: d.user.role };
    AUTH_DEAD = false;
    loginNote('');
    showApp();
  }, function (e) {
    showLoginOnly('Сервер не ответил: ' + ((e && e.error) || 'нет связи') + '. Проверьте, что Агент запущен, и войдите.');
  });
}
function maybeStartScreen() {
  try {
    if (sessionStorage.getItem('ui_start_done')) { return; }
    sessionStorage.setItem('ui_start_done', '1');
  } catch (e) { return; }
  api('/api/ui/settings', null, function (d) {
    var s = (d && d.settings) || {};
    // Река/Роза — не экраны пульта (слово владельца 17.12.2026): стартовый экран —
    // оставшаяся вкладка пульта; устаревшее сохранённое значение (river/flower) -> overview.
    var st = (s.start_screen && $('screen-' + s.start_screen)) ? s.start_screen : 'overview';
    setTab(st);
  }, function () {});
}
function showApp() {
  var ls = $('login-screen'); if (ls) ls.style.display = 'none';
  var app = $('app'); if (app) app.style.display = 'flex';
  AUTH_DEAD = false;
  maybeStartScreen();
  loginNote('');
  $('login-err').style.display = 'none';
  loadStatus();
  loadPrograms(true);
  loadTools();
  loadModels();
  refreshSpark();
  loadSessions();
  setTab('chat');
  var ci = $('chat-input'); if (ci) ci.focus();
  if (!$('chat-msgs').children.length) chatAdd('Здравствуйте. Спросите агента.', false);
  try {
    var pctx = localStorage.getItem('plm_chat_context');
    if (pctx) {
      localStorage.removeItem('plm_chat_context');
      var pc = JSON.parse(pctx);
      var draft = 'PLM-контекст: ' + (pc.designation || pc.model || '') +
        (pc.name ? ' — ' + pc.name : '') + '; модель ' + (pc.model || '') +
        '; ревизия ' + (pc.rev || '—') + '; материал ' + (pc.material || '—') +
        '; тип ' + (pc.kind || '—') + '; детей ' + (pc.n_down || 0) +
        '; родителей ' + (pc.n_up || 0) + '. Спроси по этому изделию/сборке.';
      var ci2 = $('chat-input'); if (ci2) ci2.value = draft;
      chatAdd('Получен структурированный контекст PLM: <b>' + esc(pc.designation || pc.model || '') + '</b>. Вопрос подставлен в поле ввода.', false);
    }
  } catch (ePc) { /* контекст не критичен */ }
  updateAuthUI();
}
function login() {
  var lg = ($('login-login').value || '').trim();
  var pw = $('login-pw').value || '';
  $('login-err').style.display = 'none';
  api('/login', { login: lg, pw: pw }, function (d) {
    if (!d.ok) { $('login-err').style.display = 'block'; return; }
    TK = d.token; localStorage.setItem('agent_token', TK); ME = d; AUTH_DEAD = false;
    loginNote('');
    updateAuthUI(); showApp();
  }, function () { $('login-err').style.display = 'block'; });
}
function register() {
  var lg = ($('login-login').value || '').trim();
  var pw = $('login-pw').value || '';
  api('/register', { login: lg, pw: pw }, function (d) { alert(d.msg || 'готово'); },
    function (e) { alert('регистрация: ' + (e.error || 'только админ')); });
}
function logout() {
  TK = ''; ME = null; AUTH_DEAD = false; localStorage.removeItem('agent_token');
  var app = $('app'); if (app) app.style.display = 'none';
  var ls = $('login-screen'); if (ls) ls.style.display = 'flex';
  var box = $('chat-msgs'); if (box) box.innerHTML = '';
  updateAuthUI();
  loginNote('Вы вышли. Войдите снова.');
}
function updateAuthUI() {
  var ub = $('user-block'), btn = $('btn-logout');
  if (hasToken() && ME) {
    if (ub) ub.style.display = 'flex';
    var nm = $('user-name'); if (nm) nm.textContent = ME.display_name || ME.login || '';
    var av = $('user-avatar');
    if (av) av.textContent = String(ME.display_name || ME.login || '').slice(0, 1).toUpperCase();
    if (btn) { btn.textContent = 'Выйти'; btn.onclick = logout; }
  } else {
    if (ub) ub.style.display = 'none';
    var nm2 = $('user-name'); if (nm2) nm2.textContent = '';
    var av2 = $('user-avatar'); if (av2) av2.textContent = '';
    var su = $('st-user'); if (su) su.textContent = '';
    var sr = $('st-role'); if (sr) sr.textContent = '';
    if (btn) { btn.textContent = 'Войти'; btn.onclick = openLogin; }
  }
}
function openLogin() { var ls = $('login-screen'); if (ls) ls.style.display = 'flex'; }
function closeLogin() {
  if (!hasToken() || !ME) { loginNote('Сначала войдите в пульт.'); return; }
  var ls = $('login-screen'); if (ls) ls.style.display = 'none';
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
  updateAuthUI();
  var lc = $('login-close'); if (lc) lc.addEventListener('click', closeLogin);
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
  $('programs-search').addEventListener('input', renderPrograms);
  var pg = $('programs-group'); if (pg) pg.addEventListener('change', renderPrograms);
  var pc = $('prog-cmd'); if (pc) pc.addEventListener('change', renderCommandFields);
  var pcr = $('prog-cmd-run'); if (pcr) pcr.addEventListener('click', runPanelCommand);
  var pss = $('prog-settings-save'); if (pss) pss.addEventListener('click', savePanelSettings);
  var psr = $('prog-settings-raw'); if (psr) psr.addEventListener('change', renderSettingsForm);
  var pgui = $('prog-gui'); if (pgui) pgui.addEventListener('click', function () { if (CUR_PROG) openProgramWindow(CUR_PROG.id); });
  var prun = $('prog-run'); if (prun) prun.addEventListener('click', function () { if (CUR_PROG) runProgram(CUR_PROG.id); });
  var pdb = $('prog-db'); if (pdb) pdb.addEventListener('click', function () { setTab('db'); });
  var pasti = $('prog-api-start'); if (pasti) pasti.addEventListener('click', function () { if (CUR_PROG) bridgeAction(CUR_PROG.id, 'prog_api_start'); });
  var pasto = $('prog-api-stop'); if (pasto) pasto.addEventListener('click', function () { if (CUR_PROG) bridgeAction(CUR_PROG.id, 'prog_api_stop'); });
  var plog = $('prog-logs'); if (plog) plog.addEventListener('click', function () { if (CUR_PROG) { loadPanelLog(CUR_PROG.id); var l = $('prog-log'); if (l) l.scrollIntoView({ block: 'nearest' }); } });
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
  var rml = $('rules-md-load'); if (rml) rml.addEventListener('click', showRulesMd);
  var rma = $('rules-md-attach'); if (rma) rma.addEventListener('click', ruleAttach);
  var rms = $('rules-md-select'); if (rms) rms.addEventListener('change', showRulesMd);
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
  if ($('workers-refresh')) $('workers-refresh').addEventListener('click', loadWorkers);
  if ($('workers-sch-apply')) $('workers-sch-apply').addEventListener('click', function () {
    var days = ((($('workers-sch-days') || {}).value) || '').split(',').map(function (x) { return parseInt(x, 10); }).filter(function (n) { return n >= 1 && n <= 7; });
    api('/api/plm/workers/schedule', { apply: true,
      enabled: !!(($('workers-sch-enabled') || {}).checked),
      time: ((($('workers-sch-time') || {}).value) || '').trim(),
      days: days,
      quiet_hours: !!(($('workers-sch-quiet') || {}).checked) }, function (d) {
      showModal('Расписание скана', d.ok ? 'применено: ' + (d.changed || []).join(', ') : (d.error || 'ошибка'));
      loadWorkers();
    });
  });
  if ($('workers-sch-run')) $('workers-sch-run').addEventListener('click', function () {
    api('/api/plm/workers/schedule/run', { apply: true }, function (d) {
      showModal('Расписание скана', d.ok ? (d.result || 'запущено') : (d.error || 'ошибка'));
      loadWorkers();
    });
  });
  var dh = $('diag-home-refresh'); if (dh) dh.addEventListener('click', loadHomeLogs);
  var dk = $('diag-keep-apply'); if (dk) dk.addEventListener('click', applyLogKeep);
  var drp = $('diag-report-btn'); if (drp) drp.addEventListener('click', runDiagReport);
  ['diag-layer', 'diag-level', 'diag-errkind'].forEach(function (id) {
    var el = $(id); if (el) el.addEventListener('change', loadHomeLogs);
  });
  var ds = $('diag-selfdiag-btn'); if (ds) ds.addEventListener('click', loadSelfDiag);
  $('diag-log-run').addEventListener('click', loadDiagLog);
  $('db-select').addEventListener('change', loadDb);
  $('diag-prog').addEventListener('change', function (e) { DIAG_PROG = e.target.value; loadDiagLog(); });
  document.addEventListener('keydown', function (e) {
    if (e.ctrlKey && e.key.toLowerCase() === 'k') { e.preventDefault(); setTab('tools'); var f = $('tool-search'); if (f) f.focus(); }
    if (e.ctrlKey && e.key === 'Enter') { e.preventDefault(); chatSend(); }
    if (e.key === 'Escape') {
      var lss = $('login-screen');
      if (lss && getComputedStyle(lss).display !== 'none') { closeLogin(); return; }
      if ($('modal') && $('modal').style.display === 'flex') { closeModal(); return; }
      if (STREAM_CTRL) chatStop();
    }
  });
  if (hasToken()) initSession(); else { updateAuthUI(); authExpired('Требуется вход: введите логин и пароль.'); }
  setInterval(pollSteps, 2000);
  setInterval(function () { var scr = $('screen-router'); if (hasToken() && scr && scr.classList.contains('active')) loadRouter(); }, 6000);
});
