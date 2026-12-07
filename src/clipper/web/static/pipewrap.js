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

    if (!jobs.length) {
      panel.innerHTML = '<p class="hint">No jobs yet.</p>';
      return;
    }
    let html = "";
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
    panel.innerHTML = html;
  }

  async function tick() {
    try {
      const r = await fetch("/api/status");
      if (!r.ok) throw new Error("http " + r.status);
      render(await r.json());
    } catch (e) {
      // Never break the page over the widget.
      if (dot) dot.className = "dot";
    }
  }

  // poll only while visible; stop when the tab is hidden (cheap + polite)
  function start() {
    if (timer) return;
    timer = setInterval(() => {
      if (!document.hidden && wrap.matches("[open], :hover")) tick();
    }, 2500);
    tick();
  }
  wrap.addEventListener("toggle", () => {
    if (wrap.open) tick();
  });
  start();
})();
