"""The web server for the page. Only for this Pi: it refuses requests that were not meant for 127.0.0.1, and
changes without the header that only our own page sends. tests/test_frame.py checks this (class Safety).

Every address has a small function below. It gets `frame` (see Parts) and what comes after the question mark in the
address, and gives back:
- a dictionary: sent as JSON;
- bytes: sent as a picture (JPEG or PNG) or the list of a TV stream;
- None: "not found" for a question; for a change, the new state is sent.
It raises BadRequest when what was asked makes no sense.
"""
import json
import time
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler
from typing import Any, Callable
from urllib.parse import parse_qs, urlparse

from . import VERSION
from .config import BASE
from .games import SIZES
from .memory import DELAYS, NUMBERS, OPTIONS, STORES
from .power import power
from .screen import CLOCK_SET
from .ships import TOWN
from .sources import ORDERS, Samba
from .status import status

# What the page may load: everything from PhotoFrame itself, only the sound and picture of stations from elsewhere
POLICY = "default-src 'self'; media-src 'self' http: https: blob:"
STARTS = {b"\x89PNG": "image/png", b"#EXTM3U": "application/vnd.apple.mpegurl"}  # bytes that are no JPEG
KINDS = {".html": "text/html", ".js": "text/javascript", ".css": "text/css"}


@dataclass
class Parts:
    """Everything the page can ask something from. Made in __main__.py."""
    cfg: dict
    pool: Any       # slideshow.Pool
    choices: Any    # memory.Choices
    folders: Any    # folders.Folders
    weather: Any
    news: Any
    galleries: Any
    earth: Any
    sky: Any
    planes: Any
    ships: Any
    stations: Any
    games: Any
    family: Any     # telegram.Family, or None without a token
    remote: Any
    update: Any
    screen: Any
    on_exit: Callable
    started: float = 0.0


class BadRequest(Exception):
    pass


class Query:
    """What comes after the question mark in an address: ?id=5&set=a&set=b"""

    def __init__(self, text):
        self.values = parse_qs(text)

    def text(self, name, default=""):
        return self.values.get(name, [default])[0]

    def id(self):
        try:
            return int(self.text("id", "0"))
        except ValueError:
            raise BadRequest from None

    def all(self, name):
        return self.values.get(name, [""])


# ---- questions (GET) ----

QUESTIONS, OWN_PAGE_ONLY = {}, set()


def question(path, own_page_only=False):
    """Says which address the function below it answers."""
    def remember(function):
        QUESTIONS[path] = function
        if own_page_only:  # those that show folder names or use up photos
            OWN_PAGE_ONLY.add(path)
        return function
    return remember


def state(frame):
    """All choices and picture groups; the page shows them in web/js/state.js."""
    cfg, pool, choices, screen = frame.cfg, frame.pool, frame.choices, frame.screen
    return {
        **{name: getattr(choices, name) for name in (*OPTIONS, *NUMBERS)},
        "captions": choices.captions == "on",
        "seconds": choices.seconds, "delays": DELAYS, "orders": ORDERS,
        "store": choices.store, "stores": STORES, "stored": pool.store.count() if pool.store else 0,
        "place": choices.place, "places": list(frame.weather.spots),
        "sea": choices.sea, "seas": [*frame.ships.areas, TOWN],
        "views": cfg["screens"], "change_seconds": cfg["change_seconds"],
        "clock_ok": CLOCK_SET.exists(),
        "dark": screen.report(), "backlight": bool(screen.device), "level": screen.level, "sun_times": screen.sun(),
        "most": frame.folders.most,
        "family": frame.family.report() if frame.family else None,
        "groups": [group(source) for source in pool.sources],
    }


def group(source):
    return {"id": source.id, "kind": source.kind, "label": source.label, "on": source.on, "status": source.status,
            "chosen": source.id.startswith("chosen:"), "deep": getattr(source, "deep", True),
            "progress": getattr(source, "progress", "")}


@question("/api/state")
def get_state(frame, query):
    return state(frame)


@question("/api/alive")
def get_alive(frame, query):  # for frame/browser.py
    beat = frame.pool.beat
    return {"page_seconds_ago": beat and round(time.monotonic() - beat, 1)}


@question("/api/status")
def get_status(frame, query):
    servers = [(s.server, s.port) for s in frame.pool.sources if s.kind == "samba" and s.server]
    return status(servers, BASE, frame.started)


@question("/api/update")
def get_update(frame, query):
    return frame.update.report()


@question("/api/remote")
def get_remote(frame, query):  # waits until somebody asks something with the phone
    return frame.remote.wait(query.id())


# The photos

def with_state(frame, picture):
    return {"picture": picture and {k: picture[k] for k in ("id", "info", "group")}, **state(frame)}


@question("/api/next")
def get_next(frame, query):
    return with_state(frame, frame.pool.next(query.id()))


@question("/api/previous")
def get_previous(frame, query):
    return with_state(frame, frame.pool.previous(query.id()))


