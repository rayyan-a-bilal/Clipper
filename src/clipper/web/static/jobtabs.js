/* 2026-12-09 — redesign R2 (docs/spec/cards/redesign-2026-12-09.md):
 * job-page tabs. One question per screen: the head (state + run control
 * + live pipeline strip) stays above, always visible; Clips / Registry /
 * Settings become mutually exclusive panels.
 *
 * Contract notes:
 * - Panels are NEVER removed or reordered — they are only toggled via
 *   the `.on` class (CSS shows exactly one under html.js). Every polled
 *   region (#rundetail head, #clips grid) and every mutations.js hook
 *   (#batch, #batch-fields, .batch-sel) keeps living in the DOM whether
 *   its panel is visible or not, so polling swaps, signature gates and
 *   the batch panel init all work unchanged.
 * - Deep links: #clips / #registry / #settings in the URL hash activate
 *   the matching tab on load and on hashchange (back/forward works —
 *   tab switches push a history entry).
 * - No-JS: this file never runs, no .on classes exist, and the CSS
 *   rule is scoped to html.js — the page renders as the old stacked
 *   layout with everything visible.
 * - Zero dependencies; a no-op on any page without #jobtabs. */
(function () {
  "use strict";

  var bar = document.getElementById("jobtabs");
  if (!bar) return;

  var tabs = bar.querySelectorAll("[data-tab]");
  var panels = document.querySelectorAll("[data-tabpanel]");
  var DEFAULT = "clips";

  function known(name) {
    for (var i = 0; i < tabs.length; i++) {
      if (tabs[i].getAttribute("data-tab") === name) return tabs[i];
    }
    return null;
  }

  function activate(name, pushHash) {
    var tab = known(name) || known(DEFAULT);
    name = tab.getAttribute("data-tab");
    for (var i = 0; i < tabs.length; i++) {
      var t = tabs[i];
      var on = t.getAttribute("data-tab") === name;
      t.setAttribute("aria-selected", on ? "true" : "false");
      t.tabIndex = on ? 0 : -1; // roving tabindex (ARIA tabs pattern)
    }
    for (var j = 0; j < panels.length; j++) {
      var p = panels[j];
      p.classList.toggle("on", p.getAttribute("data-tabpanel") === name);
    }
    if (pushHash && location.hash !== "#" + name) {
      // push (not replace): back/forward cycles tabs like any deep link
      try {
        history.pushState(null, "", "#" + name);
      } catch (e) {
        location.hash = name;
      }
    }
  }

  function fromHash() {
    var h = location.hash.replace(/^#/, "");
    return known(h) ? h : DEFAULT;
  }

  bar.addEventListener("click", function (ev) {
    var t = ev.target.closest ? ev.target.closest("[data-tab]") : null;
    if (t) activate(t.getAttribute("data-tab"), true);
  });

  // keyboard: ArrowLeft/Right + Home/End move AND activate (ARIA tabs)
  bar.addEventListener("keydown", function (ev) {
    var keys = ["ArrowLeft", "ArrowRight", "Home", "End"];
    if (keys.indexOf(ev.key) === -1) return;
    var cur = -1;
    for (var i = 0; i < tabs.length; i++) {
      if (tabs[i].getAttribute("aria-selected") === "true") cur = i;
    }
    var next =
      ev.key === "Home" ? 0 :
      ev.key === "End" ? tabs.length - 1 :
      ev.key === "ArrowRight" ? (cur + 1) % tabs.length :
      (cur - 1 + tabs.length) % tabs.length;
    tabs[next].focus();
    activate(tabs[next].getAttribute("data-tab"), true);
    ev.preventDefault();
  });

  window.addEventListener("hashchange", function () {
    activate(fromHash(), false);
  });

  // htmx history restores (back/forward between boosted pages) re-run
  // this page's DOM without a load event — re-sync the tabs.
  document.addEventListener("htmx:restored", function () {
    activate(fromHash(), false);
  });

  activate(fromHash(), false);

  // test/verification seam: the REAL shipped logic, exercisable from a
  // headless browser without clicking through the bar.
  window.__clipperTabs = { activate: activate, known: known };
})();