"""Ships under way in a few areas, on a map. Positions: Open Waters AIS (with those of AISHub), free for
personal use, asked once a minute and only while the screen is shown."""
import json
import logging
import threading
import time

from .news import download
from .planes import number
from .sources import clean

SHIPS = "https://ais.openwaters.io/v1/vessels?bbox={:.3f},{:.3f},{:.3f},{:.3f}&min_sog=1&max_age=15m"
TOWN = "@town"  # the area around the town of the weather


def areas(own):
    """From config.toml: name = [latitude, longitude, zoom]."""
    found = {}
    for name, (latitude, longitude, *zoom) in list(own.items())[:11]:
        zoom = int(zoom[0]) if zoom else 11
        found[str(name)[:30]] = [float(latitude), float(longitude), min(14, max(7, zoom))]
    return found


KINDS = {6: "passenger", 7: "cargo", 8: "tanker"}  # by the first digit of the code that ships send
SPECIAL = {30: "fishing", 31: "tug", 32: "tug", 33: "dredger", 36: "sailing", 37: "pleasure",
           50: "pilot", 51: "rescue", 52: "tug", 55: "police"}


def kind(code):
    code = code if type(code) is int else 0
    return KINDS.get(code // 10) or SPECIAL.get(code, "other")


def simplify(raw, most=150):
    """Moving ships, the longest first. Names and destinations are typed by crews: not trusted."""
    found = []
    for f in raw.get("features") or []:
        p, at = f.get("properties") or {}, (f.get("geometry") or {}).get("coordinates") or []
        if p.get("kind", "vessel") != "vessel" or len(at) != 2:
            continue
        lon, lat, knots = number(at[0], -180, 180), number(at[1], -90, 90), number(p.get("sog"), 0, 100)
        if lat is None or lon is None:
            continue
        way = number(p.get("cog"), 0, 359.9)
        flag = str(p.get("flag") or "")
        found.append({"id": clean(p.get("mmsi"), 12), "name": clean(p.get("name") or "", 30), "lat": lat, "lon": lon,
                      "kind": kind(p.get("type")), "to": clean(p.get("destination") or "", 30).strip("@ "),
                      "flag": flag if len(flag) == 2 and flag.isalpha() and flag.isascii() else "",
                      "speed": None if knots is None else round(knots * 1.852),
                      "length": number(p.get("length"), 1, 500),
                      "way": way if way is not None else number(p.get("heading"), 0, 359.9)})
    return sorted(found, key=lambda s: -(s["length"] or 0))[:most]


class Ships:
    fresh, slow = 60, 120  # seconds between two questions; after trouble

    def __init__(self, spots, own, maps, name):
        self.spots, self.areas, self.maps, self.name, self.lock = spots, areas(own), maps, name, threading.Lock()
        self.area, self.ships, self.when, self.next_try, self.failed = None, None, 0.0, 0.0, False

    def valid(self, area):
        return area == TOWN or area in self.areas

    def spot(self, area, place):
        return self.areas.get(area) or [*self.spots[place], 11]

    def get(self, area, place):
        spot = self.spot(area, place)
        with self.lock:
            now = time.monotonic()
            if spot != self.area:
                self.area, self.ships, self.next_try, self.failed = spot, None, 0.0, False
            if now >= self.next_try:
                self.next_try = now + self.slow
                threading.Thread(target=self.load, args=(spot,), daemon=True).start()
            return {"spot": spot[:2], "zoom": spot[2], "ships": self.ships, "failed": self.failed,
                    "age": round(now - self.when) if self.ships is not None else None}

    def load(self, spot):
        try:
            address = SHIPS.format(*self.maps.edges(*spot))
            ships = simplify(json.loads(download(address, 8_000_000, {"User-Agent": self.name})))
        except Exception as exc:
            logging.info("ships: %s: %s", type(exc).__name__, exc)
            ships = None
        with self.lock:
            if spot != self.area:
                return
            self.failed = ships is None
            if ships is not None:
                self.ships, self.when = ships, time.monotonic()
                self.next_try = self.when + self.fresh

    def map(self, area, place):
        return self.maps.get(*self.spot(area, place), sea=True)
