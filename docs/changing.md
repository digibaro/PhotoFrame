# How do I change…

For changing PhotoFrame yourself. You need a text editor and a terminal, nothing has to be built.
[Development](development.md) says what is in each file.

## The way of working

1. Change a file in your own copy of the project.
2. Run the tests. They take less than half a minute, and also find typing mistakes in the page:
   ```sh
   .venv/bin/python -m unittest tests.test_frame
   ```
   The last line must be `OK`. Some warnings above it are normal.
3. Bring it to the screen:
   ```sh
   sudo tools/install_service.sh    # only when PhotoFrame runs under its own user
   ./stop.sh; ./start.sh
   ```
4. Something wrong? `journalctl -t photoframe -b` shows the errors of the program. `git diff` shows what you changed,
   and `git checkout web/style.css` puts one file back as it was at the last commit.

## Without programming: `config.toml`

Feeds, towns, picture groups, areas for the ships, the order of the screens and the times are all in `config.toml`; see
[Configuration](configuration.md). When PhotoFrame runs under its own user, that is `/opt/photoframe/config.toml`.
Stop and start PhotoFrame afterwards.

## A text

All texts on the screen are in `web/js/texts.js`: first Dutch (`nl`), then English (`en`). Change the text between the
quotes, not the name before it: in `next: "Volgende"` only `Volgende`. The texts of the Telegram bot are in
`frame/telegram_texts.py`.

## A colour or a size

In `web/style.css`. `#clock` is the part with `id="clock"` in `web/index.html`, and `.view` is every part with
`class="view"`. Colours are written as `#rrggbb`. The screen is 800 x 480 points; keep buttons at least 56 high.

## A button

1. Put it in `web/index.html`, for example `<button id="hello" data-icon="eye" data-t="hello"></button>`. `data-t` is the
   name of the text and `data-icon` that of the icon; the icons are in `web/icons.css`.
2. Add the text `hello` in `web/js/texts.js`, in both languages.
3. Say what it does in `web/js/buttons.js`, in the table `byId`: `"hello": () => open(""),`

## A choice that PhotoFrame remembers

1. Add it to `OPTIONS` in `frame/memory.py`: the name and the allowed values, the first is the default. Numbers go in
   `NUMBERS`. It is now kept, checked and part of the state; nothing else is needed on that side.
2. In the page, `app.state.name` is the value now, and `showState(await post("name", value))` changes it. For a button that
   switches between on and off, copy the line of `"over"` in `web/js/buttons.js`.
3. For a list to pick from, add a line to `LISTS` in `web/js/settings.js`, and a button with `data-pick="name"` in
   `web/index.html`; copy the one of `transition`.

## A new screen

This example makes a screen called `hello`.

1. `frame/memory.py`: add `"hello"` at the end of `"view"` in `OPTIONS`.
2. `web/index.html`: add the screen above the line `<div id="dots" hidden></div>`. The `id` is the name of the screen:
   ```html
   <div id="hello" class="view" hidden>
     <h2 data-t="hello"></h2>
     <p id="hello-text"></p>
   </div>
   ```
3. `web/js/texts.js`: add `hello: "Hallo",` below `nl: {` and `hello: "Hello",` below `en: {`.
4. `frame/telegram_texts.py`: add `"hello": "Hallo",` below `KEYS` → `"nl"` and `"hello": "Hello",` below `KEYS` → `"en"`.
   That is the button on the phone.
5. Make `web/js/hello.js`:
   ```js
   // The screen that says hello.
   import { $, api } from "./common.js";

   export async function openHello() {
     const answer = await api("/api/hello");
     $("#hello-text").textContent = answer.text;
   }
   ```
6. `web/js/screens.js`: add `import { openHello } from "./hello.js";` at the top and `hello: { open: openHello },` to the table
   `SCREENS`.
7. `frame/web.py`: add the answer, for example above `# ---- changes (POST) ----`:
   ```python
   @question("/api/hello")
   def get_hello(frame, query):
       return {"text": "It works"}
   ```
8. `config.toml`: add `"hello"` to `screens`. Its place in the list is its place when you swipe.

Always use `textContent` for texts from outside, never `innerHTML`; then a strange text can do no harm.

## Where does this come from?

- **From the screen to the code:** find the text in `web/js/texts.js`, and search its name: `grep -rn '"hello"\|t\.hello' web`
- **From a button:** find its `id` or `data-…` in `web/index.html`, and look that up in `web/js/buttons.js`.
- **From an address:** `/api/news` in the page is the function below `@question("/api/news")` in `frame/web.py`. A
  `post("fit", …)` goes to `@change("fit")` there, or to `OPTIONS` and `NUMBERS` when there is no such line.

## When it works

Raise `VERSION` in `frame/__init__.py`, then `git add -A`, `git commit -m "What changed"` and `git push`. Look at
`git status` first: `.env`, `config.toml` and `data/` must not be in it.
