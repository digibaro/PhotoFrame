"""The screens space, art and comics. What comes from the internet is not trusted:
texts are shortened and shown as plain text, pictures are decoded and made again."""
import hashlib
import json
import logging
import random
import re
import threading
import time
import urllib.parse
import xml.etree.ElementTree as ET
from collections import OrderedDict
from datetime import date, datetime, timedelta
from pathlib import Path

from .imaging import enlarge
from .iss import passes, satellite
from .memory import write_json
from .news import download, seconds
from .sources import clean

MOST = 25  # pictures in a list
DAYS = 14  # days of art to look back on
ISS = "https://celestrak.org/NORAD/elements/gp.php?CATNR=25544&FORMAT=json"
LAUNCHES = "https://ll.thespacedevs.com/2.3.0/launches/upcoming/?limit=6&hide_recent_previous=true&format=json"
RIJKS = "https://data.rijksmuseum.nl/search/collection?"
MET = "https://collectionapi.metmuseum.org/public/collection/"
QUOTE = "https://en.wikiquote.org/w/api.php?"
MASTERS = ("Rembrandt van Rijn", "Johannes Vermeer", "Frans Hals", "Jan Steen", "Vincent van Gogh",
           "Jacob van Ruisdael", "Pieter de Hooch", "Judith Leyster", "Hendrick Avercamp", "Aelbert Cuyp",
           "Rachel Ruysch", "George Hendrik Breitner",
           "Gerard ter Borch", "Pieter Saenredam", "Jan Willem Pieneman", "Jozef Israëls", "Melchior d'Hondecoeter")
DUTCH, ENGLISH = "300388256", "300388277"  # languages in the museum's word list


def web_json(url):
    return json.loads(download(url, 3_000_000, {"Accept": "application/ld+json, application/json"}))


def identify(url):
    return hashlib.sha256(url.encode()).hexdigest()[:16]


class Kept:
    """Something from the internet: what is known now, renewed in the background when it is old."""
    retry = 300  # seconds

    def __init__(self, what, load, fresh):
        self.what, self.load, self.fresh, self.lock = what, load, fresh, threading.Lock()
        self.value, self.key, self.next_try, self.busy, self.failed = None, None, 0.0, False, False

    def get(self, key=None):
        with self.lock:
            now = time.monotonic()
            if not self.busy and (now >= self.next_try or key != self.key):
                self.busy, self.key = True, key
                threading.Thread(target=self.renew, args=(key,), daemon=True).start()
            return self.value

    def renew(self, key):
        try:
            value = self.load() if key is None else self.load(key)
        except Exception as exc:
            logging.warning("%s: %s: %s", self.what, type(exc).__name__, exc)
            value = None
        with self.lock:
            self.busy, self.failed = False, value is None
            self.value = self.value if value is None else value
            self.next_try = time.monotonic() + (self.retry if value is None else self.fresh)


def feed_pictures(data, source, attached=False):
    """The pictures in an RSS or Atom feed. attached: rather the attached picture than the one in the text."""
    items = []
    for entry in ET.fromstring(data).iter():
        if tag_of(entry) not in ("item", "entry"):
            continue
        in_text, note = picture_in_text(entry)
        url = (attached_picture(entry) or in_text) if attached else (in_text or attached_picture(entry))
        if url:
            texts = {}
            for part in entry:
                texts.setdefault(tag_of(part), part.text or "")
            title = re.sub(r"(?i)^\(comic\)\s*", "", clean(texts.get("title", ""), 150))
            when = texts.get("pubDate") or texts.get("published") or texts.get("updated")
            items.append({"title": title, "note": note, "source": source, "url": url, "time": seconds(when),
                          "id": identify(url)})
        if len(items) >= MOST:
            break
    return items


def tag_of(element):
    """The name without the address of the standard it belongs to: {http://…}item becomes item."""
    return element.tag.rsplit("}", 1)[-1]


def picture_in_text(entry):
    """The first picture in the text of an entry, and the hint that comes with it (comics put a joke there)."""
    for part in entry:
        if tag_of(part) in ("encoded", "content", "description", "summary"):
            image = re.search(r"<img\b[^>]*>", part.text or "")
            address = image and re.search(r'\bsrc="(https?://[^"]+)"', image[0])
            if address:
                hint = re.search(r'\btitle="([^"]*)"', image[0])
                return clean(address[1], 1000), clean(hint[1], 400) if hint else ""
    return "", ""


def attached_picture(entry):
    for part in entry:
        if tag_of(part) == "enclosure" and (part.get("type") or "").startswith("image") and part.get("url"):
            return part.get("url")[:1000]
    return ""


class Feeds:
    def __init__(self, feeds, attached=False):
        self.attached = attached
        self.feeds = {clean(k, 40): str(v) for k, v in feeds.items()}
        self.found = {}

    def load(self):
        good = 0
        for name, url in self.feeds.items():
            try:
                self.found[name] = feed_pictures(download(url, 5_000_000), name, self.attached)
                good += 1
            except Exception as exc:  # the other feeds still count
                logging.warning("feed: %s: %s: %s", name, type(exc).__name__, exc)
        if self.feeds and not good:
            raise ValueError("no feed could be read")
        return sorted((i for items in self.found.values() for i in items), key=lambda i: -i["time"])[:2 * MOST]


