import { texts, weatherKind } from "./texts.js";

const $ = (s) => document.querySelector(s);
const all = (s) => [...document.querySelectorAll(s)];
const layers = all(".photo");
const panels = all(".panel");
let front = 0, current = 0, group = "", paused = false, busy = false, again = false;
let timer, hideTimer, seconds = 30, view = "photos", state = null;
let t = texts.nl;
const name = (s) => t.names[s] ?? s;

// Choices go to the server one after the other, in the order of the touches. An answer
// from before the latest choice is marked by its number, so that it cannot undo it.
let posts = 0, underway = 0, line = Promise.resolve();
const ask = async (path, method) => {
  const r = await fetch(path, { method, headers: { "X-Frame-App": "1" } });
  if (!r.ok) throw new Error(r.status);
  return r.json();
};
const api = async (path, method = "GET") => {
  if (method === "GET") {
    const asked = underway ? -1 : posts;
    return { ...await ask(path, method), asked };
  }
  const asked = ++posts;
  underway++;
  const answer = line.then(() => ask(path, method)).finally(() => underway--);
  line = answer.catch(() => {});
  return { ...await answer, asked };
};
const post = (what, ...values) => api(`/api/${what}?${values.map((v) => "set=" + encodeURIComponent(v)).join("&")}`, "POST");
const duration = (s) => (s < 60 ? `${s} s` : `${s / 60} ${t.min}`);
const problem = (g) => (g.on && g.status !== "ok" && g.status !== "starting" ? name(g.status) : "");
const label = (g) => (g.kind !== "samba" ? name(g.label) : g.label);

// Buttons are reused, so an update never replaces one while it is being touched.
function fill(box, items) {
  while (box.children.length > items.length) box.lastChild.remove();
  items.forEach((item, i) => {
    let b = box.children[i];
    if (!b) {
      b = document.createElement("button");
      b.append(document.createElement("span"), document.createElement("small"));
      box.append(b);
    }
    b.dataset[item.key] = item.value;
    b.classList.toggle("on", !!item.on);
    b.children[0].textContent = item.label;
    b.children[1].textContent = item.note ?? "";
  });
}
const choice = (key, value, text, on) => ({ key, value, label: text, on, note: on ? t.chosen : "" });

function setLanguage(language) {
  if (document.documentElement.lang === language && t === texts[language] && $("#remove").textContent) return;
  t = texts[language];
  document.documentElement.lang = language;
  for (const e of all("[data-t]")) e.textContent = t[e.dataset.t];
  $("#caption").textContent = caption(info);
  drawTime();
  drawWeather();
  drawNews();
  if (GALLERIES.includes(view)) drawGallery(view);
  drawSky();
  drawEarth();
  drawPlanes();
  drawShips();
  drawGames();
}

const PICKS = {
  seconds: { title: "delayTitle", items: (s) => s.delays.map((d) => [d, duration(d)]) },
  order: { title: "orderTitle", items: (s) => Object.entries(s.orders).map(([id, text]) => [id, name(text)]) },
  fit: { title: "fitTitle", items: () => Object.entries(t.fits) },
  transition: { title: "transitionTitle", items: () => Object.entries(t.transitions) },
  store: { title: "storeTitle", items: (s) => s.stores.map((n) => [n, n ? String(n) : t.none]) },
};
let picking = "seconds", from = "controls", removing = false, emptying = false;

function drawPick(s) {
  const p = PICKS[picking];
  $("#pick-title").textContent = t[p.title];
  fill($("#choices"), p.items(s).map(([id, text]) => choice("choose", id, text, String(id) === String(s[picking]))));
  const busyDates = s.groups.find((g) => g.on && g.progress)?.progress;
  $("#pick-note").textContent = picking === "store" ? t.stored(s.stored)
    : picking === "order" && s.order === "date" && busyDates ? t.datesBusy(busyDates) : "";
  $("#restart-order").hidden = picking !== "order" || s.order === "shuffle";
}
const hhmm = (n) => `${String(Math.floor(n / 60)).padStart(2, "0")}:${String(n % 60).padStart(2, "0")}`;

function showState({ asked = posts, ...s }) {
  if (asked < posts && state) return;
  const before = state;
  state = s;
  setLanguage(s.language);
  seconds = s.seconds;
  $("#seconds").textContent = duration(seconds);
  $("#pause").textContent = paused ? t.play : t.pause;
  $("#pause").dataset.icon = paused ? "play" : "pause";
  $("#pause").classList.toggle("on", paused);
  $("#place").textContent = s.place;
  drawPick(s);
  $("#order-name").textContent = $("#v-order").textContent = name(s.orders[s.order]);
  $("#v-fit").textContent = t.fits[s.fit];
  $("#v-transition").textContent = t.transitions[s.transition];
  $("#v-store").textContent = s.store ? `${s.stored} / ${s.store}` : t.none;
  const sunny = s.sun === "on";
  const evening = `${Math.min(s.evening, s.brightness)}%`;
  const dimmed = { off: sunny ? evening : `${s.brightness}%`, dim: `${s.dim_level}%`, dark: t.screenOff };
  const night = s.night === "dim" ? dimmed.dim : t.nights.dark.toLowerCase();
  $("#v-screen").textContent = sunny
    ? `${t.day} ${s.brightness}% · ${t.eveningShort} ${evening}` + (s.night === "off" ? "" : `\n${t.night} ${night} · ${hhmm(s.night_from)}–${hhmm(s.night_to)}`)
    : s.night === "off" ? `${s.brightness}% · ${t.always}`
    : `${t.day} ${s.brightness}% · ${t.night} ${night}\n${t.night} ${hhmm(s.night_from)}–${hhmm(s.night_to)}`;
  $("#v-sun").textContent = sunny ? `${t.on} · ${t.eveningShort.toLowerCase()} ${evening}` : t.off;
  $("#v-status").textContent = t.statusNote;
  fill($("#suns"), [["off", t.off], ["on", t.on]].map(([id, text]) => ({ key: "sun", value: id, label: text, on: id === s.sun })));
  $("#evening").style.visibility = sunny ? "" : "hidden";
  $("#n-evening").textContent = evening;
  const around = (n) => [hhmm((n + 1410) % 1440), hhmm((n + 30) % 1440)];
  $("#sun-note").textContent = !sunny ? t.sunOff : !s.sun_times ? t.sunNever
    : t.sunNote(s.place, ...s.sun_times.map(hhmm), ...around(s.sun_times[1]), ...around(s.sun_times[0]));
  $("#n-dim_level").textContent = dimmed.dim;
  for (const e of $("#dimming").children) e.style.visibility = s.night === "dim" ? "" : "hidden";
  $("#n-brightness").textContent = `${s.brightness}%`;
  $("#n-night_from").textContent = hhmm(s.night_from);
  $("#n-night_to").textContent = hhmm(s.night_to);
  fill($("#nights"), Object.entries(t.nights).map(([id, text]) => ({ key: "night", value: id, label: text, note: dimmed[id], on: id === s.night })));
  $("#times").style.visibility = s.night === "off" ? "hidden" : "";
  fill($("#towns"), s.places.map((p) => ({ key: "place", value: p, label: p, on: p === s.place })));
  fill($("#sea-list"), s.seas.map((a) => ({ key: "sea", value: a, label: seaName(a), on: a === s.sea })));
  $("#sea").textContent = seaName(s.sea);
  const chosen = s.groups.filter((g) => g.chosen).length;
  if (!chosen) removing = false;
  if (!removing) emptying = false;
  $("#to-order").hidden = removing;
  $("#remove-all").hidden = !removing;
  $("#remove-all").textContent = emptying ? t.removeAllSure(chosen) : t.removeAll;
  $("#remove-all").classList.toggle("sure", emptying);
  $("#remove").hidden = !chosen;
  $("#remove").classList.toggle("on", removing);
  drawNight(before);
  if (before && before.fit !== s.fit && current) layers[front].src = `/picture?id=${current}&fit=${s.fit}`;
  for (const [kind, box] of [["internet", "internet"], ["samba", "samba"], ["family", "telegram"]]) {
    fill($("#" + box), s.groups.filter((g) => g.kind === kind).map((g) => ({
      key: "toggle", value: g.id, label: label(g), on: g.on && !removing,
      note: removing && g.chosen ? t.removing : problem(g) || (g.on ? t.on : t.off) })));
  }
  $("#telegram-title").hidden = !$("#telegram").children.length;
  $("#nothing").hidden = $("#samba").children.length > 0;
  if (s.views.join() !== VIEWS.join()) {
    VIEWS = s.views;
    $("#dots").replaceChildren(...VIEWS.map(() => document.createElement("i")));
  }
  if (view !== s.view) changeView(s.view);
  drawFamily(before);
  const photos = view === "photos";
  const over = s.overlay === "on";
  const overSky = s.overlay_weather === "on";
  $("#overlay").hidden = !photos;
  $("#over-time").hidden = $("#over-date").hidden = !over;
  $("#over-sky").hidden = !photos;
  $("#over-sky").classList.toggle("on", overSky);
  $("#over-sky small").textContent = overSky ? t.on : t.off;
  drawOverSky();
  if (photos && overSky && !skyShown) getWeather(); // from now on it keeps itself up to date
  skyShown = photos && overSky;
  $("#over").hidden = !photos;
  $("#over").classList.toggle("on", over);
  $("#over small").textContent = over ? t.on : t.off;
  $("#caption").hidden = !s.captions;
  $("#captions").hidden = !photos;
  $("#captions").classList.toggle("on", s.captions);
  $("#captions small").textContent = s.captions ? t.on : t.off;
  $("#photo-buttons").hidden = !photos && !GALLERIES.includes(view);
  $("#pause").hidden = !photos;
  drawDelete();
  $("#zoom-in").hidden = !photos && view !== "comics";
  $("#view").hidden = photos;
}

/* ---- photos ---- */

function plan(wait = seconds) {
  clearTimeout(timer);
  if (!paused && view === "photos" && state?.dark !== "dark") timer = setTimeout(() => go("next"), wait * 1000);
}

async function go(direction) {
  if (busy) { again = direction; return; }
  busy = true;
  let wait;
  try {
    const s = await api(`/api/${direction}?id=${current}`);
    showState(s);
    if (s.picture) {
      const back = layers[1 - front];
      stopMotion(back);
      back.fetchPriority = "high";
      back.src = `/picture?id=${s.picture.id}&fit=${s.fit}`;
      await back.decode();
      change(layers[front], back, direction === "previous");
      front = 1 - front;
      current = s.picture.id;
      group = s.picture.group;
      info = s.picture.info;
      $("#caption").textContent = caption(info);
      drawDelete();
      $("#message").textContent = "";
    } else if (direction === "next") {
      wait = 2; // the first pictures are still being fetched
      const on = s.groups.filter((g) => g.on);
      const stuck = on.every(problem);
      const old = !on.some((g) => g.id === group);
      if (stuck && old) { // the chosen group has nothing: say so instead of keeping an old picture
        for (const l of layers) l.classList.remove("on");
        $("#caption").textContent = "";
      }
      if (!current || (stuck && old)) {
        $("#message").textContent = on.filter(problem).map((g) => `${label(g)}: ${problem(g)}`).join(" · ") || t.looking;
      }
    }
  } catch {
    wait = 3;
  }
  busy = false;
  if (again) { const wish = again; again = false; return go(wish); }
  plan(wait);
}

