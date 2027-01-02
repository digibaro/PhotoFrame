"""PhotoFrame: a web server for this Pi only, plus Chromium full screen. This file starts all parts;
docs/development.md says what each of them does."""
import argparse
import logging
import os
import signal
import sys
import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path

from . import VERSION
from .browser import Browser
from .config import BASE, load_config, load_env  # an older version tries load_config from here before it updates
from .earth import Earth
from .folders import Folders
from .gallery import Galleries
from .games import Games
from .geo import Towns
from .maps import Maps
from .memory import Bookmarks, Choices, Dates, Store
from .news import News
from .planes import Planes
from .remote import Remote
from .screen import Screen
from .ships import TOWN, Ships
from .sky import Sky
from .slideshow import Pool
from .sources import Internet, Samba
from .stations import Stations
from .telegram import Family
from .update import Update, home_page
from .weather import DEFAULT, Weather, places
from .web import Parts, make_handler


def arguments():
    parser = argparse.ArgumentParser(prog="frame")
    parser.add_argument("--config", help="another file than config.toml")
    parser.add_argument("--state", default=BASE / "data" / "state.json",
                        help="where the choices are kept, and next to it the rest")
    parser.add_argument("--backlight", default="/sys/class/backlight", help="another folder for tests")
    parser.add_argument("--no-browser", action="store_true")
    return parser.parse_args()


def make_pool(cfg, env, choices, data):
    """The picture groups from config.toml and Telegram, and the slideshow that takes photos from them."""
    bookmarks, store = Bookmarks(data / "bookmarks.json"), Store(data / "stored.db", choices.store)
    Samba.bookmarks, Samba.dates, Samba.order = bookmarks, Dates(data / "dates.db"), choices.order
    Samba.towns = Towns(BASE / "data" / "places.db")
    user, password = env.get("FRAME_SMB_USER", ""), env.get("FRAME_SMB_PASSWORD", "")
    sources = [Internet(cfg, name, subjects) for name, subjects in cfg["internet"]["groups"].items()]
    sources += [Samba(cfg, name, path, user, password) for name, path in cfg["samba"].get("folders", {}).items()]
    pool, family = Pool(sources, store, bookmarks), None
    if token := env.get("FRAME_TELEGRAM_TOKEN"):
        family = Family(cfg, token, data / "family", language=lambda: choices.language,
                        alone=lambda: not any(s.on for s in pool.sources if s is not family))
        family.dropped = lambda: pool.forget_family(family)
        pool.sources.append(family)
    return pool, family


def restore_groups(pool, folders, choices):
    """The folders chosen on the screen, and which groups were on."""
    for folder in choices.folders:
        if folders.valid(folder["path"]):
            folders.add(folder["path"], folder["deep"])
    for source in pool.sources:
        source.on = source.id not in choices.off
    if not any(source.on for source in pool.sources):  # for example after a folder was removed
        for source in pool.sources:
            source.on = True


def restore_places(cfg, choices, weather, ships):
    """The town and the area at sea can be gone from config.toml."""
    if choices.place not in weather.spots:
        choices.place = next(iter(cfg.get("weather", {}).get("places", {})), DEFAULT)
    if not ships.valid(choices.sea):
        choices.sea = next(iter(ships.areas), TOWN)


def run_beside(function, *args):
    threading.Thread(target=function, args=args, daemon=True).start()


def main():
    args = arguments()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    logging.getLogger("smbprotocol").setLevel(logging.WARNING)
    cfg, env = load_config(args.config), load_env()
    data = Path(args.state).resolve().parent
    stop = threading.Event()         # ends PhotoFrame
    start_again = threading.Event()  # and starts it again, after an update

    # What was chosen, and the photos
    choices = Choices(args.state, cfg["seconds_per_picture"], cfg["captions"])
    choices.view = "photos"  # the start is always with photos
    pool, family = make_pool(cfg, env, choices, data)
    folders = Folders(cfg, env, pool, choices)
    restore_groups(pool, folders, choices)

    # The other screens
    weather = Weather(places(cfg.get("weather", {}).get("places", {})))
    maps = Maps(data / "maps", cfg["width"], cfg["height"])
    who_asks = f"PhotoFrame/{VERSION} ({home_page(BASE) or 'digital picture frame'})"  # Open Waters wants to know
    ships = Ships(weather.spots, cfg.get("ships", {}).get("areas", {}), maps, who_asks)
    restore_places(cfg, choices, weather, ships)
    galleries, earth = Galleries(cfg, lambda: choices.place, weather.spots), Earth()
    stations = Stations(cfg, data / "logos")
    screen = Screen(choices, args.backlight, lambda: weather.spots.get(choices.place))
    remote = Remote()
    if family:
        family.remote = remote.send
    update = Update(BASE, VERSION, args.config and Path(args.config).resolve())
    update.restart = lambda: (start_again.set(), stop.set())

    # The web server: only for this Pi
    parts = Parts(
        cfg=cfg, pool=pool, choices=choices, folders=folders, weather=weather, news=News(cfg.get("news", {})),
        galleries=galleries, earth=earth, sky=Sky(weather.spots), planes=Planes(weather.spots, maps), ships=ships,
        stations=stations, games=Games(pool, cfg), family=family, remote=remote, update=update, screen=screen,
        on_exit=stop.set,
        started=time.monotonic())
    server = ThreadingHTTPServer(("127.0.0.1", cfg["port"]), make_handler(parts))
    server.daemon_threads = True

    # What goes on at the same time
    for source in pool.sources:
        source.start()
    run_beside(server.serve_forever)
    run_beside(galleries.prepare, [name for name in galleries.names if name in cfg["screens"]], stop)
    if "earth" in cfg["screens"]:
        run_beside(earth.run, stop)
    if {"radio", "tv"} & set(cfg["screens"]):
        run_beside(stations.run, stop)
    if family:
        run_beside(family.poll, stop)
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())

    browser = None if args.no_browser else Browser(cfg["port"], BASE / "data" / "chromium", lambda: pool.beat)
    try:
        while not stop.wait(1):
            screen.tick()
            pool.bookmarks.save()
            if browser and not browser.check():
                break
    finally:
        screen.set(choices.brightness)
        pool.bookmarks.save(now=True)
        if browser:
            browser.stop()
    if start_again.is_set():
        os.execv(sys.executable, [sys.orig_argv[0], *sys.orig_argv[1:]])  # the same process, the new program


if __name__ == "__main__":
    main()
