/* htmx error-flash re-surface (gpu-roles card W3/W4 — app-wide).
 *
 * htmx 1.9.x NEVER swaps non-2xx bodies, so the flash fragment that ships
 * with a 4xx/5xx (validation error, driver refusal, admin gate, last-admin
 * guard) would be invisible to the operator. This listener re-surfaces it:
 * parse the server-escaped fragment and re-render its TEXT via textContent
 * — no raw-HTML sink (card S5). auth.js keeps its own 401 → /login
 * handler; both run, order-independent. Loaded on every page (base.html).
 */
(function () {
  "use strict";
  document.addEventListener("htmx:responseError", function (evt) {
    var xhr = evt.detail && evt.detail.xhr;
    var flash = document.getElementById("flash");
    if (!xhr || !flash) return;
    var text = "";
    try {
      text =
        new DOMParser().parseFromString(xhr.responseText || "", "text/html")
          .body.textContent || "";
    } catch (e) {
      text = "";
    }
    var p = document.createElement("p");
    p.className = "flash-err";
    p.textContent = text.trim() || "request failed (HTTP " + xhr.status + ")";
    flash.replaceChildren(p);
    // 2026-12-10 trim-visibility lane: #flash lives at the TOP of the
    // page — off-screen on long clip pages — and htmx NEVER swaps
    // non-2xx bodies, so the toast mirror in livepoll.js (which hangs on
    // htmx:afterSwap) never fires for errors. Re-surface HERE: mirror the
    // same text into the always-visible toast stack (livepoll's seam) and
    // scroll the flash into view as the persistent record.
    try {
      var t = window.__clipperMotion && window.__clipperMotion.toast;
      if (t) t(p.textContent, "err");
    } catch (e) {
      /* the toast is a bonus — the flash itself already landed */
    }
    try {
      flash.scrollIntoView({ block: "nearest", behavior: "smooth" });
    } catch (e) {
      /* older browsers: the flash is still in the DOM */
    }
  });
})();
