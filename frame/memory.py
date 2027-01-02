"""What PhotoFrame keeps on the SD card: choices, the place in each folder,
the dates of photos, and a number of photos for when the share is away."""
import json
import logging
import random
import sqlite3
import threading
import time
from collections import deque
from pathlib import Path

from .imaging import FITS
from .sources import ORDERS

DELAYS = (5, 10, 15, 30, 60, 120, 300, 600)  # seconds, offered on the screen
STORES = (0, 100, 300, 1000)                 # photos to keep on the Pi
OPTIONS = {  # name: allowed values, the first one is the default
    "language": ("nl", "en"),
    "view": ("photos", "clock", "radio", "tv", "space", "sky", "earth", "planes", "ships", "comics", "art", "games",
             "news", "status"),
    "order": tuple(ORDERS),
    "fit": FITS,
    "transition": ("fade", "slide", "zoom", "none"),
    "captions": ("on", "off"),
    "overlay": ("off", "on"),          # the clock over the photos
    "overlay_weather": ("off", "on"),
    "night": ("off", "dim", "dark"),
    "sun": ("off", "on"),              # the brightness follows the sun
}
NUMBERS = {  # name: lowest, highest, step, default
    "volume": (0, 100, 5, 50),         # percent, of radio and TV
    "brightness": (10, 100, 10, 100),  # percent
    "evening": (10, 100, 10, 40),
    "dim_level": (2, 50, 2, 4),
    "night_from": (0, 1410, 30, 1380),  # minutes after midnight
    "night_to": (0, 1410, 30, 420),
}


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value))
    tmp.replace(path)


class Choices:
    """What was chosen on the screen; written only when it changes."""

    def __init__(self, path, seconds=30, captions=True):
        self.path = Path(path)
        self.seconds, self.off, self.place, self.store, self.sea = seconds, set(), "", 300, ""
        self.folders = []  # [{"path": "//server/share/folder", "deep": True}]
        for name, allowed in OPTIONS.items():
            setattr(self, name, allowed[0])
        for name, limits in NUMBERS.items():
            setattr(self, name, limits[3])
        self.captions = "on" if captions else "off"
        try:
            saved = json.loads(self.path.read_text())
            if not isinstance(saved, dict):
                raise ValueError
        except FileNotFoundError:
            return
        except ValueError:
            logging.warning("ignored a damaged %s", self.path)
            return
        for name in OPTIONS | NUMBERS:
            if self.allowed(name, saved.get(name)):
                setattr(self, name, saved[name])
        if isinstance(saved.get("seconds"), int):
            self.seconds = max(5, saved["seconds"])
        if saved.get("store") in STORES:
            self.store = saved["store"]
        if isinstance(saved.get("off"), list):
            self.off = {str(x) for x in saved["off"]}
        self.place, self.sea = str(saved.get("place", "")), str(saved.get("sea", ""))
        old = [{"path": saved["folder"]}] if saved.get("folder") else []  # from an earlier version
        for f in saved.get("folders", old):
            if isinstance(f, dict) and isinstance(f.get("path"), str):
                self.folders.append({"path": f["path"], "deep": f.get("deep", True) is not False})

    @staticmethod
    def allowed(name, value):
        if name in OPTIONS:
            return value in OPTIONS[name]
        low, high, step, _ = NUMBERS[name]
        return type(value) is int and low <= value <= high and value % step == 0

    def save(self):
        names = ("seconds", "place", "sea", "store", "folders", *OPTIONS, *NUMBERS)
        write_json(self.path, {"off": sorted(self.off)} | {n: getattr(self, n) for n in names})


