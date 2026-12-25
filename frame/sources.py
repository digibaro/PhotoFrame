"""Picture sources. Each runs in its own thread, so one that hangs or fails
does not stop the other."""
import html
import json
import logging
import queue
import random
import re
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import smbclient

from .imaging import date_from_name, header_date, prepare

log = logging.getLogger("frame")
MAX_BYTES = 80_000_000
ORDERS = {"shuffle": "Shuffle", "alphabetical": "Alphabetical", "share": "As on the share",
          "date": "By date taken"}
HIDDEN = (".", "@", "#", "$")  # system folders and files on many servers
EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif", ".gif", ".bmp", ".tif", ".tiff")
USER_AGENT = "PhotoFrame/0.1"


def clean(text, limit=120):
    text = html.unescape(re.sub(r"<[^>]*>", " ", str(text)))
    return " ".join(text.split())[:limit]


def natural(name):
    """Sort key: ignores capitals and accents, and puts IMG_2 before IMG_10."""
    plain = unicodedata.normalize("NFKD", name.casefold())
    plain = "".join(c for c in plain if not unicodedata.combining(c))
    return [(0, int(p), "") if p.isdecimal() else (1, 0, p)
            for p in re.split(r"(\d+)", plain) if p], name


def changed(entry):
    """When the file was changed, in seconds."""
    try:
        return int(entry.smb_info.last_write_time.timestamp())
    except (AttributeError, ValueError, OverflowError, OSError):
        return 0


class Busy(Exception):
    """Wikimedia asked us to wait."""


class Source(threading.Thread):
    """One group of pictures that can be switched on and off on the screen."""
    kind = ""
    retry_seconds = 30
    turn = 0  # goes up when prepared pictures are no longer wanted

    def __init__(self, cfg, label, on=True):
        super().__init__(daemon=True)
        self.cfg, self.label, self.on = cfg, label, on
        self.id = f"{self.kind}:{label}"
        self.gone = False
        self.ready = queue.Queue(maxsize=3)
        self.status = "starting"

    def fetch(self):
        """Return (picture bytes, information for the caption, a key for this picture)."""
        raise NotImplementedError

    def original(self, key):
        """The bytes of one picture again, in more detail when there is more."""
        raise NotImplementedError

    def describe(self, info, details, key):
        return info

    def problem(self, exc):
        return "not reachable"

    def run(self):
        bad = failed = 0
        while not self.gone:
            if not self.on or self.ready.full():
                time.sleep(0.5)
                continue
            turn = self.turn
            try:
                data, info, key = self.fetch()
            except Exception as exc:
                self.status = self.problem(exc)
                log.warning("%s: %s: %s", self.id, type(exc).__name__, exc)
                failed += 1  # retry soon at first: at boot the network may still be starting
                time.sleep(min(self.retry_seconds, 5 * failed))
                continue
            failed = 0
            try:
                base, details = prepare(data, self.cfg["width"], self.cfg["height"])
            except Exception as exc:  # broken picture: skip it
                log.warning("%s: skipped a picture: %s", self.id, exc)
                bad += 1
                if bad >= 10:
                    self.status = "no readable pictures"
                    time.sleep(self.retry_seconds)
                continue
            bad = 0
            self.status = "ok"
            self.ready.put({"base": base, "info": self.describe(info, details, key), "key": key,
                            "group": self.id, "turn": turn, "order": getattr(self, "order", "")})


