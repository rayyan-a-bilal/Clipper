/** Users admin page (card ui-react-2026-12-10, lane R4) — the classic
 * /users surface over the JSON mirrors: GET /api/ui/users + add/role/
 * remove.
 *
 * Security posture inherited from the classic lane (gpu-roles card S1):
 * the server gates EVERY call (403 for non-admins, hidden nav is
 * cosmetic); the CORE last-admin guard is the only lockout protection
 * (its 422 text renders verbatim); an admin cannot delete themself
 * (403). No signup, no password change — accounts are admin-managed. */
import { ShieldCheck, Trash2, UserPlus } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import {
  getJson,
  postApi,
  type UiUsersEnvelope,
} from "../lib/api";
import { GlassCard, PillInput } from "../components/bits";
import { useNotify } from "../lib/notify";

/* D-F3-2: the established glass control material (CaptionsStage /
 * ExportStage precedent) — interaction states live once in index.css.
 * D-F3-3: text inputs are the S0 PillInput; selects take the same glass
 * material at their native density. */
const btnCls =
  "glass-ctl inline-flex items-center gap-1.5 rounded-r1 border border-glass-edge bg-glass-2 glass-surface-strong px-2 py-1 text-[0.6875rem] font-semibold text-ink";
const selectCls =
  "glass-ctl h-10 rounded-pill border border-glass-edge bg-glass-2 glass-surface-strong px-3 text-sm text-ink";

