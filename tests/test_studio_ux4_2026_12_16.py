"""UX-4 (studio-ux card, 2026-12-16): clip editor glass restyle.

RETIRED SURFACE NOTE (CF-5, 2026-12-18, D-CF-5-5): the ``#/clip/<id>``
editor page this lane restyled (D-UX4-1…7) was DELETED when the editor
route became a redirect shim (card
``docs/spec/cards/clip-flow-simplify-2026-12-18.md``). The editor-side
pins died with the page per the SP-4 strict-redundancy bar; the laws
they froze survive on the new homes and are pinned there instead:

  - trim law (window-bounds clamp, keyboard nudge, save-trim) →
    ``components/TrimTrack.tsx`` pinned in
    ``test_clipflow_cf5_2026_12_18.py``;
  - approve/reject/re-render/caption/style mirrors → the stages,
    pinned in ``test_clipflow_cf2_2026_12_18.py`` /
    ``test_clipflow_cf3_2026_12_18.py`` / ``test_clipflow_cf5_...``;
  - the S0 glass material laws live in the primitives themselves and
    their own lane pins (GlassButton / GlassCard / tokens files).

The ONE UX-4 law that outlives the page is the dist-level ban guard
(D-UX4-7, ONE SOURCE since SP-4 triage: tests/webdist.py).
"""
from __future__ import annotations


def test_real_dist_still_passes_the_ban_guard():
    """ONE SOURCE since SP-4 triage: tests/webdist.py (was copy-pasted in
    32 lane files, three drifted bodies). The pin stays per-lane; the
    implementation does not."""
    from webdist import assert_dist_ban_clean

    assert_dist_ban_clean()
