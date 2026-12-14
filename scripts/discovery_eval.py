"""discovery_eval.py — S6a discovery EVAL runner (frozen protocol).

Protocol: docs/spec/studio-discovery.md §6-§8 (FROZEN 2026-12-12). The eval
answers ONE question with evidence: is a free-LLM discovery pass worth
building? NO-GO is a successful outcome.

HARDWARE PRECONDITIONS (the script refuses nothing — you must arrange these):
  1. strata STOPPED (it holds GPU0+GPU1+GPU2 and serves the coding agent —
     stopping it also stops any loop/agent session).
  2. A GPU with >= 12 GiB free (llm_runtime.MIN_FREE_VRAM_MIB guard; check
     `nvidia-smi` — as of 2026-12-12 no GPU qualified).
  3. Model `gemma4:12b` in the store (already present; NO download).

Real run (strata down, GPU free):
  source .venv/bin/activate
  python scripts/discovery_eval.py --job-id <id-with-candidates.json> \
      --out /tmp/discovery-eval.md [--model gemma4:12b]

Dry-run (CPU, MockLLM — proves the plumbing, is NOT a verdict):
  python scripts/discovery_eval.py --job-id <id> --dry-run --out /tmp/x.md

Paste the report into docs/spec/studio-discovery.md §8 and flip D-S6a-5.
"""

from __future__ import annotations

import argparse
import re
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from clipper import scoring
from clipper.adapters.llm import MockLLM, OllamaLLMClient
from clipper.config import Config
from clipper.cuts import SUGGEST_SLACK
from clipper.llm_runtime import managed_ollama
from clipper.models import Candidate
from clipper.models.candidate_artifacts import CandidatesArtifact
from clipper.models.scoring_artifacts import (
    DiscoveryEntry,
    DiscoveryResponse,
)
from clipper.models.transcript_artifacts import SentencesArtifact
from clipper.prompts import DISCOVERY_SYSTEM

# The four frozen eval prompts (docs/spec/studio-discovery.md §6.1).
FROZEN_PROMPTS = [
    "The moment most likely to go viral on social media",
    "The most surprising fact in this video",
    "The most useful practical advice",
    "The funniest moment",
]

_STOP = set(
    """this that with from your have will about what when where which
    because they them their then than into over under very just only much
    more some should would could""".split()
)


def _tokens(text: str) -> set[str]:
    return {
        w
        for w in re.findall(r"[a-z']{5,}", text.lower())
        if w not in _STOP
    }


def _load(job_dir: Path) -> tuple[list[Candidate], list]:
    cands = CandidatesArtifact.model_validate_json(
        (job_dir / "candidates.json").read_text()
    )
    sents = SentencesArtifact.model_validate_json(
        (job_dir / "sentences.json").read_text()
    )
    return cands.candidates, sents.sentences


def _mock_client(batches, prompts) -> MockLLM:
    """Deterministic MockLLM: distinct top-1 per prompt so the G-checks
    exercise their real logic. Plumbing proof ONLY — never a verdict."""
    client = MockLLM()
    for pi in range(len(prompts)):
        for bi, batch in enumerate(batches):
            entries = []
            for ci, cand in enumerate(batch.candidates):
                rel = (ci * 3 + pi * 4 + bi) % 11
                entries.append(
                    DiscoveryEntry(
                        cand_id=cand.cand_id,
                        relevance=rel,
                        reason=f"mock reason mentioning '{cand.cand_id}'",
                        suggested_in=cand.start - 1.0,
                        suggested_out=cand.end + 1.0,
                    )
                )
            client.enqueue(DiscoveryResponse(entries=entries))
    return client


