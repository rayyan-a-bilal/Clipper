/** SP-5 shell drawer (card sources-polish-2026-12-16 §SP-5; audit
 * D-SHAFT-1): the ONE right-hand nav drawer, click-only, BOTH
 * breakpoints. The persistent left rail is RETIRED — this component
 * carries its content verbatim (identity chip on the /api/ui/me fetch,
 * the Create/Post/System sections, R4 admin gating, theme toggle); the
 * collapse machinery dies with the rail (a fixed-width drawer has
 * nothing to collapse).
 *
 * Grammar (D-SHAFT-1, binding): fixed right, w-72 max-w-[85vw], full
 * height, LEVEL-3 glass material (dock parity); scrim click-closes at
 * ALL breakpoints; Esc closes; focus moves in on open and returns to
 * the trigger on close; Tab is trapped while open; a nav-item click
 * navigates AND closes. The top-right trigger (data-role="nav-trigger")
 * opens/closes; while the ActivityDock is OPEN the trigger shifts left
 * by the dock width (transform-only) so it stays reachable.
 * (Comment wording avoids the O1 roadmap-word trap — see the SP-5 card.)
 *
 * Motion: framer-motion (SP-8 foundation) with the shared
 * lib/motion.ts variants — compositor-only (transform/opacity),
 * slides ≤250 ms (D-SP5-3); MotionConfig reducedMotion="user" at the
 * App root collapses the slide under the OS preference. CLICK-ONLY:
 * no pointerenter handlers anywhere (D-SP5-2 reading C).
 *
 * SP-6 migration (audit §5, D-SP6-5): the trigger is the GlassButton
 * icon variant; the nav-item rows AND the theme toggle get the M3
 * 150 ms color transition (D-SP5-5). Every SP-5 contract (roles,
 * aria, focus law, dock-shift wrapper) rides through untouched. */