@question("/picture")
def get_picture(frame, query):
    return frame.pool.picture(query.id(), frame.cfg["width"], frame.cfg["height"], frame.choices.fit)


@question("/whole")
def get_whole(frame, query):  # not cut to the screen, to zoom in on
    picture = frame.pool.find(query.id())
    return picture and picture["base"]


@question("/sharp")
def get_sharp(frame, query):
    return frame.pool.sharp(query.id())


@question("/api/browse", own_page_only=True)
def get_browse(frame, query):
    return frame.folders.browse(query.text("path"))


# The other screens

@question("/api/weather")
def get_weather(frame, query):
    return {**frame.weather.get(frame.choices.place), "clock_ok": CLOCK_SET.exists()}


@question("/api/news")
def get_news(frame, query):
    return frame.news.get()


@question("/news-picture")
def get_news_picture(frame, query):
    return frame.news.picture(query.text("id"))


@question("/api/space")
def get_space(frame, query):
    return frame.galleries.get("space")


@question("/api/art")
def get_art(frame, query):
    return frame.galleries.get("art")


@question("/api/comics")
def get_comics(frame, query):
    return frame.galleries.get("comics")


@question("/gallery-picture")
def get_gallery_picture(frame, query):
    return frame.galleries.picture(query.text("id"))


@question("/api/sky")
def get_sky(frame, query):
    return frame.sky.get(frame.choices.place)


@question("/api/earth")
def get_earth(frame, query):
    return {**frame.earth.get(), "spot": frame.weather.spots.get(frame.choices.place)}


@question("/earth-picture")
def get_earth_picture(frame, query):
    return frame.earth.picture(query.text("area"), query.id())


@question("/api/planes")
def get_planes(frame, query):
    return frame.planes.get(frame.choices.place)


@question("/plane-map")
def get_plane_map(frame, query):
    return frame.planes.map(frame.choices.place)


@question("/api/route")
def get_route(frame, query):
    return frame.planes.route(query.text("flight"))


@question("/api/ships")
def get_ships(frame, query):
    return frame.ships.get(frame.choices.sea, frame.choices.place)


@question("/ship-map")
def get_ship_map(frame, query):
    return frame.ships.map(frame.choices.sea, frame.choices.place)


@question("/api/stations")
def get_stations(frame, query):
    kind = query.text("kind")
    return frame.stations.get(kind) if kind in frame.stations.lists else None


@question("/tv.m3u8")
def get_tv(frame, query):
    return frame.stations.stream("tv", query.text("name"))


@question("/station-logo")
def get_station_logo(frame, query):
    return frame.stations.picture(query.text("id"))


@question("/api/quiz", own_page_only=True)
def get_quiz(frame, query):
    return frame.games.get("quiz", query.id(), frame.choices.language)


@question("/api/puzzle", own_page_only=True)
def get_puzzle(frame, query):
    return frame.games.get("puzzle", query.id(), frame.choices.language)


@question("/api/memory", own_page_only=True)
def get_memory(frame, query):
    return frame.games.get("memory", query.id(), frame.choices.language)


@question("/game-picture")
def get_game_picture(frame, query):
    size = query.text("size", "photo")
    return frame.games.picture(query.id(), size) if size in SIZES else None


# ---- changes (POST) ----

CHANGES = {}


def change(name):
    """Says which change the function below it does: POST /api/name?set=value"""
    def remember(function):
        CHANGES[name] = function
        return function
    return remember


def check(good):
    if not good:
        raise BadRequest


def choose(frame, name, value):
    setattr(frame.choices, name, value)
    frame.choices.save()


def set_option(frame, name, value):  # one of the names in memory.OPTIONS
    check(value in OPTIONS[name])
    choose(frame, name, value)


def set_number(frame, name, value):  # one of the names in memory.NUMBERS
    check(value.isdecimal() and frame.choices.allowed(name, int(value)))
    choose(frame, name, int(value))
    if name in ("brightness", "evening", "dim_level"):
        frame.screen.preview(int(value))


@change("seconds")
def set_seconds(frame, query):
    value = query.text("set")
    check(value in map(str, DELAYS))
    choose(frame, "seconds", int(value))


@change("order")
def set_order(frame, query):
    value = query.text("set")
    check(value in ORDERS)
    if value != frame.choices.order:
        choose(frame, "order", value)
        with frame.pool.lock:
            Samba.set_order(value, frame.pool.sources)


@change("restart")
def restart_order(frame, query):  # begin again at the first photo
    order = frame.choices.order
    for source in frame.pool.sources:
        if source.on and source.kind == "samba":
            frame.pool.bookmarks.drop(source.id, order)
    with frame.pool.lock:
        Samba.set_order(order, frame.pool.sources)


@change("store")
def set_store(frame, query):
    value = query.text("set")
    check(value in map(str, STORES))
    choose(frame, "store", int(value))
    frame.pool.store.set_limit(int(value))


@change("place")
def set_place(frame, query):
    check(query.text("set") in frame.weather.spots)
    choose(frame, "place", query.text("set"))


