/** Dark/light theme (ui-polish card P1, 2026-12-11).
 *
 * The SPA is 100% Tailwind-v4 token-driven (--color-* in index.css), so the
 * theme is ONE class on <html>: `.dark` redefines the semantic tokens and
 * every utility follows. No dark: variants, no second palette in components.
 *
 * Default is DARK (user directive: "the full white is hurting my eyes");
 * index.html applies the class before first paint so there is no flash —
 * this provider only owns subsequent toggles + persistence. */
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";

const KEY = "clipper.theme";

export type Theme = "dark" | "light";

function initialTheme(): Theme {
  try {
    return localStorage.getItem(KEY) === "light" ? "light" : "dark";
  } catch {
    return "dark";
  }
}

interface ThemeCtxValue {
  theme: Theme;
  toggle: () => void;
}

const ThemeCtx = createContext<ThemeCtxValue>({ theme: "dark", toggle: () => {} });

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setTheme] = useState<Theme>(initialTheme);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", theme === "dark");
  }, [theme]);

  const toggle = useCallback(() => {
    setTheme((t) => {
      const next: Theme = t === "dark" ? "light" : "dark";
      try {
        localStorage.setItem(KEY, next);
      } catch {
        /* private mode: theme still flips for this session */
      }
      return next;
    });
  }, []);

  return <ThemeCtx.Provider value={{ theme, toggle }}>{children}</ThemeCtx.Provider>;
}

export function useTheme(): ThemeCtxValue {
  return useContext(ThemeCtx);
}