// Only transform and opacity are animated: those are cheap on a Raspberry Pi.
const stopMotion = (e) => e.getAnimations().forEach((a) => a.cancel());

function change(old, next, backwards) {
  const how = state.transition;
  const had = old.classList.contains("on");
  next.classList.add("on", "top");
  old.classList.remove("top");
  const finish = () => {
    if (next.classList.contains("top")) { old.classList.remove("on"); stopMotion(old); }
  };
  if (how === "zoom") {
    next.animate([{ transform: "scale(1)" }, { transform: "scale(1.12)" }],
      { duration: Math.min(seconds + 2, 40) * 1000, fill: "forwards", easing: "linear" });
  }
  if (how === "none" || !had) return finish();
  const time = { duration: 1200, easing: "ease-in-out" };
  if (how === "slide") {
    const side = backwards ? -100 : 100;
    old.animate([{ transform: "translateX(0)" }, { transform: `translateX(${-side}%)` }], { ...time, fill: "forwards" });
    next.animate([{ transform: `translateX(${side}%)` }, { transform: "translateX(0)" }], time).onfinish = finish;
  } else next.animate([{ opacity: 0 }, { opacity: 1 }], time).onfinish = finish;
}

let info = null, doomed = 0; // the photo that a second tap deletes; never another one that came meanwhile
function drawDelete() {
  const id = view === "photos" && $("#zoom").hidden ? info?.photo ?? 0 : 0;
  if (doomed !== id) doomed = 0;
  $("#delete").hidden = !id;
  $("#delete").textContent = doomed ? t.sure : t.remove1;
  $("#delete").classList.toggle("sure", !!doomed);
}

function takeOff() { // a deleted photo leaves the screen at once
  for (const l of layers) l.classList.remove("on");
  $("#caption").textContent = group = "";
  info = null;
  drawDelete();
  go("next");
}

function caption(i) {
  if (!i) return "";
  const parts = [i.by ? t.sentBy(i.by) : "", i.caption, i.text];
  if (i.taken) {
    const [y, m, d] = i.taken.split("-").map(Number);
    parts.push(new Date(y, m - 1, d).toLocaleDateString(t.locale, { day: "numeric", month: "long", year: "numeric" }));
  }
  if (i.town) {
    const home = i.country === "NL" && t === texts.nl;
    const land = home ? "" : new Intl.DisplayNames([t.locale], { type: "region" }).of(i.country);
    parts.push(land ? `${i.town}, ${land}` : i.town);
  }
  parts.push(i.folder, i.offline ? t.offline : "");
  return parts.filter(Boolean).join(" · ");
}

/* ---- zooming in on a photo ---- */

const zoom = { size: 1, x: 0, y: 0, width: 0, height: 0, resume: false, timer: 0, woke: 0 };

function drawZoom() {
  const image = $("#zoomed");
  for (const [way, side, screen] of [["x", "width", innerWidth], ["y", "height", innerHeight]]) {
    const room = Math.max(0, (zoom[side] * zoom.size - screen) / 2); // never past the edge of the photo
    zoom[way] = Math.min(room, Math.max(-room, zoom[way]));
  }
  image.style.transform = `translate(-50%, -50%) translate(${zoom.x}px, ${zoom.y}px) scale(${zoom.size})`;
  $("[data-zoom=out]").disabled = zoom.size <= 1;
  $("[data-zoom=in]").disabled = zoom.size >= 8;
}

function zoomBy(factor) {
  const size = Math.min(8, Math.max(1, zoom.size * factor));
  zoom.x *= size / zoom.size;
  zoom.y *= size / zoom.size;
  zoom.size = size;
  drawZoom();
}

function stayZoomed() { // photos go on by themselves when nobody touches the screen any more
  clearTimeout(zoom.timer);
  zoom.timer = setTimeout(endZoom, 180000);
  if (Date.now() - zoom.woke > 30000) { // dragging also keeps the screen awake at night
    zoom.woke = Date.now();
    post("wake", 1).catch(() => {});
  }
}

async function startZoom() {
  const id = current;
  if (!id || !$("#zoom").hidden) return;
  const image = $("#zoomed");
  const wanted = () => zoom.id === id && !$("#zoom").hidden;
  zoom.id = id;
  zoom.resume = !paused;
  paused = true;
  clearTimeout(timer);
  // Open at once, so that the next touch already belongs to the zoomed photo.
  Object.assign(zoom, { size: 1, x: 0, y: 0, width: 0, height: 0 });
  open("");
  $("#zoom").hidden = false;
  $("#zoom-note").textContent = t.zoomLoading;
  stayZoomed();
  image.style.visibility = "hidden";
  image.fetchPriority = "high";
  image.src = `/whole?id=${id}`;
  try { await image.decode(); } catch { if (wanted()) endZoom(); return; }
  if (!wanted()) return;
  const fit = Math.min(innerWidth / image.naturalWidth, innerHeight / image.naturalHeight);
  Object.assign(zoom, { width: image.naturalWidth * fit, height: image.naturalHeight * fit });
  image.style.width = `${zoom.width}px`;
  image.style.height = `${zoom.height}px`;
  image.style.visibility = "";
  zoomBy(2 / zoom.size);
  const sharp = new Image();
  sharp.src = `/sharp?id=${id}`;
  let text = "";
  try {
    await sharp.decode();
    if (wanted()) image.replaceWith(sized(sharp));
  } catch { text = t.zoomOnly; }
  if (!wanted()) return;
  $("#zoom-note").textContent = text;
  if (text) setTimeout(() => { if (wanted()) $("#zoom-note").textContent = ""; }, 4000);
}

function sized(sharp) { // takes the place of the first picture, so it need not load twice
  sharp.id = "zoomed";
  sharp.draggable = false;
  sharp.style.width = `${zoom.width}px`;
  sharp.style.height = `${zoom.height}px`;
  sharp.style.transform = $("#zoomed").style.transform;
  return sharp;
}

function endZoom() {
  if ($("#zoom").hidden) return;
  $("#zoom").hidden = true;
  $("#zoomed").removeAttribute("src");
  clearTimeout(zoom.timer);
  paused = !zoom.resume;
  plan();
}

/* ---- status ---- */

function drawStatus(r) {
  const s = state, f = t.facts;
  const gb = (n) => Math.round(n / 1e9);
  const on = s.groups.filter((g) => g.on);
  const wrong = on.filter((g) => problem(g) && g.status !== "no photos yet");
  const list = !r ? [["", t.checking, null]] : [
    [f.version, $("#splash p").textContent, null],
    ...r.servers.map((x) => [`${f.server} ${x.name}`, x.ok ? t.reachable : t.unreachable, x.ok]),
    [f.internet, r.internet ? t.reachable : t.unreachable, r.internet],
    [f.groups, wrong.length ? `${label(wrong[0])}: ${problem(wrong[0])}` : t.groupsOn(on.length), !wrong.length],
    [f.address, r.address || t.noNetwork, r.address ? null : false],
    [f.wifi, r.wifi ? `${t.wifi[r.wifi.level]} (${r.wifi.dbm} dBm)` : t.wifi.none, r.wifi ? { good: true, average: "fair", bad: false }[r.wifi.level] : r.address ? null : false],
    [f.channel, r.wifi ? `${r.wifi.channel} (${Number(r.wifi.band).toLocaleString(t.locale)} GHz)` : "–", null],
    [f.temperature, r.temperature === null ? t.unknown : `${Math.round(r.temperature)} °C${r.temperature >= 80 ? ` · ${t.warm}` : ""}`,
      r.temperature === null ? null : r.temperature < 80],
    [f.power, r.power_ok === null ? t.unknown : r.power_ok ? t.good : t.weak, r.power_ok],
    [f.disk, t.diskFree(gb(r.disk_free), gb(r.disk_total)), r.disk_free > 2e9],
    [f.memory, `${r.memory_free}%`, r.memory_free >= 10],
    [f.clock, s.clock_ok ? t.checked : t.unchecked, s.clock_ok],
    [f.stored, s.store ? `${s.stored} / ${s.store}` : t.none, null],
    [f.running, new Date(Date.now() - r.running * 1000).toLocaleString(t.locale,
      { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }), null],
  ];
  $("#facts").replaceChildren(...list.slice(0, 16).map(([title, value, good]) => {
    const row = document.createElement("div");
    const dt = document.createElement("dt"), dd = document.createElement("dd");
    dt.textContent = title;
    dd.textContent = value;
    if (good !== null) dd.className = good === "fair" ? "fair" : good ? "good" : "bad";
    row.append(dt, dd);
    return row;
  }));
}

async function getStatus() {
  const r = await api("/api/status");
  if (view === "status") drawStatus(r);
}

/* ---- night ---- */

function drawNight(before) {
  const dark = state.dark;
  const layer = $("#night");
  layer.hidden = !dark;
  layer.classList.toggle("dark", dark === "dark");
  layer.classList.toggle("shade", dark === "dim" && !state.backlight);
  if (dark && !before?.dark) { endZoom(); open(""); }
  if (before?.dark === "dark" && !dark && view === "photos") plan(1);
  if (dark === "dark") clearTimeout(timer);
}

/* ---- clock and weather ---- */

let weather = null, weatherTimer, skyShown = false;
const icon = (id) => {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.append(document.createElementNS(ns, "use"));
  svg.firstChild.setAttribute("href", "#i-" + id);
  return svg;
};
const degrees = (n) => (typeof n === "number" ? `${Math.round(n)}°` : "–");
const clockTime = (d) => d.toLocaleTimeString(t.locale, { hour: "2-digit", minute: "2-digit", hour12: false });
const setText = (id, text) => { if ($(id).textContent !== text) $(id).textContent = text; };

function drawTime() {
  const now = new Date();
  setText("#time", clockTime(now));
  setText("#over-time", clockTime(now));
  setText("#over-date", state && !state.clock_ok ? t.clockUnsure
    : now.toLocaleDateString(t.locale, { weekday: "long", day: "numeric", month: "long" }));
  setText("#date", now.toLocaleDateString(t.locale, { weekday: "long", day: "numeric", month: "long", year: "numeric" }));
}

function drawOverSky() { // over the photos; nothing is better than the weather of hours ago
  const w = weather?.data, box = $("#over-weather");
  box.hidden = state?.overlay_weather !== "on" || !w || weather.place !== state.place || weather.age > 10800;
  if (box.hidden) return;
  const [, day, night] = weatherKind(w.now.code);
  box.querySelector("use").setAttribute("href", "#i-" + (w.now.day ? day : night));
  setText("#over-weather span", degrees(w.now.temp));
}

