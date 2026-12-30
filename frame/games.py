"""Photos for the games: a quiz, a sliding puzzle and memory. They are read ahead while the games are
on the screen, apart from the slideshow, so that a folder shown in order does not skip any."""
import logging
import random
import threading
import time
from collections import OrderedDict
from datetime import date

from .imaging import prepare, show

SIZES = {"photo": (800, 480, "auto"), "board": (600, 440, "fill"), "card": (180, 135, "fill")}
CITIES = [  # wrong answers for the quiz: Dutch name, English name, country
    ("Parijs", "Paris", "FR"), ("Rome", "Rome", "IT"), ("Barcelona", "Barcelona", "ES"), ("Londen", "London", "GB"),
    ("Berlijn", "Berlin", "DE"), ("Kopenhagen", "Copenhagen", "DK"), ("Wenen", "Vienna", "AT"),
    ("Lissabon", "Lisbon", "PT"), ("Amsterdam", "Amsterdam", "NL"), ("Maastricht", "Maastricht", "NL"),
    ("Groningen", "Groningen", "NL"), ("Brugge", "Bruges", "BE"),
]


class Games:
    stock_size, patience = 12, 60  # photos ready; seconds without a question before reading ahead stops

    def __init__(self, pool, cfg):
        self.pool, self.size = pool, (cfg["width"], cfg["height"])
        self.lock, self.stock, self.kept = threading.Lock(), [], OrderedDict()
        self.last, self.asked, self.busy, self.recent, self.towns, self.barren = 0, float("-inf"), False, [], [], 0

    # ---- reading ahead ----

    def wake(self):
        with self.lock:
            self.asked = time.monotonic()
            if self.busy or len(self.stock) >= self.stock_size:
                return
            self.busy = True
        threading.Thread(target=self.fill, daemon=True).start()

    def fill(self):
        failed = 0
        try:
            while len(self.stock) < self.stock_size and time.monotonic() - self.asked < self.patience and failed < 8:
                pic = self.take()
                if not pic:
                    failed += 1
                    time.sleep(0.5)
                    continue
                with self.lock:
                    self.recent = [*self.recent, (pic["group"], pic["key"])][-60:]
                    self.stock.append(pic)
                    town = (pic["info"].get("town"), pic["info"].get("country"))
                    if town[0] and town not in self.towns:
                        self.towns = [*self.towns, town][-30:]
        finally:
            self.busy = False

    def take(self):
        """One photo that was not used lately: own folders first, then what the internet groups have ready."""
        on = [s for s in self.pool.sources if s.on]
        folders = [s for s in on if s.kind == "samba" and any(files for files, *_ in list(s.tree.values()))]
        if folders:
            return self.read(random.choice(folders))
        for s in on:
            if s.kind == "internet" and not s.ready.empty():
                pic = s.ready.get()
                return {"group": s.id, **{k: pic[k] for k in ("key", "base", "info")}}
        with self.pool.lock:
            seen = [p for p in self.pool.shown if self.pool.active(p["group"])]
        fresh = [p for p in seen if (p["group"], p.get("key")) not in self.recent]
        if fresh:
            pic = random.choice(fresh)
            return {"group": pic["group"], "key": pic.get("key"), "base": pic["base"], "info": pic["info"]}
        return None

    def read(self, source):
        paths = [f"{folder}\\{name}" for folder, (files, *_) in list(source.tree.items()) for name in files]
        fresh = [p for p in random.sample(paths, min(len(paths), 80)) if (source.id, p) not in self.recent]
        if not fresh:
            return None
        try:
            base, details = prepare(source.original(fresh[0]), *self.size)
        except Exception as exc:  # unreadable, or the share is away
            logging.info("games: %s", type(exc).__name__)
            return None
        info = source.describe({"folder": fresh[0].split("\\")[-2][:60]}, details, fresh[0])
        return {"group": source.id, "key": fresh[0], "base": base, "info": info}

    # ---- the games ----

    def keep(self, pic):
        self.last += 1
        self.kept[self.last] = pic["base"]
        while len(self.kept) > 40:
            self.kept.popitem(last=False)
        return {"id": self.last, "info": pic["info"]}

    def picture(self, id_, size):
        with self.lock:
            base = self.kept.get(id_)
        return show(base, *SIZES[size]) if base and size in SIZES else None

    def get(self, kind, value, language="nl"):
        self.wake()
        reply = {"quiz": self.quiz, "puzzle": self.puzzle, "memory": self.memory}[kind](value, language)
        self.wake()
        return reply

    def waiting(self, wanted):
        return {"ready": False, "have": min(len(self.stock), wanted), "wanted": wanted, "failed": not self.busy}

    def puzzle(self, current, _):
        """The photo on the screen, or another one."""
        pic = self.pool.find(current)
        with self.lock:
            if not pic and self.stock:
                pic = self.stock.pop(0)
            return {"ready": True, "photo": self.keep(pic)} if pic else self.waiting(1)

    def memory(self, pairs, _):
        pairs = min(10, max(2, pairs))
        with self.lock:
            if len(self.stock) < pairs:
                return self.waiting(pairs)
            chosen, self.stock = self.stock[:pairs], self.stock[pairs:]
            return {"ready": True, "photos": [self.keep(p) for p in chosen]}

    def quiz(self, _, language):
        with self.lock:
            for pic in self.stock:
                if question := self.question(pic["info"], language):
                    self.stock.remove(pic)
                    self.barren = 0
                    return {"ready": True, "photo": self.keep(pic), **question}
            full = len(self.stock) >= self.stock_size
            if full:  # no date or place in any of these: try others
                self.stock.clear()
                self.barren += 1
            return {**self.waiting(1), "have": 0, "failed": self.barren >= 3 or not full and not self.busy}

    def question(self, info, language):
        """About the year or the place, with four answers; None when the photo has neither."""
        kinds = (["year"] if info.get("taken") else []) + (["place"] if info.get("town") else [])
        if not kinds:
            return None
        return self.ask_year(info) if random.choice(kinds) == "year" else self.ask_place(info, language)

    def ask_year(self, info):
        year, now = int(info["taken"][:4]), date.today().year
        if not 1826 <= year <= now:
            return None
        near = [y for y in range(year - 6, min(now, year + 6) + 1) if y != year]
        options = sorted([year, *random.sample(near, 3)])
        return {"ask": "year", "options": [{"text": str(y)} for y in options], "answer": options.index(year)}

    def ask_place(self, info, language):
        """The wrong answers are towns of other photos first, and then well-known cities."""
        right = (info["town"], info.get("country", ""))
        own = [t for t in self.towns if t[0] != right[0]]
        far = [(c[0 if language == "nl" else 1], c[2]) for c in CITIES if right[0] not in c]
        wrong = random.sample(own, min(3, len(own)))
        wrong += random.sample([c for c in far if c[0] not in [w[0] for w in wrong]], 3 - len(wrong))
        options = random.sample([right, *wrong], 4)
        return {"ask": "place", "options": [{"text": town, "country": country} for town, country in options],
                "answer": options.index(right)}
