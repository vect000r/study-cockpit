import { useEffect, useState } from "react";

import { applyTheme, readTheme, resolveTheme } from "../lib/theme";

export default function ThemeToggle() {
  const [theme, setTheme] = useState(() => resolveTheme(readTheme()));
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);
  const next = theme === "dark" ? "light" : "dark";
  return (
    <button
      type="button"
      className="theme-toggle"
      aria-label={`Switch to ${next} mode`}
      onClick={() => {
        applyTheme(next);
        setTheme(next);
      }}
    >
      <svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true">
        <circle cx="8" cy="8" r="6.5" fill="none" stroke="currentColor" strokeWidth="1.5" />
        <path d="M8 1.5a6.5 6.5 0 0 1 0 13z" fill="currentColor" />
      </svg>
      {theme === "dark" ? "Dark" : "Light"}
    </button>
  );
}