def _run_batch(
    client, batch, max_retries: int
) -> tuple[list[DiscoveryEntry] | None, int]:
    """Retry-then-degrade (M5b shape). Returns (entries|None, attempts)."""
    payload = batch.model_dump_json()
    attempts = max(1, max_retries + 1)
    for attempt in range(1, attempts + 1):
        try:
            resp = client.generate_json(DISCOVERY_SYSTEM, payload, DiscoveryResponse)
            if len(resp.entries) != len(batch.candidates):
                raise ValueError(
                    f"expected {len(batch.candidates)} entries, got {len(resp.entries)}"
                )
            for e, cand in zip(resp.entries, batch.candidates, strict=True):
                if e.cand_id != cand.cand_id:
                    raise ValueError(f"order drift: {e.cand_id} != {cand.cand_id}")
                if (
                    e.suggested_in is not None
                    and e.suggested_in < cand.start - SUGGEST_SLACK
                ):
                    raise ValueError("suggested_in below slack floor")
                if (
                    e.suggested_out is not None
                    and e.suggested_out > cand.end + SUGGEST_SLACK
                ):
                    raise ValueError("suggested_out above slack ceiling")
            return resp.entries, attempt
        except Exception:  # noqa: BLE001 — degrade is the designed path
            if attempt == attempts:
                return None, attempt
    return None, attempts  # unreachable


