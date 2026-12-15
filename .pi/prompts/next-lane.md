---
description: Session loop — pick up the next unchecked card lane, one lane only
argument-hint: "[card-slug, e.g. ui-react-2026-12-10]"
---

You are a FRESH session in the clipper session loop. One session = one
lane. Follow this ritual exactly; do not skip steps.

## 1. Load context (never wholesale — targeted reads only)

- Read `.agents/skills/clipper-project/SKILL.md` in full (operating rules).
- Add `.agents/skills/clipper-codegen/SKILL.md` (pipeline code) and/or
  `.agents/skills/clipper-ui/SKILL.md` (web surface) if the lane touches
  those.
- Card: ${1:-the NEXT lane named in `AGENTS.override.md` §Current status;
  if none is named, the card in docs/spec/cards/ whose Status section has
  the oldest unchecked lane and no BLOCKED marker — if the user gave a
  slug, use that card}. Read its lanes + acceptance + status FIRST; the
  card is the spec.
- If `BLOCKED.md` exists at repo root, read it; do not work a blocked lane.

## 2. Baseline gate (before writing anything)

- `git status --short` — must be clean (or only this card's own branch
  work). `git branch --show-current` — if not the card's branch
  (`<milestone>-<slug>`), create/checkout it off `main`.
- `python -m pytest -q` AND `ruff check .` — BOTH must be green before
  you start. If either is red on a clean tree: STOP, report, do not build.

## 3. Implement exactly ONE lane

- Red-green-refactor per the codegen skill: failing test first, then the
  minimal code, then clean up. Write ONLY what the lane requires — no
  opportunistic refactors, no speculative surface.
- Respect the card's hard constraints and every test pin you touch.
- Commit in logical chunks; each message references the card + lane.

## 4. Quality gates (before you declare done)

- Full `python -m pytest -q` green, `ruff check .` clean.
- Run the `pre-landing-review` skill on the diff since your branch point
  (two axes: Standards + Spec). Fix every finding; re-run gates.
- If the change is risky beyond its diff, run the `blast-radius` skill.
- 3 failed attempts on anything → write BLOCKED.md and stop.

## 5. Docs sync (standing rule — non-negotiable)

- Flip the lane's checkbox/status in the card.
- Append a dated progress entry to `AGENTS.md`.
- Update `AGENTS.override.md` §Current status (this is the next session's
  window onto the project).
- Update the SKILL.md files if any fact they state changed.
- **THE queue:** `docs/spec/loop-plan-2026-12-12.md` is the loop's only
  authority. Any NEW work this lane discovers (including work for later
  sessions) gets queued there as its own lane — never left in chat or only
  in a card. Flip this lane's checkbox + append its ledger line there too.
- Commit the docs.

## 6. Merge + hand off

- **STANDING MERGE GO (user, 2026-12-12): "keep going and merge into
  main after each branch is clean."** When the lane is DONE — full suite
  + ruff (+ ban-guard/tsc/build for web work) green, pre-landing-review
  clean, docs sync committed — YOU merge: `git rebase main` if the branch
  diverged, `git merge --ff-only <branch>` on main,
  `git push --no-verify origin main` (the pre-push hook blocks code on
  main; the standing GO is the bypass authorization). Also push the branch
  itself (`git push -u origin <branch>`) so history survives.
- **Do NOT merge when:** the tree is red, review findings are unfixed,
  anything is BLOCKED, or the user withheld merge for that lane
  explicitly. Stop, report, leave the branch pushed.
- End your turn with a short handoff block:
  **DONE:** lane + commits · **EVIDENCE:** suite count, acceptance cmds ·
  **NEXT:** the next unchecked lane · **OPEN:** anything needing the user.

Do not start the next lane. Stop after the handoff.