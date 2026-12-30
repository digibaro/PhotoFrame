// The slideshow.
import {
  $, all, api, app, country, isDark, isDutch, joined, label, parseDay, post, problem, t, wait,
} from "./common.js";
import { whenClosed } from "./panels.js";
import { showState } from "./state.js";
import { zoomIsOpen } from "./zoom.js";

export const photo = { id: 0, group: "", info: null }; // on the screen now

const layers = all(".photo"); // two pictures: the one on the screen, and the next one that comes over it
let front = 0;                // which of the two is on the screen
let busy = false;             // a photo is being fetched
let wish = "";                // what was asked meanwhile: next or previous
let timer;

/* ---- the next photo ---- */

export function stopPhotos() { clearTimeout(timer); }

export function planNext(seconds = app.state?.seconds ?? 30) {
  stopPhotos();
  if (!app.paused && app.view === "photos" && !isDark()) timer = setTimeout(() => go("next"), seconds * 1000);
}

export async function go(direction) { // next or previous
  if (busy) { wish = direction; return; }
  busy = true;
  let seconds; // until the one after this; normally as chosen
  try {
    const state = await api(`/api/${direction}?id=${photo.id}`);
    showState(state);
    if (state.picture) await showPhoto(state.picture, direction === "previous");
    else if (direction === "next") {
      seconds = 2; // the first pictures are still being fetched
      explainNoPhoto();
    }
  } catch {
    seconds = 3;
  }
  busy = false;
  if (wish) {
    const wanted = wish;
    wish = "";
    return go(wanted);
  }
  planNext(seconds);
}

async function showPhoto(picture, backwards) {
  const back = layers[1 - front];
  stopMotion(back);
  back.fetchPriority = "high";
  back.src = `/picture?id=${picture.id}&fit=${app.state.fit}`;
  await back.decode();
  change(layers[front], back, backwards);
  front = 1 - front;
  Object.assign(photo, { id: picture.id, group: picture.group, info: picture.info });
  $("#caption").textContent = caption(photo.info);
  drawDelete();
  $("#message").textContent = "";
}

function explainNoPhoto() {
  const on = app.state.groups.filter((group) => group.on);
  // When the chosen group has nothing: say so, instead of keeping a picture of a group that is off.
  const nothingToShow = on.every(problem) && !on.some((group) => group.id === photo.group);
  if (nothingToShow) {
    for (const layer of layers) layer.classList.remove("on");
    $("#caption").textContent = "";
  }
  if (!photo.id || nothingToShow) {
    $("#message").textContent = joined(...on.filter(problem).map((g) => `${label(g)}: ${problem(g)}`)) || t.looking;
  }
}

export function refit() { // another choice for "fit"
  if (photo.id) layers[front].src = `/picture?id=${photo.id}&fit=${app.state.fit}`;
}

export function nextIfGroupIsOff() { // do not keep looking at a photo of a group that was switched off
  const group = app.state.groups.find((g) => g.id === photo.group);
  if (app.view === "photos" && !group?.on) go("next");
}

/* ---- the change from one photo to the next ---- */

// Only transform and opacity are animated: those are cheap on a Raspberry Pi.
export const stopMotion = (e) => e.getAnimations().forEach((animation) => animation.cancel());

function change(old, next, backwards) {
  const how = app.state.transition;
  const hadPhoto = old.classList.contains("on");
  next.classList.add("on", "top");
  old.classList.remove("top");
  const finish = () => {
    if (!next.classList.contains("top")) return; // another one came already
    old.classList.remove("on");
    stopMotion(old);
  };
  if (how === "zoom") {
    next.animate([{ transform: "scale(1)" }, { transform: "scale(1.12)" }],
      { duration: Math.min(app.state.seconds + 2, 40) * 1000, fill: "forwards", easing: "linear" });
  }
  if (how === "none" || !hadPhoto) return finish();
  const time = { duration: 1200, easing: "ease-in-out" };
  if (how === "slide") {
    const from = backwards ? -100 : 100;
    old.animate([{ transform: "translateX(0)" }, { transform: `translateX(${-from}%)` }],
      { ...time, fill: "forwards" });
    next.animate([{ transform: `translateX(${from}%)` }, { transform: "translateX(0)" }], time).onfinish = finish;
  } else {
    next.animate([{ opacity: 0 }, { opacity: 1 }], time).onfinish = finish;
  }
}

/* ---- the text with a photo ---- */

export function placeName(town, code) { // the country only when it is not the Netherlands on a Dutch screen
  const atHome = code === "NL" && isDutch();
  return code && !atHome ? `${town}, ${country(code)}` : town;
}

export function caption(info) {
  if (!info) return "";
  return joined(
    info.by && t.sentBy(info.by),
    info.caption,
    info.text,
    info.taken && parseDay(info.taken).toLocaleDateString(t.locale, { day: "numeric", month: "long", year: "numeric" }),
    info.town && placeName(info.town, info.country),
    info.folder,
    info.offline && t.offline,
  );
}

/* ---- photos sent by family ---- */

let doomed = 0; // the photo that a second tap deletes; never another one that came meanwhile

export function drawDelete() {
  const sent = app.view === "photos" && !zoomIsOpen() ? photo.info?.photo ?? 0 : 0; // its number, or 0
  if (doomed !== sent) doomed = 0;
  $("#delete").hidden = !sent;
  $("#delete").textContent = doomed ? t.sure : t.remove1;
  $("#delete").classList.toggle("sure", !!doomed);
}

export async function tapDelete() {
  const sent = photo.info?.photo;
  if (!sent) return;
  if (doomed !== sent) {
    doomed = sent;
    return drawDelete();
  }
  doomed = 0;
  showState(await post("delete", sent));
  if (photo.info?.photo === sent) takeOff();
}

export function takeOff() { // a deleted photo leaves the screen at once
  for (const layer of layers) layer.classList.remove("on");
  $("#caption").textContent = photo.group = "";
  photo.info = null;
  drawDelete();
  go("next");
}

export async function showSent(sent) { // `sent`: the number of the photo
  while (busy) await wait(100);
  if (photo.info?.photo === sent && layers[front].classList.contains("on")) return; // it is there already
  stopPhotos();
  await post("show", sent);
  await go("next");
}

whenClosed("controls", () => { doomed = 0; });
