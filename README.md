# PhotoFrame

Shows pictures from the internet (Wikimedia Commons) and from a Samba share, full screen.

- Start: `./start.sh`   Stop: tap the screen, then **Power** and **Close PhotoFrame** (over SSH: `pkill -f "python -m frame"`)
- Share folders: one line per button under `[samba.folders]` in `config.toml`; user and password in `.env`. Then restart.
- Internet groups: `[internet.groups]` in `config.toml`.
- Tap the screen for the menu. Everything chosen there is remembered in `data/state.json`.
- **Swipe**: news - clock and weather - **photos** (start) - status. Swipe right for the weather, again for the news; left for the status.
- **News**: tap a headline to read more. Feeds and how often they are renewed: `[news]` in `config.toml`, then restart.
- **Picture groups**: internet groups and share folders on or off; **Remove** takes a chosen folder off the list.
- **Choose folder**: browse the shares named in `config.toml` and show one folder, with or without its subfolders (at most 8 chosen folders).
  Press a folder long to select it; do that for several folders, also in different places, and show them together.
- **Clock and weather**: full screen; tap the town to change it, or add your own under `[weather.places]` in `config.toml`.
  Forecast from Open-Meteo.com, renewed every 20 minutes; only the town's coordinates are sent.
- **Caption**: description, date, place and folder of a photo. **Clock**: time and date in the corner of the photos.
- **Zoom in**: pauses, reads the original photo again for more detail; drag to move. Ends by itself after 3 minutes.
- **Settings**
  - Screen: brightness by day, and dim (2 to 50%, shown for 3 seconds while choosing) or switch off at night. The first touch at night only wakes the screen, for 2 minutes.
  - Follow the sun: goes gradually from the day to the evening brightness, from half an hour before until half an hour
    after sunset, and back around sunrise. Calculated on the Pi for the town of the weather. The night hours go first.
  - Status: connections, temperature, power supply, free space and version. It only connects to the share and Wikimedia.
  - Order: shuffle, alphabetical, as on the share, or by date taken. The place in each folder is remembered (`data/bookmarks.json`).
    Dates are read once, in the background, and kept in `data/dates.db`.
  - Fit, transition and language (Dutch by default; all texts are in `web/texts.js`).
  - Offline photos: kept in `data/stored.db` and shown when the share or internet is away.
- Place names come from a list on this Pi (`tools/get_places.py`, source GeoNames.org, CC BY 4.0). Positions are never sent anywhere.
- **Power** on the screen closes PhotoFrame, or restarts or shuts down the Pi (tap twice to confirm). After a shutdown, unplug and replug the power to start it.
- If the page does not appear or stops responding, the browser is restarted automatically (see the log).
- Start at boot: the `photoframe` line in `~/.config/labwc/autostart`. Remove it to undo. Log: `journalctl -t photoframe`
- Test: `.venv/bin/python -m unittest tests.test_frame`

PhotoFrame only reads from the share, and its
web server is reachable only from this Pi.
- The version on the start page is `VERSION` in `frame/__init__.py`: year.month.number.