function drawWeather() {
  const w = weather?.data;
  drawOverSky();
  $("#clock-note").textContent = weather && !weather.clock_ok ? t.clockUnsure : "";
  $(".current").hidden = !w;
  $("#days").replaceChildren();
  const note = $("#weather-note");
  note.classList.toggle("old", !!weather && (weather.failed || weather.age > 7200));
  if (!w) {
    note.textContent = weather?.failed ? t.weatherFailed : t.weatherWait;
    return;
  }
  note.textContent = `${t.updated} ${clockTime(new Date(Date.now() - weather.age * 1000))} · Open-Meteo.com${w.air ? " · CAMS ENSEMBLE" : ""}`;
  const [text, day, night] = weatherKind(w.now.code);
  $("#now-icon use").setAttribute("href", "#i-" + (w.now.day ? day : night));
  $("#now-temp").textContent = degrees(w.now.temp);
  $("#now-text").textContent = t.weather[text];
  $("#now-more").textContent = `${t.feels} ${degrees(w.now.feels)} · ${t.wind} ${Math.round(w.now.wind)} km/${t.hour}`;
  const a = w.air ?? {};
  $("#air").textContent = [a.air != null ? `${t.air}: ${t.airs[a.air]}` : "",
    a.pollen != null ? `${t.pollen}: ${t.pollens[a.pollen]}${a.kinds.length ? ` (${a.kinds.map((k) => t.pollenKinds[k]).join(", ")})` : ""}` : ""].filter(Boolean).join("\n");
  $("#air").classList.toggle("bad", a.air >= 3 || a.pollen >= 3);
  w.days.forEach((d, i) => {
    const card = document.createElement("div");
    card.className = "day";
    const line = (tag, cls, value) => {
      const e = document.createElement(tag);
      e.className = cls;
      e.textContent = value;
      return e;
    };
    const [y, m, dd] = d.date.split("-").map(Number);
    const title = i === 0 ? t.today : new Date(y, m - 1, dd).toLocaleDateString(t.locale, { weekday: "short", day: "numeric" });
    const temps = document.createElement("div");
    temps.append(line("b", "", degrees(d.max)), " ", line("span", "low-temp", degrees(d.min)));
    card.append(line("div", "", title), icon(weatherKind(d.code)[1]), temps,
      line("div", "rain", typeof d.rain === "number" ? `☂ ${d.rain}%` : ""));
    $("#days").append(card);
  });
}

async function getWeather() {
  clearTimeout(weatherTimer);
  if (view !== "clock" && !(view === "photos" && state?.overlay_weather === "on")) return;
  try {
    weather = await api("/api/weather");
    if (weather.place !== state?.place) weather = null;
  } catch { /* keep what is shown */ }
  drawWeather();
  clearTimeout(weatherTimer);
  weatherTimer = setTimeout(getWeather, weather?.data || weather?.failed ? 60000 : 2000);
}

/* ---- news ---- */

let news = null, newsTimer, newsShown = "";
const newsTime = (n) => {
  if (!n) return "";
  const d = new Date(n * 1000);
  const day = d.toDateString() === new Date().toDateString() ? ""
    : d.toLocaleDateString(t.locale, { weekday: "short", day: "numeric", month: "short" }) + " ";
  return day + clockTime(d);
};

// Two at a time and only while the news is shown: the browser has just six lines to
// PhotoFrame, and touches need them too.
let waiting = [], loaders = 0;
function loadPictures() {
  while (loaders < 2 && waiting.length && view === "news") {
    loaders++;
    const [image, address] = waiting.shift();
    image.src = address;
    image.decode().catch(() => {}).then(() => { loaders--; loadPictures(); });
  }
}

function drawNews() {
  const list = news?.items ?? [];
  const old = !!news && (news.failed || news.age > 7200);
  $("#news-note").textContent = news?.age == null ? "" : `${t.newsAt} ${clockTime(new Date(Date.now() - news.age * 1000))} · ${news.feeds.join(", ")}`;
  $("#news-note").classList.toggle("old", old);
  const now = JSON.stringify([t.locale, new Date().toDateString(), list, list.length ? 0 : [news?.failed, news?.feeds.length]]);
  if (now === newsShown) return; // keep what is there while somebody reads or scrolls
  newsShown = now;
  if (!list.length) {
    const p = document.createElement("p");
    p.textContent = news && !news.feeds.length ? t.newsNone : news?.failed ? t.newsFailed : t.newsWait;
    return $("#headlines").replaceChildren(p);
  }
  waiting = [];
  $("#headlines").replaceChildren(...list.map((n, i) => {
    const b = document.createElement("button"), text = document.createElement("span");
    const title = document.createElement("b"), note = document.createElement("small");
    b.dataset.news = i;
    title.textContent = n.title;
    note.textContent = [newsTime(n.time), news.feeds.length > 1 ? n.source : ""].filter(Boolean).join(" · ");
    text.append(title, note);
    if (n.picture) {
      const image = document.createElement("img");
      image.alt = "";
      waiting.push([image, `/news-picture?id=${n.picture}`]);
      b.append(image);
    }
    b.append(text);
    return b;
  }));
  loadPictures();
}

function showStory(i) {
  const n = news?.items[i];
  if (!n) return;
  $("#story-title").textContent = n.title;
  $("#story-note").textContent = [n.source, newsTime(n.time), n.credit].filter(Boolean).join(" · ");
  $("#story-text").textContent = n.text;
  $("#story-picture").hidden = !n.picture;
  if (n.picture) $("#story-picture").src = `/news-picture?id=${n.picture}`;
  $("#article").hidden = false;
}

async function getNews() {
  clearTimeout(newsTimer);
  if (view !== "news") return;
  try { if ($("#article").hidden) news = await api("/api/news"); } catch { /* keep what is shown */ }
  drawNews();
  clearTimeout(newsTimer);
  newsTimer = setTimeout(getNews, news?.age != null || news?.failed || !news?.feeds.length ? 60000 : 1000);
}

/* ---- space, art and comics ---- */

const GALLERIES = ["space", "art", "comics"];
const gallery = Object.fromEntries(GALLERIES.map((id) => [id, { data: null, wanted: "", shown: "", bad: "" }]));
let galleryTimer, turnTimer;

const soon = (time) => {
  const minutes = Math.max(1, Math.round((time * 1000 - Date.now()) / 60000));
  return minutes < 90 ? t.inMinutes(minutes) : minutes < 2880 ? t.inHours(Math.round(minutes / 60)) : t.inDays(Math.round(minutes / 1440));
};
const dayTime = (time, exact = true) => new Date(time * 1000).toLocaleString(t.locale,
  { weekday: "short", day: "numeric", month: "short", ...(exact ? { hour: "2-digit", minute: "2-digit", hour12: false } : {}) });

function drawGallery(id) {
  const g = gallery[id], d = g.data, box = $("#" + id);
  const item = d?.items.find((i) => i.id === g.wanted);
  const image = box.querySelector("img");
  const ready = !!item && g.shown === item.id;
  image.style.visibility = ready ? "" : "hidden";
  box.querySelector(".wait").textContent = ready ? "" : item ? (g.bad === item.id ? t.galleryFailed : t.galleryWait)
    : !d || d.busy ? t.galleryWait : d.failed ? t.galleryFailed : t.galleryNone;
  if (item && !ready && g.bad !== item.id) loadGallery(id, item.id);
  if (id === "comics") {
    box.querySelector("h2").textContent = item?.title ?? t.comics;
    box.querySelector(".name span").textContent = item ? [item.source, item.time ? dayTime(item.time, false) : ""].filter(Boolean).join(" · ") : "";
    box.querySelector(".hint").textContent = ready ? item.note : "";
  } else if (id === "space") {
    box.querySelector(".credit").textContent = item ? `${item.title} · ${item.source}` : "";
    drawLaunch(d?.launch, d);
    drawPass(d);
  } else {
    const q = item?.quote;
    const [y, m, day] = (item?.day ?? "").split("-").map(Number);
    const made = new Date(y, m - 1, day);
    $("#art-day").textContent = !item ? "" : made.toDateString() === new Date().toDateString() ? t.today
      : made.toLocaleDateString(t.locale, { weekday: "long", day: "numeric", month: "long" });
    $("#work").textContent = item ? [t === texts.nl ? item.title_nl : item.title, item.artist, item.date, item.source].filter(Boolean).join(" · ") : "";
    $("#quote").textContent = q ? `“${q.text}”` : "";
    $("#quote").classList.toggle("long", (q?.text.length ?? 0) > 220);
    $("#quote-by").textContent = q ? `${q.author} · Wikiquote` : "";
  }
}

function drawLaunch(l, d) {
  $("#launch-time").textContent = !l ? (d && !d.busy ? t.noLaunch : "…")
    : `${dayTime(l.time, l.exact === "time")} · ${soon(l.time)}`;
  $("#launch-name").textContent = l ? [l.rocket, l.load].filter(Boolean).join(" · ") : "";
  $("#launch-place").textContent = l ? [l.exact === "day" ? t.launchDay : l.exact ? "" : t.launchUnsure, l.place].filter(Boolean).join(" · ") : "";
}

function drawPass(d) {
  const p = d?.pass;
  $("#pass-title").textContent = t.pass(d?.place ?? state?.place ?? "");
  $("#pass-time").textContent = p ? `${dayTime(p.start)} · ${p.start * 1000 < Date.now() ? t.passNow : soon(p.start)}`
    : !d || d.busy ? "…" : d.known ? t.passNone : t.noLaunch;
  $("#pass-way").textContent = p ? t.passWay(t.winds[p.from], t.winds[p.to], Math.max(1, Math.round((p.end - p.start) / 60))) : "";
  $("#pass-note").textContent = p ? (p.visible ? t.passSeen(p.height) : t.passHidden(p.height)) : "";
}

async function loadGallery(id, picture) {
  const g = gallery[id];
  if (g.loading === picture) return;
  g.loading = picture;
  const fresh = new Image();
  fresh.alt = "";
  fresh.draggable = false;
  fresh.src = `/gallery-picture?id=${picture}`;
  try { await fresh.decode(); } catch { g.bad = picture; }
  if (g.loading === picture) g.loading = "";
  if (g.wanted !== picture) return; // turned to another one meanwhile
  if (g.bad !== picture) {
    const { naturalWidth: w, naturalHeight: h } = fresh;
    if (id === "comics") { // always whole; small ones are not blown up too much
      enlargeComic(false);
      fresh.style.maxWidth = `${Math.round(w * 1.8)}px`;
      fresh.style.maxHeight = `${Math.round(h * 1.8)}px`;
    }
    if (id !== "space") $("#" + id).classList.toggle("tall", w / h < (id === "art" ? 1.2 : 1.3));
    $(`#${id} img`).replaceWith(fresh);
    g.shown = picture;
  }
  if (view === id) drawGallery(id);
}

