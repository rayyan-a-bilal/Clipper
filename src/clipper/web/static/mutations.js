/* M9g-J3 — dashboard editors, batch panel, tier-1 preview, keyboard shortcuts.
 * Plain JS (no new dependency). HTMX (vendored) performs the POSTs; this
 * file builds the forms and the approximate tier-1 caption preview. */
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
    ["hook_enabled", "hook enabled"],
    ["bold", "bold"],
    ["karaoke", "karaoke"],
  ];
  const CAPTION_CHOICE = [
    ["burn_in", "burn_in", ["full", "captions_only", "none"]],
    ["safe_zone_platform", "safe-zone platform", []], // filled from installed
  ];
  const CAPTION_TEXT = [
    ["primary", "primary colour (ASS &HBBGGRR&)"],
    ["highlight", "highlight colour (ASS &HBBGGRR&)"],
    ["font", "font family (installed only, blank = default)"],
  ];
  const LAYOUT_FIELDS = [
    ["score_threshold", "face score threshold", "float"],
    ["face_follow_enabled", "face_follow enabled", "bool"],
    ["follow_persistence_min", "follow persistence min", "float"],
  ];

  const esc = (s) =>
    String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

  const inp = (name, value, extra = "") =>
    `<input type="text" name="${name}" value="${esc(value ?? "")}" ${extra}>`;

  const boolSelect = (name, value) =>
    `<select name="${name}">
       <option value="" ${value === null || value === undefined ? "selected" : ""}>inherit</option>
       <option value="true" ${value === true ? "selected" : ""}>on</option>
       <option value="false" ${value === false ? "selected" : ""}>off</option>
     </select>`;

  const choiceSelect = (name, value, options) =>
    `<select name="${name}">
       <option value="" ${value === null || value === undefined ? "selected" : ""}>inherit</option>
       ${options
         .map((o) => `<option value="${esc(o)}" ${o === value ? "selected" : ""}>${esc(o)}</option>`)
         .join("")}
     </select>`;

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

    // -- style + font + platform + layout knobs (one form: POST /layout)
    const fontOptions = fonts.map((f) => f.family);
    const html = [];
    html.push(`<h3>Status</h3>`);
    html.push(`<div class="row">
      <button type="button" hx-post="/clips/${esc(clip)}/approve" hx-swap="none">approve</button>
      <button type="button" hx-post="/clips/${esc(clip)}/reject" hx-swap="none">reject</button>
      <button type="button" data-act="metadata" hx-post="/clips/${esc(clip)}/metadata/regen" hx-swap="none"
        title="m9-6: batch=1, deterministic fallback on LLM failure — never fails the job">
        regenerate metadata</button>
    </div>`);

    // -- trim (sentences overlapping the window click-select a bound)
    html.push(`<h3>Trim (m9-2 — hard 15–75 s, no clamping)</h3>`);
    html.push(`<form class="editor" hx-post="/clips/${esc(clip)}/trim" hx-swap="none">
      <label>start (s) ${inp("start", base)}</label>
      <label>end (s) ${inp("end", baseEnd)}</label>
      <button type="submit">save trim</button>
      <span class="dim">then re-render to apply (trim → mezzanine → audio → ASS → compose)</span>
    </form>`);
    if (sentences.length) {
      html.push(`<details open><summary class="dim">sentences in the window — click a bound</summary>
        <ul class="sents">
        ${sentences
          .map(
            (s) => `<li data-start="${s.start}" data-end="${s.end}">
            <span class="dim">${s.start}s–${s.end}s</span> ${esc(s.text)}
            <button type="button" data-bind="start">→ start</button>
            <button type="button" data-bind="end">→ end</button></li>`
          )
          .join("")}
        </ul></details>`);
    }

    // -- caption knobs (winning layer + inherited value + reset)
    html.push(`<h3>Caption knobs (empty = inherit from the layer below)</h3>`);
    html.push(`<form class="editor caption-form" hx-post="/clips/${esc(clip)}/caption" hx-swap="none">`);
    const rows = [];
    for (const [key, label, lo, hi] of CAPTION_INT)
      rows.push(`<label data-key="${key}" data-min="${lo}" data-max="${hi}">${label}
        ${inp(key, caps[key])} <span class="hint">${hint(resolved, key, key)}</span></label>`);
    for (const [key, label] of CAPTION_BOOL)
      rows.push(`<label data-key="${key}">${label}
        ${boolSelect(key, caps[key])} <span class="hint">${hint(resolved, key, key)}</span></label>`);
    for (const [key, label, options] of CAPTION_CHOICE)
      rows.push(`<label data-key="${key}">${label}
        ${choiceSelect(key, caps[key], key === "safe_zone_platform" ? safeZones : options)}
        <span class="hint">${hint(resolved, key, key)}</span></label>`);
    for (const [key, label] of CAPTION_TEXT)
      rows.push(`<label data-key="${key}">${label}
        ${inp(key, caps[key] ?? "")} <span class="hint">${hint(resolved, key, key)}</span></label>`);
    html.push(rows.join("\n"));
    html.push(`<div class="row"><button type="submit">save caption knobs</button>
      <button type="button" data-reset-caption>(reset all to inherit)</button></div>
    </form>`);

    // -- style / font / platform / m9-8 layout knobs
    html.push(`<h3>Style &amp; layout</h3>`);
    html.push(`<form class="editor layout-form" hx-post="/clips/${esc(clip)}/layout" hx-swap="none">`);
    html.push(`<label>style preset ${choiceSelect("style", plan.style_id, styles.map((s) => s.id))}</label>`);
    html.push(`<label>font family ${choiceSelect("font", caps.font, fontOptions)}</label>`);
    html.push(`<label>safe-zone platform ${choiceSelect("safe_zone_platform", caps.safe_zone_platform, safeZones)}</label>`);
    for (const [key, label, kind] of LAYOUT_FIELDS)
      html.push(`<label data-key="${key}">${label} ${
        kind === "bool" ? boolSelect(key, lays[key]) : inp(key, lays[key])
      } <span class="hint">${key in lays ? "clip layer" : "inherited"}</span></label>`);
    html.push(`<div class="row"><button type="submit">save style / layout</button></div></form>`);

    // -- render / preview
    html.push(`<h3>Render (M9e)</h3>`);
    html.push(`<form class="editor" hx-post="/clips/${esc(clip)}/rerender" hx-swap="none">
      <label><input type="checkbox" name="relayout" value="true"> re-run layout for this clip</label>
      <label><input type="checkbox" name="cpu_render" value="true"> CPU render (debug)</label>
      <button type="submit" data-act="rerender">re-render</button>
    </form>`);
    if (previewReason) {
      html.push(`<p class="row">
        <button type="button" disabled title="${esc(previewReason)}">preview frame (tier 2)</button>
        <span class="err">disabled: ${esc(previewReason)}</span></p>`);
    } else {
      const mid = (((base + baseEnd) / 2).toFixed(1));
      html.push(`<form class="editor" hx-post="/clips/${esc(clip)}/preview" hx-swap="none">
        <label>at (s) ${inp("at", mid)}</label>
        <button type="submit">burn preview frame (tier 2)</button>
      </form>`);
    }

    const target = section.querySelector("#edit-forms");
    target.innerHTML = html.join("\n");

    // wiring: sentence click-select, reset, numeric bounds client-side check
    target.querySelectorAll(".sents li button").forEach((btn) => {
      btn.addEventListener("click", () => {
        const li = btn.closest("li");
        const form = target.querySelector("form[ hx-post*='/trim']") ||
          target.querySelector("form.editor");
        const field = form.querySelector(`input[name="${btn.dataset.bind}"]`);
        if (field) field.value = li.dataset[btn.dataset.bind];
      });
    });
    const resetBtn = target.querySelector("[data-reset-caption]");
    if (resetBtn)
      resetBtn.addEventListener("click", () => {
        const form = target.querySelector(".caption-form");
        form.querySelectorAll("input[name], select[name]").forEach((el) =>
          el.tagName === "SELECT" ? (el.value = "") : (el.value = "")
        );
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
          if (!document.getElementById("clip-font-face")) {
            const st = document.createElement("style");
            st.id = "clip-font-face";
            st.textContent =
              `@font-face { font-family: "ClipPreview"; src: url('/fonts/${fam.file}'); }`;
            document.head.appendChild(st);
          }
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
    html.push(`<label>style preset ${choiceSelect("style", null, styles.map((s) => s.id))}</label>`);
    for (const [key, label, lo, hi] of CAPTION_INT)
      html.push(`<label>${label} ${inp(key, "")}</label>`);
    for (const [key, label] of CAPTION_BOOL)
      html.push(`<label>${label} ${boolSelect(key, null)}</label>`);
    for (const [key, label, options] of CAPTION_CHOICE)
      html.push(`<label>${label} ${choiceSelect(key, null, key === "safe_zone_platform" ? safeZones : options)}</label>`);
    for (const [key, label] of CAPTION_TEXT)
      html.push(`<label>${label} ${inp(key, "")}</label>`);
    for (const [key, label, kind] of LAYOUT_FIELDS)
      html.push(`<label>${label} ${kind === "bool" ? boolSelect(key, null) : inp(key, "")}</label>`);
    fields.innerHTML = html.join("\n");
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
      (e.target &&
        /^(INPUT|TEXTAREA|SELECT|BUTTON)$/.test(e.target.tagName));

    const post = (path) =>
      fetch(path, { method: "POST", headers: { "HX-Request": "true" } })
        .then((r) => r.ok ? location.reload() : r.text().then((t) => alert(t)))
        .catch((err) => alert(String(err)));

    document.addEventListener("keydown", (e) => {
      if (e.key.length !== 1 || inert(e)) return;
      if (e.key === "j" || e.key === "k") {
        const ids = orderList();
        if (!ids.length) return;
        const i = ids.indexOf(currentClipId());
        const next = e.key === "j"
          ? Math.min(ids.length - 1, i < 0 ? 0 : i + 1)
          : Math.max(0, i < 0 ? ids.length - 1 : i - 1);
        e.preventDefault();
        location.href = `/clips/${ids[next]}`;
        return;
      }
      const clip = currentClipId();
      if (!clip) return;
      if (e.key === "a") post(`/clips/${clip}/approve`);
      else if (e.key === "x") post(`/clips/${clip}/reject`);
      else if (e.key === "r") post(`/clips/${clip}/rerender`);
    });
  }

  function init() {
    const clip = document.getElementById("edit");
    if (clip) buildClipEditor(clip);
    const batch = document.getElementById("batch");
    if (batch) buildBatch(batch);
    setupKeys();
  }

  // 2026-12-07 (user: "nothing happens when I press PREVIEW DIFF"): whenever a
// response lands in the diff panel or the flash, scroll it into view — a
// result the user can't see is the same as no result.
document.addEventListener("htmx:afterSwap", (ev) => {
  const el = ev.detail && ev.detail.elt;
  if (el && el.matches && el.matches("#batch-diff, #flash")) {
    const t = el.querySelector && el.querySelector("h3") || el;
    if (t.scrollIntoView) t.scrollIntoView({ behavior: "smooth", block: "start" });
  }
});

if (document.readyState === "loading")
    document.addEventListener("DOMContentLoaded", init);
  else init();
})();
