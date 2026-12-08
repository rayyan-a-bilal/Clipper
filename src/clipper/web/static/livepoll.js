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

  /* 2026-12-09 — signature-gated swaps (user: "recheck all the buttons").
   * The 2.5 s pollers swap outerHTML over regions that CONTAIN BUTTONS
   * (RUN/STOP/delete). An unconditional swap every 2.5 s destroys and
   * recreates those buttons — a click straddling a swap is silently lost
   * (the audit log showed zero /run requests while RUN was being clicked
   * on a queued job). Every polled fragment carries data-sig; when the
   * incoming fragment's signature equals the current one, NOTHING
   * changed — cancel the swap and leave the live DOM (and its buttons)
   * untouched. When the signature differs the state really changed and
   * the swap proceeds as before. */
  document.addEventListener("htmx:beforeSwap", function (ev) {
    var d = ev.detail;
    if (!d || !d.target || !d.target.getAttribute) return;
    var current = d.target.getAttribute("data-sig");
    if (current === null) return;
    // htmx 1.9 exposes the response body as detail.serverResponse (string
    // for HTML swaps); older/edge paths keep it on the xhr.
    var body =
      typeof d.serverResponse === "string"
        ? d.serverResponse
        : d.xhr && d.xhr.responseText;
    if (typeof body !== "string") return;
    var m = /data-sig="([^"]*)"/.exec(body);
    if (m && m[1] === current && ev.preventDefault) ev.preventDefault();
  });
})();