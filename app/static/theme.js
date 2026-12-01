"use strict";

// Light/dark theme: the saved choice, else the system's. Loaded in <head>, before
// the page is drawn, so it never flashes in the wrong theme. The colors of each
// theme live in style.css.

const THEMES = ["light", "dark"];
const THEME_STORAGE_KEY = "theme";

function initialTheme() {
  let saved = null;
  try {
    saved = window.localStorage.getItem(THEME_STORAGE_KEY);
  } catch {
    // storage blocked: fall through to the system's theme
  }
  if (THEMES.includes(saved)) return saved;
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

/** Apply `theme` to the page and mark it as the active option of the switch. */
function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  for (const button of document.querySelectorAll("[data-theme-choice]")) {
    button.setAttribute("aria-pressed", String(button.dataset.themeChoice === theme));
  }
}

applyTheme(initialTheme());

document.addEventListener("DOMContentLoaded", () => {
  applyTheme(document.documentElement.dataset.theme);
  for (const button of document.querySelectorAll("[data-theme-choice]")) {
    button.addEventListener("click", () => {
      try {
        window.localStorage.setItem(THEME_STORAGE_KEY, button.dataset.themeChoice);
      } catch {
        // not remembered across visits, still switched for this one
      }
      applyTheme(button.dataset.themeChoice);
    });
  }
});
