// Photos sent with Telegram: the notice that one came, and the panel with the people.
import { $, app, element, joined, name, post, t } from "./common.js";
import { open, openPanel, whenClosed } from "./panels.js";
import { go, photo, showSent, takeOff } from "./photos.js";
import { setView } from "./screens.js";
import { showState } from "./state.js";
import { endZoom, zoomIsOpen } from "./zoom.js";

const MINUTE = 60 * 1000;
const EVERYTHING = "all";

let askedFor = "";       // the first tap on "remove": the number of that person, or EVERYTHING for all photos
let newest = 0;          // the last photo that was announced
const told = new Set();  // people who want to send, and were announced

/* ---- the notice ---- */

let noticeOpens = "", noticeTimer; // "family" for the panel, or the number of the photo

function notice(text, opens, stays = MINUTE) {
  noticeOpens = opens;
  $("#notice").textContent = text;
  $("#notice").dataset.icon = opens === "family" ? "account-check" : "camera";
  $("#notice").hidden = false;
  clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => { $("#notice").hidden = true; }, stays);
}

export async function tapNotice() {
  $("#notice").hidden = true;
  if (noticeOpens === "family") return open("family");
  endZoom();
  open("");
  if (app.view !== "photos") await setView("photos");
  await showSent(noticeOpens);
}

function announce(family) {
  for (const person of family.waiting.filter((p) => !told.has(p.id))) {
    told.add(person.id);
    notice(t.wants(person.name), "family");
  }
  if (!family.news || family.news.id <= newest) return;
  newest = family.news.id;
  const groupIsOn = app.state.groups.some((group) => group.kind === "family" && group.on);
  const showNow = app.view === "photos" && groupIsOn && !app.paused && !zoomIsOpen() && !openPanel();
  notice(t.newPhoto(family.news.name), newest, showNow ? 8000 : MINUTE);
  if (showNow) showSent(newest).catch(() => {});
}

/* ---- the panel ---- */

export function drawFamily(before) { // `before`: the state until now; null when the page just started
  const family = app.state.family;
  drawTexts(family);
  drawClear(family);
  drawPeople(family);
  if (!before) newest = family?.news?.id ?? 0; // from before this page was there
  const photoIsGone = typeof noticeOpens === "number" && noticeOpens !== family?.news?.id;
  if (photoIsGone) $("#notice").hidden = true;
  if (family && !app.state.dark) announce(family); // at night they wait until somebody wakes the screen
}

function drawTexts(family) {
  let short = t.familyNone, long = t.familyOff;
  if (family?.trouble) short = long = name(family.trouble);
  else if (family) {
    short = t.familyCount(family.people.length, family.waiting.length);
    long = family.bot ? t.familyHow(family.bot) : t.checking;
  }
  $("#v-family").textContent = short;
  $("#family-note").textContent = long;
}

function drawClear(family) {
  const photos = (family?.people ?? []).reduce((sum, person) => sum + person.photos, 0);
  const asked = askedFor === EVERYTHING;
  $("#clear").hidden = !photos;
  $("#clear").textContent = asked ? t.clearSure(photos) : t.clearAll;
  $("#clear").classList.toggle("sure", asked);
}

function drawPeople(family) {
  const people = family ? [...family.waiting.map((p) => ({ ...p, isWaiting: true })), ...family.people] : [];
  const now = JSON.stringify([t.locale, askedFor, people]);
  const box = $("#people");
  if (box.dataset.shown === now) return; // else a button could be replaced while it is touched
  box.dataset.shown = now;
  box.replaceChildren(...people.map(personRow));
  if (family && !family.trouble && !people.length) box.append(element("p", t.familyNobody));
}

function personRow(person) {
  const button = (action, icon, text, style = "") => { // the action is in buttons.js
    const b = element("button", text, style);
    b.dataset[action] = person.id;
    b.dataset.icon = icon;
    return b;
  };
  const sure = askedFor === person.id;
  const who = element("div"), row = element("div", "", "person");
  who.append(element("b", person.name),
    element("small", joined(person.user && "@" + person.user, person.isWaiting ? t.asks : t.sent(person.photos))));
  row.append(who);
  if (person.isWaiting) {
    row.append(
      button("allow", "account-check", t.allow, "main"),
      button("deny", "account-cancel", sure ? t.sure : t.deny, sure ? "sure" : ""));
  } else {
    row.append(
      button("control", "remote", person.control ? t.controlOn : t.control, person.control ? "on" : ""),
      button("deny", "account-remove", sure ? t.sure : t.expel, sure ? "sure" : ""));
  }
  return row;
}

/* ---- its buttons ---- */

export const allow = async (person) => showState(await post("allow", person));
export const control = async (person) => showState(await post("control", person));

function askFirst(what) { // true at the second tap
  const again = askedFor === what;
  askedFor = again ? "" : what;
  if (!again) showState(app.state);
  return again;
}

export async function deny(person) { // this also takes away the photos of that person
  if (!askFirst(person)) return;
  showState(await post("deny", person));
  const group = app.state.groups.find((g) => g.id === photo.group);
  if (app.view === "photos" && group?.kind === "family") go("next");
}

export async function clearPhotos() {
  if (!askFirst(EVERYTHING)) return;
  showState(await post("clear", 1));
  if (photo.info?.photo) takeOff();
}

whenClosed("family", () => { askedFor = ""; });
