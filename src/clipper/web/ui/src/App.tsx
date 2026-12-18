import { useEffect, useState } from "react";
import { MotionConfig } from "framer-motion";
import { ActivityDock } from "./components/ActivityDock";
import { NavDrawer } from "./components/NavDrawer";
import { Toaster } from "./components/Toaster";
import { parseStudioRoute } from "./lib/studionav";
import { NotifyProvider } from "./lib/notify";
import { ThemeProvider } from "./lib/theme";
import { AssetLibraryPage } from "./pages/AssetLibraryPage";
import { ClipRedirect } from "./components/ClipRedirect";
import { ClipPostingPage } from "./pages/ClipPostingPage";
import { GpuPage } from "./pages/GpuPage";
import { JobDetailPage } from "./pages/JobDetailPage";
import { HomePage } from "./pages/HomePage";
import { PostsPage } from "./pages/PostsPage";
import { ProjectsPage } from "./pages/ProjectsPage";
import { StudioPage } from "./pages/StudioPage";
import { StudioPreviewPage } from "./pages/StudioPreviewPage";
import { SourcesPage } from "./pages/SourcesPage";
import { UsersPage } from "./pages/UsersPage";

/** App shell (card R1 + R2; SP-5 D-SHAFT-1): right-edge nav drawer +
 * trigger cluster + content + Activity dock (R-b) + toasts (hxflash
 * parity). The persistent left rail is RETIRED — its content lives in
 * components/NavDrawer.tsx (the ONE right-hand click drawer, both
 * breakpoints). The shell owns BOTH drawer states so they are MUTUALLY
 * EXCLUSIVE: opening one closes the other (one right-hand surface at a
 * time — the D-SHAFT-1 collision rule); the drawers overlay, content
 * never reflows (120fps law).
 *
 * Router: deliberately hand-rolled — the card approved React/Vite/
 * Tailwind/lucide/Recharts only, and a hash router is ~15 lines. Swap
 * in a real router only if a lane ever needs nested routes. Routes:
 *   #/            the real Home (D2, D-D2-1; F1: create panel +
 *                 quick-start recipes + an attention ROUTE + recent
 *                 projects/clips — NO job list; project management
 *                 lives at #/projects)
 *   #/projects    my projects — the project view layer (D1: grid/list,
 *                 search, state filters, sort over the same jobs
 *                 envelope). `?filter=<key>` deep link (F1): seeds the
 *                 state filter — the Home attention chip rides it.
 *   #/assets      asset library — the honest disk index (D3, D-D3-3:
 *                 read-only GET /api/ui/assets over sources/proxies/
 *                 rendered clips/thumbnails/captions)
 *   #/job/<id>    job detail (mutation parity, lane R2)
 *   #/job/<id>/studio[/<stage>][/clip/<clipId>]
 *                 studio workspace (studio-redesign S2; the clip tail
 *                 is the UX-3 selection channel — D-UX3-1)
 *   #/clip/<id>   retired editor route — the CF-5 redirect shim
 *                 (resolves the clip's job + the frozen destination
 *                 law, lands in the studio; D-CF-5-1)
 *   #/posts       posting outbox (lane R4)
 *   #/clip/<id>/posting  clip posting sheet (lane R4)
 *   #/gpu         GPU monitor (lane R4)
 *   #/users       users admin (lane R4, admin-gated server-side)
 *   #/studio-preview  dev-only glass-primitive gallery (studio-redesign S0)
 * anything else renders Home (UI-RETIREMENT T1a: the classic UI fallback
 * notice is gone — there is nothing left to fall back to). */
