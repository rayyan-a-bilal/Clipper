/* M13b — CSRF + session plumbing for htmx (docs/spec/m13.md m13-4).
   Loaded from base.html ONLY when web.auth is on (the middleware 401s
   everything else anyway; with auth off these cookies never exist and
   this file is inert). */
(function () {
  "use strict";

  function getCookie(name) {
    var m = document.cookie.match("(?:^|; )" + name + "=([^;]*)");
    return m ? decodeURIComponent(m[1]) : "";
  }

  // Double-submit: every htmx request echoes the CSRF cookie in a header.
  document.addEventListener("htmx:configRequest", function (evt) {
    var token = getCookie("clipper_csrf");
    if (token) {
      evt.detail.headers["X-CSRF-Token"] = token;
    }
  });

  // Same for raw fetch() calls (mutations.js keyboard shortcuts post
  // /clips/… via fetch, not htmx; the exit button became htmx in U6).
  // No-op when the cookie is absent (auth off).
  var _fetch = window.fetch;
  window.fetch = function (input, init) {
    var token = getCookie("clipper_csrf");
    if (token && (!init || init.method === undefined ||
        ["GET", "HEAD", "OPTIONS"].indexOf(String(init.method).toUpperCase()) === -1)) {
      init = init || {};
      var headers = new Headers(init.headers || {});
      if (!headers.has("X-CSRF-Token")) {
        headers.set("X-CSRF-Token", token);
      }
      init.headers = headers;
    }
    return _fetch.call(this, input, init);
  };

  // Session expired mid-use: htmx got a 401 — send the user to /login
  // (full page load, preserving where they were).
  document.addEventListener("htmx:responseError", function (evt) {
    var xhr = evt.detail && evt.detail.xhr;
    if (xhr && xhr.status === 401) {
      window.location = "/login?next=" + encodeURIComponent(window.location.pathname);
    }
  });
})();