class Internet(Source):
    kind = "internet"
    api = "https://commons.wikimedia.org/w/api.php"
    # Be polite to Wikimedia: all groups share one queue with pauses in between.
    pace, not_before = threading.Lock(), 0.0

    def __init__(self, cfg, label, places, on=True):
        super().__init__(cfg, label, on)
        self.places, self.titles, self.loaded = places, [], 0.0

    def get(self, url, pause=1.0):
        with Internet.pace:
            wait = Internet.not_before - time.monotonic()
            if wait > 10:
                raise Busy
            time.sleep(max(0, wait))
            try:
                req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(req, timeout=15) as r:
                    data = r.read(MAX_BYTES + 1)
            except urllib.error.HTTPError as exc:
                if exc.code != 429:
                    raise
                after = exc.headers.get("Retry-After", "")
                pause = min(3600, max(15, int(after) if after.isdigit() else 60))
                log.warning("Wikimedia asks to wait %d s", pause)
                raise Busy from exc
            finally:
                Internet.not_before = time.monotonic() + pause
        if len(data) > MAX_BYTES:
            raise ValueError("file too large")
        return data

    def query(self, **params):
        """Yield the result pages; at most 8 per question."""
        params.update(action="query", format="json", formatversion=2)
        more = {}
        for _ in range(8):
            url = self.api + "?" + urllib.parse.urlencode(params | more)
            for attempt in range(30):  # when asked to wait, continue here afterwards
                try:
                    r = json.loads(self.get(url, pause=1.5))
                    break
                except Busy:
                    self.status = "busy, waiting"
                    if attempt == 29:
                        raise
                    time.sleep(5)
            yield r.get("query", {})
            more = r.get("continue")
            if not more:
                return

    def load_titles(self):
        cache = Path(self.cfg["data"]) / "lists" / (urllib.parse.quote(self.label, safe="") + ".json")
        try:
            saved = json.loads(cache.read_text())
            fresh = 0 <= time.time() - saved["time"] < 7 * 86400
            if saved["places"] == self.places and (fresh or not self.loaded):
                self.titles = saved["titles"]
                random.shuffle(self.titles)
                # an old list is good enough to start with; renew it in an hour
                self.loaded = time.monotonic() - (0 if fresh else 82800)
                return
        except (OSError, ValueError, KeyError, TypeError):
            pass
        titles, galleries = set(), []
        for place in self.places:
            if place.startswith("Category:"):
                for r in self.query(list="categorymembers", cmtitle=place, cmtype="file", cmlimit=500):
                    titles.update(m["title"] for m in r.get("categorymembers", []))
            elif place.endswith("/*"):  # a gallery page and all pages below it
                name = place[:-2].removeprefix("Commons:")
                galleries.append("Commons:" + name)
                for r in self.query(list="allpages", apnamespace=4, apprefix=name + "/", aplimit=500):
                    galleries += [p["title"] for p in r.get("allpages", [])]
            else:
                galleries.append(place)
        for i in range(0, len(galleries), 50):
            for r in self.query(titles="|".join(galleries[i:i + 50]), prop="images", imlimit=500):
                for page in r.get("pages", []):
                    titles.update(m["title"] for m in page.get("images", []))
        self.titles = [t for t in titles if t.lower().endswith(EXTENSIONS)]
        random.shuffle(self.titles)
        self.loaded = time.monotonic()
        if not self.titles:
            raise LookupError("no pictures found")
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps({"time": time.time(), "places": self.places, "titles": self.titles}))
        log.info("%s: %d pictures", self.id, len(self.titles))

    def fetch(self):
        if not self.titles or time.monotonic() - self.loaded > 86400:
            try:
                self.load_titles()
            except Exception:
                if not self.titles:
                    raise
                self.loaded += 3600  # keep the old list and try again later
        page = next(self.query(titles=self.titles[-1], prop="imageinfo",
                               iiprop="url|size|extmetadata", iiurlwidth=1280,
                               iiextmetadatafilter="Artist|LicenseShortName"))["pages"][0]
        info = page.get("imageinfo", [{}])[0]
        if info.get("width", 0) < 800:  # an icon, or removed
            self.titles.pop()
            return b"", {}, ""
        data = self.get(info["thumburl"], pause=2.5)
        self.titles.pop()
        meta = info.get("extmetadata", {})
        title = page["title"].removeprefix("File:").rsplit(".", 1)[0]
        parts = [clean(title, 70)] + [clean(meta[k]["value"], 50)
                                      for k in ("Artist", "LicenseShortName") if k in meta]
        return data, {"caption": " · ".join(p for p in parts if p)}, page["title"]

    def original(self, key):
        page = next(self.query(titles=key, prop="imageinfo", iiprop="url", iiurlwidth=3840))["pages"][0]
        return self.get(page["imageinfo"][0]["thumburl"])

    def problem(self, exc):
        if isinstance(exc, Busy):
            return "busy, waiting"
        return "no pictures found" if isinstance(exc, LookupError) else "not reachable"


