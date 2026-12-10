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
  });
})();
