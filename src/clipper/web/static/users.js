/* Users admin (gpu-roles card W4). One job: clear the add-user form after
   a SUCCESSFUL create (the table fragment swaps in; a failed create keeps
   the typed values so the operator can fix them). No inline handlers —
   the project fence bans them. Inert on every page without .useraddform. */
(function () {
  "use strict";
  document.addEventListener("htmx:afterRequest", function (evt) {
    var d = evt.detail || {};
    var elt = d.elt;
    if (elt && elt.classList && elt.classList.contains("useraddform") && d.successful) {
      elt.reset();
    }
  });
})();