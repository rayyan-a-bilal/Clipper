"""Quick-clip greedy sentence packing (Q3, quickclip card 2026-12-09).

Pure core — NO I/O, NO adapters (project rule: pure core / I/O edges).
The ``quick_split`` STAGE (``clipper.stages.quick_split``) feeds it
sentences from ``sentences.json`` and persists the result.

Rules (user decision 2026-12-09, verbatim): *"sentence boundary is fine
but min 30s roughly"*. A quick-mode job skips candidates/scoring/
selection entirely — windows ARE the clips:

- greedily pack consecutive sentences toward ``TARGET_S`` (120 s),
  never past ``MAX_CLIP_S`` (180 s);
- a run that would push past 180 s closes at the last boundary inside
  the 120–180 s band;
- sub-``MIN_CLIP_S`` (30 s) tails merge into the previous chunk unless
  that would exceed 180 s; a tail that still cannot merge is dropped
  (it could never become a valid clip).

NOTE (CF-1, 2026-12-18 — D-M5-CF1-1): the numbers above are GENERATION
POLICY only (how the packer chunks sentences), NOT a validity fence —
anything this emits (and anything a user hand-picks) is valid at ANY
length. Behaviour is intentionally unchanged by CF-1.
"""

from __future__ import annotations

from dataclasses import dataclass

from .cuts import MAX_CLIP_S, MIN_CLIP_S

# Greedy target lower bound: pack until a chunk reaches this duration,
# then close at the first boundary that would exceed MAX_CLIP_S.
TARGET_S = 120.0

# A gap larger than this between two sentences ends the speech run
# (no chunk straddles a long silence).
RUN_GAP_S = 3.0


@dataclass(frozen=True)
class QuickWindow:
    """One packed clip window (sentence-boundary aligned)."""

    index: int
    start: float
    end: float
    first_sentence: int  # inclusive index into the sentence list
    last_sentence: int  # inclusive index into the sentence list

    @property
    def duration(self) -> float:
        return self.end - self.start


def quick_split_windows(
    sentences,  # list[Sentence]-like: objects with .start / .end
    *,
    min_s: float = MIN_CLIP_S,
    target_s: float = TARGET_S,
    max_s: float = MAX_CLIP_S,
    run_gap_s: float = RUN_GAP_S,
) -> list[QuickWindow]:
    """Pack consecutive sentences into 30–180 s windows.

    Args:
        sentences: objects with ``start``/``end`` floats (order matters).
        min_s: hard floor — chunks shorter than this are merged or dropped.
        target_s: greedy lower target (close as soon as a boundary keeps
            the chunk under ``max_s`` once ``target_s`` is reached).
        max_s: hard cap (``cuts.MAX_CLIP_S``).
        run_gap_s: silence longer than this ends the current run.

    Returns:
        Ordered list of :class:`QuickWindow` (``index`` 0-based).
    """
    if not sentences:
        return []

    runs: list[list[int]] = []  # runs of consecutive sentence indices
    current: list[int] = []
    for i, _ in enumerate(sentences):
        if current and (sentences[i].start - sentences[current[-1]].end) > run_gap_s:
            runs.append(current)
            current = []
        current.append(i)
    if current:
        runs.append(current)

    chunks: list[tuple[int, int, float, float]] = []  # (first, last, start, end)
    for run in runs:
        first = run[0]
        while first <= run[-1]:
            last = first
            for i in run[first + 1:]:
                # Greedy: keep packing toward the 120s target; the cap is
                # a safety net. The cut lands on the first boundary inside
                # the 120-180s band the user asked for — sentences are
                # never split and max_s is never exceeded.
                span = sentences[i].end - sentences[first].start
                if span > max_s:
                    break
                last = i
                if span >= target_s:
                    break
            chunks.append(
                (first, last, sentences[first].start, sentences[last].end)
            )
            if last == run[-1]:
                break
            first = last + 1  # the closed run CONTINUES as a new chunk

    # Merge sub-minimum chunks into the previous one unless that would
    # exceed max_s; drop chunks that cannot merge and un-clip-able
    # chunks (a single sentence longer than the cap — never split).
    merged: list[tuple[int, int, float, float]] = []
    for first, last, start, end in chunks:
        if end - start > max_s:
            continue  # un-splittable over-cap chunk: drop, never emit
        if merged and (end - start) < min_s:
            # Chunk is under the floor: merge if the combined span fits.
            if (end - merged[-1][2]) <= max_s:
                pf, _pl, ps, _pe = merged[-1]
                merged[-1] = (pf, last, ps, end)
            # else: too small AND merging would blow the cap — drop.
        else:
            merged.append((first, last, start, end))

    return [
        QuickWindow(
            index=idx,
            start=round(start, 3),
            end=round(end, 3),
            first_sentence=first,
            last_sentence=last,
        )
        for idx, (first, last, start, end) in enumerate(merged)
    ]
