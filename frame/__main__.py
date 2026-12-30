"""PhotoFrame: a web server for this Pi only, plus Chromium full screen."""
import argparse
import json
import logging
import os
import random
import signal
import subprocess
import sys
import threading
import time
import tomllib
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import VERSION
from .earth import Earth
from .gallery import Galleries
from .games import SIZES, Games
from .geo import Towns
from .imaging import enlarge, show
from .memory import DELAYS, NUMBERS, OPTIONS, STORES, Bookmarks, Choices, Dates, Store
from .maps import Maps
from .news import News
from .planes import Planes
from .remote import Remote
from .screen import CLOCK_SET, Screen
from .ships import TOWN, Ships
from .sky import Sky
from .sources import ORDERS, Internet, Samba
from .status import status
from .telegram import Family
from .update import Update, home_page
from .weather import DEFAULT, Weather, places

BASE = Path(__file__).resolve().parent.parent
WEB = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
       "/style.css": ("style.css", "text/css"), "/icons.css": ("icons.css", "text/css"), "/texts.js": ("texts.js", "text/javascript")}


def load_config(path=None):
    cfg = tomllib.loads((BASE / "config.example.toml").read_text())
    path = Path(path) if path else BASE / "config.toml"
    if path.exists():
        for key, value in tomllib.loads(path.read_text()).items():
            if isinstance(value, dict):
                cfg.setdefault(key, {}).update(value)
            else:
                cfg[key] = value
    cfg["data"] = str(BASE / "data")
    cfg["change_seconds"] = {k: max(6, round(float(v) * 60)) if float(v) > 0 else 0 for k, v in cfg["change_minutes"].items()}
    wanted = [s for s in dict.fromkeys(cfg["screens"]) if s in OPTIONS["view"]]
    cfg["screens"] = wanted if "photos" in wanted else ["photos", *wanted]
    cfg["seconds_per_picture"] = max(5, int(cfg["seconds_per_picture"]))
    return cfg


def load_env():
    env, path = {}, BASE / ".env"
    if path.exists():
        for line in path.read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, value = line.split("=", 1)
                env[key.strip()] = value.strip()
    env.update({k: v for k, v in os.environ.items() if k.startswith("FRAME_")})
    return env


class Pool:
    """The pictures shown recently, plus new ones taken from the sources."""
    patience = 8  # seconds without a new picture before older ones are used

    def __init__(self, sources, store=None, bookmarks=None):
        self.sources, self.store, self.bookmarks = sources, store, bookmarks
        self.looking, self.detail = threading.Lock(), (0, b"")  # the photo last zoomed in on
        self.beat = None  # when the page last asked for something
        self.hungry = None  # since when there is no new picture
        self.shown, self.last, self.lock = deque(maxlen=40), 0, threading.Lock()

    def active(self, group):
        return any(s.on for s in self.sources if s.id == group)

    def add(self, pic):
        self.last += 1
        self.shown.append(dict(pic, id=self.last))
        return self.shown[-1]

    def new(self):
        while ready := [s for s in self.sources if s.on and not s.ready.empty()]:
            source = random.choice(ready)
            pic = source.ready.get()
            if pic["turn"] == source.turn:  # else: prepared in an order no longer chosen
                self.hungry = None
                return self.add(pic)

    def next(self, after):
        with self.lock:
            for source in self.sources:  # just sent by family: before everything, also when somebody went back
                if source.kind == "family" and (pic := source.first()):
                    self.hungry = None
                    return self.add(pic)
            for pic in self.shown:
                if pic["id"] > after and self.active(pic["group"]):
                    return pic
            pic = self.new()
        if pic:
            if self.bookmarks and pic["order"] not in ("", "shuffle"):
                self.bookmarks.set(pic["group"], pic["order"], pic["key"])
            self.keep(pic)
            return pic
        with self.lock:  # nothing new: the share or internet is slow or away
            now = time.monotonic()
            self.hungry = self.hungry or now
            on = [s for s in self.sources if s.on]
            away = on and all(s.status not in ("ok", "starting") for s in on)
            if not away and now - self.hungry < self.patience:
                return None
            if self.store and (pic := self.store.pick([s.id for s in on])):
                return self.add(pic)
            for pic in self.shown:  # repeat the oldest suitable one
                if self.active(pic["group"]) and pic["id"] != after:
                    self.shown.remove(pic)
                    return self.add(pic)
            return None

    def keep(self, pic):
        try:
            if self.store and not pic.get("local"):
                self.store.add(pic)
        except Exception as exc:  # for example a full SD card: the show goes on
            logging.warning("store: %s", exc)

    def previous(self, before):
        with self.lock:
            older = [p for p in self.shown if p["id"] < before and self.active(p["group"])]
            return older[-1] if older else None

    def sharp(self, id_):
        """The photo in more detail, read again from where it came; None when that fails."""
        pic = self.find(id_)
        source = pic and next((s for s in self.sources if s.id == pic["group"]), None)
        if not source or not pic.get("key"):  # a photo kept on the Pi has no more detail
            return None
        with self.looking:
            if self.detail[0] != id_:
                try:
                    self.detail = id_, enlarge(source.original(pic["key"]))
                except Exception as exc:
                    logging.warning("zoom: %s: %s", type(exc).__name__, exc)
                    return None
            return self.detail[1]

    def forget_family(self, family):
        """Photos taken away are not repeated either."""
        with self.lock:
            for pic in [p for p in self.shown if p["group"] == family.id and not family.has(p["key"])]:
                self.shown.remove(pic)

    def find(self, id_):
        with self.lock:
            return next((p for p in self.shown if p["id"] == id_), None)