function enlargeComic(large) { // full width, to drag up and down
  $("#comics").classList.toggle("large", large);
  $("#comics .strip").scrollTop = 0;
  $("#zoom-in").textContent = large ? t.wholeComic : t.zoom;
  $("#zoom-in").dataset.icon = large ? "magnify-minus-outline" : "magnify-plus-outline";
}

function turn(by) {
  const g = gallery[view], items = g.data?.items ?? [];
  if (!items.length) return;
  g.wanted = items[(items.findIndex((i) => i.id === g.wanted) + by + items.length) % items.length].id;
  g.bad = "";
  drawGallery(view);
  planTurn();
}

function planTurn() { // the next one comes by itself, but not while somebody zooms in or uses the menu
  clearTimeout(turnTimer);
  const wait = GALLERIES.includes(view) ? state?.change_seconds[view] : 0;
  const inUse = () => state.dark === "dark" || $("#comics").classList.contains("large") || panels.some((p) => !p.hidden);
  if (wait) turnTimer = setTimeout(() => (inUse() ? planTurn() : turn(1)), wait * 1000);
}

function openGallery(id) {
  gallery[id].wanted = gallery[id].bad = ""; // begin with today's
  enlargeComic(false);
  drawGallery(id);
  getGallery(id);
  planTurn();
}

async function getGallery(id) {
  clearTimeout(galleryTimer);
  if (view !== id) return;
  const g = gallery[id];
  try { g.data = await api(`/api/${id}`); } catch { /* keep what is shown */ }
  if (view !== id) return;
  const items = g.data?.items ?? [];
  if (!items.some((i) => i.id === g.wanted)) g.wanted = items[g.data?.today ?? 0]?.id ?? "";
  drawGallery(id);
  clearTimeout(galleryTimer);
  galleryTimer = setTimeout(() => getGallery(id), g.data && !g.data.busy ? 60000 : 1500);
}

/* ---- stars ---- */

let sky = null, skyTimer;
const PLANETS = { Mercury: "#c9b8a8", Venus: "#fff3c4", Mars: "#ff8a5c", Jupiter: "#ffd9a0", Saturn: "#f0d060" };
const starColor = (bv) => (bv < 0 ? "#b5ccff" : bv < 0.4 ? "#e6eeff" : bv < 0.8 ? "#fff8e8" : bv < 1.3 ? "#ffe0b0" : "#ffc08a");
const wind = (way) => t.winds[["N", "NE", "E", "SE", "S", "SW", "W", "NW"][Math.round(way / 45) % 8]];

function drawMoon(c, x, y, r, age) { // the light side first, then the shadow line as half an ellipse
  c.save();
  c.translate(x, y);
  if (age > 180) c.scale(-1, 1); // waning: lit on the left
  const phase = Math.cos(age * Math.PI / 180);
  c.fillStyle = "#2b3140";
  c.beginPath(); c.arc(0, 0, r, 0, 7); c.fill();
  c.fillStyle = "#f4ecd0";
  c.beginPath();
  c.arc(0, 0, r, -Math.PI / 2, Math.PI / 2);
  c.ellipse(0, 0, Math.abs(phase) * r, r, 0, Math.PI / 2, -Math.PI / 2, phase > 0);
  c.fill();
  c.restore();
}

function drawSky() {
  if (view !== "sky") return;
  const box = $("#sky");
  box.querySelector(".wait").textContent = sky ? "" : t.galleryWait;
  box.querySelector(".side").style.visibility = sky ? "" : "hidden";
  const c = box.querySelector("canvas").getContext("2d"), middle = 240, size = 218;
  c.clearRect(0, 0, 480, 480);
  if (!sky) return;
  const at = ([x, y]) => [middle + x * size, middle + y * size];
  const back = c.createRadialGradient(middle, middle, 20, middle, middle, size);
  back.addColorStop(0, "#0b1433");
  back.addColorStop(1, "#1b2c55");
  c.fillStyle = back;
  c.beginPath(); c.arc(middle, middle, size, 0, 7); c.fill();
  c.strokeStyle = "rgb(130 165 230 / .45)";
  c.lineWidth = 1;
  for (const line of sky.lines) {
    c.beginPath();
    line.forEach((p, i) => (i ? c.lineTo(...at(p)) : c.moveTo(...at(p))));
    c.stroke();
  }
  for (const [x, y, bright, color] of sky.stars) {
    c.fillStyle = starColor(color);
    c.beginPath(); c.arc(...at([x, y]), Math.max(0.7, 3.7 - 0.72 * bright), 0, 7); c.fill();
  }
  // Labels: the most important first; one that would cover another is left out.
  const taken = [];
  const write = (text, [x, y], font, color, below = 0) => {
    c.font = font;
    const w = c.measureText(text).width / 2 + 3, left = Math.min(476 - w, Math.max(4 + w, x));
    const mine = [left - w, y + below - 8, left + w, y + below + 8];
    if (taken.some((o) => mine[0] < o[2] && mine[2] > o[0] && mine[1] < o[3] && mine[3] > o[1])) return;
    taken.push(mine);
    c.fillStyle = color;
    c.fillText(text, left, y + below);
  };
  c.textAlign = "center";
  c.textBaseline = "middle";
  t.compass.forEach((text, i) => {
    const a = i * Math.PI / 2, far = size + 11;
    write(text, [middle - Math.sin(a) * far, middle - Math.cos(a) * far], "700 17px sans-serif", "#9cc4ff");
  });
  if (sky.moon.at) {
    const [x, y] = at(sky.moon.at);
    drawMoon(c, x, y, 11, sky.moon.age);
    taken.push([x - 12, y - 12, x + 12, y + 12]);
    write(t.planets.Moon, [x, y], "700 14px sans-serif", "#fff", y > 440 ? -20 : 20);
  }
  for (const p of sky.planets) {
    if (!p.at) continue;
    const [x, y] = at(p.at);
    c.fillStyle = PLANETS[p.name];
    c.beginPath(); c.arc(x, y, 5.5, 0, 7); c.fill();
    write(t.planets[p.name], [x, y], "700 14px sans-serif", PLANETS[p.name], y > 440 ? -14 : 14);
  }
  for (const rank of [1, 2]) {
    for (const [text, r, x, y] of sky.names) if (r === rank) write(t.constellations[text] ?? text, at([x, y]), "13px sans-serif", "#a9bfe8");
  }
  for (const [x, y, , , text] of sky.stars) if (text) write(text, at([x, y]), "12px sans-serif", "#fff", 12);

  const shown = new Date(sky.time * 1000);
  $("#sky-place").textContent = t.skyFrom(sky.place);
  $("#sky-time").textContent = sky.now ? `${t.skyNow}, ${clockTime(shown)}` : t.skyLater(clockTime(shown), shown.getHours() >= 15);
  const m = sky.moon, clock = (time) => clockTime(new Date(time * 1000));
  const small = $(".moon canvas").getContext("2d");
  small.clearRect(0, 0, 76, 76);
  drawMoon(small, 38, 38, 36, m.age);
  $("#moon-name").textContent = `${t.moons[Math.round(m.age / 45) % 8]}, ${m.lit}%`;
  const where = (b) => (b.at ? `${t.highIn(wind(b.way), b.high)}${b.set && b.set - sky.time < 43200 ? `, ${t.setsAt(clock(b.set))}` : ""}`
    : b.rise && b.rise - sky.time < 50400 ? t.risesAt(clock(b.rise)) : t.notUp);
  $("#moon-way").textContent = where(m);
  $("#moon-full").textContent = t.fullMoon(new Date(m.full * 1000).toLocaleDateString(t.locale, { weekday: "short", day: "numeric", month: "long" }));
  $("#planets").replaceChildren(...sky.planets.map((p) => {
    const row = document.createElement("div"), dot = document.createElement("i");
    const dt = document.createElement("dt"), dd = document.createElement("dd");
    dot.style.background = PLANETS[p.name];
    dt.textContent = t.planets[p.name];
    dd.textContent = where(p);
    row.classList.toggle("up", !!p.at);
    row.append(dot, dt, dd);
    return row;
  }));
}

async function getSky() {
  clearTimeout(skyTimer);
  if (view !== "sky") return;
  try { sky = await api("/api/sky"); } catch { /* keep what is shown */ }
  drawSky();
  clearTimeout(skyTimer);
  skyTimer = setTimeout(getSky, sky ? 60000 : 3000);
}

/* ---- the earth from space ---- */

const film = { area: "europe", data: null, pictures: new Map(), at: 0, timer: 0, ask: 0 };
const filmTimes = () => (film.data?.films[film.area] ?? []).filter((time) => film.pictures.get(time)?.ready);

function drawEarth(time) {
  if (view !== "earth") return;
  $("#earth-area").textContent = film.area === "europe" ? t.world : t.europe;
  $("#earth .credit").textContent = `Meteosat · © EUMETSAT ${new Date().getFullYear()}`;
  const have = filmTimes().length, all_ = film.data?.films[film.area].length ?? 0;
  $("#earth .wait").textContent = have ? "" : film.data?.failed && !all_ ? t.galleryFailed : t.galleryWait;
  if (!time) return;
  const c = $("#earth canvas").getContext("2d"), image = film.pictures.get(time).image;
  if (film.area === "world") {
    c.clearRect(0, 0, 800, 480);
    c.drawImage(image, 160, 0, 480, 480);
  } else {
    c.drawImage(image, 0, 0, 800, 480);
    const spot = film.data.spot;
    if (spot) { // the chosen town, placed as on a web map
      const [left, bottom, right, top] = film.data.edges, radius = 6378137;
      const x = (radius * spot[1] * Math.PI / 180 - left) / (right - left) * 800;
      const y = (top - radius * Math.log(Math.tan(Math.PI / 4 + spot[0] * Math.PI / 360))) / (top - bottom) * 480;
      c.strokeStyle = "#ff5f6d";
      c.lineWidth = 2.5;
      c.beginPath(); c.arc(x, y, 6, 0, 7); c.stroke();
    }
  }
  const d = new Date(time * 1000);
  $("#earth-time").textContent = `${d.toLocaleDateString(t.locale, { weekday: "short" })} ${clockTime(d)}`;
}

function playFilm() {
  clearTimeout(film.timer);
  if (view !== "earth" || state?.dark === "dark") return;
  const times = filmTimes();
  if (film.at >= times.length) film.at = 0;
  const last = film.at === times.length - 1;
  drawEarth(times[film.at]);
  film.at++;
  film.timer = setTimeout(playFilm, last ? 3000 : 160); // rest at the newest picture
}

async function loadFilm() { // one at a time; the newest first, so there is something to see at once
  if (film.loading) return;
  film.loading = true;
  for (;;) {
    const area = film.area;
    const time = view === "earth" && [...film.data?.films[area] ?? []].reverse().find((x) => !film.pictures.has(x));
    if (!time) break;
    const entry = { image: new Image(), ready: false };
    film.pictures.set(time, entry);
    entry.image.src = `/earth-picture?area=${area}&id=${time}`;
    await entry.image.decode().then(() => { entry.ready = true; }, () => {});
    if (filmTimes().length === 1) { film.at = 0; playFilm(); }
  }
  film.loading = false;
}

