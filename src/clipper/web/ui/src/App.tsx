import { useEffect, useState } from "react";
import { ActivityDock } from "./components/ActivityDock";
import { Sidebar } from "./components/Sidebar";
import { Toaster } from "./components/Toaster";
import { NotifyProvider } from "./lib/notify";
import { ThemeProvider } from "./lib/theme";
import { ClipEditorPage } from "./pages/ClipEditorPage";
import { ClipPostingPage } from "./pages/ClipPostingPage";
import { GpuPage } from "./pages/GpuPage";
import { JobDetailPage } from "./pages/JobDetailPage";
import { JobsPage } from "./pages/JobsPage";
import { PostsPage } from "./pages/PostsPage";
import { StudioPreviewPage } from "./pages/StudioPreviewPage";
import { UsersPage } from "./pages/UsersPage";

/** App shell (card R1 + R2): sidebar (R-c collapse) + content + Activity
 * dock (R-b) + toasts (hxflash parity).
 *
 * Router: deliberately hand-rolled — the card approved React/Vite/
 * Tailwind/lucide/Recharts only, and a hash router is ~15 lines. Swap
 * in a real router only if a lane ever needs nested routes. Routes:
 *   #/            jobs list
 *   #/job/<id>    job detail (mutation parity, lane R2)
 *   #/clip/<id>   player-first clip editor (lane R3)
 *   #/posts       posting outbox (lane R4)
 *   #/clip/<id>/posting  clip posting sheet (lane R4)
 *   #/gpu         GPU monitor (lane R4)
 *   #/users       users admin (lane R4, admin-gated server-side)
 *   #/studio-preview  dev-only glass-primitive gallery (studio-redesign S0)
 * anything else falls back to the classic UI notice. */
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
  const known = route === "#/" || route === "" || route === "#";
  const jobMatch = /^#\/job\/([^/]+)$/.exec(route);
  const jobId = jobMatch ? decodeURIComponent(jobMatch[1]) : null;
  /* the /posting suffix must win over the bare clip-editor route. */
  const postingMatch = /^#\/clip\/([^/]+)\/posting$/.exec(route);
  const postingClipId = postingMatch ? decodeURIComponent(postingMatch[1]) : null;
  const clipMatch = /^#\/clip\/([^/]+)$/.exec(route);
  const clipId = clipMatch ? decodeURIComponent(clipMatch[1]) : null;
  return (
    <div className="flex min-h-screen bg-paper font-sans text-ink">
      <Sidebar route={route} />
      <div className="min-w-0 flex-1">
        <main className="mx-auto w-full max-w-4xl px-4 py-8 sm:px-6">
          {jobId ? (
            <JobDetailPage key={jobId} jobId={jobId} />
          ) : postingClipId ? (
            <ClipPostingPage key={postingClipId} clipId={postingClipId} />
          ) : clipId ? (
            <ClipEditorPage key={clipId} clipId={clipId} />
          ) : route === "#/posts" ? (
            <PostsPage />
          ) : route === "#/gpu" ? (
            <GpuPage />
          ) : route === "#/users" ? (
            <UsersPage />
          ) : route === "#/studio-preview" ? (
            <StudioPreviewPage />
          ) : known ? (
            <JobsPage />
          ) : (
            <div className="rounded border border-line bg-card p-6 text-sm text-ink-soft">
              <p className="mb-2 font-medium text-ink">
                Unknown page.
              </p>
              <p>
                The React build covers the jobs list, job detail, clip editor,
                outbox, posting, GPU monitor and users — anything else is still
                on the{" "}
                <a href="/" className="underline decoration-line hover:text-ink">
                  classic UI
                </a>
                .
              </p>
            </div>
          )}
        </main>
      </div>
      <Toaster />
      <ActivityDock />
    </div>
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