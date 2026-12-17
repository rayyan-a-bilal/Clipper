"""Product-refinement F1 (2026-12-13) — Home de-duplication + purpose pins.

Card: docs/spec/cards/product-refinement-2026-12-13.md §F1. The
three-purpose contract (card §0.1, user 2026-12-13): Home = the ACT-NOW
surface (intake + quick-start recipes + recent activity + attention
ROUTING); My Projects = the MANAGEMENT surface and the ONLY place a job
list lives; Asset Library = the MATERIAL surface (disk-truth inventory).

F1 removes the absorbed "Needs you" jobs list from HomePage (Projects
owns job lists), replaces it with a quiet count chip that ROUTES to
Projects' attention filter (a count + a link — never a list), records
the contract in the card + the clipper-ui skill, and fences it here at
source level (the established fence pattern).
"""

from __future__ import annotations

from pathlib import Path

UI_SRC = Path(__file__).parent.parent / "src" / "clipper" / "web" / "ui" / "src"
HOME_PAGE = (UI_SRC / "pages" / "HomePage.tsx").read_text(encoding="utf-8")
PROJECTS_PAGE = (UI_SRC / "pages" / "ProjectsPage.tsx").read_text(
    encoding="utf-8"
)
APP_TSX = (UI_SRC / "App.tsx").read_text(encoding="utf-8")
SIDEBAR_TSX = (UI_SRC / "components" / "NavDrawer.tsx").read_text(
    encoding="utf-8"
)  # SP-5 re-aim: the nav grammar lives in the right-edge drawer now
REPO = Path(__file__).parent.parent
CARD = (REPO / "docs" / "spec" / "cards" / "product-refinement-2026-12-13.md")
UI_SKILL = REPO / ".agents" / "skills" / "clipper-ui" / "SKILL.md"


# ---------------------------------------------------------------------------
# The F1 drift fence: Home renders NO jobs list — ever.
# ---------------------------------------------------------------------------

def test_home_renders_no_job_list():
    """F1 core: the absorbed Needs-you list is GONE. Home routes
    attention (a count chip), it never lists jobs — Projects owns every
    job list (card §0.1). Any re-introduction of a row/list in Home
    fails here."""
    assert "<JobRow" not in HOME_PAGE
    assert "useJobActions" not in HOME_PAGE
    assert "attention.map" not in HOME_PAGE
    assert 'aria-label="needs you"' not in HOME_PAGE


def test_home_keeps_its_purpose_sections():
    """What Home IS (card §F1): intake panel + recipe quick-starts +
    recent projects/clips — the recency surface — untouched by F1."""
    for marker in (
        "NewJobForm",
        "RECIPES",
        'data-role="home-page"',
        'data-role="recent-project"',
        'data-role="recent-clips"',
    ):
        assert marker in HOME_PAGE


def test_home_attention_chip_routes_not_lists():
    """The quiet attention ROUTE: a count chip linking to Projects'
    attention filter. Quiet-when-idle (no chip at zero), a route (href),
    never a list."""
    assert 'data-role="attention-chip"' in HOME_PAGE
    assert "#/projects?filter=attention" in HOME_PAGE
    assert "attention.length > 0" in HOME_PAGE


# ---------------------------------------------------------------------------
# The deep link lands on the filtered view (routing must be real).
# ---------------------------------------------------------------------------

def test_projects_page_accepts_filter_deeplink():
    """`#/projects?filter=<key>` seeds the filter state — validated
    against the FILTERS vocabulary; unknown keys fall back to "all"
    (zero-is-valid, never invisible)."""
    assert "location.hash" in PROJECTS_PAGE
    assert "FILTERS.some" in PROJECTS_PAGE


def test_app_and_sidebar_understand_the_projects_deeplink():
    """The router and the sidebar keep their exact-match contracts for
    `#/projects` but ALSO honor the deep-link query form — the chip must
    land on ProjectsPage with My Projects highlighted, not fall back to
    Home."""
    assert 'route.startsWith("#/projects?")' in APP_TSX
    assert 'route.startsWith("#/projects?")' in SIDEBAR_TSX


# ---------------------------------------------------------------------------
# The contract is recorded in the card AND the skill (drift-pinned).
# ---------------------------------------------------------------------------

def test_three_purpose_contract_is_recorded():
    """Card §0.1 + clipper-ui SKILL.md both carry the contract: Home =
    act-now, Projects = management (the only job list), Assets =
    material. If either doc loses it, the next session gets sent the
    wrong way."""
    for path in (CARD, UI_SKILL):
        low = path.read_text(encoding="utf-8").lower()
        assert "act-now" in low, f"{path.name}: act-now purpose missing"
        assert "management" in low, f"{path.name}: management purpose missing"
        assert "material" in low, f"{path.name}: material purpose missing"


# ---------------------------------------------------------------------------
# dist freshness (prod runs the committed bundle — no Node).
# ---------------------------------------------------------------------------

def test_committed_dist_carries_the_attention_chip():
    dist = UI_SRC.parent / "dist" / "assets"
    js = "\n".join(p.read_text(encoding="utf-8") for p in dist.glob("*.js"))
    assert "attention-chip" in js, "dist is stale — rebuild (no attention chip)"
