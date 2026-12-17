/** DEV-ONLY gallery for the S0 glass primitives (studio-redesign card
 * S0, `#/studio-preview`): every material primitive + the codified
 * interaction states, rendered on real tokens in both themes. This is NOT
 * a product surface — S1 reskins the real shell with these; the page is
 * the visual reference + the CDP verification target for the lane. */
import { useState } from "react";
import { GlassCard, GlassPanel, GlassTabs, PillInput } from "../components/bits";
/* SP-11 (D-SP11-1): the dev gallery demos the PRIMITIVE — every
 * button below rides GlassButton so the reference stays honest. */
import { GlassButton } from "../components/GlassButton";

const STAGES = [
  { id: "source", label: "Source" },
  { id: "discover", label: "Discover" },
  { id: "reframe", label: "Reframe" },
  { id: "captions", label: "Captions" },
  { id: "export", label: "Export" },
];

const CAPTION_TABS = [
  { id: "presets", label: "Presets" },
  { id: "font", label: "Font" },
  { id: "effects", label: "Effects" },
];

export function StudioPreviewPage() {
  const [stage, setStage] = useState("source");
  const [captionTab, setCaptionTab] = useState("presets");
  const [url, setUrl] = useState("");

  return (
    <div className="space-y-6">
      <header>
        <p className="text-[0.6875rem] font-semibold uppercase tracking-wide text-ink-soft">
          Dev gallery · studio-redesign S0
        </p>
        <h1 className="mt-1 text-3xl font-semibold tracking-tight text-ink">
          Glass primitives
        </h1>
      </header>

      {/* Level-2 workspace with a level-3 pill tab strip + pill intake */}
      <GlassPanel className="p-5 sm:p-6">
        <GlassTabs tabs={STAGES} active={stage} onSelect={setStage} label="Studio stages" />
        <div className="mt-4 flex min-w-0 flex-col gap-3 sm:flex-row">
          <PillInput
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            placeholder="Drop a video link…"
            aria-label="Video URL"
          />
          <GlassButton type="button" variant="primary" size="md" className="shrink-0">
            Get clips
          </GlassButton>
        </div>
        <p className="mt-2 text-xs text-ink-soft">
          Stage selected: {stage} — switching tabs never touches this input.
        </p>
      </GlassPanel>

      {/* grid-cols-1 is LOAD-BEARING at 390px: an implicit auto track sizes
       * to the tab strip's min-content and blows the viewport (phone-fit
       * law) — explicit cols-1/2 emit minmax(0,1fr) tracks. */}
      <div className="grid min-w-0 grid-cols-1 gap-4 sm:grid-cols-2">
        {/* Level-2 card + a floating control + hover states */}
        <GlassCard className="p-4">
          <p className="text-sm font-semibold text-ink">GlassCard — level 2 (r2 standalone)</p>
          <p className="mt-1 text-sm text-ink-soft">
            Hover: the edge lightens and the blur steps up (+2px). Press: scale .97.
          </p>
          <GlassButton type="button" size="md" className="mt-3">
            Floating control
          </GlassButton>
        </GlassCard>

        {/* The codified states: default / selected / disabled / busy */}
        <GlassCard className="p-4">
          <p className="text-sm font-semibold text-ink">Standard states</p>
          <div className="mt-3 flex flex-wrap gap-2">
            <GlassButton type="button" size="md" className="h-9">
              Default
            </GlassButton>
            <GlassButton type="button" size="md" active aria-pressed="true" className="h-9">
              Selected
            </GlassButton>
            <GlassButton type="button" size="md" disabled className="h-9">
              Disabled
            </GlassButton>
            <span className="glass-ctl inline-flex items-center gap-2 rounded-pill border border-glass-edge bg-glass-2 px-3 py-1.5 text-sm text-ink">
              <span aria-hidden className="size-2 animate-pulse rounded-full bg-accent" />
              Busy
            </span>
          </div>
          <div className="mt-4">
            <GlassTabs
              tabs={CAPTION_TABS}
              active={captionTab}
              onSelect={setCaptionTab}
              label="Caption panel tabs"
            />
          </div>
        </GlassCard>
      </div>

      {/* D1 amendment 2 — the CONCENTRIC law demo: the panel (24px) publishes
       * --glass-outer-r + --glass-pad (12px); the nested card computes
       * calc(24 − 12) = 12px, and the media block subtracts its own inset. */}
      <GlassPanel className="p-3" sheen={false}>
        <GlassCard className="p-4">
          <p className="text-sm font-semibold text-ink">
            Concentric — 24px outer − 12px pad = 12px inner
          </p>
          <p className="mt-1 text-sm text-ink-soft">
            The media block below subtracts its 8px inset from the same chain
            (24 − 12 − 8 = 4px). Radii never kink at the corners.
          </p>
          <div
            id="s0-nested-media"
            className="mt-3 flex h-24 w-full items-center justify-center rounded-[calc(var(--glass-outer-r)-var(--glass-pad)-8px)] bg-card/60 text-xs text-ink-soft"
          >
            nested media — 4px radius
          </div>
        </GlassCard>
      </GlassPanel>

      <p className="text-xs text-ink-soft">
        Light and dark themes retune every glass alpha — toggle the theme in
        the sidebar; both must render these surfaces correctly.
      </p>
    </div>
  );
}