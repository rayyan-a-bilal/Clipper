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
    if (m && m[1] === current && ev.preventDefault) {
      ev.preventDefault();
      return;
    }
    /* m14 change-flash: the swap PROCEEDS — remember which keyed units
     * (data-k) actually changed so htmx:afterSwap can pulse exactly
     * those and raise toasts for live→terminal state transitions.
     * Diffed here because this handler already has both strings. */
    if (!d.target.outerHTML) return;
    try {
      var diff = diffFragments(d.target.outerHTML, body);
      if (diff.changed.length || diff.toasts.length) {
        flashQueue.push({ id: d.target.id || "", diff: diff });
        if (flashQueue.length > 8) flashQueue.shift();
      }
    } catch (e) {
      /* diffing must never break a swap */
    }
  });

  /* ---- m14 — state-change motion (docs/spec/m14-ux-motion.md) -------
   * Keyed change-flash + terminal-transition toasts. The diff walks
   * [data-k] nodes in both fragments; a unit whose visible text changed
   * gets a one-shot accent ring (.state-flash) AFTER the swap. Toasts
   * fire only for live (queued/running) → terminal flips, so a finished
   * run announces itself even if you were looking at another page. */

  var flashQueue = [];
  var LIVE = { queued: 1, running: 1 };

  function frag(html) {
    var t = document.createElement("template");
    t.innerHTML = html;
    return t.content;
  }

  function keyMap(root) {
    var map = {};
    var nodes = root.querySelectorAll("[data-k]");
    for (var i = 0; i < nodes.length; i++) {
      map[nodes[i].getAttribute("data-k")] = nodes[i].textContent.replace(/\s+/g, " ").trim();
    }
    return map;
  }

  function diffFragments(oldHtml, newHtml) {
    var a = keyMap(frag(oldHtml));
    var b = keyMap(frag(newHtml));
    var changed = [];
    var toasts = [];
    for (var k in b) {
      if (!(k in a)) {
        changed.push(k); // brand-new unit (e.g. a job just appeared)
        continue;
      }
      if (a[k] !== b[k]) {
        changed.push(k);
        if (k.indexOf("state:") === 0 && LIVE[a[k]] && !LIVE[b[k]]) {
          toasts.push({ id: k.slice(6), from: a[k], to: b[k] });
        }
      }
    }
    return { changed: changed, toasts: toasts };
  }

  function flashKeys(keys) {
    var nodes = document.querySelectorAll("[data-k]");
    for (var i = 0; i < nodes.length; i++) {
      var el = nodes[i];
      if (keys.indexOf(el.getAttribute("data-k")) === -1) continue;
      el.classList.remove("state-flash");
      void el.offsetWidth; // reflow: re-arm the animation for a repeat change
      el.classList.add("state-flash");
      el.addEventListener(
        "animationend",
        function () {
          this.classList.remove("state-flash");
        },
        { once: true }
      );
    }
  }

  var TOAST_MS = 6000;
  var TOAST_MAX = 3;

  function toast(msg, tone) {
    var box = document.getElementById("clipper-toasts");
    if (!box) {
      box = document.createElement("div");
      box.id = "clipper-toasts";
      box.setAttribute("role", "status");
      box.setAttribute("aria-live", "polite");
      document.body.appendChild(box);
    }
    while (box.children.length >= TOAST_MAX) box.removeChild(box.firstChild);
    var t = document.createElement("div");
    t.className = "toast" + (tone ? " tone-" + tone : "");
    var span = document.createElement("span");
    span.textContent = msg; // textContent: never HTML, whatever the state word
    var btn = document.createElement("button");
    btn.type = "button";
    btn.className = "toast-x";
    btn.setAttribute("aria-label", "dismiss notification");
    btn.textContent = "\u00d7";
    btn.addEventListener("click", function () {
      t.remove();
    });
    t.appendChild(span);
    t.appendChild(btn);
    box.appendChild(t);
    setTimeout(function () {
      t.remove();
    }, TOAST_MS);
  }

  function stateToast(tr) {
    var short = String(tr.id).slice(0, 8);
    if (tr.to === "failed") toast("job " + short + " failed — open it for the error", "err");
    else if (tr.to === "awaiting_qc") toast("job " + short + " finished — clips ready for QC", "ok");
    else if (tr.to === "done") toast("job " + short + " done", "ok");
    else toast("job " + short + " \u2192 " + tr.to, "");
  }

  document.addEventListener("htmx:afterSwap", function (ev) {
    var d = ev.detail;
    if (!d || !d.target || !d.target.id) return;
    var entry = null;
    for (var i = flashQueue.length - 1; i >= 0; i--) {
      if (flashQueue[i].id === d.target.id) {
        entry = flashQueue.splice(i, 1)[0];
        break;
      }
    }
    if (!entry) return;
    // the swap replaced outerHTML — look the NEW node up by id (or fall
    // back to the whole document; data-k keys are page-unique).
    flashKeys(entry.diff.changed);
    for (var j = 0; j < entry.diff.toasts.length; j++) stateToast(entry.diff.toasts[j]);
  });

  /* m14-3 — mutation confirmations mirror into toasts. Mutations
   * (approve / reject / run / …) answer into #flash at the TOP of the
   * page — off-screen on long clip pages and on phone. Mirror whatever
   * lands there into the (always-visible) toast stack, tone-matched
   * with the server's own classes. #flash itself stays the persistent
   * record and still auto-clears after 10 s (mutations.js). */
  document.addEventListener("htmx:afterSwap", function (ev) {
    var d = ev.detail;
    var el = d && (d.elt || d.target);
    if (!el || el.id !== "flash" || !el.innerHTML.trim()) return;
    var ps = el.querySelectorAll("p");
    var p = ps.length ? ps[ps.length - 1] : null;
    if (!p) return;
    var text = p.textContent.trim();
    if (!text) return;
    var tone = p.classList.contains("flash-ok")
      ? "ok"
      : p.classList.contains("flash-err")
        ? "err"
        : "";
    toast(text, tone);
  });

  // test/verification seam: the REAL shipped logic, exercisable from a
  // browser (CDP render→check) without waiting for a live state change.
  window.__clipperMotion = {
    diffFragments: diffFragments,
    flashKeys: flashKeys,
    toast: toast,
  };
})();