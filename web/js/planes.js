// The screen with the planes nearby.
import { $, api, app, element, isDark, isDutch, isFree, joined, newImage, reuseButtons, t } from "./common.js";
import { onScreen, screenPlace } from "./map.js";

const TOO_OLD = 60;       // seconds; then the planes are not shown any more
const PICKED = 60 * 1000; // a plane that was tapped stays in the box for this long
const LOW = 3000;         // metres; lower ones are orange

let data = null;          // the last answer of /api/planes
let received = 0;         // when that came
let askTimer, moveTimer;
let picked = "", pickedUntil = 0;
let mapPlace = "";        // the town of the map that is shown
const routes = {};        // per flight: { from, to, airline }, or {} when unknown or not there yet

function placeAfter(plane, seconds) { // where it is now, from its speed and direction
  const km = (plane.speed ?? 0) * Math.min(seconds, 60) / 3600;
  const direction = (plane.way ?? 0) * Math.PI / 180;
  const kmPerDegree = 111.2; // from north to south; from west to east it is less
  return [
    plane.lat + km * Math.cos(direction) / kmPerDegree,
    plane.lon + km * Math.sin(direction) / kmPerDegree / Math.cos(plane.lat * Math.PI / 180),
  ];
}

export function drawPlanes() {
  if (app.view !== "planes") return;
  $("#planes .credit").textContent =
    `© OpenStreetMap${isDutch() ? "-bijdragers" : " contributors"} · adsb.fi · adsbdb.com`;
  $("#planes .wait").textContent = message();
  const planes = planesOnScreen();
  if (Date.now() > pickedUntil) picked = "";
  const main = planes.find((plane) => plane.id === picked) ?? planes[0]; // the first one is the nearest
  const taken = []; // where names are
  reuseButtons($("#flying"), planes.length, newPlane).forEach((button, i) => drawPlane(button, planes[i], main, taken));
  drawFlight(main);
}

function message() {
  if (!data || (!data.planes && !data.failed)) return t.galleryWait;
  if (data.failed && (!data.planes || data.age > TOO_OLD)) return t.planesFailed;
  return data.planes.length ? "" : t.planesNone;
}

function planesOnScreen() {
  if (!data?.planes) return [];
  const waited = (Date.now() - received) / 1000 + (data.age ?? 0);
  if (waited > TOO_OLD) return [];
  const toScreen = screenPlace(data.spot, data.zoom);
  return data.planes
    .map((plane) => ({ ...plane, ...toScreen(placeAfter(plane, waited + plane.old)) }))
    .filter(onScreen(8));
}

function newPlane() {
  const button = element("button"), icon = element("i");
  icon.dataset.icon = "airplane";
  button.append(icon, element("small"));
  return button;
}

function drawPlane(button, plane, main, taken) {
  const { x, y } = plane;
  button.dataset.plane = plane.id;
  button.style.transform = `translate(${Math.round(x - 24)}px, ${Math.round(y - 24)}px)`;
  button.firstChild.style.transform = `rotate(${plane.way ?? 0}deg)`;
  button.classList.toggle("on", plane === main);
  button.classList.toggle("low-plane", plane.height < LOW);
  const box = [x - 42, y - 14, x + 42, y + 32];
  const underTheBox = y >= 430 || (x < 420 && y > 320); // also the dots at the bottom
  const free = isFree(taken, box) && !underTheBox;
  if (free) taken.push(box);
  button.lastChild.textContent = free || plane === main ? plane.flight : "";
}

function drawFlight(plane) { // the box at the bottom
  const box = $("#flight"), [title, middle, small] = box.children;
  box.hidden = !plane;
  if (!plane) return;
  const route = routes[plane.flight], number = (n) => n.toLocaleString(t.locale);
  title.textContent = joined(plane.flight || "?", route?.airline);
  middle.textContent = route?.from && route.to ? `${route.from} → ${route.to}` : plane.type;
  small.textContent = joined(`${number(plane.height)} m ${t.high}`,
    plane.speed && `${number(plane.speed)} km/${t.hour}`, t.away(Math.round(plane.km)));
  if (plane.flight && !route) getRoute(plane.flight);
}

export function pickPlane(id) {
  picked = id;
  pickedUntil = Date.now() + PICKED;
  drawPlanes();
}

/* ---- getting them ---- */

async function getRoute(flight) {
  routes[flight] = {}; // asked only once
  try {
    routes[flight] = await api(`/api/route?flight=${encodeURIComponent(flight)}`);
  } catch {
    return;
  }
  drawPlanes();
}

async function getMap(place) {
  mapPlace = place;
  const image = newImage(`/plane-map?place=${encodeURIComponent(place)}`);
  try {
    await image.decode();
    $("#planes > img").replaceWith(image);
  } catch {
    mapPlace = ""; // tried again with the next planes
  }
}

async function getPlanes() {
  clearTimeout(askTimer);
  if (app.view !== "planes") return;
  if (!isDark()) {
    try {
      data = await api("/api/planes");
      received = Date.now();
    } catch { /* keep what is shown */ }
    if (app.view !== "planes") return;
    if (data && mapPlace !== data.place) getMap(data.place);
    drawPlanes();
  }
  clearTimeout(askTimer);
  askTimer = setTimeout(getPlanes, data?.planes || data?.failed ? 5000 : 700);
}

export function openPlanes() {
  clearInterval(moveTimer);
  moveTimer = setInterval(() => { if (!isDark()) drawPlanes(); }, 1000); // they fly on between two answers
  if (data?.place !== app.state?.place) data = null;
  drawPlanes();
  getPlanes();
}

export function closePlanes() { clearInterval(moveTimer); }