function openEarth(area = film.area) {
  if (area !== film.area) $("#earth canvas").getContext("2d").clearRect(0, 0, 800, 480);
  film.area = area;
  film.pictures = new Map();
  film.at = 0;
  $("#earth-time").textContent = "";
  drawEarth();
  getEarth();
}

async function getEarth() {
  clearTimeout(film.ask);
  if (view !== "earth") return;
  try { film.data = await api("/api/earth"); } catch { /* keep what is shown */ }
  if (view !== "earth") return;
  const now = film.data?.films[film.area] ?? [];
  for (const [time, p] of film.pictures) if (!now.includes(time) || (!p.ready && p.image.complete)) film.pictures.delete(time);
  drawEarth();
  loadFilm();
  playFilm();
  clearTimeout(film.ask);
  film.ask = setTimeout(getEarth, film.data && !film.data.busy ? 60000 : 3000);
}

/* ---- planes nearby ---- */

const fly = { data: null, got: 0, timer: 0, tick: 0, picked: "", until: 0, routes: {}, map: "" };
const mercator = ([lat, lon], zoom) => {
  const size = 256 * 2 ** zoom, r = lat * Math.PI / 180;
  return [(lon + 180) / 360 * size, (1 - Math.asinh(Math.tan(r)) / Math.PI) / 2 * size];
};

function planePlace(p, seconds) { // where it is now, from its speed and direction
  const km = (p.speed ?? 0) * Math.min(seconds, 60) / 3600, way = (p.way ?? 0) * Math.PI / 180;
  return [p.lat + km * Math.cos(way) / 111.2, p.lon + km * Math.sin(way) / 111.2 / Math.cos(p.lat * Math.PI / 180)];
}

function drawPlanes() {
  if (view !== "planes") return;
  const d = fly.data, list = d?.planes ?? [], box = $("#flying");
  $("#planes .credit").textContent = `© OpenStreetMap${t === texts.nl ? "-bijdragers" : " contributors"} · adsb.fi · adsbdb.com`;
  $("#planes .wait").textContent = !d || (!d.planes && !d.failed) ? t.galleryWait : d.failed && (!d.planes || d.age > 60) ? t.planesFailed : list.length ? "" : t.planesNone;
  const waited = (Date.now() - fly.got) / 1000 + (d?.age ?? 0);
  const middle = d ? mercator(d.spot, d.zoom) : [0, 0], taken = [];
  const shown = waited > 60 ? [] : list.map((p) => {
    const at = mercator(planePlace(p, waited + p.old), d.zoom);
    return { ...p, x: at[0] - middle[0] + innerWidth / 2, y: at[1] - middle[1] + innerHeight / 2 };
  }).filter((p) => p.x > 8 && p.x < innerWidth - 8 && p.y > 8 && p.y < innerHeight - 8);
  if (Date.now() > fly.until) fly.picked = "";
  const main = shown.find((p) => p.id === fly.picked) ?? shown[0];
  while (box.children.length > shown.length) box.lastChild.remove();
  shown.forEach((p, i) => {
    let b = box.children[i];
    if (!b) {
      b = document.createElement("button");
      b.append(document.createElement("i"), document.createElement("small"));
      b.firstChild.dataset.icon = "airplane";
      box.append(b);
    }
    b.dataset.plane = p.id;
    b.style.transform = `translate(${Math.round(p.x - 24)}px, ${Math.round(p.y - 24)}px)`;
    b.firstChild.style.transform = `rotate(${p.way ?? 0}deg)`;
    b.classList.toggle("on", p === main);
    b.classList.toggle("low-plane", p.height < 3000);
    const mine = [p.x - 42, p.y - 14, p.x + 42, p.y + 32];
    const free = !taken.some((o) => mine[0] < o[2] && mine[2] > o[0] && mine[1] < o[3] && mine[3] > o[1]) && p.y < 430 && !(p.x < 420 && p.y > 320);
    if (free) taken.push(mine);
    b.lastChild.textContent = free || p === main ? p.flight : "";
  });
  const card = $("#flight");
  card.hidden = !main;
  if (!main) return;
  const route = fly.routes[main.flight], n = (x) => x.toLocaleString(t.locale);
  card.children[0].textContent = [main.flight || "?", route?.airline].filter(Boolean).join(" · ");
  card.children[1].textContent = route?.from && route.to ? `${route.from} → ${route.to}` : main.type;
  card.children[2].textContent = [`${n(main.height)} m ${t.high}`, main.speed ? `${n(main.speed)} km/${t.hour}` : "", t.away(Math.round(main.km))].filter(Boolean).join(" · ");
  if (main.flight && !route) {
    fly.routes[main.flight] = {};
    api(`/api/route?flight=${encodeURIComponent(main.flight)}`).then((r) => { fly.routes[main.flight] = r; drawPlanes(); }).catch(() => {});
  }
}

async function getPlanes() {
  clearTimeout(fly.timer);
  if (view !== "planes") return;
  if (state?.dark !== "dark") {
    try { fly.data = await api("/api/planes"); fly.got = Date.now(); } catch { /* keep what is shown */ }
    if (view !== "planes") return;
    if (fly.data && fly.map !== fly.data.place) {
      const place = fly.map = fly.data.place, image = new Image();
      image.alt = "";
      image.src = `/plane-map?place=${encodeURIComponent(place)}`;
      image.decode().then(() => $("#planes > img").replaceWith(image), () => { fly.map = ""; });
    }
    drawPlanes();
  }
  clearTimeout(fly.timer);
  fly.timer = setTimeout(getPlanes, fly.data?.planes || fly.data?.failed ? 5000 : 700);
}

function openPlanes() {
  clearInterval(fly.tick);
  fly.tick = setInterval(() => (view === "planes" ? state?.dark !== "dark" && drawPlanes() : clearInterval(fly.tick)), 1000);
  if (fly.data?.place !== state?.place) fly.data = null;
  drawPlanes();
  getPlanes();
}

/* ---- ships ---- */

const sail = { data: null, got: 0, timer: 0, picked: "", until: 0, map: "" };
const SHIP_COLORS = { cargo: "#7bdc86", tanker: "#ff8a5c", passenger: "#6fd3ff" };
const seaName = (a) => (a === "@town" ? t.around(state.place) : a);

function drawShips() {
  if (view !== "ships") return;
  const d = sail.data, list = d?.ships ?? [], box = $("#sailing");
  const age = d?.age == null ? 0 : d.age + (Date.now() - sail.got) / 1000;
  $("#ships .credit").textContent = "© OpenStreetMap · OpenSeaMap CC BY-SA · Open Waters AIS · AISHub";
  $("#ships .wait").textContent = !d || (!d.ships && !d.failed) ? t.galleryWait : !d.ships || age > 900 ? t.shipsFailed : list.length ? "" : t.shipsNone;
  $("#ships .legend").replaceChildren(...["cargo", "tanker", "passenger", "other"].map((k) => {
    const e = document.createElement("span");
    e.textContent = t.ships[k];
    e.style.color = SHIP_COLORS[k] ?? "#ffd76a";
    return e;
  }));
  const middle = d ? mercator(d.spot, d.zoom) : [0, 0], taken = [];
  const shown = age > 900 ? [] : list.map((s) => {
    const at = mercator([s.lat, s.lon], d.zoom);
    return { ...s, x: at[0] - middle[0] + innerWidth / 2, y: at[1] - middle[1] + innerHeight / 2 };
  }).filter((s) => s.x > 6 && s.x < innerWidth - 6 && s.y > 6 && s.y < innerHeight - 6);
  if (Date.now() > sail.until) sail.picked = "";
  const main = shown.find((s) => s.id === sail.picked) ?? shown.find((s) => s.y > 30 && (s.y < 320 || (s.x > 440 && s.x < 540))) ?? shown[0]; // else the longest one in sight
  while (box.children.length > shown.length) box.lastChild.remove();
  shown.forEach((s, i) => {
    let b = box.children[i];
    if (!b) {
      b = document.createElement("button");
      b.append(document.createElement("i"), document.createElement("small"));
      box.append(b);
    }
    const hull = b.firstChild, long = Math.min(28, 12 + (s.length ?? 20) / 14);
    b.dataset.ship = s.id;
    b.style.transform = `translate(${Math.round(s.x - 18)}px, ${Math.round(s.y - 18)}px)`;
    hull.style.height = `${long}px`;
    hull.style.width = `${Math.round(long / 3.4) + 2}px`;
    hull.style.background = s === main ? "#fff" : SHIP_COLORS[s.kind] ?? "#ffd76a";
    hull.style.transform = `translate(-50%, -50%) rotate(${s.way ?? 0}deg)`;
    b.classList.toggle("on", s === main);
    const w = s.name.length * 3.6 + 4, mine = [s.x - w, s.y - 10, s.x + w, s.y + 29];
    const free = s.name && !taken.some((o) => mine[0] < o[2] && mine[2] > o[0] && mine[1] < o[3] && mine[3] > o[1])
      && s.y > 30 && s.y < 420 && !(s.x < 440 && s.y > 320) && !(s.x > 560 && s.y > 330) && (s === main || taken.length < 12);
    if (free) taken.push(mine);
    b.lastChild.textContent = free || s === main ? s.name : "";
  });
  const card = $("#ship");
  card.hidden = !main;
  if (!main) return;
  const land = main.flag ? new Intl.DisplayNames([t.locale], { type: "region" }).of(main.flag.toUpperCase()) : "";
  card.children[0].textContent = main.name || main.id;
  card.children[1].textContent = [t.ships[main.kind], land].filter(Boolean).join(" · ");
  card.children[2].textContent = [main.to ? `${t.heading} ${main.to}` : "", main.speed != null ? `${main.speed} km/${t.hour}` : "", main.length ? t.metres(main.length) : ""].filter(Boolean).join(" · ");
}

async function getShips() {
  clearTimeout(sail.timer);
  if (view !== "ships") return;
  if (state?.dark !== "dark") {
    const area = state.sea + state.place;
    let d = null;
    try { d = await api("/api/ships"); } catch { /* keep what is shown */ }
    if (view !== "ships") return;
    if (area !== state.sea + state.place) return getShips(); // another area was chosen meanwhile
    if (d) { sail.data = d; sail.got = Date.now(); }
    if (sail.map !== area) {
      sail.map = area;
      const image = new Image();
      image.alt = "";
      image.src = `/ship-map?area=${encodeURIComponent(area)}`;
      image.decode().then(() => { if (sail.map === area) $("#ships > img").replaceWith(image); }, () => { if (sail.map === area) sail.map = ""; });
    }
    drawShips();
  }
  clearTimeout(sail.timer);
  sail.timer = setTimeout(getShips, sail.data?.ships || sail.data?.failed ? 15000 : 1000);
}

function openShips() {
  if (sail.map !== state.sea + state.place) {
    sail.data = null;
    const empty = new Image(); // not the map of another area
    empty.alt = "";
    $("#ships > img").replaceWith(empty);
  }
  drawShips();
  getShips();
}

