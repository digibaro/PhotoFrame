// The screen with the clock and the weather, and the clock and weather over the photos.
import {
  $, api, app, clockTime, element, joined, parseDay, post, secondsAgo, setText, t,
} from "./common.js";
import { open } from "./panels.js";
import { showState } from "./state.js";
import { weatherKind } from "./texts.js";

const TOO_OLD = 3 * 3600; // seconds; then the weather over the photos goes away

let weather = null; // the last answer of /api/weather
let weatherTimer;

const degrees = (n) => (typeof n === "number" ? `${Math.round(n)}°` : "–");
const showsWeather = () => app.view === "clock" || (app.view === "photos" && app.state?.overlay_weather === "on");

/* ---- the time ---- */

export function drawTime() {
  const now = new Date();
  const day = { weekday: "long", day: "numeric", month: "long" };
  const unsure = app.state && !app.state.clock_ok; // no time from the internet yet
  setText("#time", clockTime(now));
  setText("#date", now.toLocaleDateString(t.locale, { ...day, year: "numeric" }));
  setText("#over-time", clockTime(now));
  setText("#over-date", unsure ? t.clockUnsure : now.toLocaleDateString(t.locale, day));
}

/* ---- the weather ---- */

function weatherIcon(id) { // the drawings are at the top of index.html
  const svgSpace = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(svgSpace, "svg");
  svg.append(document.createElementNS(svgSpace, "use"));
  svg.firstChild.setAttribute("href", "#i-" + id);
  return svg;
}

function iconNow(now) {
  const [, day, night] = weatherKind(now.code);
  return "#i-" + (now.day ? day : night);
}

export function drawOverlayWeather() {
  const data = weather?.data;
  const usable = data && weather.place === app.state.place && weather.age <= TOO_OLD;
  const box = $("#over-weather");
  box.hidden = app.state?.overlay_weather !== "on" || !usable;
  if (box.hidden) return;
  box.querySelector("use").setAttribute("href", iconNow(data.now));
  setText("#over-weather span", degrees(data.now.temp));
}

export function drawWeather() {
  const data = weather?.data;
  drawOverlayWeather();
  $("#clock-note").textContent = weather && !weather.clock_ok ? t.clockUnsure : "";
  $("#weather-note").textContent = weatherNote();
  $("#weather-note").classList.toggle("old", !!weather && (weather.failed || weather.age > 7200));
  $(".current").hidden = !data;
  $("#days").replaceChildren(...(data?.days ?? []).map(dayCard));
  if (!data) return;
  const now = data.now;
  $("#now-icon use").setAttribute("href", iconNow(now));
  $("#now-temp").textContent = degrees(now.temp);
  $("#now-text").textContent = t.weather[weatherKind(now.code)[0]];
  $("#now-more").textContent = `${t.feels} ${degrees(now.feels)} · ${t.wind} ${Math.round(now.wind)} km/${t.hour}`;
  drawAir(data.air ?? {});
}

function weatherNote() {
  if (!weather?.data) return weather?.failed ? t.weatherFailed : t.weatherWait;
  return joined(`${t.updated} ${clockTime(secondsAgo(weather.age))}`, "Open-Meteo.com",
    weather.data.air && "CAMS ENSEMBLE");
}

function drawAir({ air, pollen, kinds = [] }) { // both are levels: 0 is the best
  const lines = [];
  if (air != null) lines.push(`${t.air}: ${t.airs[air]}`);
  if (pollen != null) {
    const which = kinds.length ? ` (${kinds.map((kind) => t.pollenKinds[kind]).join(", ")})` : "";
    lines.push(`${t.pollen}: ${t.pollens[pollen]}${which}`);
  }
  $("#air").textContent = lines.join("\n");
  $("#air").classList.toggle("bad", air >= 3 || pollen >= 3);
}

function dayCard(day, i) {
  const title = i === 0 ? t.today
    : parseDay(day.date).toLocaleDateString(t.locale, { weekday: "short", day: "numeric" });
  const temperatures = element("div");
  temperatures.append(element("b", degrees(day.max)), " ", element("span", degrees(day.min), "low-temp"));
  const card = element("div", "", "day");
  card.append(element("div", title), weatherIcon(weatherKind(day.code)[1]), temperatures,
    element("div", typeof day.rain === "number" ? `☂ ${day.rain}%` : "", "rain"));
  return card;
}

export async function getWeather() { // keeps itself up to date as long as the weather is shown
  clearTimeout(weatherTimer);
  if (!showsWeather()) return;
  try {
    weather = await api("/api/weather");
    if (weather.place !== app.state?.place) weather = null;
  } catch { /* keep what is shown */ }
  drawWeather();
  clearTimeout(weatherTimer);
  weatherTimer = setTimeout(getWeather, weather?.data || weather?.failed ? 60000 : 2000);
}

let overlayWasShown = false;
export function followOverlay() { // starts getting the weather when it was just switched on
  const shown = app.view === "photos" && app.state.overlay_weather === "on";
  drawOverlayWeather();
  if (shown && !overlayWasShown) getWeather();
  overlayWasShown = shown;
}

export async function choosePlace(place) {
  weather = null;
  showState(await post("place", place));
  drawWeather();
  getWeather();
  open("");
}

export function openClock() {
  drawTime();
  getWeather();
}

export function drawClock() {
  drawTime();
  drawWeather();
}
