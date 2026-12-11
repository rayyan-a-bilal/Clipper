/** Shared state vocabulary — one tone per job/task state, drawn from
 * the app palette tokens (ok/warn/err/accent). State = colour +
 * hairline border, never fills (Runway discipline from app.css). */

export type Tone = "ok" | "warn" | "err" | "accent" | "dim";

const TONE_TEXT: Record<Tone, string> = {
  ok: "text-ok",
  warn: "text-warn",
  err: "text-err",
  accent: "text-accent-deep",
  dim: "text-ink-soft",
};

const TONE_BORDER: Record<Tone, string> = {
  ok: "border-ok/40",
  warn: "border-warn/40",
  err: "border-err/40",
  accent: "border-accent/40",
  dim: "border-line",
};

export const TONE_DOT: Record<Tone, string> = {
  ok: "bg-ok",
  warn: "bg-warn",
  err: "bg-err",
  accent: "bg-accent",
  dim: "bg-ink-soft/50",
};

/** Job/task state → tone. Unknown states stay visible as `dim` — a
 * state this map doesn't know must never be invisible (jobgroups.js
 * "Other" rule, carried over). */
export function stateTone(state: string): Tone {
  switch (state) {
    case "done":
      return "ok";
    case "failed":
      return "err";
    case "awaiting_qc":
      return "accent";
    case "queued":
    case "running":
      return "warn";
    case "cancelled":
      return "dim";
    default:
      return "dim";
  }
}

export function StateBadge({ state }: { state: string }) {
  const tone = stateTone(state);
  return (
    <span
      className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded border px-1.5 py-0.5 text-[0.6875rem] font-medium uppercase tracking-wide ${TONE_TEXT[tone]} ${TONE_BORDER[tone]}`}
    >
      <span
        aria-hidden
        className={`inline-block size-[7px] rounded-full ${TONE_DOT[tone]} ${
          state === "running" ? "animate-pulse" : ""
        }`}
      />
      {state.replace(/_/g, " ")}
    </span>
  );
}

export function QuietBadge({ text, title }: { text: string; title?: string }) {
  return (
    <span
      title={title}
      className="inline-flex items-center whitespace-nowrap rounded border border-line px-1.5 py-0.5 text-[0.6875rem] font-medium uppercase tracking-wide text-ink-soft"
    >
      {text}
    </span>
  );
}