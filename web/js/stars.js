// The screen with the stars, planets and moon. PhotoFrame does the calculations (frame/sky.py); this only draws.
import { $, api, app, clockTime, element, isFree, t } from "./common.js";

const PLANETS = { Mercury: "#c9b8a8", Venus: "#fff3c4", Mars: "#ff8a5c", Jupiter: "#ffd9a0", Saturn: "#f0d060" };
const MIDDLE = 240, RADIUS = 218; // of the round map, in pixels
const HOUR = 3600;

let sky = null; // the last answer of /api/sky
let skyTimer;

// The map in PhotoFrame's answer goes from -1 to 1
const place = ([x, y]) => [MIDDLE + x * RADIUS, MIDDLE + y * RADIUS];

function disc(c, x, y, radius, color) {
  c.fillStyle = color;
  c.beginPath();
  c.arc(x, y, radius, 0, 2 * Math.PI);
  c.fill();
}

function starColor(index) { // from blue to orange; the "B-V" of astronomers
  if (index < 0) return "#b5ccff";
  if (index < 0.4) return "#e6eeff";
  if (index < 0.8) return "#fff8e8";
  return index < 1.3 ? "#ffe0b0" : "#ffc08a";
}

function drawMoon(c, x, y, radius, age) { // age in degrees: 0 is new moon, 180 full moon
  c.save();
  c.translate(x, y);
  if (age > 180) c.scale(-1, 1); // waning: lit on the left
  const phase = Math.cos(age * Math.PI / 180);
  disc(c, 0, 0, radius, "#2b3140");
  // The light half first, then the shadow line as half an ellipse
  c.fillStyle = "#f4ecd0";
  c.beginPath();
  c.arc(0, 0, radius, -Math.PI / 2, Math.PI / 2);
  c.ellipse(0, 0, Math.abs(phase) * radius, radius, 0, Math.PI / 2, -Math.PI / 2, phase > 0);
  c.fill();
  c.restore();
}

/* ---- the round map ---- */

function drawMap(c) {
  const background = c.createRadialGradient(MIDDLE, MIDDLE, 20, MIDDLE, MIDDLE, RADIUS);
  background.addColorStop(0, "#0b1433");
  background.addColorStop(1, "#1b2c55");
  disc(c, MIDDLE, MIDDLE, RADIUS, background);
  drawConstellations(c);
  for (const [x, y, brightness, color] of sky.stars) { // a lower number is a brighter star
    disc(c, ...place([x, y]), Math.max(0.7, 3.7 - 0.72 * brightness), starColor(color));
  }
  drawNames(c);
}

function drawConstellations(c) {
  c.strokeStyle = "rgb(130 165 230 / .45)";
  c.lineWidth = 1;
  for (const line of sky.lines) {
    c.beginPath();
    line.forEach((point, i) => (i ? c.lineTo(...place(point)) : c.moveTo(...place(point))));
    c.stroke();
  }
}

function drawNames(c) { // the most important first; a name that would cover another one is left out
  const taken = [];
  const write = (text, [x, y], font, color, below = 0) => {
    c.font = font;
    const half = c.measureText(text).width / 2 + 3;
    const middle = Math.min(476 - half, Math.max(4 + half, x)); // not off the edge
    const box = [middle - half, y + below - 8, middle + half, y + below + 8];
    if (!isFree(taken, box)) return;
    taken.push(box);
    c.fillStyle = color;
    c.fillText(text, middle, y + below);
  };
  const under = (y, distance) => (y > 440 ? -distance : distance); // near the lower edge: above it
  c.textAlign = "center";
  c.textBaseline = "middle";

  t.compass.forEach((text, i) => {
    const angle = i * Math.PI / 2, far = RADIUS + 11;
    write(text, [MIDDLE - Math.sin(angle) * far, MIDDLE - Math.cos(angle) * far], "700 17px sans-serif", "#9cc4ff");
  });
  if (sky.moon.at) {
    const [x, y] = place(sky.moon.at);
    drawMoon(c, x, y, 11, sky.moon.age);
    taken.push([x - 12, y - 12, x + 12, y + 12]);
    write(t.planets.Moon, [x, y], "700 14px sans-serif", "#fff", under(y, 20));
  }
  for (const planet of sky.planets.filter((p) => p.at)) {
    const [x, y] = place(planet.at);
    disc(c, x, y, 5.5, PLANETS[planet.name]);
    write(t.planets[planet.name], [x, y], "700 14px sans-serif", PLANETS[planet.name], under(y, 14));
  }
  for (const wanted of [1, 2]) { // the well-known constellations first
    for (const [text, rank, x, y] of sky.names) {
      if (rank === wanted) write(t.constellations[text] ?? text, place([x, y]), "13px sans-serif", "#a9bfe8");
    }
  }
  for (const [x, y, , , text] of sky.stars) if (text) write(text, place([x, y]), "12px sans-serif", "#fff", 12);
}

/* ---- the text beside it ---- */

function whereIsIt(body) { // the moon or a planet: where it is, or when it rises
  const clock = (time) => clockTime(new Date(time * 1000));
  if (body.at) {
    const direction = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"][Math.round(body.way / 45) % 8];
    const setsSoon = body.set && body.set - sky.time < 12 * HOUR;
    return t.highIn(t.winds[direction], body.high) + (setsSoon ? `, ${t.setsAt(clock(body.set))}` : "");
  }
  return body.rise && body.rise - sky.time < 14 * HOUR ? t.risesAt(clock(body.rise)) : t.notUp;
}

function drawSide() {
  const shown = new Date(sky.time * 1000), moon = sky.moon;
  $("#sky-place").textContent = t.skyFrom(sky.place);
  $("#sky-time").textContent = sky.now ? `${t.skyNow}, ${clockTime(shown)}`
    : t.skyLater(clockTime(shown), shown.getHours() >= 15);

  const c = $(".moon canvas").getContext("2d");
  c.clearRect(0, 0, 76, 76);
  drawMoon(c, 38, 38, 36, moon.age);
  $("#moon-name").textContent = `${t.moons[Math.round(moon.age / 45) % 8]}, ${moon.lit}%`;
  $("#moon-way").textContent = whereIsIt(moon);
  $("#moon-full").textContent = t.fullMoon(new Date(moon.full * 1000).toLocaleDateString(t.locale,
    { weekday: "short", day: "numeric", month: "long" }));

  $("#planets").replaceChildren(...sky.planets.map((planet) => {
    const row = element("div"), dot = element("i");
    dot.style.background = PLANETS[planet.name];
    row.classList.toggle("up", !!planet.at);
    row.append(dot, element("dt", t.planets[planet.name]), element("dd", whereIsIt(planet)));
    return row;
  }));
}

/* ---- the screen ---- */

export function drawSky() {
  if (app.view !== "sky") return;
  $("#sky .wait").textContent = sky ? "" : t.galleryWait;
  $("#sky .side").style.visibility = sky ? "" : "hidden";
  const c = $("#sky canvas").getContext("2d");
  c.clearRect(0, 0, 480, 480);
  if (!sky) return;
  drawMap(c);
  drawSide();
}

export function openSky() {
  drawSky();
  getSky();
}

async function getSky() {
  clearTimeout(skyTimer);
  if (app.view !== "sky") return;
  try {
    sky = await api("/api/sky");
  } catch { /* keep what is shown */ }
  drawSky();
  clearTimeout(skyTimer);
  skyTimer = setTimeout(getSky, sky ? 60000 : 3000);
}