import { AnimatePresence, motion } from "framer-motion";
import {
  Clapperboard,
  Cpu,
  FolderKanban,
  Home,
  Import,
  Library,
  type LucideIcon,
  Moon,
  PanelRight,
  Send,
  Sun,
  Users,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { getJson, type UiMe } from "../lib/api";
import { drawerVariants, microTransition } from "../lib/motion";
import { useTheme } from "../lib/theme";
import { GlassButton } from "./GlassButton";

const FOCUSABLE = "a[href], button:not([disabled])";

interface NavDrawerProps {
  open: boolean;
  /** the ActivityDock is open — the trigger shifts left by the dock width */
  dockOpen: boolean;
  route: string;
  onToggle: () => void;
  onClose: () => void;
}

export function NavDrawer({
  open,
  dockOpen,
  route,
  onToggle,
  onClose,
}: NavDrawerProps) {
  /* P1 (ui-polish card): dark default, persisted toggle — rides the
   * content unchanged from the retired rail. */
  const { theme, toggle: toggleTheme } = useTheme();
  /* R4: identity for the admin-only nav items. COSMETIC gating only —
     /api/ui/users and /api/ui/gpu/power re-check the gate server-side.
     Fetched per mount (the drawer remounts on open): admin state stays
     honest even if it changed since last open. */
  const [me, setMe] = useState<UiMe | null>(null);
  useEffect(() => {
    if (!open) return;
    let alive = true;
    getJson<UiMe>("/api/ui/me")
      .then((m) => {
        if (alive) setMe(m);
      })
      .catch(() => {
        if (alive) setMe(null);
      });
    return () => {
      alive = false;
    };
  }, [open]);

  const drawerRef = useRef<HTMLElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const wasOpen = useRef(false);

  /* Keyboard law (card SP-5 acceptance): focus moves INTO the drawer on
   * open and RETURNS to the trigger on close; Esc closes; Tab wraps. */
  useEffect(() => {
    if (open && !wasOpen.current) drawerRef.current?.focus();
    if (!open && wasOpen.current) triggerRef.current?.focus();
    wasOpen.current = open;
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onClose();
        return;
      }
      if (e.key !== "Tab") return;
      const root = drawerRef.current;
      if (!root) return;
      const items = Array.from(
        root.querySelectorAll<HTMLElement>(FOCUSABLE),
      );
      if (items.length === 0) return;
      const first = items[0];
      const last = items[items.length - 1];
      const active = document.activeElement;
      if (e.shiftKey && (active === first || active === root)) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && active === last) {
        e.preventDefault();
        first.focus();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  const navItem = (
    href: string,
    active: boolean,
    Icon: LucideIcon,
    label: string,
  ) => (
    <a
      href={href}
      onClick={onClose}
      aria-current={active ? "page" : undefined}
      className={`flex items-center gap-3 rounded px-3 py-2 text-sm font-medium transition-colors duration-150 ${
        active
          ? "bg-accent/10 text-accent-deep"
          : "text-ink-soft hover:bg-paper hover:text-ink"
      }`}
    >
      <Icon size={18} aria-hidden className="shrink-0" />
      <span className="truncate">{label}</span>
    </a>
  );

  const sectionLabel = (text: string) => (
    <p className="px-3 pb-1 pt-3 text-[0.6875rem] font-semibold uppercase tracking-wide text-ink-soft">
      {text}
    </p>
  );

  return (
    <>
      {/* Top-right trigger cluster (D-SHAFT-1). The wrapper carries the
       * dock-open shift (transform-only, 150 ms micro law); the
       * button itself keeps the codified glass-ctl material. */}
      <div
        className={`fixed right-4 top-4 z-[60] transition-transform duration-150 ease-out ${
          dockOpen ? "-translate-x-80" : ""
        }`}
      >
        <GlassButton
          ref={triggerRef}
          type="button"
          data-role="nav-trigger"
          variant="icon"
          onClick={onToggle}
          aria-expanded={open}
          aria-controls="nav-drawer"
          aria-label={open ? "Close navigation" : "Open navigation"}
          title={open ? "Close navigation" : "Open navigation"}
          icon={<PanelRight size={18} aria-hidden />}
        />
      </div>
      <AnimatePresence>
        {open && (
          <motion.div
            key="nav-scrim"
            className="fixed inset-0 z-40 bg-black/60"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={microTransition}
            onClick={onClose}
            aria-hidden
          />
        )}
        {open && (
          <motion.aside
            key="nav-drawer"
            id="nav-drawer"
            ref={drawerRef}
            tabIndex={-1}
            variants={drawerVariants}
            initial="hidden"
            animate="open"
            exit="closed"
            className="fixed right-0 top-0 z-50 flex h-full w-72 max-w-[85vw] transform-gpu flex-col gap-1 overflow-y-auto border-l border-glass-edge bg-glass-2 glass-surface-strong p-2 outline-none"
            aria-label="primary"
          >
            {/* D-D0-2 workspace identity chip — verbatim from the retired
             * rail: brand + the signed-in user and role from the
             * /api/ui/me fetch (failure or no username → brand only,
             * never fabricated). */}
            <div
              className="flex items-center gap-2 px-2 py-3 text-ink"
              title="ClipperQC"
            >
              <Clapperboard
                size={20}
                aria-hidden
                className="shrink-0 text-accent-deep"
              />
              <span className="min-w-0">
                <span className="block truncate text-sm font-semibold">
                  ClipperQC
                </span>
                {me && me.username ? (
                  <span className="block truncate text-xs text-ink-soft">
                    {me.username}
                    {me.role ? ` · ${me.role}` : ""}
                  </span>
                ) : null}
              </span>
            </div>
            <nav
              className="flex flex-col gap-1"
              aria-label="pages"
              data-role="sidebar-nav"
            >
              {sectionLabel("Create")}
              {navItem("#/", route === "#/" || route === "" || route === "#", Home, "Home")}
              {navItem("#/sources", route === "#/sources" || route.startsWith("#/sources?"), Import, "Sources")}
              {navItem("#/projects", route === "#/projects" || route.startsWith("#/projects?"), FolderKanban, "My Projects")}
              {navItem("#/assets", route === "#/assets", Library, "Asset Library")}
              {sectionLabel("Post")}
              {navItem("#/posts", route === "#/posts", Send, "Outbox")}
              {me?.admin && (
                <>
                  {sectionLabel("System")}
                  {navItem("#/gpu", route === "#/gpu", Cpu, "GPUs")}
                  {navItem("#/users", route === "#/users", Users, "Users")}
                </>
              )}
            </nav>
            <div className="mt-auto flex flex-col gap-1">
              <button
                type="button"
                onClick={toggleTheme}
                title={
                  theme === "dark"
                    ? "Switch to light mode"
                    : "Switch to dark mode"
                }
                aria-pressed={theme === "dark"}
                className="flex items-center gap-3 rounded px-3 py-2 text-sm text-ink-soft transition-colors duration-150 hover:bg-paper hover:text-ink"
              >
                {theme === "dark" ? (
                  <Sun size={16} aria-hidden className="shrink-0" />
                ) : (
                  <Moon size={16} aria-hidden className="shrink-0" />
                )}
                <span>
                  {theme === "dark" ? "Light mode" : "Dark mode"}
                </span>
              </button>
            </div>
          </motion.aside>
        )}
      </AnimatePresence>
    </>
  );
}