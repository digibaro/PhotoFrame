// The screen with the ships.
import {
  $, api, app, country, element, isDark, isFree, joined, newImage, post, reuseButtons, t,
} from "./common.js";
import { onScreen, screenPlace } from "./map.js";
import { open } from "./panels.js";
import { showState } from "./state.js";

const TOO_OLD = 900;       // seconds; then the ships are not shown any more
const PICKED = 120 * 1000; // a ship that was tapped stays in the box for this long
const MOST_NAMES = 12;
const COLORS = { cargo: "#7bdc86", tanker: "#ff8a5c", passenger: "#6fd3ff", other: "#ffd76a" };

let data = null;           // the last answer of /api/ships
let received = 0;          // when that came
let askTimer;
let picked = "", pickedUntil = 0;
let mapArea = "";          // the area of the map that is shown

export const areaName = (area) => (area === "@town" ? t.around(app.state.place) : area);
const areaNow = () => app.state.sea + app.state.place;
const color = (ship) => COLORS[ship.kind] ?? COLORS.other;

export function drawShips() {
  if (app.view !== "ships") return;
  const age = data?.age == null ? 0 : data.age + (Date.now() - received) / 1000;
  $("#ships .credit").textContent = "© OpenStreetMap · OpenSeaMap CC BY-SA · Open Waters AIS · AISHub";
  $("#ships .wait").textContent = message(age);
  $("#ships .legend").replaceChildren(...Object.entries(COLORS).map(([kind, shade]) => {
    const word = element("span", t.ships[kind]);
    word.style.color = shade;
    return word;
  }));
  const ships = age > TOO_OLD ? [] : shipsOnScreen();
  const main = mainShip(ships);
  const taken = []; // where names are
  reuseButtons($("#sailing"), ships.length, newShip).forEach((button, i) => drawShip(button, ships[i], main, taken));
  drawCard(main);
}

function message(age) {
  if (!data || (!data.ships && !data.failed)) return t.galleryWait;
  if (!data.ships || age > TOO_OLD) return t.shipsFailed;
  return data.ships.length ? "" : t.shipsNone;
}

function shipsOnScreen() { // the longest first
  if (!data?.ships) return [];
  const toScreen = screenPlace(data.spot, data.zoom);
  return data.ships.map((ship) => ({ ...ship, ...toScreen([ship.lat, ship.lon]) })).filter(onScreen(6));
}

function mainShip(ships) { // the one that was tapped, else the longest one that is not behind a box or button
  if (Date.now() > pickedUntil) picked = "";
  const inSight = ({ x, y }) => y > 30 && (y < 320 || (x > 440 && x < 540));
  return ships.find((ship) => ship.id === picked) ?? ships.find(inSight) ?? ships[0];
}

function newShip() {
  const button = element("button");
  button.append(element("i"), element("small"));
  return button;
}

function drawShip(button, ship, main, taken) {
  const { x, y } = ship;
  const hull = button.firstChild, long = Math.min(28, 12 + (ship.length ?? 20) / 14);
  button.dataset.ship = ship.id;
  button.style.transform = `translate(${Math.round(x - 18)}px, ${Math.round(y - 18)}px)`;
  button.classList.toggle("on", ship === main);
  hull.style.height = `${long}px`;
  hull.style.width = `${Math.round(long / 3.4) + 2}px`;
  hull.style.background = ship === main ? "#fff" : color(ship);
  hull.style.transform = `translate(-50%, -50%) rotate(${ship.way ?? 0}deg)`;

  const half = ship.name.length * 3.6 + 4; // about half the width of the name
  const box = [x - half, y - 10, x + half, y + 29];
  const underTheBox = x < 440 && y > 320, underTheButton = x > 560 && y > 330;
  const inSight = y > 30 && y < 420 && !underTheBox && !underTheButton;
  const free = ship.name && inSight && isFree(taken, box) && (ship === main || taken.length < MOST_NAMES);
  if (free) taken.push(box);
  button.lastChild.textContent = free || ship === main ? ship.name : "";
}

function drawCard(ship) { // the box at the bottom
  const box = $("#ship"), [title, middle, small] = box.children;
  box.hidden = !ship;
  if (!ship) return;
  title.textContent = ship.name || ship.id;
  middle.textContent = joined(t.ships[ship.kind], ship.flag && country(ship.flag.toUpperCase()));
  small.textContent = joined(ship.to && `${t.heading} ${ship.to}`,
    ship.speed != null && `${ship.speed} km/${t.hour}`, ship.length && t.metres(ship.length));
}

export function pickShip(id) {
  picked = id;
  pickedUntil = Date.now() + PICKED;
  drawShips();
}

/* ---- getting them ---- */

async function getMap(area) {
  mapArea = area;
  const image = newImage(`/ship-map?area=${encodeURIComponent(area)}`);
  try {
    await image.decode();
    if (mapArea === area) $("#ships > img").replaceWith(image);
  } catch {
    if (mapArea === area) mapArea = ""; // tried again with the next ships
  }
}

async function getShips() {
  clearTimeout(askTimer);
  if (app.view !== "ships") return;
  if (!isDark()) {
    const area = areaNow();
    let answer = null;
    try {
      answer = await api("/api/ships");
    } catch { /* keep what is shown */ }
    if (app.view !== "ships") return;
    if (area !== areaNow()) return getShips(); // another area was chosen meanwhile
    if (answer) {
      data = answer;
      received = Date.now();
    }
    if (mapArea !== area) getMap(area);
    drawShips();
  }
  clearTimeout(askTimer);
  askTimer = setTimeout(getShips, data?.ships || data?.failed ? 15000 : 1000);
}

export function openShips() {
  if (mapArea !== areaNow()) {
    data = null;
    $("#ships > img").replaceWith(newImage()); // not the map of another area
  }
  drawShips();
  getShips();
}

export async function chooseArea(area) {
  showState(await post("sea", area));
  open("");
  openShips();
}