def launches():
    found = []
    for r in web_json(LAUNCHES)["results"]:
        when = datetime.fromisoformat(r["net"])
        rocket, _, load = str(r["name"]).partition("|")
        pad = r.get("pad") or {}
        exact = (r.get("net_precision") or {}).get("name")
        found.append({"time": int(when.timestamp()), "rocket": clean(rocket, 60), "load": clean(load, 80),
                      "place": clean((pad.get("location") or {}).get("name", ""), 90),
                      "exact": "time" if exact in ("Second", "Minute", "Hour") else "day" if exact == "Day" else ""})
    return found


def orbit(path):
    """The orbit of the space station. Kept in a file: CelesTrak refuses to give the same data
    again soon, for example after a restart. An older orbit is still good for some days."""
    old = None
    try:
        old, age = json.loads(path.read_text()), time.time() - path.stat().st_mtime
        if 0 <= age < 12 * 3600:
            return old
    except (OSError, ValueError):
        pass
    try:
        new = web_json(ISS)[0]
        write_json(path, new)
        return new
    except Exception as exc:
        if not old:
            raise
        logging.warning("space station: keeping the old orbit: %s", exc)
        return old


def rijks(rng):
    painter = rng.choice(MASTERS)
    list_ = web_json(RIJKS + urllib.parse.urlencode({"type": "painting", "imageAvailable": "true", "creator": painter}))
    work = web_json(rng.choice(list_["orderedItems"])["id"])
    names = {}
    for n in work["identified_by"]:
        if n.get("type") == "Name" and isinstance(n.get("content"), str):
            for language in n.get("language", []):
                names.setdefault(language["id"].rsplit("/", 1)[-1], clean(n["content"], 150))
    other = next(iter(names.values()), "")
    timespan = work.get("produced_by", {}).get("timespan", {})
    dates = [n for n in timespan.get("identified_by", []) if isinstance(n.get("content"), str)]
    seen = web_json(work["shows"][0]["id"])
    file = web_json(seen["digitally_shown_by"][0]["id"])["access_point"][0]["id"]
    return {"title": names.get(ENGLISH, other), "title_nl": names.get(DUTCH, other), "artist": painter,
            "date": clean(dates[0]["content"], 40) if dates else "", "source": "Rijksmuseum",
            "url": file.replace("/full/max/", "/full/!1600,1600/")}


def met(rng):
    found = web_json(MET + "v1.1/search?" + urllib.parse.urlencode(
        {"isHighlight": "true", "hasImages": "true", "medium": "Paintings", "q": "painting"}))["objectIDs"]
    work = web_json(f"{MET}v1/objects/{int(rng.choice(found))}")
    if not work.get("isPublicDomain") or not work.get("primaryImageSmall"):
        raise ValueError("no free picture")
    title = clean(work["title"], 150)
    return {"title": title, "title_nl": title, "date": clean(work.get("objectDate", ""), 40),
            "artist": clean(work.get("artistDisplayName") or work.get("culture") or "", 80),
            "source": "The Met, New York", "url": work["primaryImageSmall"]}


def works(day, before=()):
    """One Dutch masterpiece and one work from the rest of the world, not one of those shown `before`."""
    found = []
    for museum in (rijks, met):
        rng = random.Random(f"{day} {museum.__name__}")
        for _ in range(12):
            try:
                work = museum(rng)
                work["id"] = identify(work["url"])
                if work["id"] not in before:
                    found.append(work)
                    break
            except (KeyError, IndexError, TypeError, ValueError) as exc:  # this one has no picture: take another
                logging.info("art: %s: %s", museum.__name__, exc)
            except OSError as exc:
                logging.warning("art: %s: %s", museum.__name__, exc)
                break
    return found


def quote(day):
    d = date.fromisoformat(day)
    page = f"Wikiquote:Quote of the day/{d:%B} {d.day}, {d.year}"
    text = web_json(QUOTE + urllib.parse.urlencode(
        {"action": "parse", "page": page, "prop": "text", "format": "json", "formatversion": 2}))["parse"]["text"]
    return read_quote(text)


def read_quote(text):
    text = clean(re.sub(r"(?s)<style.*?</style>", " ", text), 5000)
    found = re.search(r"“\s*(.+)\s*”\s*[—–~]\s*(.+?)\s*[—–~]?\s*$", text)
    if not found:
        raise ValueError("no quote found")
    words = re.sub(r"\s+([,.;:!?’])", r"\1", found[1]).strip()
    if len(words) > 420:
        words = words[:420].rsplit(" ", 1)[0] + " …"
    return {"text": words, "author": clean(found[2], 80)}


