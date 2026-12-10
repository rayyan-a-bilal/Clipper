/* GPU monitor (gpu-roles card W3 — docs/spec/cards/gpu-roles-2026-12-10.md).
 *
 * Polls GET /api/gpu every 2.5 s, keeps a client-side ring buffer (~40
 * samples) and draws hand-rolled SVG sparklines. NO chart library, NO
 * build step (no-new-deps rule).
 *
 * SECURITY (card S5): driver-sourced strings (GPU names, process paths)
 * are rendered via textContent / createElement ONLY — never a raw-HTML
 * sink (pinned by tests/test_gpu_web_w3_2026_12_10.py). The power-limit form
 * is native htmx (hx-post + hx-confirm); CSRF rides the auth.js
 * htmx:configRequest hook.
 *
 * Cards are built ONCE on the first successful poll; later polls only
 * update text/paths so the operator's watts input is never clobbered.
 */
(function () {
  "use strict";

  var mount = document.getElementById("gpumon");
  if (!mount) return; /* every other page: inert */

  var POLL_MS = parseInt(mount.getAttribute("data-poll-ms") || "2500", 10);
  /* G2 (downloads-gpuhist card): the ring buffer moved SERVER-side
     (web/gpu.py, _HISTORY_MAX). The client is stateless — every response
     carries the last 30 observed samples, so a refresh or tab-switch no
     longer resets the sparklines. x-axis divisor mirrors the server ring
     so partial history keeps a stable chart width. */
  var HMAX = 30;
  /* sample row layout: [ts, util, mem_used, power_draw, temp, fan] */
  var SAMPLE_IDX = { util: 1, mem: 2, power: 3, temp: 4, fan: 5 };
  var statusEl = document.getElementById("gpu-status");
  var updatedEl = document.getElementById("gpu-updated");
  var cardsEl = document.getElementById("gpu-cards");

  /* Per-GPU state, keyed by uuid: ring buffers + DOM refs. */
  var state = {};
  var built = false;
  var timer = null;

  function fmt(v, unit) {
    if (v === null || v === undefined) return "—";
    return v + (unit || "");
  }

  /* Human-scale memory: MiB is driver-speak; GiB with one decimal is what
     an operator reads (8192 MiB → "8.0 GiB"). */
  function gib(mib) {
    if (mib === null || mib === undefined) return null;
    if (mib >= 1024) return (mib / 1024).toFixed(1) + " GiB";
    return Math.round(mib) + " MiB";
  }

  /* --- sparkline: hand-rolled SVG polyline (no library) ----------------
     Draws from the SERVER history (s.hist) — nulls ([N/A] fan) skip the
     point instead of plotting a fake zero. */
  function spark(gpu, key, max) {
    var hist = state[gpu.uuid].hist || [];
    var idx = SAMPLE_IDX[key];
    var svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("class", "spark");
    svg.setAttribute("viewBox", "0 0 100 24");
    svg.setAttribute("preserveAspectRatio", "none");
    svg.setAttribute("aria-hidden", "true");
    if (hist.length >= 2) {
      var pts = [];
      for (var i = 0; i < hist.length; i++) {
        var raw = hist[i][idx];
        if (raw === null || raw === undefined) continue;
        var x = (i / (HMAX - 1)) * 100;
        var v = Math.max(0, Math.min(1, raw / max));
        pts.push(x.toFixed(1) + "," + (23 - v * 22).toFixed(1));
      }
      if (pts.length >= 2) {
        var pl = document.createElementNS("http://www.w3.org/2000/svg", "polyline");
        pl.setAttribute("points", pts.join(" "));
        pl.setAttribute("fill", "none");
        pl.setAttribute("stroke", "currentColor");
        pl.setAttribute("stroke-width", "1.5");
        svg.appendChild(pl);
      }
    }
    return svg;
  }

  /* --- card construction (ONCE — textContent only, S5) ------------------ */
  function metricRow(card, key, label, unit) {
    var row = document.createElement("div");
    row.className = "gpu-metric";
    var lab = document.createElement("span");
    lab.className = "gpu-mlabel";
    lab.textContent = label;
    var val = document.createElement("b");
    val.className = "gpu-mval mono";
    val.textContent = "—";
    var sp = document.createElement("span");
    sp.className = "gpu-spark";
    row.appendChild(lab);
    row.appendChild(sp);
    row.appendChild(val);
    card.appendChild(row);
    state[gpu_uuid_of(card)].metrics[key] = { val: val, sparkHost: sp, unit: unit };
  }

  var gpu_uuid_of = function (card) { return card.getAttribute("data-uuid"); };

  function buildCard(gpu) {
    var card = document.createElement("section");
    card.className = "gpucard";
    card.setAttribute("data-uuid", gpu.uuid);

    var head = document.createElement("div");
    head.className = "gpu-head";
    var title = document.createElement("h2");
    title.className = "gpu-name";
    title.textContent = "GPU " + gpu.index + " · " + gpu.name; /* textContent — S5 */
    var idx = document.createElement("span");
    idx.className = "gpu-idx mono";
    idx.textContent = "[" + gpu.index + "]";
    head.appendChild(title);
    head.appendChild(idx);
    card.appendChild(head);

    state[gpu.uuid] = {
      hist: [], /* server history, replaced wholesale each poll (G2) */
      metrics: {},
      procsBody: null,
      limit: null,
    };
    metricRow(card, "util", "utilization");
    metricRow(card, "mem", "memory");
    metricRow(card, "power", "power");
    metricRow(card, "temp", "temp");
    metricRow(card, "fan", "fan");

    /* processes table (S5: pid/name/mem via textContent) */
    var tbl = document.createElement("table");
    tbl.className = "gpu-procs";
    var thead = document.createElement("thead");
    var hr = document.createElement("tr");
    ["pid", "process", "mem"].forEach(function (h) {
      var th = document.createElement("th");
      th.textContent = h;
      hr.appendChild(th);
    });
    thead.appendChild(hr);
    var tbody = document.createElement("tbody");
    tbl.appendChild(thead);
    tbl.appendChild(tbody);
    card.appendChild(tbl);
    state[gpu.uuid].procsBody = tbody;

    /* power-limit control — admin-only surface; native htmx confirm+post.
       Input is NOT rebuilt on poll (card DOM is built once). */
    var form = document.createElement("form");
    form.className = "gpu-powerform";
    form.setAttribute("hx-post", "/api/gpu/power");
    form.setAttribute("hx-target", "#flash");
    form.setAttribute("hx-swap", "innerHTML");
    form.setAttribute(
      "hx-confirm",
      "Set the power limit on GPU " + gpu.index + "? The change applies immediately."
    );
    var gi = document.createElement("input");
    gi.type = "hidden";
    gi.name = "gpu_index";
    gi.value = String(gpu.index);
    var wi = document.createElement("input");
    wi.type = "number";
    wi.name = "watts";
    wi.required = true;
    wi.className = "mono";
    wi.min = "1";
    wi.max = "1000";
    wi.placeholder = "watts";
    wi.setAttribute("aria-label", "power limit in watts for GPU " + gpu.index);
    /* Envelope hint (filled from telemetry): the driver's own min–max for
       THIS card — an operator should never have to guess the legal range. */
    var hint = document.createElement("div");
    hint.className = "gpu-envelope mono";
    hint.textContent = "envelope …";
    var btn = document.createElement("button");
    btn.type = "submit";
    btn.className = "btn";
    btn.textContent = "set power limit";
    form.appendChild(gi);
    form.appendChild(wi);
    form.appendChild(hint);
    form.appendChild(btn);
    card.appendChild(form);

    cardsEl.appendChild(card);
    /* htmx 1.9.x does NOT auto-observe new DOM (that landed in 2.0) —
       the power-limit form only works after an explicit process(). */
    if (window.htmx && window.htmx.process) window.htmx.process(card);
  }

  /* --- per-poll update (text/paths only) -------------------------------- */
  function updateCard(gpu) {
    var s = state[gpu.uuid];
    if (!s) return;

    var memPct = gpu.mem_total_mib
      ? Math.round((gpu.mem_used_mib / gpu.mem_total_mib) * 100)
      : null;
    /* compact "6.7/8.0 GiB · 84%" — the full "6.7 GiB / 8.0 GiB" form
       overflowed the 320px minimum card width */
    var memStr = "—";
    if (gpu.mem_used_mib !== null && gpu.mem_used_mib !== undefined && gpu.mem_total_mib) {
      memStr = (gpu.mem_used_mib / 1024).toFixed(1) + "/" +
        (gpu.mem_total_mib / 1024).toFixed(1) + " GiB";
    }
    var vals = {
      util: fmt(gpu.util_gpu_pct, "%"),
      mem: memStr + (memPct === null ? "" : " · " + memPct + "%"),
      power: (gpu.power_draw_w === null || gpu.power_draw_w === undefined)
        ? "—" : gpu.power_draw_w.toFixed(1) + " W"
        + (gpu.power_limit_w ? " · cap " + gpu.power_limit_w + " W" : ""),
      temp: gpu.temp_c === null || gpu.temp_c === undefined
        ? "—" : gpu.temp_c + " °C",
      fan: (gpu.fan_pct === null || gpu.fan_pct === undefined)
        ? "n/a" : gpu.fan_pct + "%",
    };
    Object.keys(s.metrics).forEach(function (key) {
      var m = s.metrics[key];
      m.val.textContent = vals[key];
      var max = key === "mem" ? gpu.mem_total_mib || 1
        : key === "power" ? gpu.power_max_limit_w || 400 : 100;
      var fresh = spark(gpu, key, max);
      m.sparkHost.replaceChildren(fresh);
    });

    /* process rows — rebuilt with textContent only (S5) */
    var body = s.procsBody;
    body.replaceChildren();
    (gpu.processes || []).forEach(function (p) {
      var tr = document.createElement("tr");
      var td1 = document.createElement("td");
      td1.className = "mono";
      td1.textContent = String(p.pid);
      var td2 = document.createElement("td");
      td2.className = "gpu-procname";
      td2.textContent = p.name;
      td2.title = p.name;
      var td3 = document.createElement("td");
      td3.className = "mono";
      td3.textContent = gib(p.used_mib) || "—";
      tr.appendChild(td1);
      tr.appendChild(td2);
      tr.appendChild(td3);
      body.appendChild(tr);
    });

    /* prefetch the power-limit envelope into the watts input + hint */
    var card = cardsEl.querySelector('[data-uuid="' + gpu.uuid + '"]');
    var wi = card && card.querySelector('input[name="watts"]');
    var hint = card && card.querySelector(".gpu-envelope");
    if (wi && gpu.power_min_limit_w !== null && gpu.power_min_limit_w !== undefined) {
      wi.placeholder = String(gpu.power_min_limit_w);
      wi.min = String(gpu.power_min_limit_w);
      wi.max = String(gpu.power_max_limit_w);
      if (hint) {
        hint.textContent = "allowed " + gpu.power_min_limit_w + "–" + gpu.power_max_limit_w + " W";
      }
    }
  }

  function renderError(msg) {
    statusEl.textContent = "driver error — " + msg;
    statusEl.className = "sub gpu-errtext";
    updatedEl.textContent = "";
  }

  function poll() {
    fetch("/api/gpu", { headers: { accept: "application/json" } })
      .then(function (r) {
        return r.json().then(function (body) { return { ok: r.ok, body: body }; });
      })
      .then(function (res) {
        if (!res.ok || res.body.error) {
          renderError(res.body.error || ("HTTP " + res.body.status));
          return;
        }
        statusEl.textContent =
          res.body.gpus.length + " GPU" + (res.body.gpus.length === 1 ? "" : "s");
        statusEl.className = "sub";
        updatedEl.textContent = "updated " + new Date().toLocaleTimeString();
        var hist = res.body.history || {};
        res.body.gpus.forEach(function (gpu) {
          if (!state[gpu.uuid]) buildCard(gpu);
          /* G2: swap in the server history BEFORE rendering, so even the
             first paint after a refresh shows a full sparkline. */
          state[gpu.uuid].hist = hist[gpu.uuid] || [];
          updateCard(gpu);
        });
        built = true;
      })
      .catch(function () {
        renderError("dashboard unreachable");
      });
  }

  poll();
  timer = setInterval(poll, POLL_MS);
  /* Pause polling when the tab is hidden (be nice to the driver). */
  document.addEventListener("visibilitychange", function () {
    if (document.hidden) {
      clearInterval(timer);
      timer = null;
    } else if (!timer) {
      poll();
      timer = setInterval(poll, POLL_MS);
    }
  });
})();