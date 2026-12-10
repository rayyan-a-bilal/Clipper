"""Q5 — knob feedback (quickclip card 2026-12-09, §Q5).

User directive: "when it comes to adjusting the knobs and everything is
not intuitive at all to what is changing that need a serious redesign
as well." This lane pins:

1. every knob carries a plain-language "what this changes" line
   (KNOB_WHAT → .knob-what) and human labels (the KEY stays the API);
2. sections are grouped by intent: Cut / Look / Motion & shape;
3. the trim gate matches the Q1 product bounds (30–180 s) — the old
   15–75 s warning was stale after Q1 shipped;
4. the tier-1 stage is the LIVE mock: every caption knob + the output
   format reshape it in place (no save), with inherit falling back to
   the resolved value;
5. a SUCCESSFUL caption/layout save auto-burns one real tier-2 frame
   (per save, never per keystroke), gated on preview availability.

No new dependencies; mutations.js stays plain JS.
"""

# ruff: noqa: F811
from pathlib import Path

from test_m9f_web import client, env  # noqa: F401

JS = Path("src/clipper/web/static/mutations.js").read_text()
CSS = Path("src/clipper/web/static/app.css").read_text()


# ---------------------------------------------------------------- 1. plain words
def test_every_knob_key_has_a_plain_what_line():
    """KNOB_WHAT must cover every knob key the editors can emit — a knob
    without a what-line is exactly the 'not intuitive' complaint."""
    body = JS.split("const KNOB_WHAT = {", 1)[1].split("};", 1)[0]
    for key in (
        "size", "margin_v", "margin_l", "margin_r", "safe_top", "safe_right",
        "max_words", "max_line_chars", "max_lines", "outline", "shadow",
        "enabled", "hook_enabled", "bold", "karaoke", "burn_in",
        "safe_zone_platform", "primary", "highlight", "font", "style",
        "format", "score_threshold", "face_follow_enabled",
        "follow_persistence_min",
    ):
        assert f"{key}:" in body, f"KNOB_WHAT missing {key!r}"
    # the what text is user voice, not jargon (no underscore keys in prose)
    assert "gap between the text and the bottom edge" in body


def test_knob_head_renders_the_what_line():
    assert "knob-what" in JS
    frag = '<span class="knob-what">${esc(whatText)}</span>'
    assert frag in JS
    # every constructor forwards o.what into the head
    assert JS.count("knobHead(o.label, o.hint, v !== \"\", o.what)") == 4


def test_human_labels_replace_bare_key_labels():
    for frag in (
        '["size", "text size"',
        '["margin_v", "bottom margin"',
        '["safe_top", "top safe area"',
        '["enabled", "captions on"',
        '["score_threshold", "face confidence"',
        '["face_follow_enabled", "follow face"',
        'label: "burn-in mode"',
        '"text colour"',
        '"highlight colour"',
    ):
        assert frag in JS, frag


# ---------------------------------------------------------------- 2. grouping
def test_sections_grouped_cut_look_motion():
    assert "<h3>Cut <span" in JS
    assert "Look — captions, font, colours" in JS
    assert "Motion &amp; shape — output format, camera follow" in JS
    # the old jargon headings are gone
    assert "Caption knobs <span" not in JS
    assert "<h3>Style &amp; layout</h3>" not in JS


# ---------------------------------------------------------------- 3. trim gate
def test_trim_gate_matches_q1_bounds():
    """Q1 moved the product to 30–180 s; the editor warning must agree
    (it shipped stale at 15–75 after Q1 landed).

    2026-12-10 trim-visibility lane: the gate line now reads
    ``len < gateMin || len > 180`` where ``gateMin`` mirrors
    cuts.effective_cut's LEGACY floor (original window < 30 s ⇒ 15 s) —
    the 180 s bound and the never-15–75 intent are unchanged."""
    assert "const outside = len < gateMin || len > 180;" in JS
    assert "(plan.end - plan.start) < 30 ? 15 : 30" in JS
    assert "180 s gate" in JS
    assert "len < 15 || len > 75" not in JS
    assert "15–75" not in JS