/* ---- games ---- */

const game = { kind: "", level: "easy", turn: 0, busy: false, message: null };
const QUESTIONS = 10;
const picture = (id, size) => `/game-picture?id=${id}&size=${size}`;
const loaded = async (src) => { const i = new Image(); i.alt = ""; i.draggable = false; i.src = src; await i.decode(); return i; };

function drawGames() {
  if (view !== "games") return;
  const kind = game.kind;
  $("#game-menu").hidden = !!kind;
  for (const id of ["quiz", "puzzle", "memory"]) $("#" + id).hidden = kind !== id || !game.ready;
  $("#game-side").hidden = !kind;
  $("#games").classList.toggle("full", kind === "quiz");
  for (const b of all("[data-level]")) b.classList.toggle("on", b.dataset.level === game.level);
  $("#games .wait").textContent = game.message ? game.message() : "";
  if (!kind) return;
  $("#game-side h2").textContent = game.over ? t.solved : t[kind];
  $("#peek").hidden = kind !== "puzzle" || !game.ready || game.over;
  $("#game-count").textContent = !game.ready || kind === "quiz" ? "" : kind === "puzzle" ? t.moves(game.count) : t.turns(game.count);
  $("#game-text").textContent = game.ready && game.shown ? caption(game.shown) : "";
  if (kind === "quiz" && game.question) {
    const q = game.question, done = game.chosen !== null;
    $("#quiz .score").textContent = [t.score(game.good, game.count), done ? caption(q.photo.info) : ""].filter(Boolean).join(" · ");
    $("#quiz h2").textContent = q.ask === "year" ? t.askYear : t.askPlace;
    const row = $("#quiz .row");
    while (row.children.length < 4) row.append(document.createElement("button"));
    q.options.forEach((o, i) => {
      const b = row.children[i];
      const land = o.country && !(o.country === "NL" && t === texts.nl) ? `, ${new Intl.DisplayNames([t.locale], { type: "region" }).of(o.country)}` : "";
      b.dataset.answer = i;
      b.textContent = o.text + land;
      b.className = done && i === q.answer ? "right" : done && i === game.chosen ? "sure" : "";
    });
  }
}

async function askGame(kind, value) { // asks again until there are enough photos; null when the game was left
  const mine = game.turn;
  for (let tries = 0; ; tries++) {
    let r = null;
    if (view === "games") try { r = await api(`/api/${kind}?id=${value}`); } catch { /* again */ }
    if (mine !== game.turn) return null;
    if (r?.ready) { game.message = null; return r; }
    if (r) game.message = r.failed && tries > 8 ? () => (kind === "quiz" ? t.quizNone : t.gameNone) : () => t.gameWait(r.have, r.wanted);
    drawGames();
    await new Promise((done) => setTimeout(done, 1000));
    if (mine !== game.turn) return null;
  }
}

async function startGame(kind) {
  const mine = ++game.turn;
  Object.assign(game, { kind, ready: false, over: false, count: 0, good: 0, shown: null, question: null, chosen: null, message: () => t.gameWait(0, 1) });
  drawGames();
  if (!kind) { game.message = null; return drawGames(); }
  try {
    if (kind === "quiz") await nextQuestion();
    else if (kind === "puzzle") await startPuzzle(mine);
    else await startMemory(mine);
  } catch {
    if (mine === game.turn) { game.message = () => t.failed; drawGames(); }
  }
}

async function nextQuestion() {
  const mine = game.turn;
  if (game.count >= QUESTIONS) {
    Object.assign(game, { ready: false, over: true, message: () => t.score(game.good, game.count) });
    return drawGames();
  }
  const q = await askGame("quiz", 0);
  if (!q) return;
  const image = await loaded(picture(q.photo.id, "photo"));
  if (mine !== game.turn) return;
  $("#quiz img").replaceWith(image);
  Object.assign(game, { question: q, chosen: null, ready: true });
  drawGames();
}

function answer(i) {
  if (!game.question || game.chosen !== null) return;
  const mine = game.turn;
  game.chosen = i;
  game.count++;
  if (i === game.question.answer) game.good++;
  drawGames();
  setTimeout(() => { if (mine === game.turn) nextQuestion().catch(() => startGame("")); }, 3500);
}

async function startPuzzle(mine) {
  const r = await askGame("puzzle", current);
  if (!r) return;
  const image = await loaded(picture(r.photo.id, "board"));
  if (mine !== game.turn) return;
  const size = game.size = game.level === "easy" ? 3 : 4, board = $("#puzzle .board");
  board.classList.remove("done", "peek");
  board.style.backgroundImage = `url("${image.src}")`;
  game.tiles = Array.from({ length: size * size }, (_, i) => i); // game.tiles[place] = piece; the last piece is the hole
  let hole = size * size - 1, before = -1;
  for (let i = 0; i < size * size * 25; i++) { // only real moves, so it can always be solved
    const ways = beside(hole).filter((p) => p !== before);
    const to = ways[Math.floor(Math.random() * ways.length)];
    [game.tiles[hole], game.tiles[to]] = [game.tiles[to], game.tiles[hole]];
    [before, hole] = [hole, to];
  }
  if (game.tiles.every((piece, i) => piece === i)) return startPuzzle(mine);
  board.replaceChildren(...Array.from({ length: size * size - 1 }, (_, piece) => {
    const b = document.createElement("button");
    b.dataset.piece = piece;
    b.style.width = b.style.height = `${100 / size}%`;
    b.style.backgroundImage = `url("${image.src}")`;
    b.style.backgroundSize = `${size * 100}% ${size * 100}%`;
    b.style.backgroundPosition = `${(piece % size) / (size - 1) * 100}% ${Math.floor(piece / size) / (size - 1) * 100}%`;
    return b;
  }));
  game.info = r.photo.info;
  game.ready = true;
  placePieces();
  drawGames();
}

const beside = (place) => {
  const n = game.size, x = place % n;
  return [x > 0 ? place - 1 : -1, x < n - 1 ? place + 1 : -1, place - n, place + n].filter((p) => p >= 0 && p < n * n);
};

function placePieces() {
  game.tiles.forEach((piece, place) => {
    const b = $(`[data-piece="${piece}"]`);
    if (b) b.style.transform = `translate(${place % game.size * 100}%, ${Math.floor(place / game.size) * 100}%)`;
  });
}

function movePiece(piece) { // also moves the ones between it and the hole
  if (game.over) return;
  const n = game.size, hole = game.tiles.indexOf(n * n - 1), from_ = game.tiles.indexOf(piece);
  const step = Math.floor(from_ / n) === Math.floor(hole / n) ? Math.sign(from_ - hole) : from_ % n === hole % n ? Math.sign(from_ - hole) * n : 0;
  if (!step) return;
  for (let at = hole; at !== from_; at += step) [game.tiles[at], game.tiles[at + step]] = [game.tiles[at + step], game.tiles[at]];
  game.count++;
  placePieces();
  $("#puzzle .board").classList.remove("peek");
  if (game.tiles.every((x, i) => x === i)) {
    game.over = true;
    game.shown = game.info;
    setTimeout(() => $("#puzzle .board").classList.toggle("done", game.over), 250);
  }
  drawGames();
}

async function startMemory(mine) {
  const pairs = game.level === "easy" ? 6 : 10;
  const r = await askGame("memory", pairs);
  if (!r) return;
  const images = [];
  for (const p of r.photos) { // one at a time, touches need the lines to the server too
    images.push(await loaded(picture(p.id, "card")));
    if (mine !== game.turn) return;
  }
  const cards = r.photos.flatMap((p, i) => [i, i]);
  for (let i = cards.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [cards[i], cards[j]] = [cards[j], cards[i]];
  }
  const board = $("#memory .board");
  board.classList.toggle("many", pairs > 6);
  board.replaceChildren(...cards.map((c) => {
    const b = document.createElement("button");
    b.dataset.card = c;
    b.append(images[c].cloneNode());
    return b;
  }));
  Object.assign(game, { ready: true, photos: r.photos, open: [], busy: false });
  drawGames();
}

function turnCard(b) {
  if (game.busy || b.classList.contains("open")) return;
  b.classList.add("open");
  game.open.push(b);
  if (game.open.length < 2) return;
  const [one, two] = game.open, mine = game.turn;
  game.open = [];
  game.count++;
  if (one.dataset.card === two.dataset.card) {
    for (const x of [one, two]) x.classList.add("found");
    game.shown = game.photos[b.dataset.card].info;
    game.over = all("#memory .board button").every((x) => x.classList.contains("found"));
  } else {
    game.busy = true;
    setTimeout(() => {
      if (mine !== game.turn) return;
      for (const x of [one, two]) x.classList.remove("open");
      game.busy = false;
    }, 1300);
  }
  drawGames();
}

/* ---- wishes from a phone ---- */

async function listen() { // the server answers as soon as there is one, or after 25 seconds
  let last = -1;
  for (;;) {
    try {
      const r = await api(`/api/remote?id=${last}`);
      last = r.id;
      if (r.wish && $("#splash").hidden) await obey(r.wish);
    } catch { await new Promise((done) => setTimeout(done, 3000)); }
  }
}

async function obey(wish) {
  if (state?.dark) showState(await post("wake", 1));
  endZoom();
  open("");
  if (VIEWS.includes(wish)) return setView(wish);
  if (wish === "pause" || wish === "play") {
    paused = wish === "pause";
    showState(state);
    if (view !== "photos") return setView("photos");
    return plan();
  }
  if (GALLERIES.includes(view)) return turn(wish === "next" ? 1 : -1);
  if (view !== "photos") await setView("photos");
  await go(wish);
}

/* ---- a newer version ---- */

let fresh = null, updateTimer;
function drawUpdate() {
  const u = fresh, busy = u?.busy;
  $("#update span").textContent = u?.version && !busy ? t.updateInstall : t.update;
  $("#update").classList.toggle("on", !!u?.version && !busy);
  $("#update").disabled = !!busy;
  if (!u) return;
  $("#power-note").textContent = busy === "check" ? t.updateChecking : busy ? t.updateBusy : u.problem ? t.updateProblems[u.problem]
    : u.version ? t.updateFound(u.version, u.news) : t.updateNone;
}

async function followUpdate(what) {
  clearTimeout(updateTimer);
  try { fresh = what ? await post("update", what) : await api("/api/update"); } catch { /* it is starting again */ }
  if ($("#power").hidden && !["install", "restart"].includes(fresh?.busy)) return;
  if (!$("#power").hidden) open("power");
  if (fresh) drawUpdate();
  if (fresh?.busy) updateTimer = setTimeout(followUpdate, 1000);
}

/* ---- photos sent by family ---- */

let noticeTimer, noticeOpens = "", told = new Set(), expel = "", newest = 0;
function notice(text, opens, wait = 60000) { // `opens`: the panel, or the number of the photo
  noticeOpens = opens;
  $("#notice").textContent = text;
  $("#notice").dataset.icon = opens === "family" ? "account-check" : "camera";
  $("#notice").hidden = false;
  clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => { $("#notice").hidden = true; }, wait);
}

