/* View-mode switch — desktop/phone layout, toggled from the topbar icon.
   Effective mode lives on <html data-view>; the user preference persists in
   localStorage ("clipper.view" = phone | desktop | absent = auto). Auto mode
   follows the viewport (max-width 760px or coarse pointer).
   Plain JS + DOM only, no dependencies — same pattern as pipewrap.js.
   The pre-paint inline script in base.html already applied the mode before
   first paint; this file wires the toggle and keeps "auto" honest. */
(function () {
  "use strict";
  var KEY = "clipper.view";
  var mq = window.matchMedia("(max-width: 760px), (pointer: coarse)");

  function pref() {
    try { return localStorage.getItem(KEY); } catch (e) { return null; }
  }

  function apply() {
    var p = pref();
    var m = (p === "phone" || p === "desktop") ? p : (mq.matches ? "phone" : "desktop");
    document.documentElement.setAttribute("data-view", m);
    var btn = document.getElementById("viewtoggle");
    if (btn) {
      btn.title = "Switch to " + (m === "phone" ? "desktop" : "phone") + " layout";
    }
  }

  function toggle() {
    var next = document.documentElement.getAttribute("data-view") === "phone"
      ? "desktop" : "phone";
    try { localStorage.setItem(KEY, next); } catch (e) { /* private mode: session-only */ }
    apply();
  }

  var btn = document.getElementById("viewtoggle");
  if (btn) btn.addEventListener("click", toggle);
  if (mq.addEventListener) mq.addEventListener("change", apply);
  else if (mq.addListener) mq.addListener(apply); /* old Safari */
  apply();
})();