class Art:
    """The works and quotes of today and the days before, kept in a small file."""

    pause = 2  # seconds between days, so that the websites are not asked too much at once

    def __init__(self, path):
        self.path, self.days = path, {}
        try:
            saved = json.loads(path.read_text())
            self.days = {d: {"works": list(v["works"]), "quote": v["quote"]} for d, v in saved.items()}
        except FileNotFoundError:
            pass
        except (ValueError, KeyError, TypeError, AttributeError):
            logging.warning("ignored a damaged %s", path)

    def items(self):
        return [{**work, "day": day, "quote": found["quote"]}
                for day, found in sorted(self.days.items(), reverse=True) for work in found["works"]]

    def load(self, today):
        last, missed = date.fromisoformat(today), 0
        wanted = [(last - timedelta(days=n)).isoformat() for n in range(DAYS)]
        self.days = {d: v for d, v in self.days.items() if d in wanted}
        for day in wanted:  # today first
            had = self.days.get(day, {"works": [], "quote": None})
            if len(had["works"]) == 2 and had["quote"]:
                continue
            found, words = had["works"], had["quote"]
            if len(found) < 2:
                found = works(day, {w["id"] for d, v in self.days.items() if d != day for w in v["works"]}) or found
            try:
                words = words or quote(day)
            except Exception as exc:
                logging.warning("quote: %s: %s", type(exc).__name__, exc)
                missed += isinstance(exc, OSError)
            missed += len(found) < 2
            self.days = {**self.days, day: {"works": found, "quote": words}}
            write_json(self.path, self.days)
            if day == today and not found:
                raise ValueError("no museum could be reached")
            time.sleep(self.pause)
        if missed:
            raise ValueError(f"{missed} missing, trying again later")
        return True


class Galleries:
    names = ("space", "art", "comics")

    def __init__(self, cfg, place, spots):
        """`place` gives the name of the chosen town, `spots` knows where the towns are."""
        self.place, self.spots = place, spots
        space, comics = cfg.get("space", {}).get("feeds", {}), cfg.get("comics", {}).get("feeds", {})
        self.space_feeds = Kept("space pictures", Feeds(space, attached=True).load, 6 * 3600)
        self.comic_feeds = Kept("comics", Feeds(comics).load, 2 * 3600)
        self.launches = Kept("launches", launches, 3600)
        self.orbit = Kept("space station", lambda: orbit(Path(cfg["data"]) / "iss.json"), 12 * 3600)
        self.orbit.retry = 2 * 3600
        self.passes = Kept("space station", self.find_passes, 6 * 3600)
        self.art = Art(Path(cfg["data"]) / "art.json")
        self.works = Kept("art", self.art.load, 86400)
        self.pictures, self.loading = OrderedDict(), threading.Lock()

    def find_passes(self, place):
        return {"place": place, "passes": passes(satellite(self.orbit.value), self.spots[place], time.time())}

    def parts(self, name):
        return {"space": (self.space_feeds, self.launches, self.orbit, self.passes),
                "art": (self.works,), "comics": (self.comic_feeds,)}[name]

    def known(self, name):
        if name == "art":
            self.works.get(date.today().isoformat())
            return self.art.items()
        return (self.space_feeds if name == "space" else self.comic_feeds).get() or []

    def get(self, name):
        now, items = time.time(), self.known(name)
        answer = {"items": [{k: v for k, v in i.items() if k != "url"} for i in items]}
        if name == "space":
            answer["launch"] = next((x for x in self.launches.get() or [] if x["time"] > now), None)
            place = self.place()
            found = self.passes.get(place) if self.orbit.get() else None
            found = found if found and found["place"] == place else None
            answer["place"], answer["known"] = place, bool(found)
            answer["pass"] = next((p for p in found["passes"] if p["end"] > now), None) if found else None
        elif name == "comics":  # a new comic on the day it comes out, and otherwise another one every day
            is_new = not items or now - items[0]["time"] < 86400
            answer["today"] = 0 if is_new else date.today().toordinal() % len(items)
        parts = self.parts(name)
        return {**answer, "busy": any(p.busy for p in parts), "failed": parts[0].failed}

    def picture(self, id_):
        """A picture from one of the lists, or None."""
        lists = (self.space_feeds.value, self.art.items(), self.comic_feeds.value)
        item = next((i for items in lists for i in items or [] if id_ and i["id"] == id_), None)
        if not item:
            return None
        with self.loading:
            if id_ not in self.pictures:
                try:
                    self.pictures[id_] = enlarge(download(item["url"], 15_000_000), 1600, "white")
                except Exception as exc:
                    logging.warning("picture: %s: %s", type(exc).__name__, exc)
                    return None
                while len(self.pictures) > 16:
                    self.pictures.popitem(last=False)
            self.pictures.move_to_end(id_)
            return self.pictures[id_]

    def prepare(self, names, stop):
        """Get the first pictures ready, so that they are there at the first swipe."""
        wait = 45
        while not stop.wait(wait):
            wait = 1800
            for name in names:
                self.get(name)
            if stop.wait(20):
                return
            for name in names:
                answer = self.get(name)
                for item in answer["items"][:2] if name == "art" else answer["items"][answer.get("today", 0):][:1]:
                    self.picture(item["id"])
