/* river.js — «Река времени» V251: красочные, живые русла (Catmull-Rom → кубические
   Безье) с градиентом и свечением, бегущие частицы по течению, крупные читаемые узлы
   по категориям, живая фильтрация, боковая карточка деталей. Только чтение. */
(function () {
  "use strict";
  var TK = new URLSearchParams(location.search).get("token") ||
           localStorage.getItem("agent_token") || "";
  var CATS = {
    git:    { label: "Код / Git",             color: "#38b6ff", glow: "#8fd8ff" },
    doc:    { label: "Документация / Скиллы", color: "#46e08a", glow: "#9ff0c4" },
    plm:    { label: "PLM / БД",              color: "#a78bfa", glow: "#d6c4ff" },
    worker: { label: "Воркеры PLM",           color: "#2fd4c8", glow: "#8ef0e6" },
    error:  { label: "Ошибки",                color: "#ff5d73", glow: "#ffa3b4" },
    watch:  { label: "Сторож",                color: "#ffb84d", glow: "#ffd991" }
  };
  var CAT_ORDER = ["git", "doc", "plm", "worker", "error", "watch"];
  var state = { events: [], all: [], counts: {}, palette: [] };
  var on = {}; CAT_ORDER.forEach(function (c) { on[c] = true; });
  var liveOn = true, pollTimer = null, anim = null;

  function $(id) { return document.getElementById(id); }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c];
    });
  }
  function headers() { var h = {}; if (TK) { h["X-Token"] = TK; } return h; }
  function cat(e) {
    var t = e.type || "plm";
    if (t === "commit" || t === "edit") return e.repo === "repo" ? "doc" : "git";
    if (t === "error") return "error";
    if (t === "watch") return "watch";
    if (t === "worker") return "worker";
    return "plm";
  }
  function qs() {
    var p = "?limit=" + encodeURIComponent($("limit").value || "200") +
            "&hours=" + encodeURIComponent($("hours").value || "0");
    var q = ($("q").value || "").trim();
    if (q) { p += "&q=" + encodeURIComponent(q); }
    return p;
  }

  function applySnapshot(d) {
    var raw = d.events || [];
    state.all = raw;
    state.events = raw.filter(function (e) { return on[cat(e)]; });
    state.counts = d.counts || {};
    state.palette = d.palette || [];
    render();
  }
  function fetchOnce() {
    fetch("/api/river/events" + qs(), { headers: headers() })
      .then(function (r) { return r.json(); })
      .then(function (d) {
        if (d && d.ok) { applySnapshot(d); }
        else { $("stat").textContent = "ошибка: " + ((d && d.error) || "?"); }
      })
      .catch(function (e) { $("stat").textContent = "сеть: " + e.message; });
  }
  function startSSE() {
    if (!window.fetch || !window.TextDecoder) { return startPolling(); }
    fetch("/api/river/stream" + qs(), { headers: headers() })
      .then(function (resp) {
        if (!resp.ok || !resp.body) { throw new Error("no stream"); }
        var reader = resp.body.getReader(), dec = new TextDecoder(), buf = "";
        (function pump() {
          reader.read().then(function (res) {
            if (res.done) { if (liveOn) { setTimeout(startSSE, 1500); } return; }
            buf += dec.decode(res.value, { stream: true });
            var i;
            while ((i = buf.indexOf("\n\n")) >= 0) {
              var chunk = buf.slice(0, i); buf = buf.slice(i + 2);
              var line = chunk.split("\n").filter(function (l) { return l.indexOf("data:") === 0; })[0];
              if (line) { try { applySnapshot(JSON.parse(line.slice(5).trim())); } catch (e) {} }
            }
            pump();
          }).catch(function () { if (liveOn) { setTimeout(startSSE, 2000); } });
        })();
      })
      .catch(function () { startPolling(); });
  }
  function startPolling() {
    if (pollTimer) { clearInterval(pollTimer); }
    fetchOnce();
    pollTimer = setInterval(fetchOnce, 5000);
  }

  /* Catmull-Rom → кубические Безье: гладкое русло по времени. */
  function bedPath(pts) {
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

  var beds = [], nodes = [];
  function render() {
    var evs = state.events;
    $("stat").textContent = evs.length + " событий · " + CAT_ORDER.filter(function (c) { return on[c]; })
      .map(function (c) { return CATS[c].label + " " + countCat(evs, c); }).join(" · ");
    renderChips();
    drawRiver(evs);
    renderList(evs);
    showDetail(state.sel);
  }
  function countCat(evs, c) {
    var n = 0;
    evs.forEach(function (e) { if (cat(e) === c) { n++; } });
    return n;
  }
  function renderChips() {
    $("chips").innerHTML = CAT_ORDER.map(function (c) {
      return '<span class="chip' + (on[c] ? " on" : "") + '" data-cat="' + c + '">' +
             '<i style="background:' + CATS[c].color + '"></i>' + esc(CATS[c].label) +
             ' <b>' + countCat(state.events, c) + "</b></span>";
    }).join("");
    Array.prototype.forEach.call($("chips").querySelectorAll(".chip"), function (ch) {
      ch.addEventListener("click", function () {
        var c = ch.getAttribute("data-cat");
        on[c] = !on[c];
        if (liveOn) { startSSE(); } else { fetchOnce(); }
      });
    });
  }

  function drawRiver(evs) {
    var svg = $("river"), W = 960, H = 430, padL = 96, padR = 18, padT = 18, padB = 34;
    var iw = W - padL - padR, ih = H - padT - padB;
    var cats = CAT_ORDER.filter(function (c) { return on[c] && evs.some(function (e) { return cat(e) === c; }); });
    if (!evs.length || !cats.length) {
      svg.innerHTML = '<text x="' + padL + '" y="60" fill="#8fa5b3" font-size="14">пусто — по фильтру нет событий</text>';
      beds = []; nodes = []; return;
    }
    var tmin = Math.min.apply(null, evs.map(function (e) { return e.ts; }));
    var tmax = Math.max.apply(null, evs.map(function (e) { return e.ts; }));
    if (tmax - tmin < 1) { tmax = tmin + 1; }
    var laneH = ih / cats.length;
    function x(ts) { return padL + (ts - tmin) / (tmax - tmin) * iw; }
    function y(c) { return padT + cats.indexOf(c) * laneH + laneH / 2; }
    var out = ['<defs><filter id="glow" x="-30%" y="-40%" width="160%" height="180%">',
      '<feGaussianBlur stdDeviation="4.5" result="b"/><feMerge><feMergeNode in="b"/>',
      '<feMergeNode in="SourceGraphic"/></feMerge></filter>'];
    CAT_ORDER.forEach(function (c) {
      out.push('<linearGradient id="g_' + c + '" x1="0" y1="0" x2="1" y2="0">' +
        '<stop offset="0" stop-color="' + CATS[c].color + '" stop-opacity="0.25"/>' +
        '<stop offset="0.65" stop-color="' + CATS[c].color + '" stop-opacity="0.95"/>' +
        '<stop offset="1" stop-color="' + CATS[c].glow + '" stop-opacity="1"/></linearGradient>');
    });
    out.push("</defs>");
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" rx="14" fill="#0b1218"/>');
    cats.forEach(function (c) {
      var ly = padT + cats.indexOf(c) * laneH;
      out.push('<rect x="' + padL + '" y="' + ly.toFixed(1) + '" width="' + iw + '" height="' +
        (laneH - 3).toFixed(1) + '" rx="6" fill="' + CATS[c].color + '" fill-opacity="0.07"/>');
      out.push('<text x="12" y="' + (ly + laneH / 2 + 4).toFixed(1) + '" fill="' + CATS[c].glow +
        '" font-size="12" font-weight="600">' + esc(CATS[c].label) + "</text>");
      var pts = evs.filter(function (e) { return cat(e) === c; })
        .map(function (e) { return [x(e.ts), y(c)]; })
        .sort(function (a, b) { return a[0] - b[0]; });
      if (pts.length > 1) {
        var d = bedPath(pts);
        out.push('<path class="bed" data-cat="' + c + '" d="' + d + '" fill="none" stroke="url(#g_' + c + ')" stroke-width="' +
          Math.max(3, Math.min(9, laneH * 0.35)).toFixed(1) + '" stroke-linecap="round" stroke-linejoin="round" filter="url(#glow)"/>');
        out.push('<path class="bed-flow" d="' + d + '" fill="none" stroke="' + CATS[c].glow +
          '" stroke-width="1.2" stroke-opacity="0.55" stroke-dasharray="14 22"/>');
      }
    });
    out.push('<g class="flow"></g>');
    out.push('<g class="nodes">');
    evs.forEach(function (e, i) {
      var c = cat(e);
      if (cats.indexOf(c) < 0) { return; }
      var r = c === "error" ? 9 : 6.5, cx = x(e.ts), cy = y(c);
      out.push('<circle class="node" data-i="' + i + '" cx="' + cx.toFixed(1) + '" cy="' + cy.toFixed(1) +
        '" r="' + r + '" fill="' + CATS[c].color + '" stroke="' + CATS[c].glow + '" stroke-width="1.6" filter="url(#glow)"><title>' +
        esc(e.iso + " · " + e.repo + " · " + e.title) + "</title></circle>");
    });
    out.push("</g>");
    out.push('<line x1="' + padL + '" y1="' + (H - padB + 8) + '" x2="' + (W - padR) + '" y2="' + (H - padB + 8) +
      '" stroke="#2b3944" stroke-width="1"/>');
    out.push('<text x="' + padL + '" y="' + (H - 10) + '" fill="#8fa5b3" font-size="10">' +
      esc(new Date(tmin * 1000).toLocaleString()) + "</text>");
    out.push('<text x="' + (W - padR) + '" y="' + (H - 10) + '" fill="#8fa5b3" font-size="10" text-anchor="end">' +
      esc(new Date(tmax * 1000).toLocaleString()) + "</text>");
    svg.innerHTML = out.join("");
    beds = Array.prototype.slice.call(svg.querySelectorAll("path.bed"));
    nodes = Array.prototype.slice.call(svg.querySelectorAll("circle.node"));
    nodes.forEach(function (n) {
      n.style.cursor = "pointer";
      n.addEventListener("click", function () { showDetail(parseInt(n.getAttribute("data-i"), 10)); });
    });
    startFlow();
  }

  function startFlow() {
    var svg = $("river");
    var g = svg.querySelector("g.flow");
    if (!g) { return; }
    var parts = [];
    var cap = Math.min(48, beds.length * 8);
    for (var b = 0; b < beds.length && parts.length < cap; b++) {
      var c = beds[b].getAttribute("data-cat");
      for (var k = 0; k < 6 && parts.length < cap; k++) {
        var el = document.createElementNS("http://www.w3.org/2000/svg", "circle");
        el.setAttribute("r", "2.4");
        el.setAttribute("fill", (CATS[c] || { glow: "#fff" }).glow);
        g.appendChild(el);
        parts.push({ el: el, bed: beds[b], cat: c, phase: k / 6, len: beds[b].getTotalLength() });
      }
    }
    if (anim) { cancelAnimationFrame(anim); anim = null; }
    if (!parts.length) { return; }
    var t0 = performance.now();
    (function step(now) {
      if (!document.body.contains(svg)) { return; }
      var t = (now - t0) / 1000;
      parts.forEach(function (p) {
        if (!p.len) { return; }
        var pos = ((t * 40 + p.phase * p.len) % p.len);
        var pt = p.bed.getPointAtLength(pos);
        p.el.setAttribute("cx", pt.x.toFixed(1));
        p.el.setAttribute("cy", pt.y.toFixed(1));
        p.el.setAttribute("opacity", (0.35 + 0.5 * Math.sin(t * 2 + p.phase * 6)).toFixed(2));
      });
      anim = requestAnimationFrame(step);
    })(t0);
  }

  function renderList(evs) {
    if (!evs.length) { $("list").innerHTML = '<div class="empty">Нет событий по фильтру.</div>'; return; }
    $("list").innerHTML = evs.map(function (e, i) {
      var c = cat(e);
      return '<div class="ev' + (state.sel === i ? " sel" : "") + '" data-i="' + i + '">' +
        '<span class="dot" style="background:' + CATS[c].color + '"></span>' +
        '<div class="t"><div class="ttl">' + esc(e.title) + "</div>" +
        '<div class="meta">' + esc(CATS[c].label) + " · " + esc(e.repo) + " · " + esc(e.iso) + "</div></div></div>";
    }).join("");
    Array.prototype.forEach.call($("list").querySelectorAll(".ev"), function (el) {
      el.addEventListener("click", function () { showDetail(parseInt(el.getAttribute("data-i"), 10)); });
    });
  }

  function showDetail(i) {
    state.sel = i;
    var e = state.events[i];
    if (!e) { $("detail").innerHTML = '<pre>Выберите событие — здесь появятся детали.</pre>'; return; }
    var c = cat(e);
    $("detail").innerHTML = '<div class="d-cat" style="color:' + CATS[c].glow + '">' + esc(CATS[c].label) + "</div>" +
      '<div class="d-title">' + esc(e.title) + "</div>" +
      '<div class="d-row"><span>время</span><span>' + esc(e.iso) + "</span></div>" +
      '<div class="d-row"><span>источник</span><span>' + esc(e.repo || "—") + " · " + esc(e.who || "—") + "</span></div>" +
      (e.ref ? '<div class="d-row"><span>ссылка</span><span>' + esc(e.ref) + "</span></div>" : "") +
      "<pre>" + esc(JSON.stringify(e, null, 2)) + "</pre>";
    Array.prototype.forEach.call($("list").querySelectorAll(".ev"), function (el) {
      el.classList.toggle("sel", parseInt(el.getAttribute("data-i"), 10) === i);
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

  window.__RIVER_UI = true;
  if (TK) { startSSE(); } else { fetchOnce(); }
})();
