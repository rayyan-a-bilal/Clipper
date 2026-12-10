/* Studio overhaul V3 (docs/spec/cards/studio-overhaul-2026-12-10.md §3):
   candidate-registry filter chips — All / Selected / Near misses > 6.0.

   Enhancement-only: the table renders complete without JS (every row
   visible); this file only HIDES rows client-side. The chips are hidden
   without JS via the `html:not(.js) .regfilter` CSS gate, so there is
   never a dead control. Zero dependencies, no polling interaction —
   the registry lives in the job page's static tab. */
(function () {
  "use strict";

  function wire(section) {
    var chips = section.querySelectorAll(".regfilter .fchipbtn");
    var table = section.querySelector("table.regtable");
    if (!chips.length || !table) return;
    var tbody = table.querySelector("tbody");
    if (!tbody) return;

    function apply(filter) {
      chips.forEach(function (c) {
        c.classList.toggle("on", c.dataset.f === filter);
      });
      tbody.querySelectorAll("tr").forEach(function (tr) {
        var selected = tr.dataset.selected === "1";
        var score = parseFloat(tr.dataset.score);
        var show =
          filter === "all" ||
          (filter === "selected" && selected) ||
          (filter === "near" && !selected && Number.isFinite(score) && score > 6.0);
        tr.classList.toggle("reg-hide", !show);
      });
    }

    chips.forEach(function (c) {
      c.addEventListener("click", function () {
        apply(c.dataset.f);
      });
    });
  }

  function init() {
    document.querySelectorAll("#candidates, .regfilter").forEach(function (el) {
      var section = el.classList && el.classList.contains("regfilter")
        ? el.closest("section") || el.parentElement
        : el;
      if (section) wire(section);
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();