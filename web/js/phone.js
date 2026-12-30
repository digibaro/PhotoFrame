// Wishes from a phone (Telegram): another screen, or next, previous, pause and play.
import { $, api, app, post, wait } from "./common.js";
import { GALLERIES, turn } from "./gallery.js";
import { open } from "./panels.js";
import { go, planNext } from "./photos.js";
import { setView } from "./screens.js";
import { showState } from "./state.js";
import { endZoom } from "./zoom.js";

export async function listen() { // PhotoFrame answers as soon as there is a wish, or after 25 seconds
  let last = -1;
  for (;;) {
    try {
      const answer = await api(`/api/remote?id=${last}`);
      last = answer.id;
      if (answer.wish && $("#splash").hidden) await obey(answer.wish);
    } catch {
      await wait(3000);
    }
  }
}

async function obey(wish) {
  if (app.state?.dark) showState(await post("wake", 1));
  endZoom();
  open("");
  if (app.views.includes(wish)) return setView(wish);
  if (wish === "pause" || wish === "play") {
    app.paused = wish === "pause";
    showState(app.state);
    return app.view === "photos" ? planNext() : setView("photos");
  }
  if (GALLERIES.includes(app.view)) return turn(wish === "next" ? 1 : -1);
  if (app.view !== "photos") await setView("photos");
  await go(wish);
}
