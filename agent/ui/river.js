/* river.js — «Река времени» витрины 8765 (Этап 3). READ-ONLY агрегатор. */
(function () {
  "use strict";
  var TK = localStorage.getItem("agent_token") || "";
  var TYPE_COLOR = { commit: "#5b8db8", edit: "#6fbf7c", plm: "#b07cd1", worker: "#4ab0b0",
                     error: "#d16a8a", watch: "#e8a33d" };
  var TYPE_LABEL = { commit: "коммит", edit: "правка", plm: "PLM", worker: "воркер",
                     error: "ошибка", watch: "сторож" };
  var REPOS = ["tools", "repo", "session_manager", "plm_reader", "plm", "worker", "watch"];
  var activeRepos = {};
  REPOS.forEach(function (r) { activeRepos[r] = true; });
  var state = { events: [], counts: {}, palette: [] };
  var liveOn = true;
  var pollTimer = null;

  function $(id) { return document.getElementById(id); }

  function headers() { var h = {}; if (TK) { h["X-Token"] = TK; } return h; }

  function qs() {
    var h = ($("hours").value || "0");
    var lim = ($("limit").value || "200");
    var q = ($("q").value || "").trim();
    var repos = Object.keys(activeRepos).filter(function (k) { return activeRepos[k]; });
    var p = "?limit=" + encodeURIComponent(lim) + "&hours=" + encodeURIComponent(h);
    if (q) { p += "&q=" + encodeURIComponent(q); }
    if (repos.length && repos.length < REPOS.length) { p += "&repos=" + encodeURIComponent(repos.join(",")); }
    return p;
  }

  function applySnapshot(d) {
    state.events = d.events || [];
    state.counts = d.counts || {};
    state.palette = d.palette || [];
    render();
  }

  function fetchOnce() {
    fetch("/api/river/events" + qs(), { headers: headers() })
      .then(function (r) { return r.json(); })
      .then(function (d) { if (d && d.ok) { applySnapshot(d); } else { $("stat").textContent = "ошибка: " + (d && d.error || "?"); } })
      .catch(function (e) { $("stat").textContent = "сеть: " + e.message; });
  }

  function startSSE() {
    if (!window.fetch || !window.TextDecoder) { return startPolling(); }
    fetch("/api/river/stream" + qs(), { headers: headers() })
      .then(function (resp) {
        if (!resp.ok || !resp.body) { throw new Error("no stream"); }
        var reader = resp.body.getReader();
        var dec = new TextDecoder();
        var buf = "";
        function pump() {
          reader.read().then(function (res) {
            if (res.done) { if (liveOn) { setTimeout(startSSE, 1500); } return; }
            buf += dec.decode(res.value, { stream: true });
            var idx;
            while ((idx = buf.indexOf("\n\n")) >= 0) {
              var chunk = buf.slice(0, idx); buf = buf.slice(idx + 2);
              var line = chunk.split("\n").filter(function (l) { return l.indexOf("data:") === 0; })[0];
              if (line) {
                try { applySnapshot(JSON.parse(line.slice(5).trim())); } catch (e) { /* ignore */ }
              }
            }
            pump();
          }).catch(function () { if (liveOn) { setTimeout(startSSE, 2000); } });
        }
        pump();
      })
      .catch(function () { startPolling(); });
  }

  function startPolling() {
    if (pollTimer) { clearInterval(pollTimer); }
    fetchOnce();
    pollTimer = setInterval(fetchOnce, 5000);
  }

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c];
    });
  }

  function render() {
    var evs = state.events;
    $("stat").textContent = evs.length + " событий · " +
      Object.keys(state.counts).map(function (k) { return (TYPE_LABEL[k] || k) + " " + state.counts[k]; }).join(" · ");
    renderLegend();
    renderRiver(evs);
    renderList(evs);
  }

  function renderLegend() {
    var p = state.palette && state.palette.length ? state.palette : Object.keys(TYPE_COLOR).map(function (k) { return TYPE_COLOR[k]; });
    $("legend").innerHTML = Object.keys(TYPE_COLOR).map(function (k) {
      return '<span><i style="background:' + TYPE_COLOR[k] + '"></i>' + (TYPE_LABEL[k] || k) + "</span>";
    }).join("");
    void p;
  }

  function renderRiver(evs) {
    var svg = $("river");
    var W = 900, H = 320, padL = 70, padR = 16, padT = 16, padB = 28;
    var iw = W - padL - padR, ih = H - padT - padB;
    if (!evs.length) { svg.innerHTML = '<text x="' + padL + '" y="40" fill="#8aa0ad">пусто</text>'; return; }
    var types = ["error", "watch", "worker", "plm", "edit", "commit"].filter(function (t) {
      return evs.some(function (e) { return e.type === t; });
    });
    var tmin = Math.min.apply(null, evs.map(function (e) { return e.ts; }));
    var tmax = Math.max.apply(null, evs.map(function (e) { return e.ts; }));
    if (tmax - tmin < 1) { tmax = tmin + 1; }
    var laneH = ih / Math.max(1, types.length);
    function x(ts) { return padL + (ts - tmin) / (tmax - tmin) * iw; }
    function laneY(t) { return padT + types.indexOf(t) * laneH; }
    var out = ['<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#fbfbfb"/>'];
    function bedPath(pts) {
      /* V250: русло реки — гладкая кривая (Catmull-Rom → кубические Безье) по времени. */
      if (pts.length < 2) { return ""; }
      var d = "M" + pts[0][0].toFixed(1) + " " + pts[0][1].toFixed(1);
      for (var i = 0; i < pts.length - 1; i++) {
        var p0 = pts[Math.max(0, i - 1)], p1 = pts[i], p2 = pts[i + 1], p3 = pts[Math.min(pts.length - 1, i + 2)];
        var c1x = p1[0] + (p2[0] - p0[0]) / 6, c1y = p1[1] + (p2[1] - p0[1]) / 6;
        var c2x = p2[0] - (p3[0] - p1[0]) / 6, c2y = p2[1] - (p3[1] - p1[1]) / 6;
        d += "C" + c1x.toFixed(1) + " " + c1y.toFixed(1) + " " + c2x.toFixed(1) + " " + c2y.toFixed(1) +
          " " + p2[0].toFixed(1) + " " + p2[1].toFixed(1) + " ";
      }
      return d.trim();
    }
    types.forEach(function (t) {
      var y = laneY(t);
      out.push('<rect x="' + padL + '" y="' + y + '" width="' + iw + '" height="' + (laneH - 2) + '" fill="#eef3f6"/>');
      var pts = evs.filter(function (e) { return (e.type || "plm") === t; })
        .map(function (e) { return [x(e.ts), laneY(t) + laneH / 2]; })
        .sort(function (a, b) { return a[0] - b[0]; });
      if (pts.length > 1) {
        out.push('<path class="bed" d="' + bedPath(pts) + '" fill="none" stroke="' + TYPE_COLOR[t] +
          '" stroke-width="' + Math.max(2, Math.min(10, laneH * 0.4)).toFixed(1) +
          '" stroke-opacity="0.35" stroke-linecap="round" stroke-linejoin="round"/>');
      }
      out.push('<text x="8" y="' + (y + laneH / 2) + '" fill="#4a5b66" font-size="11">' + (TYPE_LABEL[t] || t) + "</text>");
    });
    evs.forEach(function (e) {
      var t = e.type || "plm";
      if (types.indexOf(t) < 0) { return; }
      var cx = x(e.ts), cy = laneY(t) + laneH / 2;
      var r = 3 + Math.min(6, (e.title || "").length / 40);
      out.push('<circle class="dot" data-i="' + evs.indexOf(e) + '" cx="' + cx.toFixed(1) +
        '" cy="' + cy.toFixed(1) + '" r="' + r.toFixed(1) + '" fill="' + (e.color || TYPE_COLOR[t] || "#888") +
        '" fill-opacity="0.85"><title>' + esc(e.iso + " · " + e.repo + " · " + e.title) + "</title></circle>");
    });
    out.push('<line x1="' + padL + '" y1="' + (H - padB + 6) + '" x2="' + (W - padR) + '" y2="' + (H - padB + 6) + '" stroke="#c0ccd4"/>');
    out.push('<text x="' + padL + '" y="' + (H - 8) + '" fill="#7a8a94" font-size="10">' +
      esc(new Date(tmin * 1000).toLocaleString()) + "</text>");
    out.push('<text x="' + (W - padR) + '" y="' + (H - 8) + '" fill="#7a8a94" font-size="10" text-anchor="end">' +
      esc(new Date(tmax * 1000).toLocaleString()) + "</text>");
    svg.innerHTML = out.join("");
    Array.prototype.forEach.call(svg.querySelectorAll("circle.dot"), function (c) {
      c.style.cursor = "pointer";
      c.addEventListener("click", function () { showDetail(parseInt(c.getAttribute("data-i"), 10)); });
    });
  }

  function renderList(evs) {
    if (!evs.length) { $("list").innerHTML = '<div class="empty">Нет событий по фильтру.</div>'; return; }
    $("list").innerHTML = evs.map(function (e, i) {
      var col = e.color || TYPE_COLOR[e.type] || "#888";
      return '<div class="ev" data-i="' + i + '"><span class="dot" style="background:' + col + '"></span>' +
        '<div class="t"><div class="ttl">' + esc(e.title) + '</div>' +
        '<div class="meta">' + esc(e.repo) + " · " + esc(e.who || "") + " · " + esc(e.iso) + "</div></div></div>";
    }).join("");
    Array.prototype.forEach.call($("list").querySelectorAll(".ev"), function (el) {
      el.addEventListener("click", function () { showDetail(parseInt(el.getAttribute("data-i"), 10)); });
    });
  }

  function showDetail(i) {
    var e = state.events[i];
    if (!e) { return; }
    $("detail").innerHTML = "<pre>" + esc(JSON.stringify(e, null, 2)) + "</pre>";
  }

  function buildRepos() {
    $("repos").innerHTML = REPOS.map(function (r) {
      return '<span class="chip on" data-repo="' + r + '">' + r + "</span>";
    }).join("");
    Array.prototype.forEach.call($("repos").querySelectorAll(".chip"), function (c) {
      c.addEventListener("click", function () {
        var r = c.getAttribute("data-repo");
        activeRepos[r] = !activeRepos[r];
        c.classList.toggle("on", activeRepos[r]);
        if (liveOn) { startSSE(); } else { fetchOnce(); }
      });
    });
  }

  $("live").addEventListener("click", function () {
    liveOn = !liveOn;
    $("live").classList.toggle("on", liveOn);
    $("live").textContent = liveOn ? "● live" : "◦ pause";
    if (liveOn) { startSSE(); } else if (pollTimer) { clearInterval(pollTimer); }
  });
  ["q", "hours", "limit"].forEach(function (id) {
    var el = $(id);
    el.addEventListener("change", function () { if (liveOn) { startSSE(); } else { fetchOnce(); } });
    if (id === "q") { el.addEventListener("keyup", function (ev) { if (ev.key === "Enter") { fetchOnce(); } }); }
  });

  buildRepos();
  window.__RIVER_UI = true;
  if (TK) { startSSE(); } else { fetchOnce(); }
})();
