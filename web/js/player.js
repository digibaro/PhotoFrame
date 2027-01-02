// Radio and TV: the tiles with the stations, and playing one of them. The radio goes on behind the other screens;
// TV stops when you leave its screen. The browser gets the stream from the station itself.
import { $, all, api, app, element, joined, newImage, post, reuseButtons, t } from "./common.js";
import { open } from "./panels.js";
import { drawDots } from "./screens.js";
import { showState } from "./state.js";

const CHECK = 4000;             // milliseconds between two looks at whether it still plays
const STUCK = 4;                // after so many looks without progress: connect again
const TRIES = { new: 3, played: 40 }; // connect this often before giving up
const TV_ALONE = 4 * 3600_000;  // TV stops this long after the last touch

const lists = { radio: [], tv: [] };
const media = { radio: new Audio(), tv: $("#tv video") };
const now = { kind: "", station: null, status: "" }; // status: "loading", "playing" or "failed"
let lastTime = 0, still = 0, tries = 0, played = false, lastTouch = Date.now();

export const isWatching = () => now.kind === "tv" && now.status !== "failed";
const isOn = () => now.kind && now.status !== "failed";

/* ---- the tiles ---- */

export async function openStations(kind) {
  drawStations(kind);
  const answer = await api(`/api/stations?kind=${kind}`);
  lists[kind] = answer.stations;
  drawStations(kind);
  if (answer.busy && app.view === kind) setTimeout(() => app.view === kind && openStations(kind), 3000); // more logos
}

export function drawStations(kind) {
  const tiles = reuseButtons($(`#${kind} .stations`), lists[kind].length, () => element("button"));
  tiles.forEach((tile, i) => {
    const station = lists[kind][i];
    tile.dataset.station = i;
    tile.classList.toggle("on", !!isOn() && now.station.url === station.url);
    const shown = station.name + station.logo;
    if (tile.dataset.shown === shown) return;
    tile.dataset.shown = shown;
    tile.replaceChildren(element("b", station.name));
    tile.classList.toggle("plain", !station.logo); // without a logo the name is large
    if (station.logo) tile.prepend(newImage(`/station-logo?id=${station.logo}`));
  });
  $(`#${kind} .wait`).textContent = lists[kind].length ? "" : t.stationsNone;
}

/* ---- playing ---- */

export function tapStation(i) { // the one that plays: off
  const kind = app.view, station = lists[kind][i];
  if (isOn() && now.station.url === station.url) return stop();
  play(kind, station);
}

export function zap(by) { // the next or previous channel
  const i = lists.tv.findIndex((station) => station.url === now.station.url);
  play("tv", lists.tv.at((i + by) % lists.tv.length));
}

function play(kind, station) {
  silence();
  Object.assign(now, { kind, station, status: "loading" });
  tries = 0;
  played = false;
  connect();
  drawPlayer();
  showState(app.state); // the menu gets other buttons
}

function connect() {
  const player = media[now.kind];
  lastTime = still = 0;
  const { name, url } = now.station;
  const inQualities = now.kind === "tv" && url.includes("m3u8"); // PhotoFrame picks the one for this screen
  player.src = inQualities ? `/tv.m3u8?name=${encodeURIComponent(name)}` : url;
  setVolume();
  player.play().catch(() => {}); // what went wrong is seen in check()
}

function silence() {
  for (const player of Object.values(media)) {
    player.pause();
    player.removeAttribute("src");
    player.load(); // ends the connection
  }
}

export function stop() {
  silence();
  Object.assign(now, { kind: "", station: null, status: "" });
  drawPlayer();
}

export function closeTv() { if (now.kind === "tv") stop(); }

function check() { // streams stop now and then: connect again by itself
  if (!isOn()) return;
  const player = media[now.kind];
  if (player.currentTime > lastTime && !player.error) {
    lastTime = player.currentTime;
    still = tries = 0;
    played = true;
    return setStatus("playing");
  }
  if (!player.error && !player.ended && ++still < STUCK) return;
  if (++tries >= (played ? TRIES.played : TRIES.new)) {
    silence();
    return setStatus("failed");
  }
  setStatus("loading");
  connect();
}

function setStatus(status) {
  if (now.status === status) return;
  now.status = status;
  drawPlayer();
}

for (const [kind, player] of Object.entries(media)) {
  player.addEventListener("playing", () => { if (now.kind === kind) setStatus("playing"); });
}
setInterval(check, CHECK);

// Somebody who watches TV does not touch the screen: keep it awake at night, but not for ever
addEventListener("pointerdown", () => { lastTouch = Date.now(); });
setInterval(() => {
  if (!isWatching()) return;
  if (Date.now() - lastTouch > TV_ALONE) stop();
  else post("wake", 1).catch(() => {});
}, 60_000);

/* ---- what is shown of it ---- */

function setVolume() {
  const level = (app.state?.volume ?? 50) / 100;
  for (const player of Object.values(media)) player.volume = level * level; // sounds more even than without the square
}

export function drawPlayer() {
  const name = now.station?.name ?? "";
  const note = { loading: t.connecting, failed: t.stationFailed, playing: t.tapToStop }[now.status];
  for (const kind of ["radio", "tv"]) {
    $(`#${kind} .head span`).textContent = now.kind === kind ? joined(name, note) : "";
    drawStations(kind);
  }
  const watching = isWatching();
  $("#watch").hidden = !watching;
  for (const part of all("#tv > .head, #tv > .scroll")) part.hidden = watching; // no buttons behind the picture
  $("#watch p").textContent = watching && now.status === "loading" ? joined(name, t.connecting) : "";
  drawSound();
  drawDots();
}

export function drawSound() { // the row in the menu
  $("#sound").hidden = !isOn();
  $("#sound-name").textContent = now.station ? `${t.stopSound} ${now.station.name}` : "";
  $("#n-volume").textContent = `${app.state?.volume ?? 50}%`;
  setVolume();
}

export function stopSound() {
  stop();
  showState(app.state);
  open("");
}
