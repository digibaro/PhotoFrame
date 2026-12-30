// The games. PhotoFrame gives the photos and questions (frame/games.py); the games themselves are played here.
import { $, all, api, app, element, joined, newImage, reuseButtons, t, wait } from "./common.js";
import { caption, photo, placeName } from "./photos.js";

const QUESTIONS = 10;

const game = {
  kind: "",       // quiz, puzzle, memory, or "" for the menu
  level: "easy",  // or hard
  turn: 0,        // goes up with every new game, so that what still comes for the one before is ignored
  ready: false,   // the photos are there
  over: false,
  count: 0,       // questions, moves or turns
  message: null,  // a function that gives the text in the middle, in the language of that moment
  shown: null,    // the details of the photo to name
};

const pictureOf = (id, size) => `/game-picture?id=${id}&size=${size}`; // size: photo, board or card

async function loadImage(address) {
  const image = newImage(address);
  await image.decode();
  return image;
}

function swap(list, a, b) { [list[a], list[b]] = [list[b], list[a]]; }

export function drawGames() {
  if (app.view !== "games") return;
  const { kind, ready } = game;
  $("#game-menu").hidden = !!kind;
  for (const id of ["quiz", "puzzle", "memory"]) $("#" + id).hidden = kind !== id || !ready;
  $("#game-side").hidden = !kind;
  $("#games").classList.toggle("full", kind === "quiz");
  for (const button of all("[data-level]")) button.classList.toggle("on", button.dataset.level === game.level);
  $("#games .wait").textContent = game.message ? game.message() : "";
  if (!kind) return;
  const counted = { quiz: () => "", puzzle: t.moves, memory: t.turns }[kind];
  $("#game-side h2").textContent = game.over ? t.solved : t[kind];
  $("#peek").hidden = kind !== "puzzle" || !ready || game.over;
  $("#game-count").textContent = ready ? counted(game.count) : "";
  $("#game-text").textContent = ready && game.shown ? caption(game.shown) : "";
  if (kind === "quiz" && quiz.question) drawQuestion();
}

/* ---- starting ---- */

export async function startGame(kind) { // "" goes back to the menu
  const turn = ++game.turn;
  Object.assign(game, { kind, ready: false, over: false, count: 0, shown: null, message: () => t.gameWait(0, 1) });
  Object.assign(quiz, { question: null, chosen: null, good: 0 });
  drawGames();
  if (!kind) {
    game.message = null;
    return drawGames();
  }
  try {
    if (kind === "quiz") await nextQuestion();
    if (kind === "puzzle") await startPuzzle(turn);
    if (kind === "memory") await startMemory(turn);
  } catch {
    if (turn !== game.turn) return;
    game.message = () => t.failed;
    drawGames();
  }
}

export const startAgain = () => startGame(game.kind);

export function chooseLevel(level) {
  game.level = level;
  drawGames();
}

async function askPhotos(kind, value) { // asks again until there are enough; gives null when the game was left
  const turn = game.turn;
  for (let tries = 0; ; tries++) {
    let answer = null;
    if (app.view === "games") {
      try {
        answer = await api(`/api/${kind}?id=${value}`);
      } catch { /* again */ }
    }
    if (turn !== game.turn) return null;
    if (answer?.ready) {
      game.message = null;
      return answer;
    }
    if (answer?.failed && tries > 8) game.message = () => (kind === "quiz" ? t.quizNone : t.gameNone);
    else if (answer) game.message = () => t.gameWait(answer.have, answer.wanted);
    drawGames();
    await wait(1000);
    if (turn !== game.turn) return null;
  }
}

/* ---- the quiz ---- */

const quiz = { question: null, chosen: null, good: 0 }; // chosen: the number of the answer

async function nextQuestion() {
  const turn = game.turn;
  if (game.count >= QUESTIONS) {
    Object.assign(game, { ready: false, over: true, message: () => t.score(quiz.good, game.count) });
    return drawGames();
  }
  const question = await askPhotos("quiz", 0);
  if (!question) return;
  const image = await loadImage(pictureOf(question.photo.id, "photo"));
  if (turn !== game.turn) return;
  $("#quiz img").replaceWith(image);
  Object.assign(quiz, { question, chosen: null });
  game.ready = true;
  drawGames();
}

function drawQuestion() {
  const { question, chosen, good } = quiz, answered = chosen !== null;
  $("#quiz .score").textContent = joined(t.score(good, game.count), answered && caption(question.photo.info));
  $("#quiz h2").textContent = question.ask === "year" ? t.askYear : t.askPlace;
  reuseButtons($("#quiz .row"), 4, () => element("button")).forEach((button, i) => {
    const option = question.options[i];
    button.dataset.answer = i;
    button.textContent = placeName(option.text, option.country);
    button.className = !answered ? "" : i === question.answer ? "right" : i === chosen ? "sure" : "";
  });
}

export function answer(i) {
  if (!quiz.question || quiz.chosen !== null) return;
  const turn = game.turn;
  quiz.chosen = i;
  game.count++;
  if (i === quiz.question.answer) quiz.good++;
  drawGames();
  setTimeout(() => { if (turn === game.turn) nextQuestion().catch(() => startGame("")); }, 3500);
}

/* ---- the sliding puzzle ---- */

