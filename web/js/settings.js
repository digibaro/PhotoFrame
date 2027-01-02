// The panels with the settings, and the lists to pick something from.
import { $, api, app, choice, duration, fill, minutesToTime, name, post, t } from "./common.js";
import { open, openPanel } from "./panels.js";
import { go, planNext } from "./photos.js";
import { areaName } from "./ships.js";
import { showState } from "./state.js";

/* ---- the list to pick one thing from: time per photo, order, fit, transition, offline photos ---- */

// title: the name of the text; items: the choices as [value, text]
const LISTS = {
  seconds: { title: "delayTitle", items: (state) => state.delays.map((d) => [d, duration(d)]) },
  order: { title: "orderTitle", items: (state) => Object.entries(state.orders).map(([id, text]) => [id, name(text)]) },
  fit: { title: "fitTitle", items: () => Object.entries(t.fits) },
  transition: { title: "transitionTitle", items: () => Object.entries(t.transitions) },
  store: { title: "storeTitle", items: (state) => state.stores.map((n) => [n, n ? String(n) : t.none]) },
};
let list = "seconds";      // the one that is shown
let cameFrom = "controls"; // the panel to go back to

export function drawList(state) {
  $("#pick-title").textContent = t[LISTS[list].title];
  fill($("#choices"), LISTS[list].items(state).map(([value, text]) =>
    choice("choose", value, text, String(value) === String(state[list]))));
  $("#pick-note").textContent = listNote(state);
  $("#restart-order").hidden = list !== "order" || state.order === "shuffle";
}

function listNote(state) {
  if (list === "store") return t.stored(state.stored);
  const progress = state.groups.find((group) => group.on && group.progress)?.progress; // reading dates
  return list === "order" && state.order === "date" && progress ? t.datesBusy(progress) : "";
}

export async function openList(which) {
  list = which;
  cameFrom = openPanel()?.id ?? "controls";
  open("pick");
  showState(await api("/api/state"));
}

export async function choose(value) {
  showState(await post(list, value));
  if (list === "seconds") planNext();
}

export async function closeList() {
  open(cameFrom);
  showState(await api("/api/state"));
}

export async function restartOrder() { // begin again at the first photo
  showState(await post("restart", 1));
  open("");
  setTimeout(() => go("next"), 1500);
}

/* ---- the panel with all settings ---- */

export function drawSettings(state) {
  $("#seconds").textContent = duration(state.seconds);
  $("#order-name").textContent = $("#v-order").textContent = name(state.orders[state.order]);
  $("#v-fit").textContent = t.fits[state.fit];
  $("#v-transition").textContent = t.transitions[state.transition];
  $("#v-store").textContent = state.store ? `${state.stored} / ${state.store}` : t.none;
  $("#v-status").textContent = t.statusNote;
  drawScreen(state);
  drawSun(state);
  drawTowns(state);
}

/* ---- the brightness by day and at night ---- */

const eveningLevel = (state) => Math.min(state.evening, state.brightness);

function drawScreen(state) {
  const followsSun = state.sun === "on", nightOn = state.night !== "off";
  const evening = `${eveningLevel(state)}%`, dim = `${state.dim_level}%`;
  const times = `${minutesToTime(state.night_from)}–${minutesToTime(state.night_to)}`;
  const night = `${t.night} ${state.night === "dim" ? dim : t.nights.dark.toLowerCase()}`;

  // The short text on the button in the settings
  let text = followsSun ? `${t.day} ${state.brightness}% · ${t.eveningShort} ${evening}`
    : `${state.brightness}% · ${t.always}`;
  if (nightOn && followsSun) text += `\n${night} · ${times}`;
  if (nightOn && !followsSun) text = `${t.day} ${state.brightness}% · ${night}\n${t.night} ${times}`;
  $("#v-screen").textContent = text;

  $("#n-brightness").textContent = `${state.brightness}%`;
  $("#n-dim_level").textContent = dim;
  $("#n-night_from").textContent = minutesToTime(state.night_from);
  $("#n-night_to").textContent = minutesToTime(state.night_to);
  const notes = { off: followsSun ? evening : `${state.brightness}%`, dim, dark: t.screenOff };
  fill($("#nights"), Object.entries(t.nights).map(([id, label]) =>
    ({ key: "night", value: id, label, note: notes[id], on: id === state.night })));
  // Hidden, but keeping their place, so that nothing jumps
  for (const e of $("#dimming").children) e.style.visibility = state.night === "dim" ? "" : "hidden";
  $("#times").style.visibility = nightOn ? "" : "hidden";
}

function drawSun(state) {
  const on = state.sun === "on", evening = `${eveningLevel(state)}%`;
  $("#v-sun").textContent = on ? `${t.on} · ${t.eveningShort.toLowerCase()} ${evening}` : t.off;
  fill($("#suns"), [["off", t.off], ["on", t.on]].map(([id, label]) =>
    ({ key: "sun", value: id, label, on: id === state.sun })));
  $("#evening").style.visibility = on ? "" : "hidden";
  $("#n-evening").textContent = evening;
  $("#sun-note").textContent = !on ? t.sunOff : state.sun_times ? sunNote(state) : t.sunNever;
}

function sunNote({ place, sun_times: [rise, set] }) { // the brightness changes from half an hour before to after
  const day = 24 * 60;
  const around = (minutes) => [minutesToTime((minutes - 30 + day) % day), minutesToTime((minutes + 30) % day)];
  return t.sunNote(place, minutesToTime(rise), minutesToTime(set), ...around(set), ...around(rise));
}

export async function step(what, by) { // the buttons - and +
  const state = app.state;
  let value;
  if (what.startsWith("night_")) {
    value = (state[what] + by + 1440) % 1440; // the clock goes round
  } else {
    const [low, high] = { volume: [0, 100], brightness: [10, 100], evening: [10, state.brightness], dim_level: [2, 50] }[what];
    const now = what === "evening" ? eveningLevel(state) : state[what];
    value = Math.min(high, Math.max(low, now + by));
  }
  showState({ ...state, [what]: value }); // at once, so that quick taps all count
  await post(what, value);
}

/* ---- the towns of the weather and the areas of the ships ---- */

function drawTowns(state) {
  $("#place").textContent = state.place;
  $("#sea").textContent = areaName(state.sea);
  fill($("#towns"), state.places.map((town) => ({ key: "place", value: town, label: town, on: town === state.place })));
  fill($("#sea-list"), state.seas.map((area) =>
    ({ key: "sea", value: area, label: areaName(area), on: area === state.sea })));
}