function drawFamily(before) {
  const f = state.family;
  $("#v-family").textContent = !f ? t.familyNone : f.trouble ? name(f.trouble) : t.familyCount(f.people.length, f.waiting.length);
  $("#family-note").textContent = !f ? t.familyOff : f.trouble ? name(f.trouble) : f.bot ? t.familyHow(f.bot) : t.checking;
  const sent = f ? f.people.reduce((n, p) => n + p.photos, 0) : 0;
  $("#clear").hidden = !sent;
  $("#clear").textContent = expel === "all" ? t.clearSure(sent) : t.clearAll;
  $("#clear").classList.toggle("sure", expel === "all");
  const list = f ? [...f.waiting.map((p) => ({ ...p, asks: true })), ...f.people] : [];
  const now = JSON.stringify([t.locale, expel, list]);
  if ($("#people").dataset.shown !== now) { // else a button could be replaced while it is touched
    $("#people").dataset.shown = now;
    $("#people").replaceChildren(...list.map((p) => {
      const row = document.createElement("div"), who = document.createElement("div");
      const title = document.createElement("b"), note = document.createElement("small");
      row.className = "person";
      title.textContent = p.name;
      note.textContent = [p.user ? "@" + p.user : "", p.asks ? t.asks : t.sent(p.photos)].filter(Boolean).join(" · ");
      who.append(title, note);
      const button = (key, text, style) => {
        const b = document.createElement("button");
        b.dataset[key] = p.id;
        b.textContent = text;
        b.dataset.icon = key === "allow" ? "account-check" : p.asks ? "account-cancel" : "account-remove";
        if (style) b.className = style;
        return b;
      };
      const no = button("deny", expel === p.id ? t.sure : p.asks ? t.deny : t.expel, expel === p.id ? "sure" : "");
      const steer = p.asks ? null : button("control", p.control ? t.controlOn : t.control, p.control ? "on" : "");
      if (steer) steer.dataset.icon = "remote";
      row.append(who, p.asks ? button("allow", t.allow, "main") : steer, no);
      return row;
    }));
    if (f && !f.trouble && !list.length) {
      const p = document.createElement("p");
      p.textContent = t.familyNobody;
      $("#people").replaceChildren(p);
    }
  }
  if (!before) newest = f?.news?.id ?? 0; // from before this page was there
  if (typeof noticeOpens === "number" && noticeOpens !== f?.news?.id) $("#notice").hidden = true; // taken away again
  if (!f || state.dark) return; // at night they wait until somebody wakes the screen
  for (const p of f.waiting) if (!told.has(p.id)) { told.add(p.id); notice(t.wants(p.name), "family"); }
  if (f.news && f.news.id > newest) {
    newest = f.news.id;
    const now = view === "photos" && state.groups.some((g) => g.kind === "family" && g.on) && !paused && $("#zoom").hidden && panels.every((p) => p.hidden);
    notice(t.newPhoto(f.news.name), newest, now ? 8000 : 60000);
    if (now) showSent(newest).catch(() => {});
  }
}

async function showSent(id) { // the photo itself, on the photo screen
  while (busy) await new Promise((r) => setTimeout(r, 100));
  if (info?.photo === id && layers[front].classList.contains("on")) return; // it is there already
  clearTimeout(timer);
  await post("show", id);
  await go("next");
}

/* ---- folder explorer ---- */

const PER_PAGE = 6;
let place = { path: "", folders: [], photos: 0, shares: [], problem: "" }, page = 0, loading = false, asked = 0, deep = true;
let marked = []; // folders selected with a long press; they stay selected while browsing

function drawExplorer() {
  const parts = place.path.split("/").filter(Boolean);
  const shareList = !place.path;
  const list = shareList ? place.shares : place.folders;
  const pages = Math.max(1, Math.ceil(list.length / PER_PAGE));
  page = Math.min(Math.max(page, 0), pages - 1);
  $("#where").textContent = shareList ? t.choosePart : (parts.length > 3 ? "… › " : "") + parts.slice(-3).join(" › ");
  $("#count").textContent = loading || shareList || place.problem ? "" : t.count(place.photos, place.folders.length);
  $("#hint").textContent = marked.length ? t.marked(marked.length, state.most) : t.hold;
  const box = $("#folders");
  if (box.querySelector("p")) box.replaceChildren();
  const text = loading ? t.reading : place.problem ? name(place.problem) : shareList && !list.length ? t.nothing : "";
  if (text) {
    const p = document.createElement("p");
    p.textContent = text;
    box.replaceChildren(p);
  } else {
    fill(box, list.slice(page * PER_PAGE, (page + 1) * PER_PAGE).map((f) => {
      const value = shareList ? f : `${place.path}/${f}`;
      return choice("folder", value, f, marked.includes(value));
    }));
  }
  $("#deep").classList.toggle("on", deep);
  $("#deep small").textContent = deep ? t.on : t.off;
  $("#page").textContent = pages > 1 && !text ? `${page + 1}/${pages}` : "";
  $("#page-back").disabled = !!text || page === 0;
  $("#page-on").disabled = !!text || page >= pages - 1;
  $("#up").disabled = shareList || (parts.length <= 2 && place.shares.length < 2);
  $("#show-folder").textContent = marked.length ? t.showMarked(marked.length) : t.showFolder;
  $("#show-folder").disabled = !marked.length && (loading || shareList || !!place.problem);
}

function mark(path) {
  if (marked.includes(path)) marked = marked.filter((p) => p !== path);
  else if (marked.length < state.most) marked.push(path);
  drawExplorer();
}

async function browse(path) {
  const mine = ++asked;
  loading = true;
  if (path) place = { ...place, path, folders: [], photos: 0, problem: "" };
  page = 0;
  drawExplorer();
  let r;
  try { r = await api(`/api/browse?path=${encodeURIComponent(path)}`); }
  catch { r = { ...place, problem: t.failed }; }
  if (mine !== asked) return; // another folder was opened meanwhile
  loading = false;
  place = r;
  drawExplorer();
}

function up() {
  const parts = place.path.split("/").filter(Boolean);
  if (parts.length > 2) return browse("//" + parts.slice(0, -1).join("/"));
  asked++;
  loading = false;
  place = { ...place, path: "", folders: [], problem: "" };
  drawExplorer();
}

/* ---- buttons ---- */

let sure = "", sureTimer;
function askSure(action) { // the first tap asks, the second one within 5 seconds does it
  sure = action;
  clearTimeout(sureTimer);
  if (action) sureTimer = setTimeout(() => askSure(""), 5000);
  for (const b of all("[data-power]")) {
    b.classList.toggle("sure", b.dataset.power === action);
    b.querySelector("small").textContent = b.dataset.power === action ? t.again : "";
  }
  $("#power-note").textContent = action === "close" ? t.closeNote : "";
}

function open(id) {
  if (id !== "pictures") removing = emptying = false;
  if (id !== "power") askSure("");
  if (id !== "family") expel = "";
  if (id !== "power") fresh = null;
  if (id !== "controls") doomed = 0;
  for (const p of panels) p.hidden = p.id !== id;
  clearTimeout(hideTimer);
  if (id) hideTimer = setTimeout(() => open(""), id === "controls" ? 15000 : id === "explorer" ? 90000 : 30000);
}

async function setView(value, side = 0) {
  open("");
  slide = side;
  if (state) showState({ ...state, view: value }); // at once; the server hears it afterwards
  slide = 0;
  showState(await post("view", value));
  if (view === "photos") { if (current) plan(); else go("next"); }
}

// Swiping goes along this row; the finger pulls in the screen next to it.
let VIEWS = []; // from config.toml
const ALL = ["clock", "photos", "space", "sky", "earth", "planes", "ships", "games", "comics", "art", "news", "status"];
let slide = 0;

function swipe(right) {
  const next = VIEWS.includes(view) ? VIEWS[VIEWS.indexOf(view) + (right ? -1 : 1)] : "photos";
  if (next) setView(next, right ? 1 : -1).catch(() => {});
}

function changeView(next) {
  const box = (id) => (id === "photos" ? null : $("#" + id)); // the photos are always there, behind
  const old = box(view), fresh = box(next), side = slide;
  view = next;
  for (const id of ALL) if (box(id)) { stopMotion(box(id)); box(id).hidden = box(id) !== fresh && !(side && box(id) === old); }
  const time = { duration: 280, easing: "ease-out" };
  if (side) {
    fresh?.animate([{ transform: `translateX(${-side * 100}%)` }, { transform: "none" }], time);
    if (old) old.animate([{ transform: "none" }, { transform: `translateX(${side * 100}%)` }], { ...time, fill: "forwards" })
      .onfinish = () => { if (box(view) !== old) old.hidden = true; stopMotion(old); };
  }
  $("#dots").hidden = next === "photos";
  [...$("#dots").children].forEach((dot, i) => dot.classList.toggle("on", VIEWS[i] === next));
  $("#article").hidden = true;
  if (next === "clock") { drawTime(); getWeather(); }
  if (next === "news") { $("#headlines").scrollTop = 0; loadPictures(); getNews(); }
  else $("#story-picture").removeAttribute("src");
  if (GALLERIES.includes(next)) openGallery(next);
  if (next === "sky") { drawSky(); getSky(); }
  if (next === "planes") openPlanes();
  if (next === "ships") openShips();
  if (next === "games") drawGames();
  if (next === "earth") openEarth();
  else { clearTimeout(film.timer); film.pictures = new Map(); } // gives the memory back
  if (next === "status") { drawStatus(null); getStatus().catch(() => {}); }
}

