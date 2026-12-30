// The panel with the picture groups: internet, share folders and Telegram.
import { $, app, fill, label, post, problem, t } from "./common.js";
import { whenClosed } from "./panels.js";
import { nextIfGroupIsOff } from "./photos.js";
import { showState } from "./state.js";

let removing = false; // a tap on a chosen folder takes it off the list
let emptying = false; // "remove all" was tapped once

export function drawGroups(state) {
  const chosen = state.groups.filter((group) => group.chosen).length; // chosen on the screen, not in config.toml
  if (!chosen) removing = false;
  if (!removing) emptying = false;
  for (const [kind, box] of [["internet", "#internet"], ["samba", "#samba"], ["family", "#telegram"]]) {
    fill($(box), state.groups.filter((group) => group.kind === kind).map((group) => ({
      key: "toggle", value: group.id, label: label(group), on: group.on && !removing, note: groupNote(group),
    })));
  }
  $("#telegram-title").hidden = !$("#telegram").children.length;
  $("#nothing").hidden = $("#samba").children.length > 0;

  $("#to-order").hidden = removing;
  $("#remove").hidden = !chosen;
  $("#remove").classList.toggle("on", removing);
  $("#remove-all").hidden = !removing;
  $("#remove-all").textContent = emptying ? t.removeAllSure(chosen) : t.removeAll;
  $("#remove-all").classList.toggle("sure", emptying);
}

function groupNote(group) {
  if (removing && group.chosen) return t.removing;
  return problem(group) || (group.on ? t.on : t.off);
}

export async function tapGroup(id) { // on or off, or off the list
  if (removing) {
    if (!app.state.groups.find((group) => group.id === id)?.chosen) return;
    emptying = false;
  }
  showState(await post(removing ? "remove" : "toggle", id));
  nextIfGroupIsOff();
}

export function tapRemove() {
  removing = !removing;
  showState(app.state);
}

export async function tapRemoveAll() { // the first tap asks, the second one does it
  emptying = !emptying;
  if (emptying) return showState(app.state);
  showState(await post("removeall", 1));
  nextIfGroupIsOff();
}

whenClosed("pictures", () => { removing = emptying = false; });
