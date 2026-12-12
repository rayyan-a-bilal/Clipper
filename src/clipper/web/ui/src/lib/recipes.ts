/** O1 (opus-intake card, docs/spec/cards/opus-intake-2026-12-12.md):
 * the recipe table — a CLIENT-SIDE PRESET vocabulary over the knobs the
 * server ALREADY honors (`sources.parse_job_knobs`: client / niche /
 * mode / captions / format). A recipe may only set real knobs — no new
 * backend concept, no lying control.
 *
 * Honesty rules (card §Recipes + decisions D2/D3):
 *  - "live" recipes preset exactly today's pipeline behavior;
 *  - "coming" recipes (AI b-roll, clean up recording) are VISIBLE but
 *    DISABLED with a soon badge and carry ZERO knobs — there is nothing
 *    real to preset yet;
 *  - the two ROADMAP recipes the user deferred ("maybe in the future",
 *    per the card §Recipes table) are deliberately absent — they surface
 *    only when a pipeline lane for them exists. */

export type RecipeMode = "smart" | "quick";
export type RecipeFormat = "tiktok" | "landscape" | "square";

/** The subset of the server knob vocabulary a recipe may preset. */
export interface RecipeKnobs {
  mode?: RecipeMode;
  niche?: string;
  captions?: "yes" | "no";
  format?: RecipeFormat;
}

export interface Recipe {
  id: string;
  label: string;
  /** Honest one-liner shown under the dropdown for the selection. */
  hint: string;
  status: "live" | "coming";
  /** EMPTY for coming recipes — a disabled option that carries knobs
   * would invite "just let me submit it" (the pin enforces {}). */
  knobs: RecipeKnobs;
}

/** Order = dropdown order. The first entry is the neutral default:
 * custom knobs, no preset (today's S3 pill anatomy survives — D3). */
export const RECIPES: Recipe[] = [
  {
    id: "custom",
    label: "Custom knobs",
    hint: "No preset — set the individual options below.",
    status: "live",
    knobs: {},
  },
  {
    id: "gaming",
    label: "Clip gaming streams",
    hint: "Smart scoring pass for gaming content.",
    status: "live",
    knobs: { mode: "smart", niche: "gaming" },
  },
  {
    id: "longvideo",
    label: "Clip long video",
    hint: "Full scoring pass — best for long recordings.",
    status: "live",
    knobs: { mode: "smart" },
  },
  {
    id: "autoedit",
    label: "Auto-edit talking videos",
    hint: "Quick mode — split into clips fast, no scoring pass.",
    status: "live",
    knobs: { mode: "quick" },
  },
  {
    id: "captions",
    label: "Add captions",
    hint: "Burned-in karaoke captions — the toggle stays reachable below.",
    status: "live",
    knobs: { captions: "yes" },
  },
  {
    id: "reframe",
    label: "Reframe social edits",
    hint: "Output-format preset — smart reframe arrives in a later update.",
    status: "live",
    knobs: { format: "tiktok" },
  },
  {
    id: "broll",
    label: "AI b-roll",
    hint: "Coming soon — not in the pipeline yet.",
    status: "coming",
    knobs: {},
  },
  {
    id: "cleanup",
    label: "Clean up recording",
    hint: "Coming soon — filler/dead-air removal is not in the pipeline yet.",
    status: "coming",
    knobs: {},
  },
];

export function recipeById(id: string): Recipe | undefined {
  return RECIPES.find((r) => r.id === id);
}