async function press(b) {
  const d = b.dataset;
  if (d.pick) {
    picking = d.pick;
    from = panels.find((p) => !p.hidden)?.id ?? "controls";
    open("pick");
    showState(await api("/api/state"));
  } else if (d.choose !== undefined) {
    showState(await post(picking, d.choose));
    if (picking === "seconds") plan();
  } else if (d.step) {
    const limits = { brightness: [10, 100], evening: [10, state.brightness], dim_level: [2, 50] }[d.step];
    let n = state[d.step] + Number(d.by);
    if (d.step === "evening") n = Math.min(state.evening, state.brightness) + Number(d.by);
    if (limits) n = Math.min(limits[1], Math.max(limits[0], n));
    else n = (n + 1440) % 1440; // the clock goes round
    showState({ ...state, [d.step]: n }); // at once, so that quick taps all count
    await post(d.step, n);
  } else if (d.sun) {
    showState(await post("sun", d.sun));
  } else if (d.zoom) {
    if (d.zoom === "done") endZoom();
    else zoomBy(d.zoom === "in" ? 1.5 : 1 / 1.5);
  } else if (d.night) {
    showState(await post("night", d.night));
  } else if (d.open) {
    open(d.open);
    $("#power-note").textContent = "";
    if (d.open === "power") drawUpdate();
    showState(await api("/api/state"));
  } else if (d.toggle && removing) {
    if (!state.groups.find((g) => g.id === d.toggle)?.chosen) return;
    emptying = false;
    const s = await post("remove", d.toggle);
    showState(s);
    if (view === "photos" && !s.groups.find((g) => g.id === group)?.on) go("next");
  } else if (d.toggle) {
    const s = await post("toggle", d.toggle);
    showState(s);
    if (view === "photos" && !s.groups.find((g) => g.id === group)?.on) go("next");
  } else if (d.place) {
    weather = null;
    showState(await post("place", d.place));
    drawWeather();
    getWeather();
    open("");
  } else if (d.plane) {
    Object.assign(fly, { picked: d.plane, until: Date.now() + 60000 });
    drawPlanes();
  } else if (d.ship) {
    Object.assign(sail, { picked: d.ship, until: Date.now() + 120000 });
    drawShips();
  } else if (d.sea) {
    showState(await post("sea", d.sea));
    open("");
    openShips();
  } else if (b.id === "seas-done") open("");
  else if (d.game) await startGame(d.game);
  else if (d.level) { game.level = d.level; drawGames(); }
  else if (d.answer) answer(Number(d.answer));
  else if (d.piece) movePiece(Number(d.piece));
  else if (d.card) turnCard(b);
  else if (b.id === "peek") $("#puzzle .board").classList.toggle("peek");
  else if (b.id === "game-new") await startGame(game.kind);
  else if (b.id === "game-stop") await startGame("");
  else if (d.control) showState(await post("control", d.control));
  else if (b.id === "update") {
    askSure("");
    await followUpdate(fresh?.version ? "install" : "check");
  } else if (d.allow) {
    showState(await post("allow", d.allow));
  } else if (d.deny) {
    const sureNow = expel === d.deny;
    expel = sureNow ? "" : d.deny;
    showState(sureNow ? await post("deny", d.deny) : state);
    if (sureNow && view === "photos" && state.groups.find((g) => g.id === group)?.kind === "family") go("next");
  } else if (b.id === "delete") {
    const id = info?.photo;
    if (!id) return;
    if (doomed !== id) { doomed = id; return drawDelete(); }
    doomed = 0;
    showState(await post("delete", id));
    if (info?.photo === id) takeOff();
  } else if (b.id === "clear") {
    const sureNow = expel === "all";
    expel = sureNow ? "" : "all";
    showState(sureNow ? await post("clear", 1) : state);
    if (sureNow && info?.photo) takeOff();
  } else if (b.id === "notice") {
    b.hidden = true;
    if (noticeOpens === "family") open("family");
    else {
      endZoom();
      open("");
      if (view !== "photos") await setView("photos");
      await showSent(noticeOpens);
    }
  } else if (b.id === "earth-area") openEarth(film.area === "europe" ? "world" : "europe");
  else if (d.folder) {
    await browse(d.folder);
  } else if (d.power) {
    if (sure !== d.power) return askSure(d.power);
    askSure("");
    if (d.power === "close") {
      $("#power-note").textContent = t.closing;
      return api("/api/exit", "POST");
    }
    $("#power-note").textContent = d.power === "reboot" ? t.restarting : t.stopping;
    const r = await post("power", d.power).catch(() => ({ error: true }));
    if (r.error) $("#power-note").textContent = t.refused;
  } else if (b.id === "choose-folder") {
    open("explorer");
    deep = true;
    marked = [];
    await browse("");
  } else if (b.id === "up") up();
  else if (b.id === "page-back" || b.id === "page-on") {
    page += b.id === "page-on" ? 1 : -1;
    drawExplorer();
  } else if (b.id === "show-folder") {
    paused = false;
    showState(await post(deep ? "folder" : "flat", ...(marked.length ? marked : [place.path])));
    open("");
    go("next");
  } else if (d.news) showStory(Number(d.news));
  else if (b.id === "story-done") $("#article").hidden = true;
  else if (b.id === "to-status") await setView("status");
  else if (b.id === "zoom-in" && view === "comics") {
    enlargeComic(!$("#comics").classList.contains("large"));
    open("");
  } else if (b.id === "zoom-in") startZoom();
  else if (b.id === "view") await setView("photos");
  else if (b.id === "language") showState(await post("language", state.language === "nl" ? "en" : "nl"));
  else if (b.id === "over-sky") showState(await post("overlay_weather", state.overlay_weather === "on" ? "off" : "on"));
  else if (b.id === "over") showState(await post("overlay", state.overlay === "on" ? "off" : "on"));
  else if (b.id === "captions") showState(await post("captions", state.captions ? "off" : "on"));
  else if (b.id === "deep") { deep = !deep; drawExplorer(); }
  else if (b.id === "remove") { removing = !removing; showState(state); }
  else if (b.id === "remove-all") {
    if (!emptying) { emptying = true; return showState(state); }
    emptying = false;
    const s = await post("removeall", 1);
    showState(s);
    if (view === "photos" && !s.groups.find((g) => g.id === group)?.on) go("next");
  }
  else if (b.id === "pick-done") { open(from); showState(await api("/api/state")); }
  else if (b.id === "restart-order") {
    showState(await post("restart", 1));
    open("");
    setTimeout(() => go("next"), 1500);
  } else if (b.id === "places-done") open("");
  else if (b.id === "pause") {
    paused = !paused;
    showState(state);
    plan();
  }
  else if (GALLERIES.includes(view)) turn(Number(d.turn) || (b.id === "next" ? 1 : -1));
  else go(b.id);
}

// The touch screen behaves like a mouse, so dragging a list has to be done here.
// A tap is judged here as well, because a finger is not exact: it may move a little,
// slip off the edge of a button, or land just beside it.
let pressed = null, drag = null, dragged = false, hold = null, moving = null, swiping = null;
const letGo = () => { clearTimeout(hold?.timer); hold = null; };
document.addEventListener("pointerdown", (e) => {
  dragged = false;
  letGo();
  pressed = { button: buttonAt(e), x: e.clientX, y: e.clientY };
  if (!$("#zoom").hidden) {
    stayZoomed();
    if (!pressed.button) moving = { x: e.clientX - zoom.x, y: e.clientY - zoom.y };
    return;
  }
  const free = panels.every((p) => p.hidden) && $("#splash").hidden && !state?.dark;
  swiping = free ? { x: e.clientX, y: e.clientY } : null;
  const folder = pressed.button;
  if (folder?.dataset.folder) {
    const path = folder.dataset.folder;
    hold = { x: e.clientX, y: e.clientY, timer: setTimeout(() => {
      hold = null;
      if (folder.dataset.folder !== path || !folder.isConnected) return;
      dragged = true; // letting go must not open the folder as well
      open("explorer");
      mark(path);
    }, 600) };
  }
  const box = e.pointerType === "mouse" && e.target.closest(".scroll");
  drag = box && box.scrollHeight > box.clientHeight ? { box, y: e.clientY, top: box.scrollTop } : null;
});
document.addEventListener("pointermove", (e) => {
  if (moving) {
    zoom.x = e.clientX - moving.x;
    zoom.y = e.clientY - moving.y;
    return drawZoom();
  }
  if (swiping) {
    const x = e.clientX - swiping.x, y = e.clientY - swiping.y;
    if (Math.abs(x) > 70 && Math.abs(x) > 1.8 * Math.abs(y)) {
      swiping = drag = null;
      dragged = true; // letting go is not a tap
      swipe(x > 0);
      return;
    }
  }
  if (hold && Math.hypot(e.clientX - hold.x, e.clientY - hold.y) > 25) letGo();
  if (!drag) return;
  if (Math.abs(e.clientY - drag.y) > 22) dragged = true; // 4 mm; less is still a tap
  if (dragged) drag.box.scrollTop = drag.top + drag.y - e.clientY;
});
const endTouch = () => { drag = moving = swiping = pressed = null; letGo(); };
document.addEventListener("pointercancel", endTouch);
document.addEventListener("pointerup", (e) => {
  const p = pressed;
  endTouch();
  if (!p || dragged) return;
  const far = Math.hypot(e.clientX - p.x, e.clientY - p.y) > 45; // 8 mm: changed their mind
  if (far && (!p.button || buttonAt(e) !== p.button)) return;
  tap(p.button);
});

function buttonAt(e) {
  const hit = e.target.closest?.("button");
  if (hit?.dataset.plane || hit?.dataset.ship) { // they can overlap: the one nearest to the finger
    const away = (b) => { const r = b.getBoundingClientRect(); return Math.hypot(r.x + r.width / 2 - e.clientX, r.y + r.height / 2 - e.clientY); };
    return [...hit.parentElement.children].reduce((a, b) => (away(b) < away(a) ? b : a));
  }
  if (hit) return hit.disabled ? null : hit;
  let best = null, nearest = 14; // pixels, 2.5 mm
  const screen = panels.find((p) => !p.hidden) ?? (!$("#zoom").hidden ? $("#zoom") : !$("#article").hidden ? $("#article") : $("#" + view));
  for (const b of screen?.querySelectorAll("button:not(:disabled)") ?? []) {
    const r = b.getBoundingClientRect();
    if (!r.width || getComputedStyle(b).visibility === "hidden") continue;
    const away = Math.hypot(Math.max(r.left - e.clientX, 0, e.clientX - r.right), Math.max(r.top - e.clientY, 0, e.clientY - r.bottom));
    if (away < nearest) [best, nearest] = [b, away];
  }
  return best;
}

document.addEventListener("dragstart", (e) => e.preventDefault()); // else a swipe would pick up the photo
document.addEventListener("contextmenu", (e) => e.preventDefault());

function tap(b) {
  if (!$("#splash").hidden) return;
  if (state?.dark) { // the first touch at night only wakes the screen
    post("wake", 1).then(showState).catch(() => {});
    return;
  }
  const shown = panels.find((p) => !p.hidden);
  if (b) {
    if (shown) open(shown.id);
    b.classList.add("pressed"); // shows that the touch was felt, also when the answer takes a moment
    setTimeout(() => b.classList.remove("pressed"), 250);
    press(b).catch(() => {});
  } else if (!$("#zoom").hidden) return;
  else if (!shown) open("controls");
  else if (shown.id === "controls") open("");
}

// The start page: 5 seconds from the moment it is really on the screen.
function endSplash() {
  const splash = $("#splash");
  if (splash.hidden) return;
  splash.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 600 }).onfinish = () => { splash.hidden = true; };
  if (current) plan(); // the first photo gets its full time
}
let splashTimer = setTimeout(endSplash, 9000); // in case the page is never drawn
requestAnimationFrame(() => requestAnimationFrame(() => {
  clearTimeout(splashTimer);
  splashTimer = setTimeout(endSplash, 5000);
}));

setLanguage("nl");
listen();
$("#message").textContent = t.looking;
go("next");
setInterval(drawTime, 1000);
// Tell PhotoFrame that the page is alive; without this it restarts the browser.
setInterval(() => {
  api("/api/state").then(showState).then(() => view === "status" && getStatus()).catch(() => {});
}, 10000);
