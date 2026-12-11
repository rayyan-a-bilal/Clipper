import { useEffect, useState } from "react";
import { ActivityDock } from "./components/ActivityDock";
import { Sidebar } from "./components/Sidebar";
import { Toaster } from "./components/Toaster";
import { NotifyProvider } from "./lib/notify";
import { ClipEditorPage } from "./pages/ClipEditorPage";
import { JobDetailPage } from "./pages/JobDetailPage";
import { JobsPage } from "./pages/JobsPage";

/** App shell (card R1 + R2): sidebar (R-c collapse) + content + Activity
 * dock (R-b) + toasts (hxflash parity).
 *
 * Router: deliberately hand-rolled — the card approved React/Vite/
 * Tailwind/lucide/Recharts only, and a hash router is ~15 lines. Swap
 * in a real router only if a lane ever needs nested routes. Routes:
 *   #/            jobs list
 *   #/job/<id>    job detail (mutation parity, lane R2)
 *   #/clip/<id>   player-first clip editor (lane R3)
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
  const clipMatch = /^#\/clip\/([^/]+)$/.exec(route);
  const clipId = clipMatch ? decodeURIComponent(clipMatch[1]) : null;
  return (
    <div className="flex min-h-screen bg-paper font-sans text-ink">
      <Sidebar route={route} />
      <div className="min-w-0 flex-1">
        <main className="mx-auto w-full max-w-4xl px-4 py-8 sm:px-6">
          {jobId ? (
            <JobDetailPage key={jobId} jobId={jobId} />
          ) : clipId ? (
            <ClipEditorPage key={clipId} clipId={clipId} />
          ) : known ? (
            <JobsPage />
          ) : (
            <div className="rounded border border-line bg-white p-6 text-sm text-ink-soft">
              <p className="mb-2 font-medium text-ink">
                This page arrives in a later lane.
              </p>
              <p>
                The React build covers the jobs list, job detail and the clip
                editor so far — the rest of the dashboard is still on the{" "}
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
    <NotifyProvider>
      <Shell />
    </NotifyProvider>
  );
}