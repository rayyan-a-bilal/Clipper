/* 2026-12-09 — dashboard freshness fix (user: "updates take a minute").
 *
 * htmx's `every 2500ms` timers freeze while the tab is hidden (phones
 * suspend them outright; desktop Chrome throttles background tabs to
 * ~1/min). So a run that finishes while you're in another app leaves the
 * dashboard stale, and the first refresh after returning can be a minute
 * late. This script wakes every live-polling element the moment the tab
 * becomes visible again: it re-fires the htmx "load" trigger, which the
 * pollers already carry (hx-trigger="load, every 2500ms"), forcing an
 * immediate request. Zero dependencies; a no-op if htmx is absent. */
(function () {
  "use strict";

  function wake() {
    if (!window.htmx || !window.htmx.trigger) return;
    var els = document.querySelectorAll('[hx-trigger*="every"]');
    for (var i = 0; i < els.length; i++) {
      window.htmx.trigger(els[i], "load");
    }
  }

  document.addEventListener("visibilitychange", function () {
    if (!document.hidden) wake();
  });
  // Also cover the pageshow case (back/forward cache restores).
  window.addEventListener("pageshow", function () {
    if (!document.hidden) wake();
  });
})();