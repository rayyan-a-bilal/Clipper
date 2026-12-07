/* M9g-J3 — dashboard editors, batch panel, tier-1 preview, keyboard shortcuts.
 * Plain JS (no new dependency). HTMX (vendored) performs the POSTs.
 *
 * 2026-12-07 editor redesign ("spec-sheet" controls):
 *  - knobs are TYPED controls: sliders with a ghost marker at the resolved
 *    (inherited) value, segmented inherit/on/off, ASS colour swatches,
 *    per-knob reset. Every control commits through a hidden input that keeps
 *    the ORIGINAL field name, so the form payload and the server contract are
 *    byte-for-byte the same: value "" === inherit.
 *  - trim is a real timeline: draggable start/end handles over sentence
 *    blocks (out-of-window sentences dim), live length readout with the
 *    15–75 s gate warning, and a scrubber over the current render labelled in
 *    source-time — timing changes are finally visible without re-rendering.
 *  - dirty sections: a dot on the heading + primary-styled save button while
 *    a form has unsaved edits; a successful HTMX response clears it.
 *
 * Contract (skill clipper-ui): form/input NAMES are the API; keep
 * .caption-form / .layout-form / .editor classes, #batch-fields,
 * .sents li[data-start][data-end] + [data-bind], [data-reset-caption],
 * data-act markers, and the buildClipEditor/buildBatch/setupKeys/buildTier1
 * entry points. */
