// The screens space, art and comics: each a row of pictures to go through.
import { $, api, app, isDark, isDutch, joined, newImage, parseDay, t } from "./common.js";
import { openPanel } from "./panels.js";

export const GALLERIES = ["space", "art", "comics"];

// Per screen. data: the last answer of /api/space and so on. The other three are ids of pictures.
const newGallery = () => ({ data: null, wanted: "", shown: "", failed: "", loading: "" });
const galleries = { space: newGallery(), art: newGallery(), comics: newGallery() };
let askTimer, turnTimer;

/* ---- drawing ---- */

export function drawGallery(id) {
  if (app.view !== id) return;
  const gallery = galleries[id], box = $("#" + id);
  const item = gallery.data?.items.find((i) => i.id === gallery.wanted);
  const ready = !!item && gallery.shown === item.id;
  box.querySelector("img").style.visibility = ready ? "" : "hidden";
  box.querySelector(".wait").textContent = ready ? "" : whyWaiting(gallery, item);
  if (item && !ready && gallery.failed !== item.id) loadPicture(id, item.id);
  if (id === "space") drawSpace(item, gallery.data);
  if (id === "art") drawArt(item);
  if (id === "comics") drawComic(item, ready);
}

function whyWaiting({ data, failed }, item) {
  if (item) return failed === item.id ? t.galleryFailed : t.galleryWait;
  if (!data || data.busy) return t.galleryWait;
  return data.failed ? t.galleryFailed : t.galleryNone;
}

function drawComic(item, ready) {
  const box = $("#comics");
  box.querySelector("h2").textContent = item?.title ?? t.comics;
  box.querySelector(".name span").textContent = item ? joined(item.source, item.time && dayText(item.time)) : "";
  box.querySelector(".hint").textContent = ready ? item.note : "";
}

function drawArt(item) {
  const quote = item?.quote;
  $("#art-day").textContent = item ? artDay(parseDay(item.day ?? "")) : "";
  const title = isDutch() ? item?.title_nl : item?.title;
  $("#work").textContent = item ? joined(title, item.artist, item.date, item.source) : "";
  $("#quote").textContent = quote ? `“${quote.text}”` : "";
  $("#quote").classList.toggle("long", (quote?.text.length ?? 0) > 220);
  $("#quote-by").textContent = quote ? `${quote.author} · Wikiquote` : "";
}

function artDay(date) {
  if (date.toDateString() === new Date().toDateString()) return t.today;
  return date.toLocaleDateString(t.locale, { weekday: "long", day: "numeric", month: "long" });
}

/* ---- space: the next launch, and when the space station can be seen ---- */

const DAY = { weekday: "short", day: "numeric", month: "short" };
const TIME = { hour: "2-digit", minute: "2-digit", hour12: false };
const dayText = (time) => new Date(time * 1000).toLocaleString(t.locale, DAY);
const dayAndTime = (time) => new Date(time * 1000).toLocaleString(t.locale, { ...DAY, ...TIME });

function fromNow(time) {
  const minutes = Math.max(1, Math.round((time * 1000 - Date.now()) / 60000));
  if (minutes < 90) return t.inMinutes(minutes);
  if (minutes < 2 * 1440) return t.inHours(Math.round(minutes / 60));
  return t.inDays(Math.round(minutes / 1440));
}

function drawSpace(item, data) {
  $("#space .credit").textContent = item ? `${item.title} · ${item.source}` : "";
  const waiting = !data || data.busy;
  drawLaunch(data?.launch, waiting);
  drawPass(data, waiting);
}

function drawLaunch(launch, waiting) {
  if (!launch) {
    $("#launch-time").textContent = waiting ? "…" : t.noLaunch;
    $("#launch-name").textContent = $("#launch-place").textContent = "";
    return;
  }
  // How sure the time is: "time", "day" (only the day is known) or "" (not even that)
  const unsure = { time: "", day: t.launchDay }[launch.exact] ?? t.launchUnsure;
  const when = launch.exact === "time" ? dayAndTime(launch.time) : dayText(launch.time);
  $("#launch-time").textContent = `${when} · ${fromNow(launch.time)}`;
  $("#launch-name").textContent = joined(launch.rocket, launch.load);
  $("#launch-place").textContent = joined(unsure, launch.place);
}

