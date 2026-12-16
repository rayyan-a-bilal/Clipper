/** studio-followups SU-1 (2026-12-16, D-SU1-1) — the ONE run view.
 *
 * SX-3's auto-clip button carried an inline state→view ternary; SU-1
 * needs the SAME vocabulary for a "Generate transcript" button beside
 * the manual-clip gate note. This pure module is the single copy:
 * the job page state decides whether a run affordance exists at all.
 *
 * The server stays the sole authority (its RunBusy check is the real
 * double-submit gate); this is presentation truth only — unknown or
 * terminal states offer NOTHING (zero-is-valid). */

export interface RunView {
  /** a run POST may be offered (queued) or a rerun (failed). */
  available: boolean;
  /** the failed state — rerun semantics (the EXISTING /rerun mirror). */
  retry: boolean;
  /** the pipeline is up — disabled, honest label. */
  running: boolean;
}

export function runView(state: string): RunView {
  return {
    available: state === "queued" || state === "failed",
    retry: state === "failed",
    running: state === "running",
  };
}

/** The page-computed view for a glass-ctl action button (the SX-3
 * auto-clip view and the SU-1 transcript button share this shape). */
export interface ActionButtonView {
  show: boolean;
  label: string;
  disabled: boolean;
  title: string;
}