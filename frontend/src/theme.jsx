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

export function ThemeSwitch() {
  const chosen = useSyncExternalStore(
    watch, () => localStorage.getItem(KEY) ?? "auto");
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
