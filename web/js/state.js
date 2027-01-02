// Shows the state of PhotoFrame: everything that was chosen. It comes with almost every answer.
import { $, all, app, drawSwitch, isOutdated, t, useLanguage } from "./common.js";
import { followOverlay } from "./clock.js";
import { drawFamily } from "./family.js";
import { GALLERIES } from "./gallery.js";
import { drawGroups } from "./groups.js";
import { open } from "./panels.js";
import { drawPlayer, drawSound, isWatching } from "./player.js";
import { caption, drawDelete, photo, planNext, refit, stopPhotos } from "./photos.js";
import { changeView, redrawScreens, setViews } from "./screens.js";
import { drawList, drawSettings } from "./settings.js";
import { endZoom } from "./zoom.js";

export function showState({ asked, ...state }) {
  if (app.state && isOutdated(asked)) return; // from before the latest choice
  const before = app.state;
  app.state = state;
  setLanguage(state.language);
  drawSettings(state);
  drawList(state);
  drawGroups(state);
  drawNight(before);
  if (before && before.fit !== state.fit) refit();
  setViews(state.views);
  if (app.view !== state.view) changeView(state.view);
  drawFamily(before);
  drawMenu(state);
  followOverlay();
}

let language = "";
export function setLanguage(wanted) {
  if (language === wanted) return;
  language = wanted;
  useLanguage(language);
  document.documentElement.lang = language;
  for (const e of all("[data-t]")) e.textContent = t[e.dataset.t]; // fixed texts, named in index.html
  $("#caption").textContent = caption(photo.info);
  redrawScreens();
  drawPlayer();
}

function drawMenu(state) { // the menu, and what is shown over the photos
  const onPhotos = app.view === "photos", clock = state.overlay === "on";
  $("#pause").hidden = !onPhotos;
  $("#pause").textContent = app.paused ? t.play : t.pause;
  $("#pause").dataset.icon = app.paused ? "play" : "pause";
  $("#pause").classList.toggle("on", app.paused);
  $("#photo-buttons").hidden = !onPhotos && !GALLERIES.includes(app.view) && !isWatching();
  $("#zoom-in").hidden = !onPhotos && app.view !== "comics";
  $("#photo-choices").hidden = !onPhotos && app.view !== "games"; // the games take their photos from the groups
  $("#choose-folder").hidden = $("#delay").hidden = !onPhotos;
  for (const id of ["#over", "#over-sky", "#captions"]) $(id).hidden = !onPhotos;
  drawSwitch("#over", clock);
  drawSwitch("#over-sky", state.overlay_weather === "on");
  drawSwitch("#captions", state.captions);
  drawDelete();
  drawSound();

  $("#overlay").hidden = !onPhotos;
  $("#over-time").hidden = $("#over-date").hidden = !clock;
  $("#caption").hidden = !state.captions;
}

function drawNight(before) { // dark: "" by day, "dim" or "dark"
  const { dark, backlight } = app.state;
  $("#night").hidden = !dark;
  $("#night").classList.toggle("dark", dark === "dark");
  $("#night").classList.toggle("shade", dark === "dim" && !backlight); // without a backlight: a grey layer
  if (dark && !before?.dark) {
    endZoom();
    open("");
  }
  if (dark === "dark") stopPhotos();
  else if (!dark && before?.dark === "dark") planNext(1);
}
