#!/usr/bin/env bash
# Unattended lane-loop driver (vendored 2026-12-12, lane D5).
#
# Runs headless `pi -p` sessions, one lane per session, against the ordered
# queue in docs/spec/loop-plan-2026-12-12.md, self-merging each clean lane
# under the standing merge GO. Runtime state (logs, STATUS.md) lives OUTSIDE
# the repo (default: $HOME/lane-loop) so the tree a session's baseline gate
# checks stays clean. Started detached:
#
#   setsid nohup bash scripts/loop/run-loop.sh >> "$HOME/lane-loop/logs/driver.log" 2>&1 &
#
# Stop early: pkill -f run-loop.sh   (kill the driver, not a running session)
# Full ritual per lane: AGENTS.md §Session loop + .pi/prompts/next-lane.md.
set -u

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PLAN="$REPO/docs/spec/loop-plan-2026-12-12.md"   # THE queue — the only authority
MODEL="strata/qwen4-35b-a3b-ud-q4_k_xl:high"
MAX_ITER=${MAX_ITER:-20}
PER_SESSION_TIMEOUT=${PER_SESSION_TIMEOUT:-10800}   # 3h per session
DEADLINE=${DEADLINE:-"23:59"}                       # UTC HH:MM stop-launching time
STATE_DIR=${LOOP_STATE_DIR:-"$HOME/lane-loop"}
LOGS="$STATE_DIR/logs"
STATUS="$STATE_DIR/STATUS.md"
mkdir -p "$LOGS"

cd "$REPO"

echo "=== loop driver start $(date -u +%FT%TZ) pid $$ ===" >> "$LOGS/driver.log"
{
  echo "# Lane loop status"
  echo ""
  echo "- Started: $(date -u)"
  echo "- Plan: docs/spec/loop-plan-2026-12-12.md (THE queue)"
  echo ""
  echo "| # | UTC | outcome | last line |"
  echo "|---|-----|---------|-----------|"
} > "$STATUS"

for i in $(seq 1 "$MAX_ITER"); do
  now_hm=$(date -u +%H:%M)
  if [[ "$now_hm" > "$DEADLINE" ]]; then
    echo "- DEADLINE reached ($now_hm UTC), loop stopping" >> "$STATUS"
    echo "LOOP-DEADLINE"
    break
  fi
  # never start a session on a dirty tree or a diverged main
  if [[ -n "$(git status --porcelain)" ]]; then
    echo "- [$i] $(date -u +%H:%M) SKIPPED: tree dirty, loop stopped" >> "$STATUS"
    echo "LOOP-STOP: dirty tree at $(git rev-parse --short HEAD)"
    break
  fi
  git fetch -q origin main || true
  behind=$(git rev-list --count HEAD..origin/main)
  if [[ "$behind" != "0" ]]; then
    echo "- [$i] $(date -u +%H:%M) SKIPPED: main $behind behind origin, loop stopped" >> "$STATUS"
    echo "LOOP-STOP: main behind origin/main by $behind"
    break
  fi

  # REFUSE to launch a session when the queue has no unchecked lanes — the
  # driver never invents work; new lanes belong in THE queue (living-doc
  # rule), checked before EVERY iteration so items queued mid-run are picked up.
  unchecked=$(grep -c '^- \[ \]' "$PLAN")
  if [[ "$unchecked" == "0" ]]; then
    echo "- [$i] $(date -u +%H:%M) REFUSED: no unchecked lanes in the loop plan" >> "$STATUS"
    echo "LOOP-DONE"
    exit 0
  fi

  log="$LOGS/session-$i.log"
  echo "- [$i] $(date -u +%H:%M) starting… ($unchecked unchecked lane(s); log: logs/session-$i.log)" >> "$STATUS"

  timeout --kill-after=60 "$PER_SESSION_TIMEOUT" pi -p --name "lane-loop-$i" --model "$MODEL" "
You are ONE session of the ClipperQC lane loop, running unattended. Follow the
project ritual exactly: read AGENTS.override.md and .agents/skills/clipper-project/SKILL.md,
run the baseline gate (python -m pytest -q and ruff check .), then do EXACTLY ONE lane.

THE QUEUE is docs/spec/loop-plan-2026-12-12.md — it is the ONLY authority for
what comes next. Pick the FIRST unchecked lane checkbox in that file. If a
lane is marked SKIP or is genuinely blocked (needs sudo, new dependencies,
model downloads, user credentials, a prod restart, or a product/design
decision), do NOT attempt it: record why (a dated line in the ledger + a note
in the owning card's BLOCKED/notes section), check the box with a '(skipped:
reason)' suffix, and end your session reporting SKIP — the driver starts the
next session which will pick the next lane. Do NOT stop the loop just because
one lane was blocked.

LIVING-DOC RULE (binding): this plan is continuously updated. Whatever you
discover or do, write it into the docs IN THE SAME SESSION — if the lane
changes scope, adds/removes/renumbers lanes, or you discover work that belongs
to another lane, edit docs/spec/loop-plan-2026-12-12.md (queue order, notes,
ledger) and the owning card BEFORE ending. A session that ships without
updating the plan BREAKS THE LOOP for whoever runs next.

Every session MUST end by: (a) flipping that lane's checkbox in the loop plan,
(b) appending ONE dated line to the plan's progress ledger (outcome, key
commits, suite counts), (c) the normal docs sync (card status, AGENTS.md
entry, AGENTS.override.md Current status, skills), and (d) merging under the
standing GO when green: rebase on main if needed, git merge --ff-only the
lane branch, git push --no-verify origin main, push the branch. If red, stop
before merging and report what is red.

Hard rules while unattended: never run sudo or touch production services; do
not kill or disturb the strata server; do not delete remote branches; do not
start lanes that need user credentials or design decisions; one lane only.
" > "$log" 2>&1
  rc=$?

  last_line=$(grep -v '^Warning:' "$log" | tail -2 | head -1 | cut -c1-160)
  if [[ $rc -eq 124 ]]; then
    echo "- [$i] $(date -u +%H:%M) TIMEOUT after ${PER_SESSION_TIMEOUT}s" >> "$STATUS"
    echo "  last: $last_line" >> "$STATUS"
    continue
  fi
  echo "- [$i] $(date -u +%H:%M) exit=$rc | $last_line" >> "$STATUS"

  # STOP only on exact-line LOOP-DONE (queue exhausted) or LOOP-STOP (driver
  # guard tripped). Substring matching false-positived once: a session summary
  # saying "Not printing LOOP-DONE" ended the 2026-12-12 run after B4 with
  # seven lanes still actionable.
  if grep -qx "LOOP-DONE" "$log"; then
    echo "- QUEUE EXHAUSTED — loop complete" >> "$STATUS"
    echo "LOOP-DONE"
    exit 0
  fi
  if grep -q "^LOOP-STOP" "$log"; then
    echo "- Session reported STOP — loop ending for review" >> "$STATUS"
    echo "LOOP-HALTED"
    exit 0
  fi
done

echo "- Max iterations reached or loop ended" >> "$STATUS"
echo "LOOP-END"