def make_handler(pool, cfg, choices, folders, weather, news, galleries, earth, sky, planes, ships, games, family, remote, update, screen, on_exit):
    started = time.monotonic()
    hosts = {f"127.0.0.1:{cfg['port']}", f"localhost:{cfg['port']}"}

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
            self.send_header("Content-Security-Policy", "default-src 'self'")
            self.end_headers()
            self.wfile.write(body)

        def allowed(self):
            if self.headers.get("Host") in hosts:
                return True
            self.reply({"error": "forbidden"}, code=403)

        def state(self):
            return {**{n: getattr(choices, n) for n in (*OPTIONS, *NUMBERS)},
                    "seconds": choices.seconds, "delays": DELAYS, "orders": ORDERS,
                    "captions": choices.captions == "on", "store": choices.store, "stores": STORES,
                    "stored": pool.store.count() if pool.store else 0,
                    "place": choices.place, "places": list(weather.spots), "sea": choices.sea, "seas": [*ships.areas, TOWN],
                    "clock_ok": CLOCK_SET.exists(), "dark": screen.report(), "backlight": bool(screen.device),
                    "most": folders.most, "level": screen.level, "sun_times": screen.sun(),
                    "family": family.report() if family else None, "views": cfg["screens"], "change_seconds": cfg["change_seconds"],
                    "groups": [{"id": s.id, "kind": s.kind, "label": s.label, "on": s.on, "status": s.status,
                                "chosen": s.id.startswith("chosen:"), "deep": getattr(s, "deep", True),
                                "progress": getattr(s, "progress", "")} for s in pool.sources]}

        def do_GET(self):
            if not self.allowed():
                return
            url = urlparse(self.path)
            if self.headers.get("X-Frame-App") == "1":
                pool.beat = time.monotonic()
            if url.path in WEB:
                name, kind = WEB[url.path]
                body = (BASE / "web" / name).read_bytes()
                if url.path == "/":
                    body = body.replace(b"{version}", VERSION.encode())
                return self.reply(body, kind + "; charset=utf-8")
            if url.path == "/api/browse":
                if self.headers.get("X-Frame-App") != "1":
                    return self.reply({"error": "forbidden"}, code=403)
                return self.reply(folders.browse(parse_qs(url.query).get("path", [""])[0]))
            if url.path == "/api/news":
                return self.reply(news.get())
            if url.path == "/news-picture":
                body = news.picture(parse_qs(url.query).get("id", [""])[0])
                return self.reply(body, "image/jpeg") if body else self.reply({}, code=404)
            if url.path.removeprefix("/api/") in galleries.names:
                return self.reply(galleries.get(url.path.removeprefix("/api/")))
            if url.path == "/gallery-picture":
                body = galleries.picture(parse_qs(url.query).get("id", [""])[0])
                return self.reply(body, "image/jpeg") if body else self.reply({}, code=404)
            if url.path == "/api/earth":
                return self.reply({**earth.get(), "spot": weather.spots.get(choices.place)})
            if url.path == "/api/sky":
                return self.reply(sky.get(choices.place))
            if url.path == "/api/weather":
                return self.reply({**weather.get(choices.place), "clock_ok": CLOCK_SET.exists()})
            if url.path == "/api/planes":
                return self.reply(planes.get(choices.place))
            if url.path == "/plane-map":
                body = planes.map(choices.place)
                return self.reply(body, "image/jpeg") if body else self.reply({}, code=404)
            if url.path == "/api/ships":
                return self.reply(ships.get(choices.sea, choices.place))
            if url.path == "/ship-map":
                body = ships.map(choices.sea, choices.place)
                return self.reply(body, "image/jpeg") if body else self.reply({}, code=404)
            if url.path == "/api/route":
                return self.reply(planes.route(parse_qs(url.query).get("flight", [""])[0]))
            if url.path == "/api/update":
                return self.reply(update.report())
            try:
                id_ = int(parse_qs(url.query).get("id", ["0"])[0])
            except ValueError:
                return self.reply({"error": "bad id"}, code=400)
            if url.path == "/api/remote":
                return self.reply(remote.wait(id_))
            if url.path in ("/api/quiz", "/api/puzzle", "/api/memory"):
                if self.headers.get("X-Frame-App") != "1":  # it uses up photos
                    return self.reply({"error": "forbidden"}, code=403)
                return self.reply(games.get(url.path.removeprefix("/api/"), id_, choices.language))
            if url.path == "/game-picture":
                size = parse_qs(url.query).get("size", ["photo"])[0]
                body = games.picture(id_, size) if size in SIZES else None
                return self.reply(body, "image/jpeg") if body else self.reply({}, code=404)
            if url.path == "/earth-picture":
                body = earth.picture(parse_qs(url.query).get("area", [""])[0], id_)
                return self.reply(body, "image/jpeg") if body else self.reply({}, code=404)
            if url.path == "/picture":
                pic = pool.find(id_)
                if not pic:
                    return self.reply({}, code=404)
                return self.reply(show(pic["base"], cfg["width"], cfg["height"], choices.fit), "image/jpeg")
            if url.path == "/whole":  # not cut to the screen, to zoom in on
                pic = pool.find(id_)
                return self.reply(pic["base"], "image/jpeg") if pic else self.reply({}, code=404)
            if url.path == "/sharp":
                body = pool.sharp(id_)
                return self.reply(body, "image/jpeg") if body else self.reply({}, code=404)
            if url.path in ("/api/next", "/api/previous"):
                pic = pool.next(id_) if url.path.endswith("next") else pool.previous(id_)
                pic = pic and {k: pic[k] for k in ("id", "info", "group")}
                return self.reply({"picture": pic, **self.state()})
            if url.path == "/api/status":
                return self.reply(status([(s.server, s.port) for s in pool.sources if s.kind == "samba" and s.server],
                                         BASE, started))
            if url.path == "/api/state":
                return self.reply(self.state())
            self.reply({"error": "not found"}, code=404)

        def do_POST(self):
            if not self.allowed():
                return
            if self.headers.get("X-Frame-App") != "1":  # other websites cannot set this
                return self.reply({"error": "forbidden"}, code=403)
            url = urlparse(self.path)
            if url.path == "/api/exit":
                self.reply({})
                return on_exit()
            screen.touched()
            values = parse_qs(url.query).get("set", [""])
            value = values[0]
            what = url.path.removeprefix("/api/")
            if url.path == "/api/seconds" and value in map(str, DELAYS):
                choices.seconds = int(value)
                choices.save()
                return self.reply(self.state())
            if what == "order" and value in ORDERS or what == "restart":
                if what == "restart":  # begin again at the first photo
                    for s in pool.sources:
                        if s.on and s.kind == "samba":
                            pool.bookmarks.drop(s.id, choices.order)
                elif value == choices.order:
                    return self.reply(self.state())
                else:
                    choices.order = value
                    choices.save()
                with pool.lock:
                    Samba.set_order(choices.order, pool.sources)
                return self.reply(self.state())
            if (what in OPTIONS and value in OPTIONS[what] or what == "place" and value in weather.spots
                    or what == "sea" and ships.valid(value)):
                setattr(choices, what, value)
                choices.save()
                return self.reply(self.state())
            if what in NUMBERS and value.isdecimal() and choices.allowed(what, int(value)):
                setattr(choices, what, int(value))
                choices.save()
                if what in ("brightness", "evening", "dim_level"):
                    screen.preview(int(value))
                return self.reply(self.state())
            if what == "store" and value in map(str, STORES):
                choices.store = int(value)
                choices.save()
                pool.store.set_limit(choices.store)
                return self.reply(self.state())
            if what in ("allow", "deny") and family and (family.allow if what == "allow" else family.deny)(value):
                return self.reply(self.state())
            if what == "control" and family and family.control(value):
                return self.reply(self.state())
            if what == "update" and value in ("check", "install"):
                update.start(value)
                return self.reply(update.report())
            if what == "show" and family and family.show(value):
                return self.reply(self.state())
            if what == "delete" and family and family.delete(value):
                return self.reply(self.state())
            if what == "clear" and family:
                family.clear()
                return self.reply(self.state())
            if what == "wake":
                return self.reply(self.state())
            if what in ("folder", "flat") and len(values) <= folders.most and all(map(folders.valid, values)):
                folders.choose(*map(folders.valid, values), deep=what == "folder")
                return self.reply(self.state())
            if what == "remove" and folders.remove(value):
                return self.reply(self.state())
            if what == "removeall":
                folders.remove_all()
                return self.reply(self.state())
            if url.path == "/api/power" and value in ("reboot", "poweroff"):
                return self.reply({"error": not power(value)})
            source = next((s for s in pool.sources if s.id == value), None)
            if url.path == "/api/toggle" and source:
                others = any(s.on for s in pool.sources if s is not source)
                if others or not source.on:  # the last one stays on
                    source.on = not source.on
                    choices.off = {s.id for s in pool.sources if not s.on}
                    choices.save()
                return self.reply(self.state())
            self.reply({"error": "bad request"}, code=400)

    return Handler