function drawPass(data, waiting) {
  const pass = data?.pass;
  $("#pass-title").textContent = t.pass(data?.place ?? app.state?.place ?? "");
  if (!pass) {
    $("#pass-time").textContent = waiting ? "…" : data.known ? t.passNone : t.noLaunch;
    $("#pass-way").textContent = $("#pass-note").textContent = "";
    return;
  }
  const now = pass.start * 1000 < Date.now();
  const minutes = Math.max(1, Math.round((pass.end - pass.start) / 60));
  $("#pass-time").textContent = `${dayAndTime(pass.start)} · ${now ? t.passNow : fromNow(pass.start)}`;
  $("#pass-way").textContent = t.passWay(t.winds[pass.from], t.winds[pass.to], minutes);
  $("#pass-note").textContent = pass.visible ? t.passSeen(pass.height) : t.passHidden(pass.height);
}

/* ---- loading a picture ---- */

async function loadPicture(id, picture) {
  const gallery = galleries[id];
  if (gallery.loading === picture) return;
  gallery.loading = picture;
  const image = newImage(`/gallery-picture?id=${picture}`);
  try {
    await image.decode();
  } catch {
    gallery.failed = picture;
  }
  if (gallery.loading === picture) gallery.loading = "";
  if (gallery.wanted !== picture) return; // turned to another one meanwhile
  if (gallery.failed !== picture) {
    putPicture(id, image);
    gallery.shown = picture;
  }
  drawGallery(id);
}

function putPicture(id, image) {
  const { naturalWidth: width, naturalHeight: height } = image;
  if (id === "comics") { // always whole; small ones are not blown up too much
    enlargeComic(false);
    image.style.maxWidth = `${Math.round(width * 1.8)}px`;
    image.style.maxHeight = `${Math.round(height * 1.8)}px`;
  }
  const tallBelow = { art: 1.2, comics: 1.3 }[id]; // width / height; tall ones get the text beside them
  if (tallBelow) $("#" + id).classList.toggle("tall", width / height < tallBelow);
  $(`#${id} img`).replaceWith(image);
}

/* ---- going through them ---- */

const comicIsLarge = () => $("#comics").classList.contains("large");
export const toggleComic = () => enlargeComic(!comicIsLarge());

function enlargeComic(large) { // full width, to drag up and down
  $("#comics").classList.toggle("large", large);
  $("#comics .strip").scrollTop = 0;
  $("#zoom-in").textContent = large ? t.wholeComic : t.zoom;
  $("#zoom-in").dataset.icon = large ? "magnify-minus-outline" : "magnify-plus-outline";
}

export function turn(by) { // 1 for the next one, -1 for the one before
  const gallery = galleries[app.view], items = gallery.data?.items ?? [];
  if (!items.length) return;
  const now = items.findIndex((item) => item.id === gallery.wanted);
  gallery.wanted = items[(now + by + items.length) % items.length].id;
  gallery.failed = "";
  drawGallery(app.view);
  planTurn();
}

function planTurn() { // the next one comes by itself, but not while somebody zooms in or uses the menu
  clearTimeout(turnTimer);
  const seconds = GALLERIES.includes(app.view) ? app.state?.change_seconds[app.view] : 0;
  if (!seconds) return;
  turnTimer = setTimeout(() => {
    if (isDark() || comicIsLarge() || openPanel()) planTurn();
    else turn(1);
  }, seconds * 1000);
}

/* ---- the screen ---- */

export function openGallery(id) {
  galleries[id].wanted = galleries[id].failed = ""; // begin with today's
  enlargeComic(false);
  drawGallery(id);
  getGallery(id);
  planTurn();
}

async function getGallery(id) {
  clearTimeout(askTimer);
  if (app.view !== id) return;
  const gallery = galleries[id];
  try {
    gallery.data = await api(`/api/${id}`);
  } catch { /* keep what is shown */ }
  if (app.view !== id) return;
  const items = gallery.data?.items ?? [];
  if (!items.some((item) => item.id === gallery.wanted)) gallery.wanted = items[gallery.data?.today ?? 0]?.id ?? "";
  drawGallery(id);
  clearTimeout(askTimer);
  askTimer = setTimeout(() => getGallery(id), gallery.data && !gallery.data.busy ? 60000 : 1500);
}
