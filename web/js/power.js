// The panel to close PhotoFrame, to restart or shut down the Pi, and to get a newer version.
import { $, all, api, post, send, t } from "./common.js";
import { open, whenClosed } from "./panels.js";

/* ---- close, restart, shut down: the first tap asks, a second one within 5 seconds does it ---- */

let sure = "", sureTimer;

export function askSure(action) {
  sure = action;
  clearTimeout(sureTimer);
  if (action) sureTimer = setTimeout(() => askSure(""), 5000);
  for (const button of all("[data-power]")) {
    const asked = button.dataset.power === action;
    button.classList.toggle("sure", asked);
    button.querySelector("small").textContent = asked ? t.again : "";
  }
  $("#power-note").textContent = action === "close" ? t.closeNote : "";
}

export async function tapPower(action) { // close, reboot or poweroff
  if (sure !== action) return askSure(action);
  askSure("");
  if (action === "close") {
    $("#power-note").textContent = t.closing;
    return send("/api/exit");
  }
  $("#power-note").textContent = action === "reboot" ? t.restarting : t.stopping;
  const answer = await post("power", action).catch(() => ({ error: true }));
  if (answer.error) $("#power-note").textContent = t.refused;
}

/* ---- a newer version ---- */

let update = null; // the last answer of /api/update
let updateTimer;

function updateNote() {
  if (update.busy === "check") return t.updateChecking;
  if (update.busy) return t.updateBusy;
  if (update.problem) return t.updateProblems[update.problem];
  return update.version ? t.updateFound(update.version, update.news) : t.updateNone;
}

export function drawUpdate() {
  const canInstall = !!update?.version && !update.busy;
  $("#update span").textContent = canInstall ? t.updateInstall : t.update;
  $("#update").classList.toggle("on", canInstall);
  $("#update").disabled = !!update?.busy;
  if (update) $("#power-note").textContent = updateNote();
}

async function followUpdate(what) { // what: check or install; without it only looks how far it is
  clearTimeout(updateTimer);
  try {
    update = what ? await post("update", what) : await api("/api/update");
  } catch { /* PhotoFrame is starting again */ }
  const installing = ["install", "restart"].includes(update?.busy);
  if ($("#power").hidden && !installing) return;
  if (!$("#power").hidden) open("power"); // keeps it open
  if (update) drawUpdate();
  if (update?.busy) updateTimer = setTimeout(followUpdate, 1000);
}

export function tapUpdate() {
  askSure("");
  return followUpdate(update?.version ? "install" : "check");
}

whenClosed("power", () => { askSure(""); update = null; });
