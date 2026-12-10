# Card — trim-visibility fix + caption font set (2026-12-10)

Branch: `trim-visibility-2026-12-10` (off `multigpu-p5b-2026-12-10` @ `7b21b41`).
Two user asks, one lane each. Suite 1725 → **1732 passed / 1 deselected**, ruff clean.

## Lane 1 — "trim and save, then re-render does nothing" (`bb3780b`)

### Diagnosis (evidence, not theory)
`run/audit.log` + the `tasks` table reconstruct the exact session
(job `20617b0e…`, clip01):

| time | event |
|---|---|
| 19:25 | job RUN → render done 19:26:55 |
| 19:39:54 | `POST /clips/…/trim` → **422** |
| 19:40:09 | re-render task → done in 2 s (m9-5 **no-op**: nothing changed) |
| 19:40:34/37/40 | `POST …/trim` → **422** ×3 |
| 19:40:53 | re-render → done in 0.5 s (no-op) |

Every trim was **refused by the 30–180 s cut gate** (the clip window is
174.4 s — 5.6 s under the ceiling; a small outward drag tips it over).
The re-renders were CORRECT no-ops (nothing had changed). The defect is
that the refusal was **invisible**:

1. the 422 fragment lands in `#flash` — top of page, off-screen on long
   clip pages;
2. htmx NEVER swaps non-2xx bodies, so the toast mirror in `livepoll.js`
   (which hangs on `htmx:afterSwap`) never fired for errors;
3. the flash auto-clears after 10 s anyway.

Repro (throwaway copy, TestClient): valid trims → 200; `18→200` → 422
"too long: 182.000s > 180.0s"; `100→110` → 422 "too short" — the server
gate itself is correct and untouched.

### Fix (three coordinated surfaces — a refusal is now impossible to miss, and mostly impossible to make)
- **`hxflash.js`** — the error re-surface now ALSO mirrors the text into
  the always-visible toast stack (`window.__clipperMotion.toast`,
  livepoll's seam) and scrolls `#flash` into view.
- **`mutations.js`** — the **save-trim button is disabled** while the cut
  length is outside the gate (and on NaN): the server 422 becomes
  unreachable from the UI. The gate mirrors `cuts.effective_cut`
  EXACTLY, including the legacy floor (original window < 30 s ⇒ 15 s):
  `const gateMin = (plan.end - plan.start) < 30 ? 15 : 30;` — the warn
  text and section heading use the effective `gateMin`.
- **`queue.py` + `tasktray.html`** — a no-op rerender result records tray
  progress **"no changes — nothing to re-render"**; the tray now shows
  progress on ANY status (was: only `running`). A no-op is never a
  silent "done" again.

### Tests
- `tests/test_trim_visibility_2026_12_10.py` (**7**): hxflash toast +
  scroll pins; save-button gate + legacy-floor pins; no-op → tray
  progress; real render + non-dict runner untouched; tray template pin.
- `tests/test_quickclip_q5_2026_12_09.py::test_trim_gate_matches_q1_bounds`
  pin updated to the `gateMin` line — same intent (never 15–75), now
  legacy-aware.

## Lane 2 — popular caption fonts (`817bbc9`)

User ask: "install a bunch of other popular fonts so we can try them out."

`scripts/install_fonts.sh` (the ONLY font-add path, M9c-authorized) grew
from 1 → **13 fonts** and was RUN (idempotent; inventory rebuilt via
fc-scan, zero `fallback_used`):

- Montserrat companions: **Black, Bold, SemiBold** (ExtraBold stays the default)
- impact/display: **Anton, Bebas Neue, Archivo Black, Passion One Black, Alfa Slab One**
- playful: **Bangers**
- workhorses: **Barlow Bold, Lato Black, Poppins ExtraBold**

Rules honored: SIL OFL only; STATIC ttf only (variable `[wght]` fonts
deliberately excluded — libass renders them at default weight); every
URL HEAD-checked 200 before landing (Luckiest Guy + Roboto statics are
gone from google/fonts → skipped). Verified live: the clip-editor font
picker serves the new families from `inventory.json`. TTFs committed
(Montserrat precedent: fonts are tracked).

## Lanes checklist
- [x] trim refusal made visible (toast + scroll) and preventable (gated button)
- [x] no-op re-render surfaced in the Activity tray
- [x] 12 new OFL fonts installed + inventory rebuilt + picker verified
- [ ] user: hard-refresh the dashboard (static JS is cached), try the fonts per clip