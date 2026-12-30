// The screen with the news.
import { $, api, app, clockTime, element, joined, secondsAgo, t } from "./common.js";

const OLD = 7200; // seconds; then the time turns orange

let news = null; // the last answer of /api/news
let newsTimer, shown = "";

function newsTime(time) {
  if (!time) return "";
  const date = new Date(time * 1000);
  if (date.toDateString() === new Date().toDateString()) return clockTime(date);
  const day = date.toLocaleDateString(t.locale, { weekday: "short", day: "numeric", month: "short" });
  return `${day} ${clockTime(date)}`;
}

/* ---- the pictures with the headlines ---- */

// Two at a time and only while the news is shown: the browser has just six lines to
// PhotoFrame, and touches need them too.
let waiting = [], loading = 0;

function loadPictures() {
  while (loading < 2 && waiting.length && app.view === "news") {
    loading++;
    const [image, address] = waiting.shift();
    image.src = address;
    image.decode().catch(() => {}).then(() => { loading--; loadPictures(); });
  }
}

/* ---- the headlines ---- */

export function drawNews() {
  const list = news?.items ?? [];
  $("#news-note").textContent = news?.age == null ? ""
    : `${t.newsAt} ${clockTime(secondsAgo(news.age))} · ${news.feeds.join(", ")}`;
  $("#news-note").classList.toggle("old", !!news && (news.failed || news.age > OLD));

  // Keep what is there when nothing changed: somebody may be reading or scrolling.
  const why = list.length ? "" : news && !news.feeds.length ? t.newsNone : news?.failed ? t.newsFailed : t.newsWait;
  const now = JSON.stringify([t.locale, new Date().toDateString(), list, why]);
  if (now === shown) return;
  shown = now;
  if (!list.length) {
    $("#headlines").replaceChildren(element("p", why));
    return;
  }
  waiting = [];
  $("#headlines").replaceChildren(...list.map(headline));
  loadPictures();
}

function headline(item, i) {
  const button = element("button"), text = element("span");
  button.dataset.news = i;
  const source = news.feeds.length > 1 && item.source;
  text.append(element("b", item.title), element("small", joined(newsTime(item.time), source)));
  if (item.picture) {
    const image = element("img");
    image.alt = "";
    waiting.push([image, `/news-picture?id=${item.picture}`]);
    button.append(image);
  }
  button.append(text);
  return button;
}

export function showStory(i) {
  const item = news?.items[i];
  if (!item) return;
  $("#story-title").textContent = item.title;
  $("#story-note").textContent = joined(item.source, newsTime(item.time), item.credit);
  $("#story-text").textContent = item.text;
  $("#story-picture").hidden = !item.picture;
  if (item.picture) $("#story-picture").src = `/news-picture?id=${item.picture}`;
  $("#article").hidden = false;
}

export function closeStory() { $("#article").hidden = true; }

/* ---- the screen ---- */

async function getNews() {
  clearTimeout(newsTimer);
  if (app.view !== "news") return;
  try {
    if ($("#article").hidden) news = await api("/api/news");
  } catch { /* keep what is shown */ }
  drawNews();
  clearTimeout(newsTimer);
  const complete = news?.age != null || news?.failed || !news?.feeds.length;
  newsTimer = setTimeout(getNews, complete ? 60000 : 1000);
}

export function openNews() {
  $("#headlines").scrollTop = 0;
  loadPictures();
  getNews();
}

export function closeNews() {
  closeStory();
  $("#story-picture").removeAttribute("src"); // gives the memory back
}
