// The panel to choose folders of the share. A tap opens a folder; a long press selects it.
import { $, api, app, choice, drawSwitch, element, fill, name, post, t } from "./common.js";
import { open } from "./panels.js";
import { go } from "./photos.js";
import { showState } from "./state.js";

const PER_PAGE = 6;

// The last answer of /api/browse. Without a path the list of shares is shown.
let place = { path: "", folders: [], photos: 0, shares: [], problem: "" };
let page = 0, loading = false;
let asked = 0;          // the number of the last question; answers to older ones are ignored
let withSubfolders = true;
let selected = [];      // paths; they stay selected while browsing

const partsOf = (path) => path.split("/").filter(Boolean); // the server, the share and the folders

function drawFolders() {
  const showsShares = !place.path, parts = partsOf(place.path);
  const names = showsShares ? place.shares : place.folders;
  const pages = Math.max(1, Math.ceil(names.length / PER_PAGE));
  page = Math.min(Math.max(page, 0), pages - 1);

  $("#where").textContent = showsShares ? t.choosePart : (parts.length > 3 ? "… › " : "") + parts.slice(-3).join(" › ");
  $("#count").textContent = loading || showsShares || place.problem ? "" : t.count(place.photos, place.folders.length);
  $("#hint").textContent = selected.length ? t.marked(selected.length, app.state.most) : t.hold;
  drawSwitch("#deep", withSubfolders);

  let message = showsShares && !names.length ? t.nothing : "";
  if (place.problem) message = name(place.problem);
  if (loading) message = t.reading;
  const box = $("#folders");
  if (message) {
    box.replaceChildren(element("p", message));
  } else {
    if (box.querySelector("p")) box.replaceChildren();
    fill(box, names.slice(page * PER_PAGE, (page + 1) * PER_PAGE).map((folder) => {
      const path = showsShares ? folder : `${place.path}/${folder}`;
      return choice("folder", path, folder, selected.includes(path));
    }));
  }

  $("#page").textContent = pages > 1 && !message ? `${page + 1}/${pages}` : "";
  $("#page-back").disabled = !!message || page === 0;
  $("#page-on").disabled = !!message || page >= pages - 1;
  $("#up").disabled = showsShares || (parts.length <= 2 && place.shares.length < 2);
  $("#show-folder").textContent = selected.length ? t.showMarked(selected.length) : t.showFolder;
  $("#show-folder").disabled = !selected.length && (loading || showsShares || !!place.problem);
}

export async function openFolder(path) { // "" goes to where the photos come from now
  const question = ++asked;
  loading = true;
  if (path) place = { ...place, path, folders: [], photos: 0, problem: "" };
  page = 0;
  drawFolders();
  let answer;
  try {
    answer = await api(`/api/browse?path=${encodeURIComponent(path)}`);
  } catch {
    answer = { ...place, problem: t.failed };
  }
  if (question !== asked) return; // another folder was opened meanwhile
  loading = false;
  place = answer;
  drawFolders();
}

export function openExplorer() {
  open("explorer");
  withSubfolders = true;
  selected = [];
  return openFolder("");
}

export function folderUp() {
  const parts = partsOf(place.path);
  if (parts.length > 2) return openFolder("//" + parts.slice(0, -1).join("/"));
  asked++;
  loading = false;
  place = { ...place, path: "", folders: [], problem: "" };
  drawFolders();
}

export function selectFolder(path) { // or not any more
  if (selected.includes(path)) selected = selected.filter((p) => p !== path);
  else if (selected.length < app.state.most) selected.push(path);
  drawFolders();
}

export function turnPage(by) {
  page += by;
  drawFolders();
}

export function toggleSubfolders() {
  withSubfolders = !withSubfolders;
  drawFolders();
}

export async function showFolders() { // the selected ones, or else the one that is open
  app.paused = false;
  showState(await post(withSubfolders ? "folder" : "flat", ...(selected.length ? selected : [place.path])));
  open("");
  go("next");
}
