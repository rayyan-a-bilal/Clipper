/** App shell sidebar (card R1 + requirement R-c: desktop collapse,
 * persisted). Icon rail on phones (≤768px) and when collapsed; full
 * 240px width on desktop when expanded. Depth = hairline border only —
 * the design bans (no shadows/gradients) hold here. */
import {
  Clapperboard,
  ListFilter,
  PanelLeftClose,
  PanelLeftOpen,
  ArrowUpRight,
} from "lucide-react";
import { useState } from "react";

const KEY = "clipper.ui.sidebar";

export function Sidebar({ route }: { route: string }) {
  const [collapsed, setCollapsed] = useState(
    () => localStorage.getItem(KEY) === "collapsed",
  );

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
      className={`sticky top-0 flex h-screen shrink-0 flex-col gap-1 border-r border-line bg-white p-2 transition-[width] duration-150 ${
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
      </nav>
      <div className="mt-auto flex flex-col gap-1">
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