class Samba(Source):
    kind = "samba"
    login = threading.Lock()
    order = "shuffle"  # one of ORDERS, for all share folders
    bookmarks = dates = towns = None  # set by main()
    # All folders share one connection, and the server allows it only so many requests
    # at a time. So: few photos at once, each in small parts.
    lane, part = threading.BoundedSemaphore(2), 1_000_000
    reading = threading.Lock()  # one folder at a time reads its dates

    def __init__(self, cfg, label, path, user="", password="", on=True, deep=True):
        super().__init__(cfg, label, on)
        self.deep = deep  # with subfolders
        self.user, self.password = user, password
        parts = [p for p in path.replace("\\", "/").split("/") if p]
        self.server = parts[0] if parts else ""
        self.root = "\\\\" + "\\".join(parts) if len(parts) > 1 else ""
        self.port = cfg["samba"]["port"]
        self.tree, self.version = {}, 0  # folder: (files, subfolders, when changed), as the share lists them
        self.cached, self.files = None, []
        self.deck, self.scanned, self.scanning = [], 0.0, False
        self.last, self.place, self.place_turn, self.bridge = None, 0, -1, None
        self.taken, self.progress, self.dated = None, "", 0.0
        if not user:  # guest sessions have no key to sign with
            smbclient.ClientConfig(require_secure_negotiate=False)

    def connect(self):
        guest = not self.user
        with Samba.login:
            smbclient.register_session(
                self.server, username=self.user or "guest", password=self.password,
                port=self.port, connection_timeout=10, require_signing=not guest)

    def share(self):
        """The share this folder is on, as //server/share."""
        return "/".join(["/", *self.root.strip("\\").split("\\")[:2]]) if self.root else ""

    def path(self):
        return self.root.replace("\\", "/")

    def browse(self):
        """The subfolders of this folder, and how many pictures are in it."""
        self.connect()
        folders, photos = [], 0
        for e in smbclient.scandir(self.root, port=self.port):
            if e.name.startswith(HIDDEN) or e.is_symlink():
                continue
            if e.is_dir():
                folders.append(e.name)
            elif e.name.lower().endswith(EXTENSIONS):
                photos += 1
        return sorted(folders, key=natural), photos

    @classmethod
    def set_order(cls, order, sources):
        cls.order = order
        cls.turn += 1
        for s in sources:  # drop the pictures prepared in the old order
            while s.kind == cls.kind and not s.ready.empty():
                try:
                    s.ready.get_nowait()
                except queue.Empty:
                    break

    def scan(self):
        """List the pictures; runs in the background as shares can be large."""
        first, tree, todo, count = not self.tree, {}, [self.root], 0
        try:
            while todo and count < 100_000:
                folder = todo.pop()
                files, subs, times = [], [], []
                try:
                    for e in smbclient.scandir(folder, port=self.port):
                        if e.name.startswith(HIDDEN) or e.is_symlink():
                            continue
                        if e.is_dir():
                            if self.deep:
                                subs.append(e.name)
                        elif e.name.lower().endswith(EXTENSIONS):
                            files.append(e.name)
                            times.append(changed(e))
                except OSError:
                    if folder == self.root:
                        raise
                    files, subs, times = [], [], []  # no access to this subfolder
                tree[folder] = (files, subs, times)
                count += len(files)
                visit = sorted(subs, key=natural) if self.order == "alphabetical" else subs
                todo += [f"{folder}\\{s}" for s in reversed(visit)]
                if first:  # usable before the scan is complete
                    self.tree = tree
                    self.version += 1
            for folder in todo:
                tree[folder] = ([], [], [])
            self.tree, self.scanned = tree, time.monotonic()
            self.version += 1
            if first:
                self.deck = []  # shuffle again, now with everything
        except Exception as exc:
            self.scan_error = exc
        finally:
            self.scanning = False

    def listing(self):
        """All pictures in the chosen order: first those in a folder itself, then
        its subfolders. During the first scan an ordered list ends at the first
        folder that is not read yet, so that nothing is shown out of order."""
        now = (self.order, self.version)
        if now != self.cached:
            order, tree, files, times, todo = now[0], self.tree, [], [], [self.root]
            if order == "date" and not self.scanned:
                return []  # needs all of them
            while todo:
                folder = todo.pop()
                if folder not in tree:
                    if order == "shuffle":
                        continue
                    break
                names, subs, when = tree[folder]
                if order == "alphabetical":
                    names, subs = sorted(names, key=natural), sorted(subs, key=natural)
                files += [f"{folder}\\{n}" for n in names]
                times += when
                todo += [f"{folder}\\{s}" for s in reversed(subs)]
            if order == "date":
                files = self.by_date(files, times)
            self.files, self.cached = files, now
        return self.files

    def by_date(self, files, times):
        """Oldest first. Without a date in the photo: the date in its name, or of the file."""
        if self.taken is None:
            self.taken = self.dates.load(self.root)
        keys = {}
        for path, when in zip(files, times):
            name = path.rsplit("\\", 1)[1]
            known = self.taken.get(path, (0, ""))[1]
            keys[path] = (known or date_from_name(name)
                          or time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(when)), natural(name))
        return sorted(files, key=keys.get)

    def read_dates(self):
        """Read the dates that are not known yet; runs in the background. When it is
        interrupted, it continues later with what is left."""
        with Samba.reading:
            todo = [(f"{folder}\\{name}", when) for folder, (names, _, times) in self.tree.items()
                    for name, when in zip(names, times)]
            if self.taken is None:
                self.taken = self.dates.load(self.root)
            todo = [(p, w) for p, w in todo if self.taken.get(p, (None,))[0] != w]
            if not todo:
                return
            log.info("%s: reading the dates of %d photos", self.id, len(todo))
            rows, saved, failed = [], time.monotonic(), 0
            for n, (path, when) in enumerate(todo):
                if self.gone or not self.on or self.order != "date":
                    break
                self.progress = f"{n}/{len(todo)}"
                try:
                    rows.append((path, when, self.read_date(path)))
                    failed = 0
                except Exception:  # share away or file removed: try again after the next scan
                    failed += 1
                    if failed >= 5:
                        break
                    continue
                if len(rows) >= 500 or time.monotonic() - saved > 60:
                    self.dates.save(rows)
                    self.taken.update({p: (w, d) for p, w, d in rows})
                    rows, saved = [], time.monotonic()
            self.dates.save(rows)
            self.taken.update({p: (w, d) for p, w, d in rows})
            self.progress = ""
            self.version += 1  # sort again
            log.info("%s: dates read", self.id)

    def read_date(self, path):
        """The first part of the file is enough, except for iPhone's HEIC."""
        whole = path.lower().endswith((".heic", ".heif"))
        with smbclient.open_file(path, mode="rb", port=self.port, share_access="r", buffering=0) as f:
            data = f.read(131072)
            while whole and len(data) < 40_000_000 and (more := f.read(1_000_000)):
                data += more
        try:
            return header_date(data)
        except Exception:  # damaged, or no details in the first part
            return ""

    def choose(self):
        """Return the next picture's path, or None when there is none (yet)."""
        files, turn = self.listing(), self.turn
        if self.order == "shuffle":  # every picture once before any repeats
            if not files:
                return None
            deck = self.deck or random.sample(files, len(files))
            path = deck.pop()
            self.deck = deck
            return path
        if self.place_turn != turn:  # just started or another order: continue where it was
            self.last = self.bookmarks and self.bookmarks.get(self.id, self.order)
            self.place, self.place_turn, self.bridge = 0, turn, None
        if self.last in files:
            place = files.index(self.last) + 1
        elif self.last and not self.scanned:  # not found yet: go on in its own folder meanwhile
            if self.order == "date":
                return None
            if self.bridge is None:
                self.bridge = self.after(self.last)
            if not self.bridge:
                return None
            self.last = self.bridge.pop(0)
            return self.last
        elif not files:
            return None
        elif self.last and self.order == "alphabetical":  # that file is gone: take the one after it
            folder, name = self.last.rsplit("\\", 1)
            later = [n for n in self.tree.get(folder, ([],))[0] if natural(n) > natural(name)]
            place = files.index(f"{folder}\\{min(later, key=natural)}") if later else self.place
        else:
            place = self.place
        if place >= len(files):
            if self.scanning and not self.scanned:
                return None
            place = 0
        self.last, self.place = files[place], place
        return self.last

    def after(self, path):
        """The pictures that follow this one in its own folder."""
        folder, name = path.rsplit("\\", 1)
        if not (folder + "\\").startswith(self.root + "\\"):
            return []
        try:
            names = [e.name for e in smbclient.scandir(folder, port=self.port)
                     if not e.name.startswith(HIDDEN) and e.name.lower().endswith(EXTENSIONS) and not e.is_dir()]
        except OSError:
            return []
        if self.order == "alphabetical":
            names.sort(key=natural)
            names = [n for n in names if natural(n) > natural(name)]
        else:
            names = names[names.index(name) + 1:] if name in names else []
        return [f"{folder}\\{n}" for n in names]

    def read(self, path):
        data = bytearray()
        with Samba.lane, smbclient.open_file(path, mode="rb", port=self.port, share_access="r", buffering=0) as f:
            while len(data) <= MAX_BYTES and (more := f.read(self.part)):
                data += more
        return bytes(data)

    def original(self, key):
        self.connect()
        return self.read(key)

    def fetch(self):
        if not self.root:
            raise LookupError("not set up")
        self.connect()
        age = time.monotonic() - self.scanned
        if not self.scanning and (not self.scanned or age > self.cfg["samba"]["rescan_minutes"] * 60):
            self.scanning, self.scan_error = True, None
            threading.Thread(target=self.scan, daemon=True).start()
        if self.order == "date" and self.scanned and not self.scanning and self.dated != self.scanned:
            self.dated = self.scanned
            threading.Thread(target=self.read_dates, daemon=True).start()
        while not (path := self.choose()):
            if not self.scanning and not (path := self.choose()):
                raise self.scan_error or LookupError("no pictures found")
            if path:
                break
            time.sleep(0.2)
        try:
            data = self.read(path)
        except FileNotFoundError:
            data = b""  # deleted since the last scan
        if len(data) > MAX_BYTES:
            data = b""  # skipped as unreadable
        folder = clean(path.split("\\")[-2], 60)
        return data, {"folder": folder if self.label in folder else f"{self.label} · {folder}"}, path

    def describe(self, info, details, key):
        town, country = self.towns.nearest(details["spot"]) if self.towns else ("", "")
        return {**info, "taken": details["taken"][:10] or date_from_name(key.rsplit("\\", 1)[1]),
                "town": town, "country": country, "text": details["text"]}

    def problem(self, exc):
        if isinstance(exc, LookupError):
            return str(exc.args[0])
        text = f"{type(exc).__name__} {exc}".lower()
        if "logon" in text or "access_denied" in text or "access is denied" in text:
            return "login refused"
        if "bad_network_name" in text or "not_found" in text or "no_such_file" in text or "no such file" in text:
            return "folder not found"
        if "credits are available" not in text:  # that is only a busy moment; others still use the connection
            smbclient.reset_connection_cache(fail_on_error=False)
        return "not reachable"
