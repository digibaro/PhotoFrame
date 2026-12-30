// Zooming in on a photo. The slideshow waits meanwhile.
import { $, app, post, t } from "./common.js";
import { open } from "./panels.js";
import { photo, planNext, stopPhotos } from "./photos.js";

const MOST = 8;                 // times larger than the whole photo
const STAY = 3 * 60 * 1000;     // without a touch the photos go on by themselves

// width and height: of the whole photo on the screen. x and y: how far it was dragged from the middle.
export const zoom = { photo: 0, size: 1, x: 0, y: 0, width: 0, height: 0 };
let wasPaused = false, closeTimer, lastWake = 0;

export const zoomIsOpen = () => !$("#zoom").hidden;

export function drawZoom() {
  const inside = (moved, size, screen) => { // never past the edge of the photo
    const room = Math.max(0, (size * zoom.size - screen) / 2);
    return Math.min(room, Math.max(-room, moved));
  };
  zoom.x = inside(zoom.x, zoom.width, innerWidth);
  zoom.y = inside(zoom.y, zoom.height, innerHeight);
  $("#zoomed").style.transform = `translate(-50%, -50%) translate(${zoom.x}px, ${zoom.y}px) scale(${zoom.size})`;
  $("[data-zoom=out]").disabled = zoom.size <= 1;
  $("[data-zoom=in]").disabled = zoom.size >= MOST;
}

export function zoomBy(factor) {
  const size = Math.min(MOST, Math.max(1, zoom.size * factor));
  zoom.x *= size / zoom.size;
  zoom.y *= size / zoom.size;
  zoom.size = size;
  drawZoom();
}

export function stayZoomed() { // at every touch
  clearTimeout(closeTimer);
  closeTimer = setTimeout(endZoom, STAY);
  if (Date.now() - lastWake > 30000) { // dragging also keeps the screen awake at night
    lastWake = Date.now();
    post("wake", 1).catch(() => {});
  }
}

export async function startZoom() {
  const id = photo.id;
  if (!id || zoomIsOpen()) return;
  const stillWanted = () => zoom.photo === id && zoomIsOpen();
  wasPaused = app.paused;
  app.paused = true;
  stopPhotos();
  // Open at once, so that the next touch already belongs to the zoomed photo.
  Object.assign(zoom, { photo: id, size: 1, x: 0, y: 0, width: 0, height: 0 });
  open("");
  $("#zoom").hidden = false;
  $("#zoom-note").textContent = t.zoomLoading;
  stayZoomed();

  const image = $("#zoomed");
  image.style.visibility = "hidden";
  image.fetchPriority = "high";
  image.src = `/whole?id=${id}`;
  try {
    await image.decode();
  } catch {
    if (stillWanted()) endZoom();
    return;
  }
  if (!stillWanted()) return;
  const fit = Math.min(innerWidth / image.naturalWidth, innerHeight / image.naturalHeight);
  zoom.width = image.naturalWidth * fit;
  zoom.height = image.naturalHeight * fit;
  image.style.width = `${zoom.width}px`;
  image.style.height = `${zoom.height}px`;
  image.style.visibility = "";
  zoomBy(2 / zoom.size);
  await sharpen(id, stillWanted);
}

async function sharpen(id, stillWanted) { // the same photo in more detail takes the place of the first one
  const sharp = new Image();
  sharp.src = `/sharp?id=${id}`;
  let failed = false;
  try {
    await sharp.decode();
  } catch {
    failed = true;
  }
  if (!stillWanted()) return;
  $("#zoom-note").textContent = failed ? t.zoomOnly : "";
  if (failed) {
    setTimeout(() => { if (stillWanted()) $("#zoom-note").textContent = ""; }, 4000);
    return;
  }
  sharp.id = "zoomed";
  sharp.draggable = false;
  sharp.style.width = `${zoom.width}px`;
  sharp.style.height = `${zoom.height}px`;
  sharp.style.transform = $("#zoomed").style.transform;
  $("#zoomed").replaceWith(sharp);
}

export function endZoom() {
  if (!zoomIsOpen()) return;
  $("#zoom").hidden = true;
  $("#zoomed").removeAttribute("src");
  clearTimeout(closeTimer);
  app.paused = wasPaused;
  planNext();
}