(() => {
  "use strict";

  // ---------------------------------------------------------------- spec
  const CAPTION_INT = [
    ["size", "size (px)", 40, 160],
    ["margin_v", "margin_v", 0, 900],
    ["margin_l", "margin_l", 0, 400],
    ["margin_r", "margin_r", 0, 400],
    ["safe_top", "safe_top", 0, 600],
    ["safe_right", "safe_right", 0, 400],
    ["max_words", "max_words", 1, 8],
    ["max_line_chars", "max_line_chars", 8, 40],
    ["max_lines", "max_lines", 1, 3],
    ["outline", "outline", 0, 8],
    ["shadow", "shadow", 0, 8],
  ];
  const CAPTION_BOOL = [
    ["enabled", "enabled"],
    ["hook_enabled", "hook_enabled"],
    ["bold", "bold"],
    ["karaoke", "karaoke"],
  ];
  const CAPTION_CHOICE = [
    ["burn_in", "burn_in", ["full", "captions_only", "none"]],
    ["safe_zone_platform", "safe_zone_platform", []], // filled from installed
  ];
  const LAYOUT_FIELDS = [
    ["score_threshold", "score_threshold", "float", 0, 1, 0.05],
    ["face_follow_enabled", "face_follow_enabled", "bool"],
    ["follow_persistence_min", "follow_persistence_min", "float", 0, 30, 0.5],
  ];

  // 2026-12-07 audit fix: quotes ARE escaped — esc() output lands inside
  // double-quoted attributes (sentblock title, inp value) and ASR sentence
  // text routinely contains "/' (media-derived): an unescaped " broke out
  // of the attribute (malformed HTML at best).
  const esc = (s) =>
    String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;")
      .replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;");

  const inp = (name, value, extra = "") =>
    `<input type="text" name="${name}" value="${esc(value ?? "")}" ${extra}>`;

  const trunc = (s, n) => (String(s).length > n ? String(s).slice(0, n - 1) + "…" : String(s));

  // ASS BGR &HBBGGRR& ↔ #rrggbb (first hex pair is BLUE, like assToCss below)
  const assToHex = (c) => {
    const m = /^&H([0-9A-Fa-f]{6})(?:[0-9A-Fa-f]{2})?&$/.exec(c || "");
    if (!m) return null;
    const n = parseInt(m[1], 16);
    const p = (x) => x.toString(16).padStart(2, "0");
    return `#${p(n & 0xff)}${p((n >> 8) & 0xff)}${p((n >> 16) & 0xff)}`;
  };
  const hexToAss = (hex) => {
    const m = /^#?([0-9a-f]{6})$/i.exec(hex || "");
    if (!m) return "";
    const n = parseInt(m[1], 16);
    const p = (x) => x.toString(16).padStart(2, "0");
    return `&H${p(n & 0xff).toUpperCase()}${p((n >> 8) & 0xff).toUpperCase()}${p((n >> 16) & 0xff).toUpperCase()}&`;
  };

  // ------------------------------------------------------- knob controls
  // Every knob: head row (label · resolved hint · ×reset) + control + the
  // hidden input that carries the committed value under the original name.
  const knobHead = (label, hint, set) =>
    `<div class="knob-head"><span class="knob-label">${esc(label)}</span>
      <span class="knob-hint">${hint || ""}</span>
      <button type="button" class="knob-reset" title="reset to inherit (empty)"${set ? "" : " hidden"}>×</button></div>`;

  const knobNum = (o) => {
    const v = o.value === null || o.value === undefined ? "" : String(o.value);
    return `<div class="knob" data-key="${o.key}">
      ${knobHead(o.label, o.hint, v !== "")}
      <div class="knob-ctl">
        <span class="rangewrap"><span class="ghost" hidden></span><input type="range" class="knob-range" min="${o.min}" max="${o.max}" step="${o.step || 1}" value="${v === "" ? o.min : esc(v)}" aria-label="${esc(o.label)}"></span>
        <input type="number" class="knob-num" min="${o.min}" max="${o.max}" step="${o.step || 1}" value="${esc(v)}" placeholder="inherit" aria-label="${esc(o.label)} value">
        <input type="hidden" name="${o.key}" value="${esc(v)}">
      </div></div>`;
  };

  const knobSeg = (o) => {
    const v = o.value === null || o.value === undefined ? "" : String(o.value);
    const opts = [{ v: "", label: "inherit" }].concat(o.options.map((x) => ({ v: x, label: x })));
    return `<div class="knob knob-inline" data-key="${o.key}">
      ${knobHead(o.label, o.hint, v !== "")}
      <div class="knob-ctl"><span class="seg" role="group" aria-label="${esc(o.label)}">
        ${opts.map((x) => `<button type="button" data-v="${esc(x.v)}" aria-pressed="${x.v === v}">${esc(x.label)}</button>`).join("")}
      </span>
      <input type="hidden" name="${o.key}" value="${esc(v)}"></div></div>`;
  };

  const knobSelect = (o) => {
    const v = o.value === null || o.value === undefined ? "" : String(o.value);
    return `<div class="knob knob-inline" data-key="${o.key}">
      ${knobHead(o.label, o.hint, v !== "")}
      <div class="knob-ctl"><select aria-label="${esc(o.label)}">
        <option value="">inherit</option>
        ${o.options.map((x) => `<option value="${esc(x)}"${x === v ? " selected" : ""}>${esc(x)}</option>`).join("")}
      </select>
      <input type="hidden" name="${o.key}" value="${esc(v)}"></div></div>`;
  };

  const knobColor = (o) => {
    const v = o.value === null || o.value === undefined ? "" : String(o.value);
    return `<div class="knob knob-inline" data-key="${o.key}">
      ${knobHead(o.label, o.hint, v !== "")}
      <div class="knob-ctl"><span class="knob-color">
        <input type="color" value="${assToHex(v) || "#ffffff"}"${v === "" ? " disabled" : ""} aria-label="${esc(o.label)} colour">
        <code class="knob-raw">${v === "" ? "inherit" : esc(v)}</code>
      </span>
      <input type="hidden" name="${o.key}" value="${esc(v)}"></div></div>`;
  };

  // Wire one knob container: controls write the hidden input, then dispatch
  // an "input" event on the owning form so the tier-1 preview and the dirty
  // tracking react exactly like they do for hand-typed values.
  function wireKnobs(root) {
    root.querySelectorAll(".knob").forEach((knob) => {
      const hidden = knob.querySelector('input[type="hidden"]');
      const reset = knob.querySelector(".knob-reset");
      const raw = knob.querySelector(".knob-raw");
      const range = knob.querySelector(".knob-range");
      const num = knob.querySelector(".knob-num");
      const sel = knob.querySelector("select");
      const col = knob.querySelector('input[type="color"]');
      const form = knob.closest("form") || root;

      const paint = () => {
        const set = hidden.value !== "";
        knob.classList.toggle("set", set);
        if (reset) reset.hidden = !set;
        if (raw) raw.textContent = set ? hidden.value : "inherit";
        if (col && col.dataset.touched !== "1") col.disabled = !set;
      };
      const commit = (val) => {
        hidden.value = val === null || val === undefined ? "" : String(val);
        paint();
        form.dispatchEvent(new Event("input", { bubbles: true }));
      };
      knob._commit = commit; // used by RESET-ALL

      if (reset) reset.addEventListener("click", () => commit(""));
      if (range)
        range.addEventListener("input", () => {
          if (num) num.value = range.value;
          commit(range.value);
        });
      if (num)
        num.addEventListener("input", () => {
          if (num.value === "") return commit("");
          if (range) {
            const v = parseFloat(num.value);
            if (!Number.isNaN(v))
              range.value = Math.min(Math.max(v, parseFloat(range.min)), parseFloat(range.max));
          }
          commit(num.value);
        });
      if (sel) sel.addEventListener("input", () => commit(sel.value));
      if (col)
        col.addEventListener("input", () => {
          col.dataset.touched = "1";
          commit(hexToAss(col.value));
        });
      knob.querySelectorAll(".seg > button").forEach((btn) =>
        btn.addEventListener("click", () => {
          knob.querySelectorAll(".seg > button").forEach((b) =>
            b.setAttribute("aria-pressed", String(b === btn)));
          commit(btn.dataset.v);
        }));

      // initial state comes from the hidden value (override or inherit)
      const v = hidden.value;
      if (range && v === "") range.value = range.min;
      paint();
    });
  }

  // ghost marker: where the RESOLVED (inherited) value sits on the track —
  // the override slider visibly drags away from it.
  function setGhost(form, key, resolvedVal, min, max) {
    if (resolvedVal === null || resolvedVal === undefined) return;
    const v = parseFloat(resolvedVal);
    if (!Number.isFinite(v) || v < min || v > max) return;
    const knob = form.querySelector(`.knob[data-key="${key}"]`);
    const ghost = knob && knob.querySelector(".ghost");
    if (!ghost) return;
    ghost.style.left = (((v - min) / (max - min)) * 100).toFixed(2) + "%";
    ghost.hidden = false;
    ghost.title = `resolved now: ${v} (${key} inherits this)`;
  }

  // ---------------------------------------------------------------- clip page
  function buildClipEditor(section) {
    const clip = section.dataset.clip;
    const plan = JSON.parse(section.dataset.plan || "{}");
    const resolvedRaw = section.dataset.resolved || "null";
    const resolved = resolvedRaw === "null" ? null : JSON.parse(resolvedRaw);
    const styles = JSON.parse(section.dataset.styles || "[]");
    const fonts = JSON.parse(section.dataset.fonts || "[]");
    const safeZones = JSON.parse(section.dataset.safeZones || "[]");
    const sentences = JSON.parse(section.dataset.sentences || "[]");
    const previewReason = section.dataset.previewReason || "";
    const caps = plan.caption_overrides || {};
    const lays = plan.layout_overrides || {};
    const base = plan.manual_start !== null && plan.manual_start !== undefined
      ? plan.manual_start : plan.start;
    const baseEnd = plan.manual_end !== null && plan.manual_end !== undefined
      ? plan.manual_end : plan.end;

    const fontOptions = fonts.map((f) => f.family);
    const styleIds = styles.map((s) => s.id);
    const html = [];

    // -- status
    html.push(`<section class="edsec"><h3>Status</h3>
      <div class="row">
      <button type="button" hx-post="/clips/${esc(clip)}/approve" hx-swap="none">approve</button>
      <button type="button" hx-post="/clips/${esc(clip)}/reject" hx-swap="none">reject</button>
      <button type="button" data-act="metadata" hx-post="/clips/${esc(clip)}/metadata/regen" hx-swap="none"
        title="m9-6: batch=1, deterministic fallback on LLM failure — never fails the job">
        regenerate metadata</button>
      </div></section>`);

    // -- trim: timeline + window handles + render scrubber + sentence list
    const dur = Math.max(1, baseEnd - base);
    const pad = Math.max(8, dur * 0.25);
    const tMin = base - pad, tMax = baseEnd + pad, span = tMax - tMin;
    const pct = (t) => Math.min(100, Math.max(0, ((t - tMin) / span) * 100));
    const blocks = sentences.map((s) => {
      const l = pct(s.start), r = pct(s.end);
      if (r - l < 0.4) return "";
      return `<span class="sentblock" data-start="${s.start}" data-end="${s.end}"
        style="left:${l.toFixed(2)}%;width:${(r - l).toFixed(2)}%"
        title="${esc(s.text)} (${s.start}s–${s.end}s)">${esc(trunc(s.text, 26))}</span>`;
    }).join("");
    html.push(`<section class="edsec"><h3>Trim <span class="dim">(m9-2 — hard 15–75 s, no clamping)</span></h3>
      <div class="trimpanel">
        <div class="trimread">
          <span><span class="trimlab">start</span> <b class="trim-s">—</b></span>
          <span><span class="trimlab">end</span> <b class="trim-e">—</b></span>
          <span class="trimlen">length <b class="trim-len">—</b></span>
          <span class="trimwarn" hidden>⚠ length outside the 15–75 s gate — the trim service will refuse it</span>
        </div>
        <div class="trimtrack" aria-label="trim timeline — sentence blocks over the source window">
          ${blocks}
          <div class="trimwin">
            <div class="trimh trimh-s" role="slider" tabindex="0" aria-label="trim start (s) — arrow keys ±0.5 s, shift ±5 s"></div>
            <div class="trimh trimh-e" role="slider" tabindex="0" aria-label="trim end (s) — arrow keys ±0.5 s, shift ±5 s"></div>
          </div>
        </div>
        <form class="editor trim-form" hx-post="/clips/${esc(clip)}/trim" hx-swap="none">
          {# 2026-12-07 audit: numeric inputs (step/min/max — typed trims
             get the numeric keyboard + real bounds instead of free text) #}
          <label>start (s) <input type="number" name="start" step="0.1" min="${tMin.toFixed(1)}" max="${tMax.toFixed(1)}" value="${esc(base)}"></label>
          <label>end (s) <input type="number" name="end" step="0.1" min="${tMin.toFixed(1)}" max="${tMax.toFixed(1)}" value="${esc(baseEnd)}"></label>
          <button type="submit">save trim</button>
          <span class="hint">then re-render to apply (trim → mezzanine → audio → ASS → compose)</span>
        </form>
        <div class="scrubrow" hidden>
          <span class="klabel">scrub render</span>
          <input type="range" class="scrub" step="0.1" min="0" value="0" aria-label="scrub the current render">
          <span class="scrubtime"></span>
        </div>
        ${sentences.length ? `<details open><summary class="dim">sentences in the window — click a bound</summary>
        <ul class="sents">
        ${sentences
          .map(
            (s) => `<li data-start="${s.start}" data-end="${s.end}">
            <span class="dim">${s.start}s–${s.end}s</span> ${esc(s.text)}
            <button type="button" data-bind="start">→ start</button>
            <button type="button" data-bind="end">→ end</button></li>`
          )
          .join("")}
        </ul></details>` : ""}
      </div></section>`);

    // -- caption knobs (sliders carry a ghost at the resolved value)
    html.push(`<section class="edsec"><h3>Caption knobs <span class="dim">(empty = inherit from the layer below)</span></h3>
      <form class="editor caption-form" hx-post="/clips/${esc(clip)}/caption" hx-swap="none">
      <div class="knobgrid">`);
    for (const [key, label, lo, hi] of CAPTION_INT)
      html.push(knobNum({
        key, label, min: lo, max: hi, value: caps[key],
        hint: hint(resolved, key, key),
      }));
    for (const [key, label] of CAPTION_BOOL)
      html.push(knobSeg({ key, label, options: ["true", "false"], value: caps[key], hint: hint(resolved, key, key) }));
    html.push(knobSeg({
      key: "burn_in", label: "burn_in", options: ["full", "captions_only", "none"],
      value: caps.burn_in, hint: hint(resolved, "burn_in", "burn_in"),
    }));
    html.push(knobSelect({
      key: "safe_zone_platform", label: "safe_zone_platform", options: safeZones,
      value: caps.safe_zone_platform, hint: hint(resolved, "safe_zone_platform", "safe_zone_platform"),
    }));
    for (const key of ["primary", "highlight"])
      html.push(knobColor({ key, label: key, value: caps[key], hint: hint(resolved, key, key) }));
    html.push(knobSelect({
      key: "font", label: "font", options: fontOptions,
      value: caps.font, hint: hint(resolved, "font", "font"),
    }));
    html.push(`</div><div class="row">
      <button type="submit">save caption knobs</button>
      <button type="button" data-reset-caption>(reset all to inherit)</button>
      </div></form></section>`);

    // -- style / font / platform / m9-8 layout knobs
    html.push(`<section class="edsec"><h3>Style &amp; layout</h3>
      <form class="editor layout-form" hx-post="/clips/${esc(clip)}/layout" hx-swap="none">
      <div class="knobgrid">`);
    html.push(knobSelect({ key: "style", label: "style preset", options: styleIds, value: plan.style_id }));
    html.push(knobSelect({ key: "font", label: "font family", options: fontOptions, value: caps.font }));
    html.push(knobSelect({ key: "safe_zone_platform", label: "safe-zone platform", options: safeZones, value: caps.safe_zone_platform }));
    for (const [key, label, kind, lo, hi, step] of LAYOUT_FIELDS) {
      const h = key in lays ? "clip layer" : "inherited";
      if (kind === "bool")
        html.push(knobSeg({ key, label, options: ["true", "false"], value: lays[key], hint: h }));
      else
        html.push(knobNum({ key, label, min: lo, max: hi, step, value: lays[key], hint: h }));
    }
    html.push(`</div><div class="row"><button type="submit">save style / layout</button></div></form></section>`);

    // -- render / preview
    html.push(`<section class="edsec"><h3>Render <span class="dim">(M9e)</span></h3>
      <form class="editor" hx-post="/clips/${esc(clip)}/rerender" hx-swap="none">
      <label class="chk"><input type="checkbox" name="relayout" value="true"> re-run layout for this clip</label>
      <label class="chk"><input type="checkbox" name="cpu_render" value="true"> CPU render (debug)</label>
      <button type="submit" data-act="rerender">re-render</button>
      </form></section>`);
    if (previewReason) {
      html.push(`<p class="row">
        <button type="button" disabled title="${esc(previewReason)}">preview frame (tier 2)</button>
        <span class="err">disabled: ${esc(previewReason)}</span></p>`);
    } else {
      const mid = (((base + baseEnd) / 2).toFixed(1));
      html.push(`<section class="edsec"><form class="editor" hx-post="/clips/${esc(clip)}/preview" hx-swap="none">
        <label>preview frame at (s) ${inp("at", mid)}</label>
        <button type="submit">burn preview frame (tier 2)</button>
      </form></section>`);
    }

    const target = section.querySelector("#edit-forms");
    target.innerHTML = html.join("\n");

    // ghost markers at the resolved values (caption sliders only)
    const capForm = target.querySelector(".caption-form");
    for (const [key, , lo, hi] of CAPTION_INT)
      if (resolved) setGhost(capForm, key, resolved[key], lo, hi);

    wireKnobs(target);

    // -- trim timeline wiring
    const trimForm = target.querySelector(".trim-form");
    const sInp = trimForm.querySelector('input[name="start"]');
    const eInp = trimForm.querySelector('input[name="end"]');
    const track = target.querySelector(".trimtrack");
    const win = target.querySelector(".trimwin");
    const hS = target.querySelector(".trimh-s");
    const hE = target.querySelector(".trimh-e");
    const readS = target.querySelector(".trim-s");
    const readE = target.querySelector(".trim-e");
    const readLen = target.querySelector(".trim-len");
    const warn = target.querySelector(".trimwarn");

    const applyWindow = () => {
      const s = parseFloat(sInp.value);
      const e = parseFloat(eInp.value);
      if (Number.isNaN(s) || Number.isNaN(e)) return;
      const cs = Math.min(Math.max(s, tMin), tMax);
      const ce = Math.min(Math.max(e, tMin), tMax);
      win.style.left = pct(cs).toFixed(2) + "%";
      win.style.width = Math.max(0, pct(ce) - pct(cs)).toFixed(2) + "%";
      readS.textContent = s.toFixed(1) + "s";
      readE.textContent = e.toFixed(1) + "s";
      const len = e - s;
      readLen.textContent = len.toFixed(1) + "s";
      warn.hidden = !(len < 15 || len > 75);
      hS.setAttribute("aria-valuenow", s);
      hE.setAttribute("aria-valuenow", e);
      // 2026-12-07 audit: role="slider" needs a full value range or
      // screen readers announce a bare number.
      hS.setAttribute("aria-valuemin", tMin.toFixed(1));
      hS.setAttribute("aria-valuemax", tMax.toFixed(1));
      hE.setAttribute("aria-valuemin", tMin.toFixed(1));
      hE.setAttribute("aria-valuemax", tMax.toFixed(1));
      // dim what the cut removes — in the track AND in the sentence list
      target.querySelectorAll(".sentblock, .sents li").forEach((el) => {
        const ls = parseFloat(el.dataset.start), le = parseFloat(el.dataset.end);
        el.classList.toggle("out", le <= s || ls >= e);
      });
    };
    sInp.addEventListener("input", applyWindow);
    eInp.addEventListener("input", applyWindow);
    // 2026-12-07 audit: typed values clamp to the padded source window on
    // blur (drag/keys already clamped; typed numbers did not).
    for (const f of [sInp, eInp])
      f.addEventListener("blur", () => {
        const v = parseFloat(f.value);
        if (Number.isNaN(v)) return;
        f.value = Math.min(Math.max(v, tMin), tMax).toFixed(1);
        applyWindow();
      });
    applyWindow();

    const posToTime = (clientX) => {
      const r = track.getBoundingClientRect();
      const f = Math.min(1, Math.max(0, (clientX - r.left) / (r.width || 1)));
      return tMin + f * span;
    };
    const dragHandle = (handle, field, isStart) => {
      handle.addEventListener("pointerdown", (ev) => {
        ev.preventDefault();
        handle.setPointerCapture(ev.pointerId);
        const move = (e2) => {
          const other = parseFloat(field === sInp ? eInp.value : sInp.value);
          if (Number.isNaN(other)) return;
          let t = Math.round(posToTime(e2.clientX) * 10) / 10;
          t = isStart ? Math.min(t, other - 0.5) : Math.max(t, other + 0.5);
          field.value = Math.min(Math.max(t, tMin), tMax).toFixed(1);
          applyWindow();
        };
        const up = () => {
          handle.removeEventListener("pointermove", move);
          handle.removeEventListener("pointerup", up);
          handle.removeEventListener("pointercancel", up);
        };
        handle.addEventListener("pointermove", move);
        handle.addEventListener("pointerup", up);
        handle.addEventListener("pointercancel", up);
      });
      handle.addEventListener("keydown", (ev) => {
        const step = ev.shiftKey ? 5 : 0.5;
        let d = 0;
        if (ev.key === "ArrowLeft") d = -step;
        else if (ev.key === "ArrowRight") d = step;
        else return;
        ev.preventDefault();
        const cur = parseFloat(field.value);
        if (Number.isNaN(cur)) return;
        field.value = (Math.round((cur + d) * 10) / 10).toFixed(1);
        applyWindow();
      });
    };
    dragHandle(hS, sInp, true);
    dragHandle(hE, eInp, false);

    // sentence click-select (contract: [data-bind] buttons)
    target.querySelectorAll(".sents li button").forEach((btn) => {
      btn.addEventListener("click", () => {
        const li = btn.closest("li");
        const field = trimForm.querySelector(`input[name="${btn.dataset.bind}"]`);
        if (field) {
          field.value = li.dataset[btn.dataset.bind];
          applyWindow();
        }
      });
    });

    // scrubber over the CURRENT render, labelled in source time — lets the
    // operator see the content at any point without waiting for re-render.
    const scrubRow = target.querySelector(".scrubrow");
    const video = document.querySelector("#video video");
    if (scrubRow && video) {
      const rng = scrubRow.querySelector(".scrub");
      const lab = scrubRow.querySelector(".scrubtime");
      const setup = () => {
        if (!Number.isFinite(video.duration) || video.duration <= 0) return;
        rng.max = video.duration;
        const show = () => {
          lab.textContent = `src ${(base + video.currentTime).toFixed(1)}s — ${(base + video.duration).toFixed(1)}s (current cut, approx)`;
        };
        rng.addEventListener("input", () => {
          video.currentTime = parseFloat(rng.value);
          show();
        });
        video.addEventListener("timeupdate", () => {
          if (document.activeElement !== rng) rng.value = video.currentTime;
          show();
        });
        show();
        scrubRow.hidden = false;
      };
      if (video.readyState >= 1) setup();
      else video.addEventListener("loadedmetadata", setup);
    }

    // -- reset-all to inherit (contract: [data-reset-caption])
    const resetBtn = target.querySelector("[data-reset-caption]");
    if (resetBtn)
      resetBtn.addEventListener("click", () => {
        const form = target.querySelector(".caption-form");
        form.querySelectorAll(".knob").forEach((k) => k._commit && k._commit(""));
        form.dispatchEvent(new Event("input", { bubbles: true }));
      });

    // -- dirty tracking: dot the heading + emphasise save while unsaved
    target.addEventListener("input", (ev) => {
      const sec = ev.target.closest && ev.target.closest(".edsec");
      if (sec) sec.classList.add("dirty");
    });

    buildTier1(section, resolved, fonts, fonts[0] && fonts[0].file
      ? fonts.find((f) => f.family === (caps.font || fonts[0].family))?.file : (fonts[0] && fonts[0].file));
  }

  function hint(resolved, key, alt) {
    if (!resolved) return "inherited";
    const sources = resolved.sources || {};
    const val = resolved[alt];
    const valText = val === null || val === undefined ? "(inherit)" : String(val);
    return `${valText} — ${sources[key] || "config"}`;
  }

  // successful HTMX response clears the dirty dot of the owning section
  document.addEventListener("htmx:afterRequest", (ev) => {
    const el = ev.detail && ev.detail.elt;
    if (!ev.detail || !ev.detail.successful || !el || !el.closest) return;
    const sec = el.closest(".edsec");
    if (sec) sec.classList.remove("dirty");
  });

  // -------------------------------------------------------- tier-1 CSS preview
  function assToCss(color) {
    // ASS BGR &HBBGGRR& / &HAABBGGRR& -> css rgb().  ASS is BGR, so the
    // FIRST hex pair is BLUE (last in CSS): &H00FFFF& = yellow, &H0000FF& = red.
    const m = /^&H([0-9A-Fa-f]{6})([0-9A-Fa-f]{2})?&$/.exec(color || "");
    if (!m) return null;
    const n = parseInt(m[1], 16);
    return `rgb(${n & 0xff}, ${(n >> 8) & 0xff}, ${(n >> 16) & 0xff})`;
  }

  function buildTier1(section, resolved, fonts, defaultFile) {
    const stage = section.querySelector("#css-stage");
    const box = section.querySelector("#css-preview");
    if (!stage || !box) return;
    if (section.dataset.thumbnail)
      stage.style.backgroundImage = `url("${section.dataset.thumbnail}")`;
    let fontFile = defaultFile || null;

    const apply = (state) => {
      const el = section.querySelector(".caption-form");
      const get = (k) => {
        const input = el && el.querySelector(`[name="${k}"]`);
        if (!input) return state[k];
        const v = input.value;
        return v === "" ? null : v;
      };
      const s = Object.assign({}, state, {
        size: get("size"), margin_v: get("margin_v"),
        primary: get("primary"), highlight: get("highlight"),
        font: (section.querySelector(".layout-form [name=font]") &&
          section.querySelector(".layout-form [name=font]").value) || null,
        kar: get("karaoke"),
      });
      // font
      const fam = s.font ? fonts.find((f) => f.family === s.font) : null;
      if (fam && fam.file) {
        if (fontFile !== fam.file) {
          fontFile = fam.file;
          // 2026-12-07 audit fix: UPDATE the existing <style> — the old
          // code created #clip-font-face once and never touched it again,
          // so every later font selection kept rendering the first one.
          let st = document.getElementById("clip-font-face");
          if (!st) {
            st = document.createElement("style");
            st.id = "clip-font-face";
            document.head.appendChild(st);
          }
          st.textContent =
            `@font-face { font-family: "ClipPreview"; src: url('/fonts/${fam.file}'); }`;
        }
        box.style.fontFamily = 'ClipPreview, sans-serif';
      } else {
        box.style.fontFamily = "sans-serif";
      }
      if (s.size) box.style.fontSize = `${s.size}px`;
      if (s.margin_v) stage.style.paddingBottom = `${s.margin_v}px`;
      if (s.primary) box.style.color = assToCss(s.primary) || box.style.color;
      box.style.textShadow =
        "0 2px 3px rgba(0,0,0,0.75), 0 0 2px rgba(0,0,0,0.9)";
      box.style.outline = "none";
      box.style.fontWeight = s.kar === "true" || state.bold ? "800" : "400";
    };
    apply(resolved || {});
    const form = section.querySelector(".caption-form");
    if (form) form.addEventListener("input", () => apply(resolved || {}));
  }

  // ------------------------------------------------------------ batch panel
  function buildBatch(section) {
    const fields = section.querySelector("#batch-fields");
    if (!fields) return;
    const styles = JSON.parse(section.dataset.styles || "[]");
    const safeZones = JSON.parse(section.dataset.safeZones || "[]");
    const html = [];
    html.push(`<div class="knobgrid batchgrid">`);
    html.push(knobSelect({ key: "style", label: "style preset", options: styles.map((s) => s.id), value: null }));
    for (const [key, label, lo, hi] of CAPTION_INT)
      html.push(knobNum({ key, label, min: lo, max: hi, value: null }));
    for (const [key, label] of CAPTION_BOOL)
      html.push(knobSeg({ key, label, options: ["true", "false"], value: null }));
    for (const [key, label, options] of CAPTION_CHOICE)
      html.push(key === "safe_zone_platform"
        ? knobSelect({ key, label, options: safeZones, value: null })
        : knobSeg({ key, label, options, value: null }));
    for (const key of ["primary", "highlight"])
      html.push(knobColor({ key, label: key, value: null }));
    html.push(knobSelect({ key: "font", label: "font", options: [], value: null }));
    for (const [key, label, kind, lo, hi, step] of LAYOUT_FIELDS) {
      if (kind === "bool")
        html.push(knobSeg({ key, label, options: ["true", "false"], value: null }));
      else
        html.push(knobNum({ key, label, min: lo, max: hi, step, value: null }));
    }
    html.push(`</div>`);
    fields.innerHTML = html.join("\n");
    wireKnobs(fields);
  }

  // ------------------------------------------------------ keyboard shortcuts
  function orderList() {
    const el =
      document.getElementById("clips") || document.getElementById("edit");
    return el && el.dataset.clipOrder
      ? el.dataset.clipOrder.split(",").filter(Boolean)
      : [];
  }

  function currentClipId() {
    const row = document.querySelector("[data-clip][data-current]");
    if (row) return row.dataset.clip;
    const page = document.getElementById("edit");
    if (page) return page.dataset.clip;
    return null;
  }

  function setupKeys() {
    // default: first clip on the job page is "current"
    const first = document.querySelector("#clips [data-clip]");
    if (first && !document.querySelector("[data-current]")
      ) first.setAttribute("data-current", "");

    const inert = (e) =>
      e.metaKey || e.ctrlKey || e.altKey ||
      // 2026-12-07 audit fix: BUTTON is NOT inert — focus stays on a
      // button after every approve/reject/rerender click, which killed
      // all j/k/a/x/r shortcuts right after using them. Buttons have no
      // native single-letter behavior (Enter/Space still work).
      (e.target &&
        /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName));

    // 2026-12-07 audit: failures land in #flash (the project's own error
    // contract) — never alert(rawHtml): the 409/422 bodies ARE fragments.
    // Shares the SAME auto-clear timer as the htmx:afterSwap handler below.
    const flashHtml = (html) => {
      const el = document.getElementById("flash");
      if (!el) return;
      el.innerHTML = html;
      if (el.scrollIntoView) el.scrollIntoView({ behavior: "smooth", block: "center" });
      window.__clipFlashTimer && clearTimeout(window.__clipFlashTimer);
      window.__clipFlashTimer = setTimeout(() => { el.innerHTML = ""; }, 10000);
    };

    // 2026-12-07 audit fix: one keyboard mutation in flight at a time —
    // hammering `r` used to fire parallel rerender POSTs (the htmx
    // buttons get a spinner; this fetch path had no guard).
    let postBusy = false;
    const post = (path) => {
      if (postBusy) return;
      postBusy = true;
      fetch(path, { method: "POST", headers: { "HX-Request": "true" } })
        .then((r) => (r.ok ? location.reload() : r.text().then((t) => flashHtml(t))))
        .catch((err) => flashHtml(`<p class="flash-err">request failed: ${esc(err)}</p>`))
        .finally(() => { postBusy = false; });
    };

    document.addEventListener("keydown", (e) => {
      if (e.key.length !== 1 || inert(e)) return;
      // 2026-12-07 audit fix: CapsLock/Shift produced "J"/"A" — compare
      // case-insensitively.
      const key = e.key.toLowerCase();
      if (key === "j" || key === "k") {
        const ids = orderList();
        if (!ids.length) return;
        const i = ids.indexOf(currentClipId());
        const next = key === "j"
          ? Math.min(ids.length - 1, i < 0 ? 0 : i + 1)
          : Math.max(0, i < 0 ? ids.length - 1 : i - 1);
        e.preventDefault();
        // 2026-12-07 audit: on the JOB page j/k moves the rail selection
        // (a/x/r act on it) instead of navigating away to the clip page;
        // on the CLIP page it keeps the next/prev-clip navigation.
        const rail = document.getElementById("clips");
        if (rail && !document.getElementById("edit")) {
          const card = rail.querySelector(
            '[data-clip="' + (window.CSS && CSS.escape ? CSS.escape(ids[next]) : ids[next]) + '"]');
          if (card) {
            rail.querySelectorAll("[data-current]")
              .forEach((el) => el.removeAttribute("data-current"));
            card.setAttribute("data-current", "");
            if (card.scrollIntoView) card.scrollIntoView({ behavior: "smooth", block: "center" });
          }
          return;
        }
        location.href = `/clips/${ids[next]}`;
        return;
      }
      const clip = currentClipId();
      if (!clip) return;
      if (key === "a") post(`/clips/${clip}/approve`);
      else if (key === "x") post(`/clips/${clip}/reject`);
      else if (key === "r") post(`/clips/${clip}/rerender`);
    });
  }

  // ------------------------------------------------------------ QoL wiring
  // 2026-12-07 audit fix: the job head POLLS every 2.5 s and swaps
  // outerHTML over the STOP RUN button — a keyboard user tabbing toward it
  // lost focus repeatedly mid-run. Remember the focused element (by id)
  // across a #rundetail swap and restore it after.
  document.addEventListener("htmx:beforeSwap", (ev) => {
    const d = ev.detail;
    if (!d || !d.target || d.target.id !== "rundetail") return;
    const ae = document.activeElement;
    if (ae && ae.id && d.target.contains(ae)) d.preserveFocus = ae.id;
  });
  document.addEventListener("htmx:afterSwap", (ev) => {
    const d = ev.detail;
    if (!d || !d.preserveFocus) return;
    const el = document.getElementById(d.preserveFocus);
    if (el && el.focus) el.focus();
  });

  // batch selection counter — the empty-selection case used to surface only
  // as a 422 after clicking Preview diff; now the count is always visible.
  function updateBatchCount() {
    const el = document.getElementById("batch-count");
    if (el) el.textContent = document.querySelectorAll(".batch-sel:checked").length;
  }
  document.addEventListener("change", (ev) => {
    if (ev.target.classList && ev.target.classList.contains("batch-sel"))
      updateBatchCount();
  });

  // copy-to-clipboard buttons (data-copy) — job/clip ids get pasted into the
  // CLI constantly (`clipper run <job>`); localhost is a secure context.
  document.addEventListener("click", (ev) => {
    const btn = ev.target.closest && ev.target.closest("[data-copy]");
    if (!btn) return;
    const label = btn.textContent;
    const done = (ok) => {
      btn.textContent = ok ? "copied ✓" : "copy failed";
      setTimeout(() => { btn.textContent = label; }, 1200);
    };
    if (navigator.clipboard && navigator.clipboard.writeText)
      navigator.clipboard.writeText(btn.dataset.copy).then(
        () => done(true), () => done(false));
    else done(false);
  });

  function init() {
    const clip = document.getElementById("edit");
    if (clip) buildClipEditor(clip);
    const batch = document.getElementById("batch");
    if (batch) buildBatch(batch);
    updateBatchCount();
    setupKeys();
  }

  // 2026-12-07 (user: "nothing happens when I press PREVIEW DIFF"): whenever a
  // response lands in the diff panel or the flash, scroll it into view — a
  // result the user can't see is the same as no result. 2026-12-07 audit:
  // flash messages also auto-clear after 10 s (readable, never stacked).
  document.addEventListener("htmx:afterSwap", (ev) => {
    const el = ev.detail && ev.detail.elt;
    if (el && el.matches && el.matches("#batch-diff, #flash")) {
      const t = el.querySelector && el.querySelector("h3") || el;
      if (t.scrollIntoView) t.scrollIntoView({ behavior: "smooth", block: "start" });
      if (el.id === "flash" && el.innerHTML.trim()) {
        window.__clipFlashTimer && clearTimeout(window.__clipFlashTimer);
        window.__clipFlashTimer = setTimeout(() => { el.innerHTML = ""; }, 10000);
      }
    }
  });

  if (document.readyState === "loading")
    document.addEventListener("DOMContentLoaded", init);
  else init();
})();