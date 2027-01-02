"""Headlines from the RSS or Atom feeds in config.toml, fetched only while the
news is on the screen. What a feed contains is not trusted: texts are shortened
and shown as plain text, pictures are decoded and made again."""
import hashlib
import ipaddress
import logging
import socket
import threading
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections import OrderedDict
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

from .imaging import enlarge
from .sources import clean

MOST = 40  # headlines on the screen


def public(url):
    """Refuse addresses in the home network: a feed must not make the Pi open those."""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("not a web address")
    for found in socket.getaddrinfo(parts.hostname, parts.port or 443, type=socket.SOCK_STREAM):
        if not ipaddress.ip_address(found[4][0].split("%")[0]).is_global:
            raise ValueError("not a public address")


class Redirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        public(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download(url, most, headers={}):
    return download_from(url, most, headers)[0]


def download_from(url, most, headers={}):
    """(what is there, the address it came from in the end)"""
    public(url)
    req = urllib.request.Request(url, headers={"User-Agent": "PhotoFrame/0.1", **headers})
    with urllib.request.build_opener(Redirects).open(req, timeout=15) as r:
        data, address = r.read(most + 1), r.geturl()
    if len(data) > most:
        raise ValueError("too large")
    return data, address


def seconds(text):
    """The time of an item, in seconds like time.time(); 0 when unknown."""
    text = (text or "").strip()
    for read in (parsedate_to_datetime, datetime.fromisoformat):
        try:
            when = read(text)
            return int((when if when.tzinfo else when.replace(tzinfo=timezone.utc)).timestamp())
        except (ValueError, TypeError, OverflowError):
            pass
    return 0


def parse(data, source):
    items = []
    for e in ET.fromstring(data).iter():
        if e.tag.rsplit("}", 1)[-1] not in ("item", "entry"):
            continue
        found, picture = {}, ""
        for k in e:
            tag = k.tag.rsplit("}", 1)[-1]
            found.setdefault(tag, k.text)
            url = k.get("url") or (k.get("href") if k.get("rel") == "enclosure" else "")
            kind = k.get("type") or k.get("medium") or ("image" if tag == "thumbnail" else "")
            if url and not picture and kind.startswith("image"):
                picture = url[:1000]
        title = clean(found.get("title") or "", 200)
        if title:
            items.append({"title": title, "text": clean(found.get("description") or found.get("summary") or "", 700),
                          "time": seconds(found.get("pubDate") or found.get("published") or found.get("updated")
                                          or found.get("date")),
                          "source": source, "credit": clean(found.get("rights") or "", 80), "url": picture,
                          "picture": hashlib.sha256(picture.encode()).hexdigest()[:16] if picture else ""})
        if len(items) >= MOST:
            break
    return items


class News:
    retry = 60  # seconds

    def __init__(self, cfg):
        self.feeds = {clean(k, 40): str(v) for k, v in cfg.get("feeds", {}).items()}
        self.fresh = max(5, int(cfg.get("minutes", 15))) * 60
        self.lock, self.loading = threading.Lock(), threading.Lock()
        self.found, self.when, self.next_try, self.failed = {}, 0.0, 0.0, False
        self.pictures = OrderedDict()

    def items(self):
        both = [i for name in self.feeds for i in self.found.get(name, [])]
        return sorted(both, key=lambda i: -i["time"])[:MOST]

    def get(self):
        """Return what is known now; renew it in the background when it is old."""
        with self.lock:
            now = time.monotonic()
            if self.feeds and now >= self.next_try:
                self.next_try = now + self.retry
                threading.Thread(target=self.load, daemon=True).start()
            return {"items": [{k: v for k, v in i.items() if k != "url"} for i in self.items()],
                    "feeds": list(self.feeds), "failed": self.failed,
                    "age": int(now - self.when) if self.when else None}

    def load(self):
        good = {}
        for name, url in self.feeds.items():
            try:
                good[name] = parse(download(url, 3_000_000), name)
            except Exception as exc:  # the other feeds still count
                logging.warning("news: %s: %s: %s", name, type(exc).__name__, exc)
        with self.lock:
            self.found.update(good)
            self.failed = len(good) < len(self.feeds)
            if good:
                self.when = time.monotonic()
            if not self.failed:
                self.next_try = self.when + self.fresh

    def picture(self, id_):
        """A picture that belongs to one of the headlines, or None."""
        with self.lock:
            url = next((i["url"] for i in self.items() if id_ and i["picture"] == id_), None)
        if not url:
            return None
        with self.loading:
            if id_ not in self.pictures:
                try:
                    self.pictures[id_] = enlarge(download(url, 8_000_000), 512)
                except Exception as exc:
                    logging.warning("news picture: %s: %s", type(exc).__name__, exc)
                    return None
                while len(self.pictures) > 2 * MOST:
                    self.pictures.popitem(last=False)
            return self.pictures[id_]
