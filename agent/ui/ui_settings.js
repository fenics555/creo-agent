/* ui_settings.js — пользовательские настройки витрины 8765 (Этап 4). */
(function () {
  "use strict";
  var TK = localStorage.getItem("agent_token") || "";
  function $(id) { return document.getElementById(id); }

  function apply(s) {
    if (!s) { return; }
    if ($("uiset-start")) { $("uiset-start").value = s.start_screen || "overview"; }
    if ($("uiset-hours")) { $("uiset-hours").value = (s.river_hours != null ? s.river_hours : 72); }
    if ($("uiset-limit")) { $("uiset-limit").value = (s.river_limit != null ? s.river_limit : 200); }
    if ($("uiset-refresh")) { $("uiset-refresh").value = (s.refresh_sec != null ? s.refresh_sec : 5); }
    if ($("uiset-stream")) { $("uiset-stream").value = s.stream_mode || "sse"; }
    if ($("uiset-retention")) { $("uiset-retention").value = (s.log_retention_days != null ? s.log_retention_days : 7); }
  }

  function load() {
    fetch("/api/ui/settings", { headers: { "X-Token": TK } })
      .then(function (r) { return r.json(); })
      .then(function (d) {
        if (d && d.ok) {
          apply(d.settings);
          if ($("uiset-retention") && d.retention_days != null) { $("uiset-retention").value = d.retention_days; }
        }
      })
      .catch(function () { /* форма остаётся с дефолтами */ });
  }

  function save() {
    var body = {
      start_screen: $("uiset-start").value,
      river_hours: parseInt($("uiset-hours").value, 10),
      river_limit: parseInt($("uiset-limit").value, 10),
      refresh_sec: parseInt($("uiset-refresh").value, 10),
      stream_mode: $("uiset-stream").value,
      log_retention_days: parseInt($("uiset-retention").value, 10)
    };
    fetch("/api/ui/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Token": TK },
      body: JSON.stringify(body)
    }).then(function (r) { return r.json(); })
      .then(function (d) {
        if (d && d.ok) {
          apply(d.settings);
          if ($("uiset-msg")) { $("uiset-msg").textContent = "Сохранено " + new Date().toLocaleTimeString() + " · логи " + d.retention_days + " дн."; }
        } else if ($("uiset-msg")) {
          $("uiset-msg").textContent = "Ошибка: " + ((d && d.error) || "?");
        }
      })
      .catch(function (e) {
        if ($("uiset-msg")) { $("uiset-msg").textContent = "Сеть: " + e.message; }
      });
  }

  document.addEventListener("DOMContentLoaded", function () {
    if ($("uiset-save")) { $("uiset-save").addEventListener("click", save); }
    load();
  });
})();
