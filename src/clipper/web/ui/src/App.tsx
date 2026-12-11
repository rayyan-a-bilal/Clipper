import { useEffect, useState } from "react";
import { Clapperboard } from "lucide-react";

/** R0 scaffold (docs/spec/cards/ui-react-2026-12-10.md): proves the full
 * stack is wired — React + TS + Tailwind + lucide — and that the SPA can
 * reach its first JSON endpoint (`GET /api/ui/jobs`). The real jobs page
 * lands in lane R1; this panel is deliberately a smoke test, not a UI. */

interface UiJob {
  job_id: string;
  source_path: string;
  niche: string | null;
  state: string;
  mode: string;
  format: string | null;
  created_at: string;
  clip_count: number;
}

interface JobsEnvelope {
  schema_version: number;
  jobs: UiJob[];
}

export default function App() {
  const [jobs, setJobs] = useState<UiJob[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetch("/api/ui/jobs")
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json() as Promise<JobsEnvelope>;
      })
      .then((data) => setJobs(data.jobs))
      .catch((e: Error) => setError(e.message));
  }, []);

  return (
    <main className="min-h-screen bg-paper text-ink font-sans p-8">
      <div className="mx-auto max-w-3xl">
        <h1 className="flex items-center gap-2 text-xl font-semibold">
          <Clapperboard className="text-accent-deep" size={22} aria-hidden />
          ClipperQC <span className="text-ink-soft font-normal">— ui scaffold (R0)</span>
        </h1>
        <div className="mt-6 border border-line bg-white p-4 text-sm">
          {error && <p className="text-red-700">jobs API unreachable: {error}</p>}
          {!error && jobs === null && <p className="text-ink-soft">loading jobs…</p>}
          {jobs !== null && (
            <p>
              /api/ui/jobs OK — <strong>{jobs.length}</strong> job
              {jobs.length === 1 ? "" : "s"} in the database.
            </p>
          )}
        </div>
      </div>
    </main>
  );
}