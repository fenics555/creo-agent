/* flower.js — «Цветок / Роза» V251: лепестки с градиентом и свечением, живое дыхание,
   связи-жилки, боковая карточка групп, карточка деталей по клику. Только чтение. */
(function () {
  "use strict";
  var TK = new URLSearchParams(location.search).get("token") ||
           localStorage.getItem("agent_token") || "";
  var data = null, angle = 0, zoomK = 1, CX = 360, CY = 360, breathe = 0, sel = null;

  function $(id) { return document.getElementById(id); }
  function headers() { var h = {}; if (TK) { h["X-Token"] = TK; } return h; }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c];
    });
  }
  function lighten(hex, k) {
    var m = /^#?([0-9a-f]{6})$/i.exec(hex || "");
    if (!m) { return hex || "#8aa0ad"; }
    var n = parseInt(m[1], 16);
    var r = (n >> 16) & 255, g = (n >> 8) & 255, b = n & 255;
    r = Math.min(255, Math.round(r + (255 - r) * k));
    g = Math.min(255, Math.round(g + (255 - g) * k));
    b = Math.min(255, Math.round(b + (255 - b) * k));
    return "#" + ((1 << 24) + (r << 16) + (g << 8) + b).toString(16).slice(1);
  }

  function load() {
    fetch("/api/flower/graph", { headers: headers() })
      .then(function (r) { return r.json(); })
      .then(function (d) {
        if (d && d.ok) { data = d; render(); }
        else { $("stat").textContent = "ошибка: " + ((d && d.error) || "?"); }
      })
      .catch(function (e) { $("stat").textContent = "сеть: " + e.message; });
  }

  function petalPath(a0, a1, r0, r1) {
    var A0 = a0 * Math.PI * 2 + angle, A1 = a1 * Math.PI * 2 + angle;
    var x0 = CX + r0 * Math.cos(A0), y0 = CY + r0 * Math.sin(A0);
    var x1 = CX + r1 * Math.cos(A0), y1 = CY + r1 * Math.sin(A0);
    var x2 = CX + r1 * Math.cos(A1), y2 = CY + r1 * Math.sin(A1);
    var x3 = CX + r0 * Math.cos(A1), y3 = CY + r0 * Math.sin(A1);
    var large = (a1 - a0) > 0.5 ? 1 : 0;
    return "M" + x0.toFixed(1) + " " + y0.toFixed(1) +
      " L" + x1.toFixed(1) + " " + y1.toFixed(1) +
      " A" + r1.toFixed(1) + " " + r1.toFixed(1) + " 0 " + large + " 1 " + x2.toFixed(1) + " " + y2.toFixed(1) +
      " L" + x3.toFixed(1) + " " + y3.toFixed(1) +
      " A" + r0.toFixed(1) + " " + r0.toFixed(1) + " 0 " + large + " 0 " + x0.toFixed(1) + " " + y0.toFixed(1) + " Z";
  }
  function mid(a0, a1, r) {
    var A = ((a0 + a1) / 2) * Math.PI * 2 + angle;
    return { x: CX + r * Math.cos(A), y: CY + r * Math.sin(A) };
  }

  function render() {
    var svg = $("flower");
    var nodes = data.nodes || [];
    var R0 = 72 * zoomK, R1 = 300 * zoomK;
    var maxW = Math.max.apply(null, nodes.map(function (n) { return n.weight; }).concat([1]));
    var groups = {};
    nodes.forEach(function (n) {
      var g = n.group || n.class || "home";
      if (!groups[g]) { groups[g] = n.color || "#5b8db8"; }
    });
    var out = ['<defs><filter id="pglow" x="-20%" y="-20%" width="140%" height="140%">' +
      '<feGaussianBlur stdDeviation="3.2" result="b"/><feMerge><feMergeNode in="b"/>' +
      '<feMergeNode in="SourceGraphic"/></feMerge></filter>'];
    Object.keys(groups).forEach(function (g, i) {
      out.push('<radialGradient id="gr' + i + '" cx="0.5" cy="0.5" r="0.85">' +
        '<stop offset="0" stop-color="' + lighten(groups[g], 0.45) + '"/>' +
        '<stop offset="1" stop-color="' + groups[g] + '"/></radialGradient>');
    });
    out.push("</defs>");
    out.push('<circle cx="' + CX + '" cy="' + CY + '" r="' + (R1 + 22).toFixed(1) +
      '" fill="#0e161d" stroke="#22313c"/>');
    out.push('<g class="edges">');
    (data.edges || []).forEach(function (e) {
      var a = find(e.source), b = find(e.target);
      if (a < 0 || b < 0) { return; }
      var p1 = mid(nodes[a].angle0, nodes[a].angle1, R0 + 6);
      var p2 = mid(nodes[b].angle0, nodes[b].angle1, R0 + (R1 - R0) * 0.6);
      out.push('<path class="vein" data-id="' + esc(e.source) + '" d="M' + p1.x.toFixed(1) + " " + p1.y.toFixed(1) +
        " Q" + CX.toFixed(1) + " " + CY.toFixed(1) + " " + p2.x.toFixed(1) + " " + p2.y.toFixed(1) +
        '" fill="none" stroke="#4a6070" stroke-width="0.9" stroke-opacity="0.5"/>');
    });
    out.push("</g>");
    out.push('<g class="petals">');
    nodes.forEach(function (n, i) {
      var outer = R0 + (R1 - R0) * (0.42 + 0.58 * (n.weight / maxW));
      var g = n.group || n.class || "home";
      var gi = Object.keys(groups).indexOf(g);
      var fill = n.health === "warn" ? "#c9cfd6" : "url(#gr" + gi + ")";
      out.push('<path class="petal" data-i="' + i + '" d="' + petalPath(n.angle0, n.angle1, R0, outer) +
        '" fill="' + fill + '" fill-opacity="0.86" stroke="' + lighten(groups[g], 0.25) +
        '" stroke-width="1.1" filter="url(#pglow)"><title>' + esc(n.title) + " (" + esc(n.id) +
        ") · файлов " + n.files + "</title></path>");
      var m = mid(n.angle0, n.angle1, (R0 + outer) / 2);
      var short = (n.id || "").length > 15 ? (n.id || "").slice(0, 14) + "…" : (n.id || "");
      out.push('<text x="' + m.x.toFixed(1) + '" y="' + m.y.toFixed(1) +
        '" fill="#0b1013" font-size="9.5" font-weight="600" text-anchor="middle" pointer-events="none">' +
        esc(short) + "</text>");
    });
    out.push("</g>");
    out.push('<circle class="heart" cx="' + CX + '" cy="' + CY + '" r="' + R0.toFixed(1) +
      '" fill="#17222c" stroke="#4ab0b0" stroke-width="1.4" filter="url(#pglow)"/>');
    out.push('<text x="' + CX + '" y="' + (CY - 4) + '" fill="#eaf2f7" font-size="14" font-weight="600" text-anchor="middle">дом</text>');
    out.push('<text x="' + CX + '" y="' + (CY + 14) + '" fill="#8fa5b3" font-size="10" text-anchor="middle">' +
      nodes.length + " прогр.</text>");
    svg.innerHTML = out.join("");
    $("stat").textContent = nodes.length + " лепестков · " + (data.links || 0) + " связей · v" +
      new Date((data.generated || 0) * 1000).toLocaleTimeString();
    Array.prototype.forEach.call(svg.querySelectorAll(".petal"), function (p) {
      var i = parseInt(p.getAttribute("data-i"), 10);
      p.addEventListener("click", function () { sel = nodes[i].id; select(i); });
    });
    renderLegend(groups);
    startBreath();
  }

  function startBreath() {
    var svg = $("flower");
    function step(now) {
      if (!document.body.contains(svg)) { return; }
      breathe = 0.004 * Math.sin(now / 1400);
      angle += 0.0006;
      var h = svg.querySelector(".heart");
      if (h) { h.setAttribute("r", ((72 * zoomK) * (1 + breathe)).toFixed(1)); }
      requestAnimationFrame(step);
    }
    requestAnimationFrame(step);
  }

  function renderLegend(groups) {
    $("side").innerHTML = '<h3 style="font-size:13px;margin:0 0 8px">Группы</h3>' +
      Object.keys(groups).map(function (g) {
        return '<div style="display:flex;align-items:center;gap:7px;padding:3px 0"><i style="width:11px;height:11px;border-radius:3px;display:inline-block;background:' +
          groups[g] + '"></i><span>' + esc(g) + "</span></div>";
      }).join("");
  }

  function find(id) {
    var nodes = data.nodes || [];
    for (var i = 0; i < nodes.length; i++) { if (nodes[i].id === id) { return i; } }
    return -1;
  }

  function select(i) {
    var n = (data.nodes || [])[i];
    if (!n) { return; }
    var links = (data.edges || []).filter(function (e) { return e.source === n.id || e.target === n.id; })
      .map(function (e) { return e.source === n.id ? "→ " + e.target : "← " + e.source; });
    Array.prototype.forEach.call($("flower").querySelectorAll(".petal"), function (p) {
      p.style.opacity = (parseInt(p.getAttribute("data-i"), 10) === i) ? "1" : "0.38";
    });
    Array.prototype.forEach.call($("flower").querySelectorAll(".vein"), function (v) {
      v.style.strokeOpacity = (v.getAttribute("data-id") === n.id) ? "0.95" : "0.15";
    });
    $("detail").innerHTML = '<div class="d-cat">' + esc(n.group || n.class || "home") + "</div>" +
      '<div class="d-title">' + esc(n.title) + "</div>" +
      '<div class="d-row"><span>id</span><span>' + esc(n.id) + "</span></div>" +
      '<div class="d-row"><span>версия</span><span>' + esc(n.version || "—") + "</span></div>" +
      '<div class="d-row"><span>файлов</span><span>' + n.files + "</span></div>" +
      '<div class="d-row"><span>здоровье</span><span>' + esc(n.health) + "</span></div>" +
      '<pre>' + esc(links.length ? links.join("\n") : "связей нет") + "</pre>";
  }

  var svg = $("flower");
  svg.addEventListener("wheel", function (e) {
    e.preventDefault();
    zoomK = Math.max(0.5, Math.min(2.0, zoomK + (e.deltaY < 0 ? 0.1 : -0.1)));
    if (data) { render(); }
  }, { passive: false });
  svg.addEventListener("mousemove", function (e) {
    if (e.buttons & 1) { angle += e.movementX * 0.004; if (data) { render(); } }
  });

  window.__FLOWER_UI = true;
  load();
})();
