// The start of the page. See docs/development.md for what is in the other files.
import { $, api, app, t } from "./common.js";
import { drawTime } from "./clock.js";
import { listen } from "./phone.js";
import { go, photo, planNext } from "./photos.js";
import { setLanguage, showState } from "./state.js";
import { getStatus } from "./status.js";
import "./touch.js";

/* ---- the start page: 5 seconds from the moment it is really on the screen ---- */

function endSplash() {
  const splash = $("#splash");
  if (splash.hidden) return;
  splash.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 600 }).onfinish = () => { splash.hidden = true; };
  if (photo.id) planNext(); // the first photo gets its full time
}

let splashTimer = setTimeout(endSplash, 9000); // in case the page is never drawn
requestAnimationFrame(() => requestAnimationFrame(() => {
  clearTimeout(splashTimer);
  splashTimer = setTimeout(endSplash, 5000);
}));

/* ---- what goes on all the time ---- */

async function report() { // tells PhotoFrame that the page is alive; without this it restarts the browser
  try {
    showState(await api("/api/state"));
    if (app.view === "status") await getStatus();
  } catch { /* again in 10 seconds */ }
}

setLanguage("nl"); // until the state is there
$("#message").textContent = t.looking;
go("next");
listen();
setInterval(drawTime, 1000);
setInterval(report, 10000);