function useHashRoute(): string {
  const [hash, setHash] = useState(() => window.location.hash || "#/");
  useEffect(() => {
    const onChange = () => setHash(window.location.hash || "#/");
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return hash;
}

function Shell() {
  const route = useHashRoute();
  /* SP-5 mutual exclusion (D-SHAFT-1): one right-hand surface at a time. */
  const [navOpen, setNavOpen] = useState(false);
  const [dockOpen, setDockOpen] = useState(false);
  const toggleNav = () => {
    setDockOpen(false);
    setNavOpen((o) => !o);
  };
  const toggleDock = () => {
    setNavOpen(false);
    setDockOpen((o) => !o);
  };
  /* the studio family (job id + optional stage + optional /clip/<id>
     selection tail — UX-3 D-UX3-1) is parsed by the ONE grammar copy in
     lib/studionav.ts and must be matched BEFORE the bare job route
     consumes the path (R4 /posting lesson). The bare-job regex is
     anchored `$`, so this is belt-and-braces — the pin tests make the
     precedence explicit. */
  const studio = parseStudioRoute(route);
  const studioJobId = studio ? studio.jobId : null;
  const studioStage = studio?.stage ?? "source";
  const studioClipId = studio?.clipId ?? null;
  const jobMatch = /^#\/job\/([^/]+)$/.exec(route);
  const jobId = jobMatch ? decodeURIComponent(jobMatch[1]) : null;
  /* the /posting suffix must win over the bare clip-editor route. */
  const postingMatch = /^#\/clip\/([^/]+)\/posting$/.exec(route);
  const postingClipId = postingMatch ? decodeURIComponent(postingMatch[1]) : null;
  const clipMatch = /^#\/clip\/([^/]+)$/.exec(route);
  const clipId = clipMatch ? decodeURIComponent(clipMatch[1]) : null;
  return (
    <div className="relative flex min-h-dvh bg-env font-sans text-ink">
      {/* S1 (studio-redesign): LEVEL-1 ambient environment — near-black/
       * wash page backdrop + two extremely muted fixed light washes behind
       * every surface. Washes are SOLID low-alpha layers blurred via
       * filter (D1 amendment — never gradient syntax), static (motion +
       * GPU discipline: no animated backgrounds), and paint behind content
       * via negative z. The glass sidebar/dock then float above them. */}
      <div
        id="env-layer"
        aria-hidden
        className="pointer-events-none fixed inset-0 -z-10 overflow-hidden"
      >
        <div
          id="env-wash-a"
          className="absolute -left-[15%] -top-[25%] size-[65vmax] rounded-full bg-ambient-a blur-[90px]"
        />
        <div
          id="env-wash-b"
          className="absolute -bottom-[30%] -right-[15%] size-[55vmax] rounded-full bg-ambient-b blur-[110px]"
        />
      </div>
      <NavDrawer
        open={navOpen}
        dockOpen={dockOpen}
        route={route}
        onToggle={toggleNav}
        onClose={() => setNavOpen(false)}
      />
      <div className="min-w-0 flex-1">
        <main className="mx-auto w-full max-w-4xl px-4 py-8 sm:px-6">
          {studioJobId ? (
            /* key = JOB only: a stage switch must NOT remount the page —
               the player lives here and playback has to survive tabs.
               The clip selection rides as a prop (URL is the ONE channel,
               UX-3 D-UX3-1) — it never remounts the page either. */
            <StudioPage
              key={studioJobId}
              jobId={studioJobId}
              stage={studioStage}
              clipId={studioClipId}
            />
          ) : jobId ? (
            <JobDetailPage key={jobId} jobId={jobId} />
          ) : postingClipId ? (
            <ClipPostingPage key={postingClipId} clipId={postingClipId} />
          ) : clipId ? (
            /* CF-5 (D-CF-5-1): the editor page retired — old deep links
               ride the honest redirect shim into the studio. */
            <ClipRedirect key={clipId} clipId={clipId} />
          ) : route === "#/projects" || route.startsWith("#/projects?") ? (
            /* D1 (D-D1-1): the dedicated project view — the absorption
               point promised in D-D1-1 shipped in D2 (D-D2-1). The
               query form (`?filter=<key>`, product-refinement F1) is the
               Home attention chip's deep link — ProjectsPage seeds its
               filter from it (unknown keys → "all"). */
            <ProjectsPage />
          ) : route === "#/sources" || route.startsWith("#/sources?") ? (
            /* SX-1 (sources-vault-2026-12-16): the vault — imported
               sources WITHOUT jobs (D-SX1-2). SX-2 (D-SX2-6): the
               query form (`?source=<id>`, the studio head's deep link)
               routes here too — SourcesPage seeds its focus filter
               (unknown id → full grid, F1 precedent). */
            <SourcesPage />
          ) : route === "#/assets" ? (
            <AssetLibraryPage />
          ) : route === "#/posts" ? (
            <PostsPage />
          ) : route === "#/gpu" ? (
            <GpuPage />
          ) : route === "#/users" ? (
            <UsersPage />
          ) : route === "#/studio-preview" ? (
            <StudioPreviewPage />
          ) : (
            <HomePage />
          )}
        </main>
      </div>
      <Toaster />
      <ActivityDock
        open={dockOpen}
        onToggle={toggleDock}
        onClose={() => setDockOpen(false)}
      />
    </div>
  );
}

export default function App() {
  return (
    <ThemeProvider>
      <NotifyProvider>
        {/* SP-8 (motion foundation, D-SP5-1 GO): framer-motion enters at
         * the App root ONLY — MotionConfig makes every animated component
         * honor the OS reduced-motion preference, pairing honestly with
         * the index.css kill-switch (audit M16 extension). The shared
         * tokens/variants live in lib/motion.ts; no component consumes
         * framer yet (SP-5 drawer / SP-9 showcase / SP-10 reflow do). */}
        <MotionConfig reducedMotion="user">
          <Shell />
        </MotionConfig>
      </NotifyProvider>
    </ThemeProvider>
  );
}