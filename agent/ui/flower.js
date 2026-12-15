/* flower.js — «Цветок / Роза» витрины 8765 (Этап 3). Радиальный SVG модулей дома. */
(function () {
  "use strict";
  var TK = localStorage.getItem("agent_token") || "";
  var data = null;
  var angle = 0;   /* поворот */
  var zoomK = 1;   /* масштаб */
  var CX = 360, CY = 360;

  function $(id) { return document.getElementById(id); }
  function headers() { var h = {}; if (TK) { h["X-Token"] = TK; } return h; }

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c];
    });
  }

  function load() {
    fetch("/api/flower/graph", { headers: headers() })
      .then(function (r) { return r.json(); })
      .then(function (d) { if (d && d.ok) { data = d; render(); } else { $("stat").textContent = "ошибка: " + (d && d.error || "?"); } })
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
    var R0 = 70 * zoomK, R1 = 300 * zoomK;
    var maxW = Math.max.apply(null, nodes.map(function (n) { return n.weight; }).concat([1]));
    var out = ['<circle cx="' + CX + '" cy="' + CY + '" r="' + R0.toFixed(1) + '" fill="#22303a" stroke="#39424a"/>'];
    out.push('<text x="' + CX + '" y="' + (CY - 4) + '" fill="#e6edf3" font-size="13" text-anchor="middle">дом</text>');
    out.push('<text x="' + CX + '" y="' + (CY + 14) + '" fill="#8aa0ad" font-size="10" text-anchor="middle">' + nodes.length + " прогр.</text>");
    out.push('<g class="petals">');
    nodes.forEach(function (n, i) {
      var outer = R0 + (R1 - R0) * (0.35 + 0.65 * (n.weight / maxW));
      var col = n.color || "#5b8db8";
      var fill = n.health === "warn" ? "#c9cfd6" : col;
      var d = petalPath(n.angle0, n.angle1, R0, outer);
      out.push('<path class="petal" data-i="' + i + '" d="' + d + '" fill="' + fill + '" fill-opacity="0.82" stroke="#0f1418" stroke-width="0.6"><title>' +
        esc(n.title) + " (" + esc(n.id) + ") · файлов " + n.files + "</title></path>");
      var m = mid(n.angle0, n.angle1, (R0 + outer) / 2);
      var short = (n.id || "").length > 14 ? (n.id || "").slice(0, 13) + "…" : (n.id || "");
      out.push('<text x="' + m.x.toFixed(1) + '" y="' + m.y.toFixed(1) + '" fill="#0b1013" font-size="9" text-anchor="middle" pointer-events="none">' + esc(short) + "</text>");
    });
    out.push("</g>");
    svg.innerHTML = out.join("");
    $("stat").textContent = nodes.length + " модулей · " + (data.links || 0) + " связей · v" +
      new Date((data.generated || 0) * 1000).toLocaleTimeString();
    Array.prototype.forEach.call(svg.querySelectorAll(".petal"), function (p) {
      var i = parseInt(p.getAttribute("data-i"), 10);
      p.addEventListener("click", function () { select(i); });
      p.addEventListener("mouseenter", function () { highlight(nodes[i].id); });
      p.addEventListener("mouseleave", function () { highlight(null); });
    });
    renderLegend(nodes);
  }

  function renderLegend(nodes) {
    var groups = {};
    nodes.forEach(function (n) { groups[n.group || n.class || "home"] = n.color; });
    $("side").innerHTML = '<h3 style="font-size:13px;margin:0 0 8px">Группы</h3>' +
      Object.keys(groups).map(function (g) {
        return '<div style="display:flex;align-items:center;gap:7px;padding:3px 0"><i style="width:11px;height:11px;border-radius:3px;display:inline-block;background:' +
          groups[g] + '"></i><span>' + esc(g) + "</span></div>";
      }).join("");
  }

  function highlight(id) {
    var svg = $("flower");
    Array.prototype.forEach.call(svg.querySelectorAll(".petal"), function (p) {
      p.style.opacity = (id === null) ? "1" : "0.35";
    });
    if (id === null) { return; }
    (data.edges || []).forEach(function (e, idx) {
      if (e.source === id || e.target === id) {
        var node = (data.nodes || [])[findNode(id)];
        void node; void idx;
      }
    });
    var i = findNode(id);
    if (i >= 0) {
      var petal = svg.querySelector('.petal[data-i="' + i + '"]');
      if (petal) { petal.style.opacity = "1"; }
    }
  }

  function findNode(id) {
    var nodes = data.nodes || [];
    for (var i = 0; i < nodes.length; i++) { if (nodes[i].id === id) { return i; } }
    return -1;
  }

  function select(i) {
    var n = (data.nodes || [])[i];
    if (!n) { return; }
    var links = (data.edges || []).filter(function (e) { return e.source === n.id || e.target === n.id; })
      .map(function (e) { return e.source === n.id ? "→ " + e.target : "← " + e.source; });
    highlight(n.id);
    $("detail").innerHTML = "<pre>" + esc(JSON.stringify(n, null, 2)) + "\n\nсвязи:\n" +
      (links.length ? esc(links.join("\n")) : "—") + "</pre>";
  }

  var svg = $("flower");
  svg.addEventListener("wheel", function (e) {
    e.preventDefault();
    zoomK = Math.max(0.5, Math.min(2.0, zoomK + (e.deltaY < 0 ? 0.1 : -0.1)));
    if (data) { render(); }
  }, { passive: false });
  svg.addEventListener("mousemove", function (e) {
    if (e.buttons & 1) {
      angle += e.movementX * 0.004;
      if (data) { render(); }
    }
  });

  window.__FLOWER_UI = true;
  load();
})();
