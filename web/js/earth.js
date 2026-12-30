// The screen with the earth: the pictures of a weather satellite, played as a film.
import { $, api, app, clockTime, isDark, t } from "./common.js";

const WIDTH = 800, HEIGHT = 480;
const FRAME = 160, REST = 3000; // milliseconds per picture, and at the newest one

let area = "europe";      // or "world"
let data = null;          // the last answer of /api/earth
let pictures = new Map(); // time: { image, ready }
let position = 0;         // in the film
let loading = false;
let playTimer, askTimer;

const allTimes = () => data?.films[area] ?? [];
const readyTimes = () => allTimes().filter((time) => pictures.get(time)?.ready);

export function drawEarth() { // everything but the film itself
  if (app.view !== "earth") return;
  $("#earth-area").textContent = area === "europe" ? t.world : t.europe;
  $("#earth .credit").textContent = `Meteosat · © EUMETSAT ${new Date().getFullYear()}`;
  $("#earth .wait").textContent = readyTimes().length ? ""
    : data?.failed && !allTimes().length ? t.galleryFailed : t.galleryWait;
}

function drawFrame(time) {
  const c = $("#earth canvas").getContext("2d"), image = pictures.get(time).image;
  if (area === "world") {
    c.clearRect(0, 0, WIDTH, HEIGHT);
    c.drawImage(image, (WIDTH - HEIGHT) / 2, 0, HEIGHT, HEIGHT); // a square one, in the middle
  } else {
    c.drawImage(image, 0, 0, WIDTH, HEIGHT);
    if (data.spot) drawTown(c, data.spot, data.edges);
  }
  const date = new Date(time * 1000);
  $("#earth-time").textContent = `${date.toLocaleDateString(t.locale, { weekday: "short" })} ${clockTime(date)}`;
}

function drawTown(c, [latitude, longitude], [left, bottom, right, top]) { // the edges are in metres, as on a web map
  const radius = 6378137;
  const east = radius * longitude * Math.PI / 180;
  const north = radius * Math.log(Math.tan(Math.PI / 4 + latitude * Math.PI / 360));
  c.strokeStyle = "#ff5f6d";
  c.lineWidth = 2.5;
  c.beginPath();
  c.arc((east - left) / (right - left) * WIDTH, (top - north) / (top - bottom) * HEIGHT, 6, 0, 2 * Math.PI);
  c.stroke();
}

function play() {
  clearTimeout(playTimer);
  if (app.view !== "earth" || isDark()) return;
  const times = readyTimes();
  if (position >= times.length) position = 0;
  const isNewest = position === times.length - 1;
  drawEarth();
  if (times.length) drawFrame(times[position]);
  position++;
  playTimer = setTimeout(play, isNewest ? REST : FRAME);
}

async function loadPictures() { // one at a time; the newest first, so there is something to see at once
  if (loading) return;
  loading = true;
  while (app.view === "earth") {
    const time = [...allTimes()].reverse().find((x) => !pictures.has(x));
    if (!time) break;
    const picture = { image: new Image(), ready: false };
    pictures.set(time, picture);
    picture.image.src = `/earth-picture?area=${area}&id=${time}`;
    try {
      await picture.image.decode();
      picture.ready = true;
    } catch { /* tried again later, by getEarth */ }
    if (readyTimes().length === 1) {
      position = 0;
      play();
    }
  }
  loading = false;
}

async function getEarth() {
  clearTimeout(askTimer);
  if (app.view !== "earth") return;
  try {
    data = await api("/api/earth");
  } catch { /* keep what is shown */ }
  if (app.view !== "earth") return;
  for (const [time, picture] of pictures) {
    const failed = !picture.ready && picture.image.complete;
    if (failed || !allTimes().includes(time)) pictures.delete(time);
  }
  drawEarth();
  loadPictures();
  play();
  clearTimeout(askTimer);
  askTimer = setTimeout(getEarth, data && !data.busy ? 60000 : 3000);
}

export function openEarth() {
  pictures = new Map();
  position = 0;
  $("#earth-time").textContent = "";
  drawEarth();
  getEarth();
}

export function closeEarth() {
  clearTimeout(playTimer);
  pictures = new Map(); // gives the memory back
}

export function changeEarthArea() {
  area = area === "europe" ? "world" : "europe";
  $("#earth canvas").getContext("2d").clearRect(0, 0, WIDTH, HEIGHT);
  openEarth();
}
