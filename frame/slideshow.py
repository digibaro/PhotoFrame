"""Which photo comes next: new ones from the groups that are on, and older ones when nothing new comes in."""
import logging
import random
import threading
import time
from collections import deque

from .imaging import enlarge, show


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

    def picture(self, id_, width, height, fit):
        """The photo in the size of the screen; None when it was too long ago."""
        pic = self.find(id_)
        return show(pic["base"], width, height, fit) if pic else None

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
