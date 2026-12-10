/* 2026-12-09 — redesign R3 (docs/spec/cards/redesign-2026-12-09.md):
 * the jobs list groups by attention (Needs you / In flight / Done) and
 * the Done group is a <details> that collapses. This script only PERSISTS
 * its open state:
 * - across page loads (localStorage "clipper.done" = open|closed);
 * - across poll swaps — while a run is in flight the #joblist region
 *   outerHTML-swaps on every real state change, which RECREATES the
 *   <details> node and would snap it shut under the user's cursor; the
 *   htmx:afterSwap re-arm restores whatever the user last chose.
 * Default (never chosen): collapsed — done jobs are history, not news.
 * Zero dependencies; a no-op on any page without #donegroup. The <details>
 * itself is native HTML: without JS the group still toggles on click. */
(function () {
  "use strict";

  var KEY = "clipper.done";

  function stored() {
    try {
      var v = localStorage.getItem(KEY);
      return v === "open" || v === "closed" ? v : null;
    } catch (e) {
      return null; // no storage: the markup default (closed) holds
    }
  }

  function apply() {
    var d = document.getElementById("donegroup");
    if (!d) return;
    var v = stored();
    if (v !== null) d.open = v === "open";
  }

  document.addEventListener("toggle", function (ev) {
    var t = ev.target;
    if (!t || t.id !== "donegroup") return;
    try {
      localStorage.setItem(KEY, t.open ? "open" : "closed");
    } catch (e) {
      /* storage full/blocked: persistence is best-effort */
    }
  }, true); // toggle does not bubble — capture phase

  // re-arm after every poll swap that recreated the region
  document.addEventListener("htmx:afterSwap", function (ev) {
    var d = ev.detail && ev.detail.target;
    if (d && d.id === "joblist") apply();
  });

  apply();
})();