import { ArrowRight } from "lucide-react";
import { useEffect, useState } from "react";
import { ActivityDock } from "./components/ActivityDock";
import { GlassCard } from "./components/bits";
import { Sidebar } from "./components/Sidebar";
import { Toaster } from "./components/Toaster";
import { NotifyProvider } from "./lib/notify";
import { ThemeProvider } from "./lib/theme";
import { ClipEditorPage } from "./pages/ClipEditorPage";
import { ClipPostingPage } from "./pages/ClipPostingPage";
import { GpuPage } from "./pages/GpuPage";
import { JobDetailPage } from "./pages/JobDetailPage";
import { HomePage } from "./pages/HomePage";
import { PostsPage } from "./pages/PostsPage";
import { ProjectsPage } from "./pages/ProjectsPage";
import { StudioPage } from "./pages/StudioPage";
import { StudioPreviewPage } from "./pages/StudioPreviewPage";
import { UsersPage } from "./pages/UsersPage";

/** App shell (card R1 + R2): sidebar (R-c collapse) + content + Activity
 * dock (R-b) + toasts (hxflash parity).
 *
 * Router: deliberately hand-rolled — the card approved React/Vite/
 * Tailwind/lucide/Recharts only, and a hash router is ~15 lines. Swap
 * in a real router only if a lane ever needs nested routes. Routes:
 *   #/            the real Home (D2, D-D2-1: create panel + quick-start
 *                 recipes + needs-you + recent projects/clips; the old
 *                 jobs list is retired — project management lives at
 *                 #/projects)
 *   #/projects    my projects — the project view layer (D1: grid/list,
 *                 search, state filters, sort over the same jobs envelope)
 *   #/assets      asset library (honest under-construction stub until D3)
 *   #/job/<id>    job detail (mutation parity, lane R2)
 *   #/job/<id>/studio[/<stage>]  studio workspace (studio-redesign S2)
 *   #/clip/<id>   player-first clip editor (lane R3)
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
  /* the studio family (job id + optional stage suffix) must be matched
     BEFORE the bare job route consumes the path (R4 /posting lesson).
     The bare-job regex is anchored `$`, so this is belt-and-braces —
     the pin test makes the precedence explicit. */
  const studioMatch = /^#\/job\/([^/]+)\/studio(?:\/([a-z]+))?$/.exec(route);
  const studioJobId = studioMatch ? decodeURIComponent(studioMatch[1]) : null;
  const studioStage = studioMatch && studioMatch[2] ? studioMatch[2] : "source";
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
      <Sidebar route={route} />
      <div className="min-w-0 flex-1">
        <main className="mx-auto w-full max-w-4xl px-4 py-8 sm:px-6">
          {studioJobId ? (
            /* key = JOB only: a stage switch must NOT remount the page —
               the player lives here and playback has to survive tabs. */
            <StudioPage key={studioJobId} jobId={studioJobId} stage={studioStage} />
          ) : jobId ? (
            <JobDetailPage key={jobId} jobId={jobId} />
          ) : postingClipId ? (
            <ClipPostingPage key={postingClipId} clipId={postingClipId} />
          ) : clipId ? (
            <ClipEditorPage key={clipId} clipId={clipId} />
          ) : route === "#/projects" ? (
            /* D1 (D-D1-1): the dedicated project view — the absorption
               point promised in D-D1-1 shipped in D2 (D-D2-1). */
            <ProjectsPage />
          ) : route === "#/assets" ? (
            <AssetLibraryStub />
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
      <ActivityDock />
    </div>
  );
}

/** D-D0-1 honest stub (the S2 StageStub precedent): the nav grammar ships
 * in D0, the real index ships in D3. No fake content, no fabricated rows —
 * just what the page will be and where media lives today. */
function AssetLibraryStub() {
  return (
    <GlassCard className="min-w-0 p-4 sm:p-6">
      <h1 className="text-2xl font-medium tracking-tight">Asset Library</h1>
      <p className="mt-2 max-w-prose text-sm text-ink-soft">
        Every source video, proxy, rendered clip and thumbnail on this server,
        indexed in one place. This view is under construction — media is
        reachable today from your projects.
      </p>
      <a
        href="#/projects"
        className="mt-3 inline-flex items-center gap-1 text-xs font-medium text-ink hover:text-accent-deep"
      >
        browse projects <ArrowRight size={11} aria-hidden />
      </a>
    </GlassCard>
  );
}

export default function App() {
  return (
    <ThemeProvider>
      <NotifyProvider>
        <Shell />
      </NotifyProvider>
    </ThemeProvider>
  );
}