@change("sea")
def set_sea(frame, query):
    check(frame.ships.valid(query.text("set")))
    choose(frame, "sea", query.text("set"))


@change("wake")
def wake(frame, query):
    pass  # every change wakes the screen


# Picture groups and folders

@change("toggle")
def toggle_group(frame, query):
    sources, choices = frame.pool.sources, frame.choices
    source = next((s for s in sources if s.id == query.text("set")), None)
    check(source)
    others_on = any(s.on for s in sources if s is not source)
    if others_on or not source.on:  # the last one stays on
        source.on = not source.on
        choices.off = {s.id for s in sources if not s.on}
        choices.save()


def choose_folders(frame, query, deep):
    paths = query.all("set")
    check(len(paths) <= frame.folders.most and all(map(frame.folders.valid, paths)))
    frame.folders.choose(*map(frame.folders.valid, paths), deep=deep)


@change("folder")
def set_folders(frame, query):
    choose_folders(frame, query, deep=True)


@change("flat")
def set_folders_without_subfolders(frame, query):
    choose_folders(frame, query, deep=False)


@change("remove")
def remove_folder(frame, query):
    check(frame.folders.remove(query.text("set")))


@change("removeall")
def remove_all_folders(frame, query):
    frame.folders.remove_all()


# Photos from Telegram, and the people who send them

@change("allow")
def allow_person(frame, query):
    check(frame.family and frame.family.allow(query.text("set")))


@change("deny")
def deny_person(frame, query):
    check(frame.family and frame.family.deny(query.text("set")))


@change("control")
def let_control(frame, query):
    check(frame.family and frame.family.control(query.text("set")))


@change("show")
def show_photo(frame, query):
    check(frame.family and frame.family.show(query.text("set")))


@change("delete")
def delete_photo(frame, query):
    check(frame.family and frame.family.delete(query.text("set")))


@change("clear")
def clear_photos(frame, query):
    check(frame.family)
    frame.family.clear()


# PhotoFrame and the Pi

@change("update")
def start_update(frame, query):
    check(query.text("set") in ("check", "install"))
    frame.update.start(query.text("set"))
    return frame.update.report()


@change("power")
def set_power(frame, query):
    check(query.text("set") in ("reboot", "poweroff"))
    return {"error": not power(query.text("set"))}


# ---- the server itself ----

def make_handler(frame):
    """The class that Python's own web server uses to answer requests."""
    port = frame.cfg["port"]
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    files = {f"/{path.relative_to(BASE / 'web')}": path  # only these can be asked: the page itself
             for path in (BASE / "web").rglob("*") if path.suffix in KINDS}
    files["/"] = files.pop("/index.html")

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, body, kind="application/json", code=200):
            if not isinstance(body, bytes):
                body = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy", POLICY)
            try:
                self.end_headers()
                self.wfile.write(body)
            except ConnectionError:  # the page does not want it any more
                pass

        def refuse(self, code, why):
            self.reply({"error": why}, code=code)

        def for_us(self):
            """Not a website that pretends to be on this Pi."""
            return self.headers.get("Host") in hosts

        def from_our_page(self):
            """Other websites cannot send this header."""
            return self.headers.get("X-Frame-App") == "1"

        def do_GET(self):
            url = urlparse(self.path)
            if not self.for_us():
                return self.refuse(403, "forbidden")
            if self.from_our_page():
                frame.pool.beat = time.monotonic()
            elif url.path in OWN_PAGE_ONLY:
                return self.refuse(403, "forbidden")
            if url.path in files:
                return self.send_file(files[url.path])
            if url.path not in QUESTIONS:
                return self.refuse(404, "not found")
            try:
                answer = QUESTIONS[url.path](frame, Query(url.query))
            except BadRequest:
                return self.refuse(400, "bad request")
            if not answer and answer != {}:
                return self.refuse(404, "not found")
            kind = "application/json"
            if isinstance(answer, bytes):
                kind = next((kind for start, kind in STARTS.items() if answer.startswith(start)), "image/jpeg")
            self.reply(answer, kind)

        def send_file(self, path):
            body = path.read_bytes()
            if path.name == "index.html":
                body = body.replace(b"{version}", VERSION.encode())
            self.reply(body, KINDS[path.suffix] + "; charset=utf-8")

        def do_POST(self):
            url = urlparse(self.path)
            if not self.for_us() or not self.from_our_page():
                return self.refuse(403, "forbidden")
            name, query = url.path.removeprefix("/api/"), Query(url.query)
            if name == "exit":  # answer first: after this there is nobody left to do it
                self.reply({})
                return frame.on_exit()
            frame.screen.touched()
            answer = None
            try:
                if name in CHANGES:
                    answer = CHANGES[name](frame, query)
                elif name in OPTIONS:
                    set_option(frame, name, query.text("set"))
                elif name in NUMBERS:
                    set_number(frame, name, query.text("set"))
                else:
                    raise BadRequest
            except BadRequest:
                return self.refuse(400, "bad request")
            self.reply(state(frame) if answer is None else answer)

    return Handler
