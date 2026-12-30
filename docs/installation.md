# Installation

## What you need

PhotoFrame was made and tested on:

- Raspberry Pi 4 with the 7" touchscreen (800 x 480)
- Raspberry Pi OS based on Debian 13 (trixie), with the labwc desktop
- Python 3.13 and Chromium

Other screens may need another `width` and `height` in `config.toml`; the menus are designed for 800 x 480.

## Install

1. Get the project with `git clone` and go into its folder. A copy without git works too, but cannot update itself.
2. Make the Python environment:
   ```sh
   python3 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   ```
3. Make your own settings; see [Configuration](configuration.md):
   ```sh
   cp config.example.toml config.toml
   cp .env.example .env
   chmod 600 .env
   ```
4. Optional: get the list of towns for place names in captions (about 12 MB on the Pi):
   ```sh
   .venv/bin/python tools/get_places.py
   ```
5. Start it: `./start.sh`

Without `config.toml` it shows only internet pictures.

Recommended after that: let it run [under its own user](service.md). It then uses the settings in `/opt/photoframe`.

## Start at boot

Add this line to `~/.config/labwc/autostart`, with the full path of your folder:

```sh
/usr/bin/systemd-cat -t photoframe /home/USER/PhotoFrame/start.sh &
```

Remove the line to undo it.

## Stop

Tap the screen, then **Power** and **Close PhotoFrame**, twice. In a terminal or over SSH: `./stop.sh`.

## Update

On the screen: **Power**, **Update**, and **Install** when there is a newer version. In a terminal, in the PhotoFrame folder:

```sh
./stop.sh
git pull --ff-only
.venv/bin/pip install -r requirements.txt
./start.sh
```

When it runs under its own user: `git pull --ff-only`, `sudo tools/install_service.sh` and `./start.sh`.

A new version can have new screens. When `config.toml` has its own `screens` line, add them there; the names are in
[config.example.toml](../config.example.toml).

## Icon on the desktop

`tools/add_icon.sh` puts PhotoFrame on the desktop and in the menu, under Graphics. `tools/add_icon.sh --remove` undoes it.
Starting it twice does no harm: the second one stops by itself.

## Move or rename the folder

Close PhotoFrame first. The full path is in the autostart line and inside `.venv`. So after moving,
change the autostart line, delete `.venv` and make it again (step 2), and run `tools/add_icon.sh` again.

## Keep a copy of your settings

`config.toml`, `.env` and `data/` are not in git. Copy the first two somewhere safe, plus
`data/state.json` for what you chose on the screen.

## Problems

Look at the log first: `journalctl -t photoframe -b`

| Problem | What to do |
|---|---|
| White screen | Wait: PhotoFrame restarts the browser by itself within about a minute |
| "not reachable" at a share folder | Open **Settings > Status**; check the server and the name in `config.toml` |
| "login refused" | Check the user and password in `.env`, then restart PhotoFrame |
| Photos appear slowly | Check the Wi-Fi speed with `iw dev wlan0 link`; a cable or 5 GHz helps |
| Touch does nothing at all | The touch chip can hang. Restart the Pi, or shut it down and unplug it for 30 seconds |
| **Update** says the program was changed | `git status` shows which files. Undo or commit your changes, then update in a terminal |
| Planes, ships or another screen say "not available now" | That service is away or your internet is; it is tried again by itself |
| Games find too few photos | Switch on a share folder in **Picture groups**. The quiz needs photos with a date or place |
| Telegram buttons do nothing | Check that **Control** is on behind that name under **Receive photos**, then send the bot any message to get the buttons again |
| First touch at night does nothing | Intended: it only wakes the screen |
| Brightness does not change | The user must be in the group `video` |
