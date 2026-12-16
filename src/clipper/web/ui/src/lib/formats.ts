/** SU-3 (studio-followups card, D-SU3-1) — the ONE output-format
 * picker vocabulary for the client. Every auto-clip surface (and the
 * intake Format select) renders its options from THIS list; a surface
 * that hand-writes option literals drifts the moment the server enum
 * grows (the NewJobForm `portrait45` defect this lane fixes).
 *
 * Drift law (Python fence, tests/test_studio_su3_2026_12_16.py):
 * set(values) must equal `sources._FORMAT_VALUES` — the enum-derived
 * validation copy. A future FormatPreset member makes the fence RED
 * until this list grows; members are never added by hand per surface.
 * Labels are human copy (the copy rule): ratio first, platform name
 * stays in the VALUE (the knob vocabulary), never in the UI text. */

export interface FormatOption {
  /** The server knob value (`FormatPreset` member — the ONE grammar). */
  value: string;
  /** Human label for the select (copy rule: no spec/platform jargon). */
  label: string;
}

/** Order = dropdown order (default first — it is the server default). */
export const FORMAT_OPTIONS: FormatOption[] = [
  { value: "tiktok", label: "vertical 9:16" },
  { value: "portrait45", label: "portrait 4:5" },
  { value: "landscape", label: "landscape 16:9" },
  { value: "square", label: "square 1:1" },
];

/** Honest label lookup: unknown value → the value itself (never a
 * fabricated label); empty/null → empty (the caller renders its own
 * sentinel copy). */
export function formatLabel(value: string | null | undefined): string {
  const v = (value ?? "").trim();
  if (!v) return "";
  return FORMAT_OPTIONS.find((o) => o.value === v)?.label ?? v;
}