export function UsersPage() {
  const { toast } = useNotify();
  const [env, setEnv] = useState<UiUsersEnvelope | null>(null);
  const [denied, setDenied] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [newName, setNewName] = useState("");
  const [newPw, setNewPw] = useState("");
  const [newRole, setNewRole] = useState("user");

  const load = useCallback(async () => {
    try {
      setEnv(await getJson<UiUsersEnvelope>("/api/ui/users"));
      setDenied(false);
      setError(null);
    } catch (e) {
      const msg = e instanceof Error ? e.message : "could not load users";
      if ((e as { status?: number }).status === 403) setDenied(true);
      else setError(msg);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function act(key: string, url: string, data: Record<string, string> = {}) {
    setBusy(key);
    try {
      const r = await postApi(url, data);
      toast(r.message || "done", "ok");
      await load();
    } catch (e) {
      toast(e instanceof Error ? e.message : "action failed", "err");
    } finally {
      setBusy(null);
    }
  }

  if (denied) {
    return (
      <GlassCard className="min-w-0 p-6 text-sm text-ink-soft">
        <p className="mb-1 font-semibold text-ink">Admin only</p>
        <p>
          Account management needs an admin account. The gate is server-side —
          this page simply cannot load yours.
        </p>
      </GlassCard>
    );
  }

  const current = env?.current ?? "";

  return (
    <div className="flex min-w-0 flex-col gap-4" data-role="users-page">
      <div className="flex items-center justify-between gap-2">
        <h1 className="text-2xl font-medium tracking-tight">Users</h1>
      </div>

      {error && (
        <p className="rounded border border-err/40 bg-card px-3 py-2 text-xs text-err">{error}</p>
      )}

      <GlassCard className="min-w-0 overflow-x-auto">
        <table className="w-full min-w-[480px] text-sm">
          <thead>
            <tr className="border-b border-line text-left text-[0.6875rem] uppercase tracking-wide text-ink-soft">
              <th className="px-3 py-2 font-semibold">Username</th>
              <th className="px-3 py-2 font-semibold">Role</th>
              <th className="px-3 py-2 font-semibold">Created</th>
              <th className="px-3 py-2 font-semibold">Actions</th>
            </tr>
          </thead>
          <tbody>
            {(env?.users ?? []).map((u) => (
              <tr key={u.username} className="border-b border-line/60 last:border-0">
                <td className="px-3 py-2 font-mono text-xs">
                  {u.username}
                  {u.username === current && (
                    <span className="ml-1.5 rounded border border-line bg-paper px-1 py-0.5 font-sans text-[0.625rem] text-ink-soft">
                      you
                    </span>
                  )}
                </td>
                <td className="px-3 py-2">
                  <RoleCell
                    username={u.username}
                    role={u.role}
                    busy={busy !== null}
                    onCommit={(role) =>
                      void act(
                        `${u.username}:role`,
                        `/api/ui/users/${encodeURIComponent(u.username)}/role`,
                        { role },
                      )
                    }
                  />
                </td>
                <td className="px-3 py-2 text-xs text-ink-soft">{u.created_at ?? "—"}</td>
                <td className="px-3 py-2">
                  <button
                    type="button"
                    disabled={busy !== null || u.username === current}
                    onClick={() =>
                      void act(
                        `${u.username}:remove`,
                        `/api/ui/users/${encodeURIComponent(u.username)}/remove`,
                      )
                    }
                    className={btnCls}
                    title={
                      u.username === current
                        ? "you cannot delete your own account (classic rule)"
                        : "delete the account and its sessions"
                    }
                  >
                    <Trash2 size={11} aria-hidden /> remove
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </GlassCard>

      {/* create — admins only, no signup anywhere */}
      <GlassCard className="min-w-0 p-4">
        <h2 className="mb-2 flex items-center gap-1.5 text-[0.6875rem] font-semibold uppercase tracking-wide text-ink-soft">
          <UserPlus size={13} aria-hidden /> add user
        </h2>
        <div className="flex flex-col gap-2 sm:flex-row sm:items-end">
          <label className="flex min-w-0 flex-1 flex-col gap-1 text-xs font-semibold text-ink-soft">
            username
            <PillInput
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              autoComplete="off"
            />
          </label>
          <label className="flex min-w-0 flex-1 flex-col gap-1 text-xs font-semibold text-ink-soft">
            password
            <PillInput
              type="password"
              value={newPw}
              onChange={(e) => setNewPw(e.target.value)}
              autoComplete="new-password"
            />
          </label>
          <label className="flex flex-col gap-1 text-xs font-semibold text-ink-soft">
            role
            <select
              value={newRole}
              onChange={(e) => setNewRole(e.target.value)}
              className={selectCls}
            >
              <option value="user">user</option>
              <option value="admin">admin</option>
            </select>
          </label>
          <button
            type="button"
            disabled={busy !== null || newName.trim() === "" || newPw === ""}
            onClick={() =>
              void act("add", "/api/ui/users/add", {
                username: newName.trim(),
                password: newPw,
                role: newRole,
              }).then(() => {
                setNewName("");
                setNewPw("");
              })
            }
            className={btnCls}
          >
            <ShieldCheck size={11} aria-hidden /> create
          </button>
        </div>
        <p className="mt-2 text-xs text-ink-soft">
          The last-admin guard is in the CORE (not here): demoting the only
          admin is refused with the reason — promote another admin first.
        </p>
      </GlassCard>
    </div>
  );
}

function RoleCell({
  username,
  role,
  busy,
  onCommit,
}: {
  username: string;
  role: string;
  busy: boolean;
  onCommit: (role: string) => void;
}) {
  const [value, setValue] = useState(role);
  useEffect(() => setValue(role), [role]);
  return (
    <span className="flex items-center gap-1.5">
      <select
        value={value}
        onChange={(e) => setValue(e.target.value)}
        disabled={busy}
        aria-label={`role for ${username}`}
        className="glass-ctl rounded-r1 border border-glass-edge bg-glass-2 glass-surface-strong px-1.5 py-1 text-xs text-ink"
      >
        <option value="user">user</option>
        <option value="admin">admin</option>
      </select>
      {value !== role && (
        <button type="button" disabled={busy} onClick={() => onCommit(value)} className={btnCls}>
          save
        </button>
      )}
    </span>
  );
}