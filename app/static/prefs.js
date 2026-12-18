// SPDX-License-Identifier: GPL-3.0-or-later
"use strict";
// Appearance settings (Settings page): colour scheme, light or dark theme, text size. Loaded in the
// <head>, before the page is drawn, by the app and by the manual, which follows the app's settings.
// Kept per app in localStorage (corpus.<key>, JSON), like the other display settings.

const APPEARANCE = {
  scheme: { values: ["green", "purple", "orange"], def: "green" },
  mode: { values: ["system", "light", "dark"], def: "system" },
  textSize: { values: [0.9, 1, 1.15, 1.3], def: 1 },
};
const DARK_QUERY = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;

function appearance(k) {
  const a = APPEARANCE[k];
  let v = null;
  try { v = JSON.parse(localStorage.getItem("corpus." + k)); } catch { /* no storage, or not JSON */ }
  return a.values.includes(v) ? v : a.def;
}

// <html data-scheme data-mode style="--ui-scale">: style.css and manual.css read these
function applyAppearance() {
  const r = document.documentElement, mode = appearance("mode");
  r.dataset.scheme = appearance("scheme");
  r.dataset.mode = mode === "system" ? (DARK_QUERY && DARK_QUERY.matches ? "dark" : "light") : mode;
  r.style.setProperty("--ui-scale", String(appearance("textSize")));
}

applyAppearance();
if (DARK_QUERY) DARK_QUERY.addEventListener("change", applyAppearance);
// a change made in another window of the app (the manual in its frame, a second window)
window.addEventListener("storage", e => { if (!e.key || e.key.startsWith("corpus.")) applyAppearance(); });
