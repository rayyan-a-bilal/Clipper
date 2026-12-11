/** App shell sidebar (card R1 + requirement R-c: desktop collapse,
 * persisted). Icon rail on phones (≤768px) and when collapsed; full
 * 240px width on desktop when expanded.
 *
 * S1 (studio-redesign): the sidebar is a LEVEL-2 glass surface — glass-1
 * fill, the codified backdrop (blur + saturate), a fine translucent edge.
 * Behaviour is untouched: collapse persistence, theme toggle, admin gating
 * and the ≤768px rail are exactly the R1/R4 logic; only the material
 * classes changed. */
import {
  Clapperboard,
  Cpu,
  ListFilter,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  ArrowUpRight,
  Send,
  Sun,
  Users,
} from "lucide-react";
import { useEffect, useState } from "react";
import { getJson, type UiMe } from "../lib/api";
import { useTheme } from "../lib/theme";

const KEY = "clipper.ui.sidebar";

export function Sidebar({ route }: { route: string }) {
  const [collapsed, setCollapsed] = useState(
    () => localStorage.getItem(KEY) === "collapsed",
  );
  /* P1 (ui-polish card): dark default, persisted toggle. The pre-paint
   * bootstrap in index.html owns first paint; this owns later flips. */
  const { theme, toggle: toggleTheme } = useTheme();
  /* R4: identity for the admin-only nav items. COSMETIC gating only —
     /api/ui/users and /api/ui/gpu/power re-check the gate server-side
     (the classic lane's S1 rule, restated in the card). */
  const [me, setMe] = useState<UiMe | null>(null);
  useEffect(() => {
    getJson<UiMe>("/api/ui/me")
      .then(setMe)
      .catch(() => setMe(null));
  }, []);

  function toggle() {
    setCollapsed((c) => {
      const next = !c;
      localStorage.setItem(KEY, next ? "collapsed" : "open");
      return next;
    });
  }

  const navItem = (
    href: string,
    active: boolean,
    Icon: typeof ListFilter,
    label: string,
  ) => (
    <a
      href={href}
      aria-current={active ? "page" : undefined}
      title={collapsed ? label : undefined}
      className={`flex items-center gap-3 rounded px-3 py-2 text-sm font-medium ${
        active
          ? "bg-accent/10 text-accent-deep"
          : "text-ink-soft hover:bg-paper hover:text-ink"
      }`}
    >
      <Icon size={18} aria-hidden className="shrink-0" />
      {!collapsed && <span className="hidden truncate md:inline">{label}</span>}
    </a>
  );

  return (
    <aside
      className={`sticky top-0 flex h-screen shrink-0 flex-col gap-1 border-r border-glass-edge bg-glass-1 glass-surface p-2 transition-[width] duration-150 ${
        collapsed ? "w-16" : "w-16 md:w-60"
      }`}
      aria-label="primary"
    >
      <div className="flex items-center gap-2 px-2 py-3 text-ink" title="ClipperQC">
        <Clapperboard size={20} aria-hidden className="shrink-0 text-accent-deep" />
        {!collapsed && (
          <span className="hidden truncate text-sm font-semibold md:inline">
            ClipperQC
          </span>
        )}
      </div>
      <nav className="flex flex-col gap-1" aria-label="pages">
        {navItem("#/", route === "#/" || route === "" || route === "#", ListFilter, "Jobs")}
        {navItem("#/posts", route === "#/posts", Send, "Outbox")}
        {me?.admin && navItem("#/gpu", route === "#/gpu", Cpu, "GPUs")}
        {me?.admin && navItem("#/users", route === "#/users", Users, "Users")}
      </nav>
      <div className="mt-auto flex flex-col gap-1">
        <button
          type="button"
          onClick={toggleTheme}
          title={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
          aria-pressed={theme === "dark"}
          className={`flex items-center gap-3 rounded px-3 py-2 text-sm text-ink-soft hover:bg-paper hover:text-ink ${
            collapsed ? "justify-center px-0" : ""
          }`}
        >
          {theme === "dark" ? (
            <Sun size={16} aria-hidden className="shrink-0" />
          ) : (
            <Moon size={16} aria-hidden className="shrink-0" />
          )}
          {!collapsed && (
            <span className="hidden md:inline">{theme === "dark" ? "Light mode" : "Dark mode"}</span>
          )}
        </button>
        <a
          href="/"
          title={collapsed ? "Classic UI" : undefined}
          className={`flex items-center gap-3 rounded px-3 py-2 text-sm text-ink-soft hover:bg-paper hover:text-ink ${
            collapsed ? "justify-center px-0" : ""
          }`}
        >
          <ArrowUpRight size={16} aria-hidden className="shrink-0" />
          {!collapsed && <span className="hidden md:inline">Classic UI</span>}
        </a>
        <button
          type="button"
          onClick={toggle}
          title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          aria-pressed={collapsed}
          className={`flex items-center gap-3 rounded px-3 py-2 text-sm text-ink-soft hover:bg-paper hover:text-ink ${
            collapsed ? "justify-center px-0" : ""
          }`}
        >
          {collapsed ? (
            <PanelLeftOpen size={16} aria-hidden className="shrink-0" />
          ) : (
            <PanelLeftClose size={16} aria-hidden className="shrink-0" />
          )}
          {!collapsed && <span className="hidden md:inline">Collapse</span>}
        </button>
      </div>
    </aside>
  );
}