// tiles[place] = piece. Places and pieces are numbered from left to right and from top to bottom.
// The last piece is the hole.
const puzzle = { size: 3, tiles: [], info: null };
const holePiece = () => puzzle.size * puzzle.size - 1;
const isSolved = () => puzzle.tiles.every((piece, place) => piece === place);
const column = (place) => place % puzzle.size;
const row = (place) => Math.floor(place / puzzle.size);

function beside(place) { // the places next to it
  const { size } = puzzle;
  return [
    column(place) > 0 ? place - 1 : -1,
    column(place) < size - 1 ? place + 1 : -1,
    place - size,
    place + size,
  ].filter((p) => p >= 0 && p < size * size);
}

function mix() { // with real moves only, so that it can always be solved
  const { size } = puzzle;
  puzzle.tiles = Array.from({ length: size * size }, (_, i) => i);
  let hole = holePiece(), before = -1;
  for (let i = 0; i < size * size * 25; i++) {
    const ways = beside(hole).filter((place) => place !== before);
    const to = ways[Math.floor(Math.random() * ways.length)];
    swap(puzzle.tiles, hole, to);
    [before, hole] = [hole, to];
  }
  if (isSolved()) mix();
}

async function startPuzzle(turn) {
  const answer = await askPhotos("puzzle", photo.id);
  if (!answer) return;
  const image = await loadImage(pictureOf(answer.photo.id, "board"));
  if (turn !== game.turn) return;
  const size = puzzle.size = game.level === "easy" ? 3 : 4;
  puzzle.info = answer.photo.info;
  mix();
  const picture = `url("${image.src}")`, board = $("#puzzle .board");
  board.classList.remove("done", "peek");
  board.style.backgroundImage = picture;
  board.replaceChildren(...Array.from({ length: holePiece() }, (_, piece) => {
    const button = element("button");
    button.dataset.piece = piece;
    button.style.width = button.style.height = `${100 / size}%`;
    button.style.backgroundImage = picture; // each piece shows its own part
    button.style.backgroundSize = `${size * 100}% ${size * 100}%`;
    button.style.backgroundPosition = `${column(piece) / (size - 1) * 100}% ${row(piece) / (size - 1) * 100}%`;
    return button;
  }));
  game.ready = true;
  placePieces();
  drawGames();
}

function placePieces() {
  puzzle.tiles.forEach((piece, place) => {
    const button = $(`[data-piece="${piece}"]`);
    if (button) button.style.transform = `translate(${column(place) * 100}%, ${row(place) * 100}%)`;
  });
}

export function movePiece(piece) { // also moves the ones between it and the hole
  if (game.over) return;
  const { size, tiles } = puzzle;
  const hole = tiles.indexOf(holePiece()), from = tiles.indexOf(piece);
  let step = 0; // from the hole towards the piece
  if (row(from) === row(hole)) step = Math.sign(from - hole);
  else if (column(from) === column(hole)) step = Math.sign(from - hole) * size;
  if (!step) return;
  for (let place = hole; place !== from; place += step) swap(tiles, place, place + step);
  game.count++;
  placePieces();
  $("#puzzle .board").classList.remove("peek");
  if (isSolved()) {
    game.over = true;
    game.shown = puzzle.info;
    setTimeout(() => $("#puzzle .board").classList.toggle("done", game.over), 250);
  }
  drawGames();
}

export const peek = () => $("#puzzle .board").classList.toggle("peek"); // the whole photo as an example

/* ---- memory ---- */

const memory = { photos: [], open: [], busy: false }; // open: the cards of this turn; busy: two wrong ones are shown

async function startMemory(turn) {
  const pairs = game.level === "easy" ? 6 : 10;
  const answer = await askPhotos("memory", pairs);
  if (!answer) return;
  const images = [];
  for (const { id } of answer.photos) { // one at a time, touches need the lines to PhotoFrame too
    images.push(await loadImage(pictureOf(id, "card")));
    if (turn !== game.turn) return;
  }
  const cards = answer.photos.flatMap((_, i) => [i, i]);
  for (let i = cards.length - 1; i > 0; i--) swap(cards, i, Math.floor(Math.random() * (i + 1)));
  const board = $("#memory .board");
  board.classList.toggle("many", pairs > 6);
  board.replaceChildren(...cards.map((card) => {
    const button = element("button");
    button.dataset.card = card;
    button.append(images[card].cloneNode());
    return button;
  }));
  Object.assign(memory, { photos: answer.photos, open: [], busy: false });
  game.ready = true;
  drawGames();
}

export function turnCard(button) {
  if (memory.busy || button.classList.contains("open")) return;
  button.classList.add("open");
  memory.open.push(button);
  if (memory.open.length < 2) return;
  const two = memory.open, turn = game.turn;
  memory.open = [];
  game.count++;
  if (two[0].dataset.card === two[1].dataset.card) {
    for (const card of two) card.classList.add("found");
    game.shown = memory.photos[button.dataset.card].info;
    game.over = all("#memory .board button").every((card) => card.classList.contains("found"));
  } else {
    memory.busy = true;
    setTimeout(() => {
      if (turn !== game.turn) return;
      for (const card of two) card.classList.remove("open");
      memory.busy = false;
    }, 1300);
  }
  drawGames();
}
