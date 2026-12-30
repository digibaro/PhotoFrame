// Taps, long presses, swipes and dragging. The touchscreen behaves like a mouse, so all of this is judged here.
// A finger is not exact: it may move a little, slip off the edge of a button, or land just beside it.
import { $, app, post } from "./common.js";
import { press } from "./buttons.js";
import { selectFolder } from "./folders.js";
import { open, openPanel } from "./panels.js";
import { swipe } from "./screens.js";
import { showState } from "./state.js";
import { drawZoom, stayZoomed, zoom, zoomIsOpen } from "./zoom.js";

// In pixels; on the 7" screen 5.5 pixels are about 1 mm
const SWIPE = 70;        // at least this far
const STILL_A_TAP = 22;  // a list starts to move after this
const STILL_HOLDING = 25;
const CHANGED_MIND = 45; // let go this far away: not a tap
const NEAR = 14;         // beside a button still counts as on it
const LONG_PRESS = 600;  // milliseconds

// What the finger is doing now; null when it does not do that.
let pressed = null;   // { button, x, y }: where it came down
let holding = null;   // { x, y, timer }: on a folder, maybe a long press
let swiping = null;   // { x, y }: maybe to another screen
let scrolling = null; // { box, y, top }: a list
let moving = null;    // { x, y }: the zoomed photo
let notATap = false;  // it already did something else

const distance = (x, y) => Math.hypot(x, y);

document.addEventListener("pointerdown", (e) => {
  notATap = false;
  stopHolding();
  pressed = { button: buttonAt(e), x: e.clientX, y: e.clientY };
  if (zoomIsOpen()) {
    stayZoomed();
    if (!pressed.button) moving = { x: e.clientX - zoom.x, y: e.clientY - zoom.y };
    return;
  }
  const canSwipe = !openPanel() && $("#splash").hidden && !app.state?.dark;
  swiping = canSwipe ? { x: e.clientX, y: e.clientY } : null;
  if (pressed.button?.dataset.folder) startHolding(pressed.button, e);
  const box = e.pointerType === "mouse" && e.target.closest(".scroll");
  scrolling = box && box.scrollHeight > box.clientHeight ? { box, y: e.clientY, top: box.scrollTop } : null;
});

document.addEventListener("pointermove", (e) => {
  if (moving) {
    zoom.x = e.clientX - moving.x;
    zoom.y = e.clientY - moving.y;
    return drawZoom();
  }
  if (swiping) {
    const x = e.clientX - swiping.x, y = e.clientY - swiping.y;
    if (Math.abs(x) > SWIPE && Math.abs(x) > 1.8 * Math.abs(y)) { // clearly sideways
      swiping = scrolling = null;
      notATap = true;
      swipe(x > 0);
      return;
    }
  }
  if (holding && distance(e.clientX - holding.x, e.clientY - holding.y) > STILL_HOLDING) stopHolding();
  if (scrolling) {
    if (Math.abs(e.clientY - scrolling.y) > STILL_A_TAP) notATap = true;
    if (notATap) scrolling.box.scrollTop = scrolling.top + scrolling.y - e.clientY;
  }
});

document.addEventListener("pointerup", (e) => {
  const start = pressed;
  endTouch();
  if (!start || notATap) return;
  const far = distance(e.clientX - start.x, e.clientY - start.y) > CHANGED_MIND;
  if (far && (!start.button || buttonAt(e) !== start.button)) return;
  tap(start.button);
});

document.addEventListener("pointercancel", endTouch);
document.addEventListener("dragstart", (e) => e.preventDefault()); // else a swipe would pick up the photo
document.addEventListener("contextmenu", (e) => e.preventDefault());

function endTouch() {
  pressed = swiping = scrolling = moving = null;
  stopHolding();
}

/* ---- a long press selects a folder ---- */

function startHolding(button, e) {
  const path = button.dataset.folder;
  const timer = setTimeout(() => {
    holding = null;
    if (button.dataset.folder !== path || !button.isConnected) return; // another folder came in its place
    notATap = true; // letting go must not open the folder as well
    open("explorer"); // keeps it open
    selectFolder(path);
  }, LONG_PRESS);
  holding = { x: e.clientX, y: e.clientY, timer };
}

function stopHolding() {
  clearTimeout(holding?.timer);
  holding = null;
}

/* ---- which button is meant ---- */

function buttonAt(e) {
  const hit = e.target.closest?.("button");
  if (hit?.dataset.plane || hit?.dataset.ship) return nearestMiddle([...hit.parentElement.children], e);
  if (hit) return hit.disabled ? null : hit;
  return nearestEdge(topLayer()?.querySelectorAll("button:not(:disabled)") ?? [], e);
}

function topLayer() { // the part of the page that is in front
  if (openPanel()) return openPanel();
  if (zoomIsOpen()) return $("#zoom");
  return $("#article").hidden ? $("#" + app.view) : $("#article");
}

function nearestMiddle(buttons, e) { // for planes and ships, which can overlap
  const away = (button) => {
    const box = button.getBoundingClientRect();
    return distance(box.x + box.width / 2 - e.clientX, box.y + box.height / 2 - e.clientY);
  };
  return buttons.reduce((a, b) => (away(b) < away(a) ? b : a));
}

function nearestEdge(buttons, e) { // the finger landed beside the buttons
  let best = null, nearest = NEAR;
  for (const button of buttons) {
    const box = button.getBoundingClientRect();
    if (!box.width || getComputedStyle(button).visibility === "hidden") continue;
    const away = distance(
      Math.max(box.left - e.clientX, 0, e.clientX - box.right),
      Math.max(box.top - e.clientY, 0, e.clientY - box.bottom));
    if (away < nearest) [best, nearest] = [button, away];
  }
  return best;
}

/* ---- a tap ---- */

function tap(button) {
  if (!$("#splash").hidden) return;
  if (app.state?.dark) { // the first touch at night only wakes the screen
    post("wake", 1).then(showState).catch(() => {});
    return;
  }
  const panel = openPanel();
  if (button) {
    if (panel) open(panel.id); // starts its time again
    button.classList.add("pressed"); // shows that the touch was felt, also when the answer takes a moment
    setTimeout(() => button.classList.remove("pressed"), 250);
    press(button).catch(() => {});
  } else if (!zoomIsOpen()) {
    if (!panel) open("controls");
    else if (panel.id === "controls") open("");
  }
}
