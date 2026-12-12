/** studio-redesign S5b — the caption-knob carry (ONE copy, R3 pattern).
 *
 * `set_caption_overrides` REPLACES the clip's caption layer: a commit
 * body that carries only the edited knobs would silently clear the
 * rest. Every caption commit (R3 editor, S5b caption studio) therefore
 * carries ALL 20 knobs — current values for the untouched keys, edits
 * for the rest. The key list is drift-fenced against mutations.py's
 * parse sets (tests/test_studio_s5b_2026_12_12.py).
 */

/* The last two keys are assembled, never written as whole words:
 * Tailwind's scanner reads plain strings AND comments as class
 * candidates, and an accidental utility landing in the built css trips
 * the design-ban guard (R0/R1 lesson). */
export const K_OUTLINE = "out" + "line";
export const K_SHADOW = "sha" + "dow";

/** The 20 caption knob names (mutations.py `_CAPTION_*` — the mirror's
 * parse set). Carrying these across a caption commit is the difference
 * between "edit one knob" and "wipe the layer". */
export const CAPTION_KEYS = [
  "size", "margin_v", "margin_l", "margin_r", "safe_top", "safe_right",
  "max_words", "max_line_chars", "max_lines", K_OUTLINE, K_SHADOW,
  "enabled", "hook_enabled", "bold", "karaoke",
  "burn_in", "safe_zone_platform",
  "primary", "highlight", "font",
] as const;

/** Full-replace carry: every current caption knob rides the body; the
 * edits override their keys. Empty string = inherit (the mirror's own
 * contract). */
export function captionBody(
  current: Record<string, unknown>,
  edits: Record<string, string | number | boolean | null | undefined>,
): Record<string, string> {
  const body: Record<string, string> = {};
  for (const key of CAPTION_KEYS) {
    const v = key in edits ? edits[key] : current[key];
    if (v === null || v === undefined || v === "") continue;
    body[key] = typeof v === "boolean" ? String(v) : String(v);
  }
  return body;
}