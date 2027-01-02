# Development

A small Python web server for this Pi only, with Chromium full screen in front of it. The page is plain HTML, CSS and
JavaScript without a build step. Python packages: Pillow, pillow-heif, smbprotocol and sgp4.

To change something, start with [How do I change…](changing.md).

## The program: `frame/`

| File | Task |
|---|---|
| `__main__.py` | Starts all parts and connects them |
| `config.py` | Reads `config.toml` and `.env` |
| `web.py` | The web server: a small function for each address |
| `slideshow.py` | Which photo comes next |
| `sources.py` | Reads pictures from Samba and Wikimedia, each group in its own thread; order and dates |
| `folders.py` | The folders chosen on the screen |
| `imaging.py` | Photo details (date, position, description), resizing and fitting |
| `memory.py` | Choices, place in each folder, dates and offline photos |
| `screen.py`, `sun.py` | Brightness, night hours, sunrise and sunset |
| `weather.py`, `news.py`, `status.py` | The other screens |
| `gallery.py`, `iss.py` | Space, art and comics; when the space station can be seen |
| `sky.py`, `stars.json` | The stars, planets and moon |
| `earth.py` | Film from the weather satellite |
| `planes.py`, `ships.py`, `maps.py` | Planes nearby and their routes; ships in a few areas; the dark maps for both |
| `stations.py` | The stations for radio and TV, and their logos |
| `games.py` | Photos and questions for the games |
| `telegram.py`, `telegram_texts.py`, `remote.py` | Photos sent by family, what the bot says, and wishes from a phone |
| `geo.py` | Place names from a list on the Pi, made by `tools/get_places.py` |
| `update.py`, `power.py` | Gets a newer version with git; restarts the Pi or shuts it down |
| `browser.py` | Shows the browser and starts it again when it hangs; also the command `photoframe` |

`service/` and `tools/install_service.sh` are for running [under its own user](service.md).

## The page: `web/`

`index.html` has all screens and panels, `style.css` how they look, and `icons.css` the icons. In `web/js/`:

| File | Task |
|---|---|
| `app.js` | The start, and what goes on all the time |
| `common.js` | What the others use: what is on the screen now, texts, asking PhotoFrame, small helpers |
| `texts.js` | All texts, Dutch and English |
| `state.js` | Shows everything that was chosen |
| `screens.js` | The table with all screens, and going from one to another |
| `buttons.js` | The tables with what every button does |
| `touch.js` | Taps, long presses, swipes and drags |
| `panels.js`, `settings.js`, `groups.js`, `folders.js`, `family.js`, `power.js` | The menu and its panels |
| `photos.js`, `zoom.js` | The slideshow and zooming in |
| `clock.js`, `news.js`, `gallery.js`, `stars.js`, `earth.js`, `planes.js`, `ships.js`, `games.js`, `status.js` | The other screens |
| `player.js` | Radio and TV: the tiles, playing, and connecting again |
| `map.js` | What the planes and ships share |
| `phone.js` | Wishes from a phone, for which the page waits |

## Data

All in `data/`, not in git: `state.json` (choices), `bookmarks.json` (place in each folder), `dates.db`, `stored.db`
(offline photos), `places.db`, `art.json` (works and quotes of two weeks), `iss.json` (orbit), `maps/` (maps for the
planes and ships), `family/` (people and photos from Telegram), `logos/` (of radio and TV stations), `lists/` (Wikimedia lists) and `chromium/` (browser
profile).

## Rules it keeps

- The web server listens on 127.0.0.1 only, checks the `Host` header, and accepts changes only with its own header.
- Pictures are only opened with `open_picture()`, which knows the normal photo formats and no others.
- Shares are only read. Only shares named in `config.toml` can be opened.
- An update is tried in a folder of its own first, and never overwrites changed files.
- With the phone only people allowed on the screen can steer; closing and shutting down are not possible.
- Only sound and picture of radio and TV stations come from elsewhere straight to the page; everything else goes through
  PhotoFrame.
- Texts from photos, feeds and the internet are shown as plain text and shortened.
- All share folders use one connection; at most two photos are read at the same time.
- The browser has six connections to the server, so slow pictures are loaded two at a time to keep touches quick.

## Touch

The desktop passes a touch on as a mouse. The page judges taps, long presses, swipes and drags itself
(`web/js/touch.js`), with room for an imprecise finger.

## Test

```sh
.venv/bin/python -m unittest tests.test_frame
```

To try changes next to a running frame, start a second copy with its own settings:

```sh
.venv/bin/python -m frame --no-browser --config test.toml --state /tmp/test/state.json --backlight /tmp/test
```

Give it another `port` in `test.toml` and open that address in a browser on the Pi.

## Version

`VERSION` in `frame/__init__.py`: year.month.number, for example 2027.01.03. Raise the number with every change that is
delivered, and start at 01 in a new month.
