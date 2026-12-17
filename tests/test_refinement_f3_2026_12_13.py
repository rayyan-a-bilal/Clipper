"""Product-refinement F3 (2026-12-13) — Glass unification: Outbox + Users.

Card: docs/spec/cards/product-refinement-2026-12-13.md §F3 + lane decisions
D-F3-1…5 (recorded before code). The R4-era `PostsPage` + `UsersPage` move
onto the S0 glass primitives (GlassCard surfaces, the established glass-ctl
button vocabulary, PillInput for the add-form) — behaviour IDENTICAL:
same request URLs, same poll gate, same admin gating, two-step LIVE confirm
untouched (it lives on ClipPostingPage — not restyled in this lane).

Pins are source-level fences (the established pattern) + a dist freshness
guard (prod runs no Node) + the ban guard on the real dist.
"""

from __future__ import annotations

from pathlib import Path

UI_SRC = Path(__file__).parent.parent / "src" / "clipper" / "web" / "ui" / "src"
DIST_DIR = Path(__file__).parent.parent / "src" / "clipper" / "web" / "ui" / "dist"
POSTS_PAGE = (UI_SRC / "pages" / "PostsPage.tsx").read_text(encoding="utf-8")
USERS_PAGE = (UI_SRC / "pages" / "UsersPage.tsx").read_text(encoding="utf-8")
SHEET = (UI_SRC / "pages" / "ClipPostingPage.tsx").read_text(encoding="utf-8")


def _src(name: str) -> str:
    return (UI_SRC / "pages" / name).read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# D-F3-1 — glass surfaces replace the bg-card containers.
# ---------------------------------------------------------------------------

def test_posts_page_surfaces_are_glass():
    """The outbox table + add surfaces mount on S0 glass primitives; the
    pre-glass bg-card CONTAINER pattern is gone (notices keep the small
    bordered treatment per D-F3-1 — they are not surfaces)."""
    assert "GlassCard" in POSTS_PAGE, "outbox table must use GlassCard (D-F3-1)"
    assert "overflow-x-auto rounded border border-line bg-card" not in POSTS_PAGE, (
        "the bg-card table container is the pre-glass pattern — D-F3-1 replaces it"
    )
    assert 'data-role="posts-page"' in POSTS_PAGE


def test_users_page_surfaces_are_glass():
    """Users table + add-user section + denied state on glass primitives."""
    assert "GlassCard" in USERS_PAGE, "users surfaces must use GlassCard (D-F3-1)"
    for old_container in (
        "overflow-x-auto rounded border border-line bg-card",
        "rounded border border-line bg-card p-4",
        "rounded border border-line bg-card p-6",
    ):
        assert old_container not in USERS_PAGE, (
            f"pre-glass container {old_container!r} — D-F3-1 replaces it"
        )
    assert 'data-role="users-page"' in USERS_PAGE


# ---------------------------------------------------------------------------
# D-F3-2 — the ONE established glass button vocabulary. SP-11 (2026-12-17)
# AMENDED the carrier: the per-file `glass-ctl` string copy is RETIRED —
# buttons ride the GlassButton primitive, which owns the .glass-ctl
# states (D-SP11-1). The fence tracks the grammar, not the string.
# ---------------------------------------------------------------------------

def test_button_vocabulary_is_the_glass_control_string():
    for page in (POSTS_PAGE, USERS_PAGE):
        assert "GlassButton" in page, "buttons must ride GlassButton (D-F3-2/D-SP11-1)"
        assert "btnCls" not in page, (
            "the per-file glass string copy is retired (D-SP11-5)"
        )
    # the primitive itself carries the .glass-ctl material
    prim = (UI_SRC / "components" / "GlassButton.tsx").read_text(encoding="utf-8")
    assert "glass-ctl" in prim and "bg-glass-2" in prim


# ---------------------------------------------------------------------------
# D-F3-3 — form controls: PillInput on the add-form, glass selects.
# ---------------------------------------------------------------------------

def test_users_add_form_uses_the_s0_input_primitive():
    assert "PillInput" in USERS_PAGE, (
        "the add-user form's text inputs are PillInput (D-F3-3)"
    )
    # the raw pre-glass input class pattern is gone
    assert "bg-paper px-2 py-1.5" not in USERS_PAGE


# ---------------------------------------------------------------------------
# D-F3-4 — headline parity with the new-page convention.
# ---------------------------------------------------------------------------

def test_headlines_use_the_new_page_convention():
    for page in (POSTS_PAGE, USERS_PAGE):
        assert "text-2xl font-medium tracking-tight" in page, (
            "h1 follows the Home/Projects/Assets convention (D-F3-4)"
        )


# ---------------------------------------------------------------------------
# D-F3-5 — behaviour-identical fence (markup-only lane).
# ---------------------------------------------------------------------------

def test_posts_page_behaviour_untouched():
    """Same endpoints, same poll gate, same terminal vocabulary, same
    m10-5 retry surface — the restyle moves no logic."""
    assert "const POLL_MS = 5000" in POSTS_PAGE
    assert 'new Set(["published", "cancelled"])' in POSTS_PAGE
    assert "/retry`" in POSTS_PAGE and "/cancel`" in POSTS_PAGE
    assert "m10-5" in POSTS_PAGE, "retry stays the explicit m10-5 surface"
    # O2 contract survives verbatim
    assert 'data-role="outbox-counts"' in POSTS_PAGE
    assert "platform_post_id" in POSTS_PAGE
    assert 'rel="noopener noreferrer"' in POSTS_PAGE


def test_users_page_behaviour_untouched():
    """Admin gating branches + the same mirror endpoints — unchanged."""
    for frag in (
        "/api/ui/users/add",
        "/role`",
        "/remove`",
        "setDenied(true)",
        "last-admin",
    ):
        assert frag in USERS_PAGE, f"users behaviour fence: {frag}"


def test_posting_sheet_live_confirm_not_restyled():
    """D-F3-5 scope fence: the two-step LIVE confirm surface
    (ClipPostingPage) is NOT part of this lane — it keeps its R4 markup."""
    assert "live_confirm" in SHEET or "liveConfirm" in SHEET
    assert "GlassCard" not in SHEET, (
        "ClipPostingPage is out of F3 scope — do not widen the lane"
    )


# ---------------------------------------------------------------------------
# dist freshness + ban guard (established pattern; prod runs no Node).
# ---------------------------------------------------------------------------

def test_committed_dist_carries_the_f3_hooks():
    blobs = [
        p.read_text(encoding="utf-8", errors="ignore")
        for p in DIST_DIR.rglob("*.js")
    ]
    joined = "\n".join(blobs)
    assert "posts-page" in joined, "dist is stale — rebuild (F3 hook)"
    assert "users-page" in joined, "dist is stale — rebuild (F3 hook)"


def test_real_dist_still_passes_the_ban_guard():
    """ONE SOURCE since SP-4 triage: tests/webdist.py (was copy-pasted in
    32 lane files, three drifted bodies). The pin stays per-lane; the
    implementation does not."""
    from webdist import assert_dist_ban_clean

    assert_dist_ban_clean()