class Bookmarks:
    """The photo last shown per folder and order. Written at most once a minute."""

    def __init__(self, path):
        self.path, self.lock, self.changed, self.written = Path(path), threading.Lock(), False, 0.0
        try:
            saved = json.loads(self.path.read_text())
            self.marks = {str(k): {str(o): str(p) for o, p in v.items()} for k, v in saved.items()}
        except (OSError, ValueError, AttributeError):
            self.marks = {}

    def get(self, group, order):
        return self.marks.get(group, {}).get(order)

    def set(self, group, order, path):
        with self.lock:
            self.marks.setdefault(group, {})[order] = path
            self.changed = True

    def drop(self, group, order=None):
        with self.lock:
            if order is None:
                self.marks.pop(group, None)
            else:
                self.marks.get(group, {}).pop(order, None)
            self.changed = True

    def save(self, now=False):
        if self.changed and (now or time.monotonic() - self.written > 60):
            with self.lock:
                write_json(self.path, self.marks)
                self.changed, self.written = False, time.monotonic()


class Database:
    table = ""

    def __init__(self, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=NORMAL")
        self.db.execute(self.table)
        self.db.commit()


class Dates(Database):
    """The date taken per file, so that each photo has to be read only once."""
    table = "CREATE TABLE IF NOT EXISTS dates (path TEXT PRIMARY KEY, changed INTEGER, taken TEXT) WITHOUT ROWID"

    def load(self, root):
        with self.lock:
            rows = self.db.execute("SELECT path, changed, taken FROM dates WHERE path > ? AND path < ?",
                                   (root + "\\", root + "]")).fetchall()  # "]" comes right after "\"
        return {path: (changed, taken) for path, changed, taken in rows}

    def save(self, rows):
        with self.lock, self.db:
            self.db.executemany("INSERT OR REPLACE INTO dates VALUES (?,?,?)", rows)


class Store(Database):
    """Photos kept on the Pi. Once full, one is replaced every 10 minutes at most,
    to protect the SD card."""
    table = """CREATE TABLE IF NOT EXISTS photos (id INTEGER PRIMARY KEY, key TEXT UNIQUE,
               grp TEXT, info TEXT, base BLOB)"""
    pause = 600

    def __init__(self, path, limit):
        super().__init__(path)
        self.replaced, self.recent = float("-inf"), deque(maxlen=50)
        self.set_limit(limit)

    def count(self):
        with self.lock:
            return self.db.execute("SELECT count(*) FROM photos").fetchone()[0]

    def set_limit(self, limit):
        self.limit = limit
        extra = self.count() - limit
        if extra > 0:
            with self.lock:
                with self.db:
                    self.db.execute("DELETE FROM photos WHERE id IN (SELECT id FROM photos ORDER BY id LIMIT ?)",
                                    (extra,))
                self.db.execute("VACUUM")
        self.wipe()

    def wipe(self):
        """Deleted photos must also leave the file itself, not only the table."""
        with self.lock:
            self.db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()

    def add(self, pic):
        if not self.limit:
            return
        full = self.count() >= self.limit
        if full and time.monotonic() - self.replaced < self.pause:
            return
        with self.lock, self.db:
            new = self.db.execute("INSERT OR IGNORE INTO photos (key, grp, info, base) VALUES (?,?,?,?)",
                                  (f"{pic['group']}|{pic['key']}", pic["group"], json.dumps(pic["info"]), pic["base"]))
            if full and new.rowcount == 1:
                self.db.execute("DELETE FROM photos WHERE id = (SELECT min(id) FROM photos)")
                self.replaced = time.monotonic()

    def pick(self, groups):
        """A random photo of these groups, not one of the last few."""
        with self.lock:
            marks = ",".join("?" * len(groups))
            ids = [r[0] for r in self.db.execute(f"SELECT id FROM photos WHERE grp IN ({marks})", groups)]
            if not ids:
                return None
            tired = list(self.recent)[-(len(ids) // 2):] if len(ids) > 1 else []
            chosen = random.choice([i for i in ids if i not in tired])
            self.recent.append(chosen)
            grp, info, base = self.db.execute("SELECT grp, info, base FROM photos WHERE id=?", (chosen,)).fetchone()
        return {"group": grp, "info": {**json.loads(info), "offline": True}, "base": base}

    def drop(self, group):
        with self.lock, self.db:
            self.db.execute("DELETE FROM photos WHERE grp=?", (group,))
        self.wipe()