def power(action):
    """Restart or shut down. Through the user's service manager, because that is
    allowed without root, also when the frame was started over SSH."""
    logging.info("power: %s", action)
    try:
        r = subprocess.run(["systemd-run", "--user", "--wait", "--quiet", "--collect",
                            "systemctl", "--no-ask-password", action],
                           capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired) as exc:
        logging.warning("power: %s", exc)
        return False
    if r.returncode:
        logging.warning("power: %s", r.stderr.strip()[:200])
    return r.returncode == 0


def start_browser(port):
    env = dict(os.environ)
    env.setdefault("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    env.setdefault("WAYLAND_DISPLAY", "wayland-0")
    return subprocess.Popen(
        ["chromium", "--kiosk", "--ozone-platform=wayland", "--no-first-run",
         "--noerrdialogs", "--disable-pinch", "--overscroll-history-navigation=0",
         "--password-store=basic", "--disk-cache-size=1000000", "--disable-sync",
         "--disable-features=Translate",  # otherwise it offers to translate the page
         f"--user-data-dir={BASE / 'data' / 'chromium'}", f"http://127.0.0.1:{port}/"],
        env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class Folders:
    """The folders chosen on the screen. Only shares named in config.toml can be opened."""

    def __init__(self, cfg, env, pool, choices):
        self.cfg, self.env, self.pool, self.choices = cfg, env, pool, choices
        self.shares = []
        for path in cfg["samba"].get("folders", {}).values():
            share = self.samba(path).share()
            if share and share.lower() not in [s.lower() for s in self.shares]:
                self.shares.append(share)

    most = 8  # chosen folders; the oldest makes room

    def samba(self, path, label="", deep=True):
        return Samba(self.cfg, label, path, self.env.get("FRAME_SMB_USER", ""),
                     self.env.get("FRAME_SMB_PASSWORD", ""), deep=deep)

    def valid(self, path):
        """Return the tidy path, or '' when it is not on an allowed share."""
        parts = [p for p in path.split("/") if p]
        bad = any(p.strip(". ") == "" or set(p) & set('\\:*?"<>|') or min(p) < " " for p in parts)
        if bad or len(path) > 1000 or len(parts) < 2:
            return ""
        allowed = "//" + "/".join(parts[:2]).lower() in [s.lower() for s in self.shares]
        return "//" + "/".join(parts) if allowed else ""

    def browse(self, path):
        if not path:  # the start: where the pictures come from now
            on = [s.path() for s in self.pool.sources if s.kind == "samba" and s.on]
            path = (on or self.shares or [""])[0]
        path = self.valid(path)
        if not path:
            return {"path": "", "shares": self.shares, "folders": [], "photos": 0, "problem": ""}
        reply = {"path": path, "shares": self.shares, "folders": [], "photos": 0, "problem": ""}
        source = self.samba(path)
        try:
            reply["folders"], reply["photos"] = source.browse()
        except Exception as exc:
            logging.warning("browse: %s: %s", type(exc).__name__, exc)
            reply["problem"] = source.problem(exc)
        return reply

    def add(self, path, deep=True, on=True):
        """Make a chosen folder a group of pictures."""
        source = self.samba(path, path.rsplit("/", 1)[-1], deep)
        source.id, source.on = "chosen:" + path, on
        with self.pool.lock:
            self.pool.sources = [s for s in self.pool.sources if not s.gone] + [source]
        return source

    def take_away(self, id_):
        with self.pool.lock:
            for s in self.pool.sources:
                if s.id == id_:
                    s.on, s.gone = False, True
            self.pool.sources = [s for s in self.pool.sources if not s.gone]
        self.choices.folders = [f for f in self.choices.folders if "chosen:" + f["path"] != id_]

    def forget(self, id_):
        self.take_away(id_)
        if self.pool.store:
            self.pool.store.drop(id_)
        if self.pool.bookmarks:
            self.pool.bookmarks.drop(id_)

    def save(self):
        self.choices.off = {s.id for s in self.pool.sources if not s.on}
        self.choices.save()

    def choose(self, *paths, deep=True):
        paths = list(dict.fromkeys(paths))
        for s in self.pool.sources:  # show only these folders
            s.on = False
        for path in paths:
            self.take_away("chosen:" + path)
        while len(self.choices.folders) + len(paths) > self.most:
            self.forget("chosen:" + self.choices.folders[0]["path"])
        self.choices.view = "photos"
        for path in paths:
            self.choices.folders.append({"path": path, "deep": deep})
            self.add(path, deep).start()
        self.save()

    def remove(self, id_):
        if id_ not in ["chosen:" + f["path"] for f in self.choices.folders]:
            return False
        self.forget(id_)
        self.keep_one_on()
        return True

    def remove_all(self):
        """Take all chosen folders off the list; those in config.toml stay."""
        for f in list(self.choices.folders):
            self.forget("chosen:" + f["path"])
        self.keep_one_on()

    def keep_one_on(self):
        if self.pool.sources and not any(s.on for s in self.pool.sources):  # something must be on
            next((s for s in self.pool.sources if s.kind == "samba"), self.pool.sources[0]).on = True
        self.save()


class Browser:
    """Keeps the page on the screen. Chromium sometimes hangs on a white window,
    for example at boot, so it is restarted when the page stops reporting."""
    first_limits = (40, 60, 90, 120)  # seconds for the page to appear, per attempt
    silent_limit = 60                 # the page reports every 10 seconds

    def __init__(self, port, pool):
        self.port, self.pool, self.attempt = port, pool, 0
        self.start()

    def start(self):
        self.pool.beat = None
        self.started = time.monotonic()
        self.loaded = False
        self.process = start_browser(self.port)

    def stop(self):
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(8)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(8)

    def check(self):
        """Restart the browser if needed; return False when it was closed normally."""
        now, beat, code = time.monotonic(), self.pool.beat, self.process.poll()
        if beat and not self.loaded:
            self.loaded, self.attempt = True, 0
            logging.info("browser: page shown after %d s", beat - self.started)
        if code == 0 and self.loaded:
            return False
        if code is not None:
            why = f"stopped with code {code}"
        elif beat and now - beat > self.silent_limit:
            why = "the page stopped responding"
        elif not beat and now - self.started > self.first_limits[min(self.attempt, 3)]:
            why = "the page did not appear"
        else:
            return True
        logging.warning("browser: %s; starting it again", why)
        self.stop()
        if code is not None:
            time.sleep(min(30, 2 + 5 * self.attempt))  # do not spin if it cannot start
        self.attempt += 1
        self.start()
        return True


def main():
    ap = argparse.ArgumentParser(prog="frame")
    ap.add_argument("--config")
    ap.add_argument("--state", default=BASE / "data" / "state.json")
    ap.add_argument("--backlight", default="/sys/class/backlight")  # another folder for tests
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    logging.getLogger("smbprotocol").setLevel(logging.WARNING)
    cfg, env = load_config(args.config), load_env()

    choices = Choices(args.state, cfg["seconds_per_picture"], cfg["captions"])
    choices.view = "photos"  # the start is always with photos
    data = Path(args.state).resolve().parent
    bookmarks = Bookmarks(data / "bookmarks.json")
    store = Store(data / "stored.db", choices.store)
    Samba.bookmarks, Samba.dates = bookmarks, Dates(data / "dates.db")
    Samba.towns = Towns(BASE / "data" / "places.db")
    sources = [Internet(cfg, name, places) for name, places in cfg["internet"]["groups"].items()]
    sources += [Samba(cfg, name, path, env.get("FRAME_SMB_USER", ""), env.get("FRAME_SMB_PASSWORD", ""))
                for name, path in cfg["samba"].get("folders", {}).items()]
    Samba.order = choices.order
    family = None
    if token := env.get("FRAME_TELEGRAM_TOKEN"):
        family = Family(cfg, token, data / "family", lambda: choices.language,
                        lambda: not any(s.on for s in pool.sources if s is not family))
        sources.append(family)
    pool = Pool(sources, store, bookmarks)
    if family:
        family.dropped = lambda: pool.forget_family(family)
    folders = Folders(cfg, env, pool, choices)
    for f in choices.folders:
        if folders.valid(f["path"]):
            folders.add(f["path"], f["deep"])
    for s in pool.sources:
        s.on = s.id not in choices.off
    if not any(s.on for s in pool.sources):  # for example after a folder was removed
        for s in pool.sources:
            s.on = True
    weather = Weather(places(cfg.get("weather", {}).get("places", {})))
    if choices.place not in weather.spots:
        own = cfg.get("weather", {}).get("places", {})
        choices.place = next(iter(own), DEFAULT)
    stop, screen = threading.Event(), Screen(
        choices, args.backlight, lambda: weather.spots.get(choices.place))
    earth, remote = Earth(), Remote()
    if family:
        family.remote = remote.send
    again = threading.Event()  # start again after an update
    update = Update(BASE, VERSION, args.config and Path(args.config).resolve())
    update.restart = lambda: (again.set(), stop.set())
    galleries = Galleries(cfg, lambda: choices.place, weather.spots)
    maps = Maps(data / "maps", cfg["width"], cfg["height"])
    ships = Ships(weather.spots, cfg.get("ships", {}).get("areas", {}), maps, f"PhotoFrame/{VERSION} ({home_page(BASE) or 'digital picture frame'})")
    if not ships.valid(choices.sea):
        choices.sea = next(iter(ships.areas), TOWN)
    server = ThreadingHTTPServer(("127.0.0.1", cfg["port"]), make_handler(
        pool, cfg, choices, folders, weather, News(cfg.get("news", {})), galleries, earth, Sky(weather.spots),
        Planes(weather.spots, maps), ships, Games(pool, cfg), family, remote, update, screen, stop.set))
    server.daemon_threads = True
    for s in pool.sources:
        s.start()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    threading.Thread(target=galleries.prepare, daemon=True,
                     args=([n for n in galleries.names if n in cfg["screens"]], stop)).start()
    if "earth" in cfg["screens"]:
        threading.Thread(target=earth.run, args=(stop,), daemon=True).start()
    if family:
        threading.Thread(target=family.poll, args=(stop,), daemon=True).start()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())
    browser = None if args.no_browser else Browser(cfg["port"], pool)
    try:
        while not stop.wait(1):
            screen.tick()
            bookmarks.save()
            if browser and not browser.check():
                break
    finally:
        screen.set(choices.brightness)
        bookmarks.save(now=True)
        if browser:
            browser.stop()
    if again.is_set():
        os.execv(sys.executable, [sys.orig_argv[0], *sys.orig_argv[1:]])  # the same process, the new program


if __name__ == "__main__":
    main()
