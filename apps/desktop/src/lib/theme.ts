export type ThemeChoice = "system" | "light" | "dark";

const KEY = "study-cockpit.theme";

export function readTheme(): ThemeChoice {
  const saved = typeof localStorage === "undefined" ? null : localStorage.getItem(KEY);
  return saved === "light" || saved === "dark" ? saved : "system";
}

export function resolveTheme(choice: ThemeChoice): "light" | "dark" {
  if (choice !== "system") {
    return choice;
  }
  const dark = typeof matchMedia === "function" && matchMedia("(prefers-color-scheme: dark)").matches;
  return dark ? "dark" : "light";
}

export function applyTheme(choice: ThemeChoice): void {
  document.documentElement.dataset.theme = resolveTheme(choice);
  if (choice === "system") {
    localStorage.removeItem(KEY);
  } else {
    localStorage.setItem(KEY, choice);
  }
}
