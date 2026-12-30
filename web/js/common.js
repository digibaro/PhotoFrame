// What all other files use: what is on the screen now, the texts, talking to PhotoFrame, and small helpers.
import { texts } from "./texts.js";

export const app = {
  state: null,     // the last answer of /api/state: all choices and picture groups
  view: "photos",  // the screen that is shown
  views: [],       // the screens to swipe between, from config.toml
  paused: false,   // the slideshow
};

export const $ = (selector) => document.querySelector(selector);
export const all = (selector) => [...document.querySelectorAll(selector)];
export const wait = (ms) => new Promise((done) => setTimeout(done, ms));
export const isDark = () => app.state?.dark === "dark"; // switched off at night

/* ---- texts ---- */

export let t = texts.nl; // the texts in the chosen language
export function useLanguage(language) { t = texts[language]; }
export const isDutch = () => t === texts.nl;
export const name = (text) => t.names[text] ?? text; // translates a name or problem that comes from PhotoFrame
export const joined = (...parts) => parts.filter(Boolean).join(" · "); // leaves out what is empty
export const country = (code) => new Intl.DisplayNames([t.locale], { type: "region" }).of(code);

/* ---- time ---- */

export const duration = (seconds) => (seconds < 60 ? `${seconds} s` : `${seconds / 60} ${t.min}`);
export const clockTime = (date) =>
  date.toLocaleTimeString(t.locale, { hour: "2-digit", minute: "2-digit", hour12: false });
export const secondsAgo = (seconds) => new Date(Date.now() - seconds * 1000);
export function parseDay(text) { // "2026-12-31", as a day here and not in Greenwich
  const [year, month, day] = text.split("-").map(Number);
  return new Date(year, month - 1, day);
}
export function minutesToTime(minutes) { // 90 becomes 01:30
  const two = (n) => String(n).padStart(2, "0");
  return `${two(Math.floor(minutes / 60))}:${two(minutes % 60)}`;
}

/* ---- talking to PhotoFrame ---- */

// Choices go to PhotoFrame one after the other, in the order of the touches. Every answer gets the number of
// the latest choice it knows about (`asked`), so that an older answer cannot undo a newer choice.
let choices = 0, underway = 0, line = Promise.resolve();
export const isOutdated = (asked) => asked < choices;

async function request(path, method) {
  const answer = await fetch(path, { method, headers: { "X-Frame-App": "1" } });
  if (!answer.ok) throw new Error(answer.status);
  return answer.json();
}

export async function api(path) {
  const asked = underway ? -1 : choices;
  return { ...await request(path, "GET"), asked };
}

export async function send(path) {
  const asked = ++choices;
  underway++;
  const answer = line.then(() => request(path, "POST")).finally(() => underway--);
  line = answer.catch(() => {});
  return { ...await answer, asked };
}

export const post = (what, ...values) =>
  send(`/api/${what}?${values.map((value) => "set=" + encodeURIComponent(value)).join("&")}`);

/* ---- making the page ---- */

export function setText(selector, text) { // only when it is different: that is cheaper every second
  if ($(selector).textContent !== text) $(selector).textContent = text;
}

export function element(tag, text = "", className = "") {
  const e = document.createElement(tag);
  if (text) e.textContent = text; // as text and never as HTML: it can come from the internet
  if (className) e.className = className;
  return e;
}

export function newImage(address = "") {
  const image = new Image();
  image.alt = "";
  image.draggable = false;
  if (address) image.src = address;
  return image;
}

// Gives a box exactly `count` buttons. They are reused, so that a button is never replaced while it is touched.
export function reuseButtons(box, count, make) {
  while (box.children.length > count) box.lastChild.remove();
  while (box.children.length < count) box.append(make());
  return [...box.children];
}

// Buttons for a list. Each item: { key, value, label, note, on }. A tap on it runs byData[key] in buttons.js.
export function fill(box, items) {
  const make = () => {
    const button = element("button");
    button.append(element("span"), element("small"));
    return button;
  };
  reuseButtons(box, items.length, make).forEach((button, i) => {
    const item = items[i];
    button.dataset[item.key] = item.value;
    button.classList.toggle("on", !!item.on);
    button.children[0].textContent = item.label;
    button.children[1].textContent = item.note ?? "";
  });
}
export const choice = (key, value, label, on) => ({ key, value, label, on, note: on ? t.chosen : "" });

export function drawSwitch(selector, on) { // a button with "on" or "off" under it
  $(selector).classList.toggle("on", on);
  $(`${selector} small`).textContent = on ? t.on : t.off;
}

// Boxes are [left, top, right, bottom]. Remembers the box when it does not cover one of those in `taken`.
export const isFree = (taken, box) =>
  !taken.some((other) => box[0] < other[2] && box[2] > other[0] && box[1] < other[3] && box[3] > other[1]);

/* ---- picture groups ---- */

export const label = (group) => (group.kind === "samba" ? group.label : name(group.label));
export const problem = (group) =>
  (group.on && group.status !== "ok" && group.status !== "starting" ? name(group.status) : "");