def run_eval(
    job_id: str,
    prompts: list[str],
    *,
    dry_run: bool = False,
    model_override: str | None = None,
    json_dir: Path | None = None,
) -> str:
    cfg = Config.load_config()
    job_dir = cfg.resolved_data_dir / "jobs" / job_id
    if not (job_dir / "candidates.json").exists():
        raise SystemExit(f"no candidates.json under {job_dir} — run a job to M4 first")
    candidates, sentences = _load(job_dir)
    contexts = [scoring.build_context(c, sentences, cfg) for c in candidates]
    batches = scoring.pack_batches(
        contexts, cfg.llm.batch_size, cfg.llm.max_batch_tokens
    )
    if not batches:
        raise SystemExit("no batches — candidates.json is empty")

    model = model_override or cfg.llm.model
    started = time.monotonic()
    per_prompt: dict[str, dict] = {}

    def _evaluate(client) -> None:
        for prompt in prompts:
            t0 = time.monotonic()
            all_entries: list[DiscoveryEntry] = []
            degraded = 0
            attempts_total = 0
            for batch in batches:
                entries, attempts = _run_batch(client, batch, cfg.llm.max_retries)
                attempts_total += attempts
                if entries is None:
                    degraded += 1
                else:
                    all_entries.extend(entries)
            per_prompt[prompt] = {
                "entries": all_entries,
                "degraded": degraded,
                "attempts": attempts_total,
                "seconds": time.monotonic() - t0,
            }

    if dry_run:
        _evaluate(_mock_client(batches, prompts))
    else:
        with managed_ollama(cfg) as base_url:
            client = OllamaLLMClient(cfg, base_url)
            if model_override:
                client.model = model_override
            _evaluate(client)
    total_s = time.monotonic() - started

    # ---- G-checks (§6.2). G1 is the human eyeball; the rest are computed.
    by_id = {c.cand_id: c for c in candidates}
    top1 = {
        p: (
            max(d["entries"], key=lambda e: e.relevance).cand_id
            if d["entries"]
            else None
        )
        for p, d in per_prompt.items()
    }
    distinct_top1 = len({t for t in top1.values() if t})
    g2_pass = distinct_top1 >= 3

    grounded = total = 0
    for d in per_prompt.values():
        for e in d["entries"]:
            cand = by_id.get(e.cand_id)
            if cand is None:
                continue
            total += 1
            s, t = cand.sentence_range
            window = " ".join(x.text for x in sentences[s : t + 1])
            if _tokens(e.reason) & _tokens(window):
                grounded += 1
    g3_frac = (grounded / total) if total else 0.0

    n_batches = len(per_prompt) * len(batches)
    g4_frac = 1.0 - (
        sum(d["degraded"] for d in per_prompt.values()) / max(1, n_batches)
    )
    g4_pass = g4_frac >= 0.90
    g5_pass = total_s <= 600.0

    # ---- Optional per-prompt JSON record (contract shape, eval-scoped).
    if json_dir is not None:
        from clipper.models.scoring_artifacts import DiscoveryArtifact

        json_dir.mkdir(parents=True, exist_ok=True)
        for prompt, d in per_prompt.items():
            art = DiscoveryArtifact(
                prompt=prompt,
                model=model,
                created_at=datetime.now(UTC).isoformat(timespec="seconds"),
                entries=d["entries"],
            )
            slug = re.sub(r"[^a-z0-9]+", "-", prompt.lower())[:40]
            (json_dir / f"discovery-eval-{slug}.json").write_text(
                art.model_dump_json(indent=2)
            )

    # ---- Report.
    lines = [
        "# S6a discovery EVAL report",
        "",
        f"- job: `{job_id}` ({len(candidates)} candidates, {len(batches)} batches)",
        f"- model: `{model}`"
        + ("  **[DRY-RUN — MockLLM, NOT a verdict]**" if dry_run else ""),
        f"- prompts: {len(prompts)} (frozen set)",
        f"- wall time: {total_s:.1f}s (G5 bar: <= 600s warm full pass)",
        "",
    ]
    for prompt, d in per_prompt.items():
        lines += [f"## Prompt: {prompt}", ""]
        ranked = sorted(d["entries"], key=lambda e: -e.relevance)[:5]
        if not ranked:
            lines += ["(no entries — all batches degraded)", ""]
            continue
        lines += ["| rank | cand | rel | window | reason |", "|---|---|---|---|---|"]
        for i, e in enumerate(ranked, 1):
            c = by_id.get(e.cand_id)
            win = f"{c.start:.0f}-{c.end:.0f}s" if c else "?"
            lines.append(
                f"| {i} | `{e.cand_id[:8]}` | {e.relevance} | {win} | {e.reason} |"
            )
        lines += [
            "",
            f"batches degraded: {d['degraded']}/{len(batches)} · "
            f"llm attempts: {d['attempts']} · {d['seconds']:.1f}s",
            "",
        ]
    lines += [
        "## Gate summary (docs/spec/studio-discovery.md §6.2)",
        "",
        "| gate | result |",
        "|---|---|",
        "| G1 plausibility | **HUMAN EYEBALL — REQUIRED** (judge the tables above) |",
        f"| G2 prompt-sensitivity | {'PASS' if g2_pass else 'FAIL'} "
        f"({distinct_top1}/4 distinct top-1) |",
        f"| G3 grounding (heuristic) | {g3_frac:.0%} of reasons share "
        "transcript tokens (eyeball the rest) |",
        f"| G4 schema integrity | {'PASS' if g4_pass else 'FAIL'} "
        f"({g4_frac:.0%} batches valid, auto-retry included) |",
        f"| G5 latency | {'PASS' if g5_pass else 'FAIL'} "
        f"({total_s:.0f}s vs 600s bar) |",
        "",
        "## PROPOSED VERDICT",
        "",
        "GO requires ALL of: G1 human-yes, G2 PASS, G4 PASS, G5 PASS.",
        "NO-GO is a successful outcome — record it and S6b stays skipped.",
        "Paste this report into docs/spec/studio-discovery.md §8 and flip D-S6a-5.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--job-id", required=True, help="job with candidates.json")
    ap.add_argument("--model", default=None, help="override cfg.llm.model")
    ap.add_argument("--out", default=None, help="write the markdown report here")
    ap.add_argument("--json-dir", default=None, help="also write per-prompt JSON here")
    ap.add_argument(
        "--dry-run",
        action="store_true",
        help="MockLLM plumbing proof (CPU); NOT a verdict",
    )
    args = ap.parse_args(argv)
    report = run_eval(
        args.job_id,
        FROZEN_PROMPTS,
        dry_run=args.dry_run,
        model_override=args.model,
        json_dir=Path(args.json_dir) if args.json_dir else None,
    )
    if args.out:
        Path(args.out).write_text(report)
        print(f"wrote {args.out}")
    else:
        print(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
