/* 2026-12-07 — pipeline activity dropdown (user: "a status dropdown to see
   the pipeline status (running, pending, failed, passed)").
   Polls GET /api/status every 2.5 s; renders the nav widget + a job list
   with status icons. Zero dependencies; degrades silently if the
   endpoint is ever removed (the widget just shows "api unavailable"). */
(function () {
  "use strict";
  const wrap = document.getElementById("pipewrap");
  const dot = document.getElementById("pipewrap-dot");
  const label = document.getElementById("pipewrap-label");
  const panel = document.getElementById("pipewrap-panel");
  if (!wrap || !dot || !label || !panel) return;

  // state → (icon class, nav label word)
  const MAP = {
    running: ["warn", "ongoing"],
    queued: ["warn", "pending"],
    failed: ["err", "failed"],
    awaiting_qc: ["ok", "passed"],
    done: ["ok", "passed"],
  };
  const esc = (s) =>
    String(s ?? "").replace(/[&<>"]/g, (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

  let timer = null;
  let failed = false;
  // m14 change guard: the panel is rebuilt every 2.5 s; assigning
  // innerHTML unconditionally destroys and recreates the row links —
  // a tap straddling a rebuild can be lost (the same click-eating bug
  // class the htmx signature gate fixed). Rebuild ONLY on real change.
  let lastPanelHtml = null;

  function render(s) {
    const jobs = s.jobs || [];
    const running = jobs.find((j) => j.state === "running");
    const failed = jobs.filter((j) => j.state === "failed");
    const latest = jobs[0];

    if (s.busy || running) {
      dot.className = "dot warn pulse";
      const jid = running ? running.job_id.slice(0, 8) : "…";
      label.textContent = `ongoing · ${jid}`;
    } else if (latest && (latest.state === "failed" || latest.state === "pending" || latest.state === 'queued')) {
      dot.className = "dot " + (MAP[latest.state] ? MAP[latest.state][0] : "err");
      if (latest.state === 'queued' || latest.state === 'pending') {
        dot.className = "dot warn";
        label.textContent = "pending";
      } else {
        label.textContent = "last: failed";
      }
    } else if (latest) {
      const cls = MAP[latest.state] ? MAP[latest.state][0] : "ok";
      dot.className = "dot " + cls;
      label.textContent = (MAP[latest.state] ? MAP[latest.state][1] : "passed") + " · idle";
    } else {
      dot.className = "dot";
      label.textContent = "idle";
    }

    // 2026-12-09: GPU readiness line — the #1 silent stall cause is another
    // app (e.g. a desktop model server) holding the VRAM the managed LLM
    // runtime needs. Answer "can a run actually start?" BEFORE pressing RUN.
    let html = "";
    const g = s.gpu;
    if (g && g.available && !g.ok) {
      html +=
        `<p class="pipe-err">GPU${g.gpu_index} free ${(g.free_mib / 1024).toFixed(1)} GiB ` +
        `&lt; ${(g.required_mib / 1024).toFixed(0)} GiB needed for scoring — ` +
        `free the GPU (or change llm.gpu_index) or the run will fail at scoring.</p>`;
    }
    if (!jobs.length) {
      setPanel(html + '<p class="hint">No jobs yet.</p>');
      return;
    }
    for (const j of jobs) {
      const m = MAP[j.state] || ["warn", j.state];
      const cls = j.state === "running" ? "ongoing" : m[1];
      const title = j.error ? ` title="${esc(j.error)}"` : "";
      // 2026-12-07 audit: rows deep-link to the job page (the widget
      // becomes real navigation, not just a status readout).
      html +=
        `<a class="pipe-row" href="/jobs/${encodeURIComponent(j.job_id)}" ${title}>` +
        `<span class="mono">${esc(j.job_id.slice(0, 12))}…</span>` +
        `<span class="dot ${m[0]}${j.state === "running" ? " pulse" : ""}"></span>` +
        `<span class="pipe-st ${cls}">${esc(m[1])}</span>` +
        (j.error ? `<span class="pipe-err">${esc(j.error)}</span>` : "") +
        (j.state === "running" && s.stop_requested
          ? `<span class="pipe-err">stop requested</span>`
          : "") +
        `</a>`;
    }
    setPanel(html);
  }

  function setPanel(html) {
    if (html === lastPanelHtml) return;
    lastPanelHtml = html;
    panel.innerHTML = html;
  }

  async function tick() {
    try {
      // 2026-12-09 freshness: never serve the status feed from HTTP cache
      // (no-store also keeps intermediate proxies honest).
      const r = await fetch("/api/status", { cache: "no-store" });
      if (!r.ok) throw new Error("http " + r.status);
      const s = await r.json();
      render(s);
      failed = false;
    } catch (e) {
      // Never break the page over the widget — but be HONEST about it
      // (2026-12-07 audit: the old catch only reset the dot, leaving a
      // stale label; the header comment always promised "api unavailable").
      if (dot) dot.className = "dot";
      if (label && !failed) {
        failed = true;
        label.textContent = "api unavailable";
      }
    }
  }

  // poll while the tab is visible (2026-12-07 audit fix: the old
  // [open]/:hover gate froze the ALWAYS-VISIBLE nav label — a finished
  // run never updated the topbar until you hovered the widget).
  function start() {
    if (timer) return;
    timer = setInterval(() => {
      if (!document.hidden) tick();
    }, 2500);
    tick();
  }
  wrap.addEventListener("toggle", () => {
    if (wrap.open) tick();
  });
  start();
})();
