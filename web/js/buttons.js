// What every button does. A button in index.html has either an id (see byId) or a data attribute (see byData):
// <button id="up"> runs byId.up, and <button data-open="settings"> runs byData.open("settings").
import { $, api, app, post } from "./common.js";
import { choosePlace } from "./clock.js";
import { changeEarthArea } from "./earth.js";
import { allow, clearPhotos, control, deny, tapNotice } from "./family.js";
import { folderUp, openExplorer, openFolder, showFolders, toggleSubfolders, turnPage } from "./folders.js";
import { GALLERIES, toggleComic, turn } from "./gallery.js";
import { answer, chooseLevel, movePiece, peek, startAgain, startGame, turnCard } from "./games.js";
import { tapGroup, tapRemove, tapRemoveAll } from "./groups.js";
import { closeStory, showStory } from "./news.js";
import { open } from "./panels.js";
import { go, planNext, tapDelete } from "./photos.js";
import { pickPlane } from "./planes.js";
import { isWatching, stopSound, tapStation, zap } from "./player.js";
import { drawUpdate, tapPower, tapUpdate } from "./power.js";
import { setView } from "./screens.js";
import { choose, closeList, openList, restartOrder, step } from "./settings.js";
import { chooseArea, pickShip } from "./ships.js";
import { showState } from "./state.js";
import { endZoom, startZoom, zoomBy } from "./zoom.js";

const change = async (what, value) => showState(await post(what, value)); // a choice that PhotoFrame keeps
const onOff = (what) => change(what, app.state[what] === "on" ? "off" : "on");

async function openPanel(id) {
  open(id);
  $("#power-note").textContent = "";
  if (id === "power") drawUpdate();
  showState(await api("/api/state"));
}

function pause() {
  app.paused = !app.paused;
  showState(app.state);
  planNext();
}

function goOn(by) { // the next (1) or previous (-1) one of what is on the screen
  if (isWatching()) return zap(by);
  return GALLERIES.includes(app.view) ? turn(by) : go(by > 0 ? "next" : "previous");
}

function zoomIn() {
  if (app.view !== "comics") return startZoom();
  toggleComic();
  open("");
}

let beforeStatus = "photos"; // the screen to go back to

function showStatus() {
  if (app.view !== "status") beforeStatus = app.view;
  return setView("status");
}

async function leaveStatus() {
  await setView(beforeStatus);
  await openPanel("settings");
}

const byId = {
  // the menu
  "choose-folder": openExplorer,
  "previous": () => goOn(-1),
  "pause": pause,
  "zoom-in": zoomIn,
  "delete": tapDelete,
  "next": () => goOn(1),
  "over": () => onOff("overlay"),
  "over-sky": () => onOff("overlay_weather"),
  "captions": () => change("captions", app.state.captions ? "off" : "on"),
  "sound-off": stopSound,
  // the panels
  "remove": tapRemove,
  "remove-all": tapRemoveAll,
  "deep": toggleSubfolders,
  "up": folderUp,
  "page-back": () => turnPage(-1),
  "page-on": () => turnPage(1),
  "show-folder": showFolders,
  "restart-order": restartOrder,
  "pick-done": closeList,
  "to-status": showStatus,
  "language": () => change("language", app.state.language === "nl" ? "en" : "nl"),
  "clear": clearPhotos,
  "places-done": () => open(""),
  "seas-done": () => open(""),
  "update": tapUpdate,
  // the screens
  "notice": tapNotice,
  "status-done": leaveStatus,
  "story-done": closeStory,
  "earth-area": changeEarthArea,
  "peek": peek,
  "game-new": startAgain,
  "game-stop": () => startGame(""),
};

const byData = { // these get the value of the attribute, and the button
  open: openPanel,
  pick: openList,
  choose: choose,
  toggle: tapGroup,
  folder: openFolder,
  step: (what, button) => step(what, Number(button.dataset.by)),
  night: (value) => change("night", value),
  sun: (value) => change("sun", value),
  place: choosePlace,
  sea: chooseArea,
  allow: allow,
  deny: deny,
  control: control,
  power: tapPower,
  zoom: (how) => (how === "done" ? endZoom() : zoomBy(how === "in" ? 1.5 : 1 / 1.5)),
  turn: (by) => turn(Number(by)),
  news: (i) => showStory(Number(i)),
  plane: pickPlane,
  ship: pickShip,
  station: (i) => tapStation(Number(i)),
  game: startGame,
  level: chooseLevel,
  answer: (i) => answer(Number(i)),
  piece: (piece) => movePiece(Number(piece)),
  card: (_, button) => turnCard(button),
};

export async function press(button) {
  for (const [key, value] of Object.entries(button.dataset)) {
    if (byData[key]) return byData[key](value, button);
  }
  return byId[button.id]?.();
}