# ---------------------------------------------------------------- 4. live mock
def test_tier1_reads_knobs_with_inherit_fallback():
    assert "const readKnob = (scope, key)" in JS
    # an emptied knob falls back to the RESOLVED value, not the last override
    assert 'return v === "" ? (state[k] !== undefined ? state[k] : null) : v;' in JS


def test_tier1_reshapes_the_stage_for_the_output_format():
    assert "fmt-tiktok" in JS and "fmt-landscape" in JS and "fmt-square" in JS
    assert 'stage.classList.add(\n        "fmt-"' in JS or "fmt-" in JS
    # the layout form (which owns the format knob) drives the stage too
    assert 'layForm.addEventListener("input", () => apply(resolved || {}));' in JS


def test_tier1_covers_every_caption_visual_knob():
    for frag in (
        "webkitTextStroke",  # outline
        "paddingLeft", "paddingRight",  # margin_l / margin_r
        "paddingTop",  # safe_top
        "maxWidth",  # max_line_chars
        "maxHeight",  # max_lines
        "SAMPLE_LINE",  # live sample text
        "max_words",  # words shown at once
    ):
        assert frag in JS, frag
    # captions-off / burn-in-none states are shown, not faked
    assert '(captions off)' in JS
    assert '(no captions burned in)' in JS


def test_css_shapes_and_what_line_ship():
    assert ".knob-what {" in CSS
    assert "#css-stage.fmt-landscape { aspect-ratio: 16 / 9;" in CSS
    assert "#css-stage.fmt-square { aspect-ratio: 1 / 1;" in CSS
    assert "#css-preview.off {" in CSS
    assert ".tier2fig {" in CSS
    assert ".knob-head {" in CSS and "flex-wrap: wrap" in CSS


# ---------------------------------------------------------------- 5. auto tier-2
def test_auto_preview_fires_only_on_successful_save():
    assert "function autoPreview(section)" in JS
    assert 'el.matches(".caption-form, .layout-form")' in JS
    # availability gate: a disabled preview (previewReason) never fires
    assert 'if (!section || section.dataset.previewReason) return;' in JS
    # cache-busted refresh of the burned frame
    assert "preview.png?t=${Date.now()}" in JS
    # the burn happens ONCE per save and never blocks the save flow
    assert ".catch(() => { /* preview is a bonus" in JS


def test_auto_preview_survives_the_save_redirect():
    """The save ends with an HX-Redirect (full page refresh) — the burn is
    handed to the FRESH page via a one-shot sessionStorage flag."""
    assert 'sessionStorage.setItem(\n            "clipper.q5preview"' in JS or (
        'sessionStorage.setItem(' in JS and '"clipper.q5preview"' in JS
    )
    assert 'sessionStorage.getItem("clipper.q5preview")' in JS
    assert 'sessionStorage.removeItem("clipper.q5preview")' in JS
    # the flag is only consumed on the clip it was queued for
    assert "edit.dataset.clip === f.clip" in JS


def test_auto_preview_uses_the_current_cut_midpoint():
    assert '.trim-form input[name="start"]' in JS
    assert "mid = ((sv + ev) / 2).toFixed(1);" in JS


# ---------------------------------------------------------------- integration
def test_clip_page_still_ships_the_editor_contract(env, client):
    """The Q5 pass must not break the M9g DOM contract."""
    from test_m9f_web import CLIP01

    html = client.get(f"/clips/{CLIP01}").text
    assert 'id="edit"' in html
    assert 'id="css-stage"' in html
    assert 'id="css-preview"' in html
    assert 'id="edit-forms"' in html
    js = client.get("/static/mutations.js").text
    for fn in ("buildClipEditor", "buildBatch", "setupKeys", "buildTier1"):
        assert fn in js
