# Development

A small Python web server for this Pi only, with Chromium full screen in front of it. The page is plain HTML, CSS and
JavaScript without a build step. Python packages: Pillow, pillow-heif, smbprotocol and sgp4.

| File | Task |
|---|---|
| `frame/__main__.py` | Start, web server, slideshow, chosen folders |
| `frame/browser.py` | Shows the browser and starts it again when it hangs; also the command `photoframe` |
| `service/`, `tools/install_service.sh` | Running [under its own user](service.md) |
| `frame/sources.py` | Reads pictures from Samba and Wikimedia, each group in its own thread; order and dates |
| `frame/imaging.py` | Photo details (date, position, description), resizing and fitting |
| `frame/memory.py` | Choices, place in each folder, dates and offline photos |
| `frame/screen.py`, `sun.py` | Brightness, night hours, sunrise and sunset |
| `frame/weather.py`, `news.py`, `status.py` | The other screens |
| `frame/gallery.py` | Space, art and comics |
| `frame/sky.py`, `stars.json` | The stars, planets and moon |
| `frame/earth.py` | Film from the weather satellite |
| `frame/planes.py`, `ships.py` | Planes nearby and their routes; ships in a few areas |
| `frame/maps.py` | The dark maps for both |
| `frame/games.py` | Photos and questions for the games; the games themselves are in `web/app.js` |
| `frame/telegram.py`, `remote.py` | Photos sent by family; wishes from a phone, for which the page waits |
| `frame/update.py` | Gets a newer version with git |
| `frame/iss.py` | When the space station can be seen |
| `frame/geo.py`, `tools/get_places.py` | Place names from a list on the Pi |
| `web/` | The page; all texts are in `texts.js` |

## Data

All in `data/`, not in git: `state.json` (choices), `bookmarks.json` (place in each folder), `dates.db`, `stored.db`
(offline photos), `places.db`, `art.json` (works and quotes of two weeks), `iss.json` (orbit), `maps/` (maps for the planes and ships), `family/` (people and photos from Telegram), `lists/` (Wikimedia lists) and `chromium/` (browser profile).

## Rules it keeps

- The web server listens on 127.0.0.1 only, checks the `Host` header, and accepts changes only with its own header.
- Pictures are only opened with `open_picture()`, which knows the normal photo formats and no others.
- Shares are only read. Only shares named in `config.toml` can be opened.
- An update is tried in a folder of its own first, and never overwrites changed files.
- With the phone only people allowed on the screen can steer; closing and shutting down are not possible.
- Texts from photos, feeds and the internet are shown as plain text and shortened.
- All share folders use one connection; at most two photos are read at the same time.
- The browser has six connections to the server, so slow pictures are loaded two at a time to keep touches quick.

## Touch

The desktop passes a touch on as a mouse. The page judges taps, long presses, swipes and drags itself (end of
`web/app.js`), with room for an imprecise finger.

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

`VERSION` in `frame/__init__.py`: year.month.number, for example 2026.12.21. Raise the number with every change that is
delivered, and start at 01 in a new month.
