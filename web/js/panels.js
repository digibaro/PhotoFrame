// The menu and the windows over a screen. One at a time is open; they close by themselves.
import { $, all } from "./common.js";

const panels = all(".panel");
const STAY = { controls: 15000, explorer: 90000 }; // milliseconds without a touch; the others 30 seconds
const forget = {}; // per panel: what to forget when it is not open
let closeTimer;

export const openPanel = () => panels.find((panel) => !panel.hidden) ?? null;

// For questions like "Are you sure?": they must not still be there when the panel opens the next time.
export function whenClosed(id, action) { forget[id] = action; }

export function open(id) { // open("") closes all
  for (const [panel, action] of Object.entries(forget)) if (panel !== id) action();
  for (const panel of panels) panel.hidden = panel.id !== id;
  clearTimeout(closeTimer);
  if (id) closeTimer = setTimeout(() => open(""), STAY[id] ?? 30000);
}
