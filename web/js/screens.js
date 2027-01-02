// Which screens there are, and going from one to another.
import { $, app, post } from "./common.js";
import { drawClock, openClock } from "./clock.js";
import { closeEarth, drawEarth, openEarth } from "./earth.js";
import { drawGallery, openGallery } from "./gallery.js";
import { drawGames } from "./games.js";
import { closeNews, drawNews, openNews } from "./news.js";
import { open } from "./panels.js";
import { closeTv, isWatching, openStations } from "./player.js";
import { go, photo, planNext, stopMotion } from "./photos.js";
import { closePlanes, drawPlanes, openPlanes } from "./planes.js";
import { drawShips, openShips } from "./ships.js";
import { drawSky, openSky } from "./stars.js";
import { showState } from "./state.js";
import { openStatus } from "./status.js";

// The name is also the id of its part of index.html. The photos are always there, behind the others.
// open: when it comes on the screen. close: when it leaves. draw: again, in another language.
const SCREENS = {
  photos: {},
  clock: { open: openClock, draw: drawClock },
  radio: { open: () => openStations("radio") },
  tv: { open: () => openStations("tv"), close: closeTv },
  space: { open: () => openGallery("space"), draw: () => drawGallery("space") },
  sky: { open: openSky, draw: drawSky },
  earth: { open: openEarth, close: closeEarth, draw: drawEarth },
  planes: { open: openPlanes, close: closePlanes, draw: drawPlanes },
  ships: { open: openShips, draw: drawShips },
  comics: { open: () => openGallery("comics"), draw: () => drawGallery("comics") },
  art: { open: () => openGallery("art"), draw: () => drawGallery("art") },
  games: { open: drawGames, draw: drawGames },
  news: { open: openNews, close: closeNews, draw: drawNews },
  status: { open: openStatus }, // not between the others: with a button in the settings
};

export function redrawScreens() {
  for (const screen of Object.values(SCREENS)) screen.draw?.();
}

const boxOf = (view) => (view === "photos" ? null : $("#" + view));

/* ---- another screen ---- */

let direction = 0; // of the movement: 1 to the right, -1 to the left, 0 for none

export async function setView(view, side = 0) {
  open("");
  direction = side;
  if (app.state) showState({ ...app.state, view }); // at once; PhotoFrame hears it afterwards
  direction = 0;
  showState(await post("view", view));
  if (app.view !== "photos") return;
  if (photo.id) planNext();
  else go("next");
}

export function swipe(toRight) { // the finger pulls in the screen next to it
  const { view, views } = app;
  const next = views.includes(view) ? views[views.indexOf(view) + (toRight ? -1 : 1)] : "photos";
  if (next) setView(next, toRight ? 1 : -1).catch(() => {});
}

export function changeView(view) { // only for showState
  const before = app.view, oldBox = boxOf(before), newBox = boxOf(view);
  app.view = view;
  for (const box of Object.keys(SCREENS).map(boxOf).filter(Boolean)) {
    stopMotion(box);
    const leaving = direction && box === oldBox; // still to be seen while it moves away
    box.hidden = box !== newBox && !leaving;
  }
  if (direction) slide(oldBox, newBox);
  drawDots();
  SCREENS[before].close?.();
  SCREENS[view].open?.();
}

function slide(oldBox, newBox) {
  const time = { duration: 280, easing: "ease-out" }, side = direction * 100;
  newBox?.animate([{ transform: `translateX(${-side}%)` }, { transform: "none" }], time);
  if (!oldBox) return;
  const leaving = oldBox.animate([{ transform: "none" }, { transform: `translateX(${side}%)` }],
    { ...time, fill: "forwards" });
  leaving.onfinish = () => {
    if (boxOf(app.view) !== oldBox) oldBox.hidden = true;
    stopMotion(oldBox);
  };
}

/* ---- the dots at the bottom ---- */

export function setViews(views) { // the screens and their order, from config.toml
  if (views.join() === app.views.join()) return;
  app.views = views;
  $("#dots").replaceChildren(...views.map(() => document.createElement("i")));
}

export function drawDots() {
  $("#dots").hidden = app.view === "photos" || isWatching() || !app.views.includes(app.view);
  [...$("#dots").children].forEach((dot, i) => dot.classList.toggle("on", app.views[i] === app.view));
}
