import { useEffect, useState } from "react";

export type Theme = "light" | "dark";
const KEY = "jobwatch.theme";

/** The saved theme; on a first visit, the system's. Storage can be blocked: then the system's applies. */
export function readTheme(): Theme {
  try {
    const saved = localStorage.getItem(KEY);
    if (saved === "light" || saved === "dark") return saved;
  } catch {
    // blocked storage
  }
  return typeof window.matchMedia === "function" && window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

export function applyTheme(t: Theme): void {
  document.documentElement.dataset.theme = t;
}

/** The theme and a way to flip it. The choice is saved only when the visitor makes it. */
export function useTheme(): [Theme, () => void] {
  const [theme, setTheme] = useState<Theme>(readTheme);
  useEffect(() => applyTheme(theme), [theme]);
  const flip = () => {
    const next = theme === "dark" ? "light" : "dark";
    try { localStorage.setItem(KEY, next); } catch { /* choice lasts for this visit */ }
    setTheme(next);
  };
  return [theme, flip];
}
