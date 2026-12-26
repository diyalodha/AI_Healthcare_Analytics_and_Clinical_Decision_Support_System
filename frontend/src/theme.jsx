import { useSyncExternalStore } from "react";

import Icon from "./icons.jsx";

// public/assets/theme.js applies the choice; "auto" follows the computer.
const KEY = "healthcare-theme";
export const THEMES = { light: "Light", dark: "Dark", auto: "Automatic" };

export function setTheme(theme) {
  localStorage.setItem(KEY, theme);
  const apply = () => { window.dispatchEvent(new Event(KEY)); };
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (document.startViewTransition && !calm) document.startViewTransition(apply);
  else apply();
}

const watch = (changed) => {
  window.addEventListener(KEY, changed);
  return () => window.removeEventListener(KEY, changed);
};

const watchPage = (changed) => {
  const observer = new MutationObserver(changed);
  observer.observe(document.documentElement,
    { attributeFilter: ["data-theme"] });
  return () => observer.disconnect();
};

/** One button that changes between light and dark. */
export function ThemeToggle() {
  const shown = useSyncExternalStore(
    watchPage, () => document.documentElement.dataset.theme);
  const other = shown === "dark" ? "light" : "dark";
  return (
    <button type="button" className="round" title={`${THEMES[other]} theme`}
      aria-label={`${THEMES[other]} theme`} onClick={() => setTheme(other)}>
      <Icon name={other} />
    </button>
  );
}

export function ThemeSwitch() {
  const chosen = useSyncExternalStore(
    watch, () => localStorage.getItem(KEY) ?? "light");
  return (
    <div className="theme-switch" role="group" aria-label="Theme">
      {Object.entries(THEMES).map(([theme, name]) => (
        <button key={theme} type="button" aria-pressed={chosen === theme}
          aria-label={`${name} theme`} title={`${name} theme`}
          onClick={() => setTheme(theme)}>
          <Icon name={theme} />
        </button>
      ))}
    </div>
  );
}
