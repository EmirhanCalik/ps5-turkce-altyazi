import type { Theme } from "./api";

const media = window.matchMedia("(prefers-color-scheme: dark)");

export function applyTheme(theme: Theme): void {
  const dark = theme === "dark" || (theme === "system" && media.matches);
  const root = document.documentElement;
  root.classList.toggle("dark", dark);
  root.classList.toggle("light", !dark);
  root.dataset.theme = dark ? "dark" : "light";
}

export function onSystemThemeChange(callback: () => void): () => void {
  media.addEventListener("change", callback);
  return () => media.removeEventListener("change", callback);
}
