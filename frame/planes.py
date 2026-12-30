"""Planes near the chosen town, on a map. Positions: adsb.fi, asked only while the screen is shown.
Map: OpenStreetMap, made into one dark picture and kept for a month. Routes: adsbdb.com, one flight
at a time, kept in memory only."""
import io
import json
import logging
import math
import re
import threading
import time
from pathlib import Path

from PIL import Image, ImageOps

from .news import download
from .sources import clean

PLANES = "https://opendata.adsb.fi/api/v3/lat/{:.2f}/lon/{:.2f}/dist/{}"
ROUTE = "https://api.adsbdb.com/v0/callsign/"
TILES = "https://tile.openstreetmap.org/{}/{}/{}.png"
NAME = {"User-Agent": "PhotoFrame/2026.12 (digital picture frame for Raspberry Pi)"}  # OpenStreetMap asks for a clear name
ZOOM, TILE = 9, 256
MONTH = 30 * 86400
FLIGHT = re.compile(r"[A-Z0-9]{3,8}")


def on_map(lat, lon):
    """The place on the web map of the whole world, in pixels."""
    size = TILE * 2 ** ZOOM
    return (lon + 180) / 360 * size, (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * size


def distance(a, b):
    """Kilometres between two places that are not far apart."""
    return 111.2 * math.hypot(a[0] - b[0], (a[1] - b[1]) * math.cos(math.radians(a[0])))


def number(value, low, high):
    return value if type(value) in (int, float) and low <= value <= high else None


def simplify(raw, spot, most=60):
    """Planes in the air, the nearest first. Everything in it comes from outside."""
    found = []
    for a in raw.get("ac") or raw.get("aircraft") or []:
        lat, lon, feet = number(a.get("lat"), -90, 90), number(a.get("lon"), -180, 180), number(a.get("alt_baro"), -2000, 100000)
        if lat is None or lon is None or feet is None:  # no position, or on the ground
            continue
        flight = str(a.get("flight") or "").strip().upper()
        knots = number(a.get("gs"), 0, 2500)
        found.append({
            "id": clean(a.get("hex"), 8), "flight": flight if FLIGHT.fullmatch(flight) else clean(a.get("r") or "", 10),
            "type": clean(a.get("desc") or a.get("t") or "", 40), "lat": lat, "lon": lon,
            "height": max(0, round(feet * 0.3048)), "speed": round(knots * 1.852) if knots is not None else None,
            "way": number(a.get("track"), 0, 360), "old": number(a.get("seen_pos"), 0, 600) or 0,
            "km": round(distance(spot, (lat, lon)), 1)})
    return sorted(found, key=lambda p: p["km"])[:most]


class Planes:
    fresh, slow = 10, 60  # seconds between two questions; after trouble

    def __init__(self, spots, folder, width=800, height=480):
        self.spots, self.folder, self.size, self.lock = spots, Path(folder), (width, height), threading.Lock()
        self.place, self.planes, self.when, self.next_try, self.failed = None, None, 0.0, 0.0, False
        self.routes, self.drawing = {}, threading.Lock()

    def reach(self, spot):
        """How far to ask, in nautical miles: to the corners of the map."""
        metres = 156543 * math.cos(math.radians(spot[0])) / 2 ** ZOOM
        return min(250, math.ceil(math.hypot(*self.size) / 2 * metres / 1852))

    def get(self, place):
        spot = self.spots[place]
        with self.lock:
            now = time.monotonic()
            if place != self.place:
                self.place, self.planes, self.next_try, self.failed = place, None, 0.0, False
            if now >= self.next_try:
                self.next_try = now + self.slow
                threading.Thread(target=self.load, args=(place, spot), daemon=True).start()
            return {"place": place, "spot": spot, "zoom": ZOOM, "planes": self.planes, "failed": self.failed,
                    "age": round(now - self.when, 1) if self.planes is not None else None}

    def load(self, place, spot):
        try:
            planes = simplify(json.loads(download(PLANES.format(*spot, self.reach(spot)), 3_000_000)), spot)
        except Exception as exc:
            logging.info("planes: %s: %s", type(exc).__name__, exc)
            planes = None
        with self.lock:
            if place != self.place:
                return
            self.failed = planes is None
            if planes is not None:
                self.planes, self.when = planes, time.monotonic()
                self.next_try = self.when + self.fresh

    def route(self, flight):
        """Where a flight that is on the map now comes from and goes to; {} when that is not known."""
        with self.lock:
            if not FLIGHT.fullmatch(flight) or flight not in [p["flight"] for p in self.planes or []]:
                return {}
            if flight in self.routes:
                return self.routes[flight]
        found = {}
        try:
            r = json.loads(download(ROUTE + flight, 100_000))["response"]["flightroute"]
            town = lambda end: clean(r[end].get("municipality") or r[end].get("name") or "", 30)
            found = {"from": town("origin"), "to": town("destination"), "airline": clean((r.get("airline") or {}).get("name") or "", 40)}
        except Exception as exc:  # many flights are not in the list
            if getattr(exc, "code", 0) != 404:
                logging.info("planes: route: %s", type(exc).__name__)
        with self.lock:
            if len(self.routes) > 500:
                self.routes.clear()
            self.routes[flight] = found
        return found

    def map(self, place):
        lat, lon = self.spots[place]
        path = self.folder / f"{ZOOM}-{lat:.2f}-{lon:.2f}.jpg"
        with self.drawing:
            try:
                if time.time() - path.stat().st_mtime < MONTH:
                    return path.read_bytes()
            except OSError:
                pass
            try:
                body = self.draw(lat, lon)
            except Exception as exc:
                logging.warning("planes: map: %s: %s", type(exc).__name__, exc)
                return path.read_bytes() if path.exists() else None  # an old map is better than none
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(body)
            for old in sorted(path.parent.glob("*.jpg"), key=lambda f: f.stat().st_mtime)[:-20]:
                old.unlink()
            return body

    def draw(self, lat, lon):
        width, height = self.size
        x, y = on_map(lat, lon)
        left, top = round(x - width / 2), round(y - height / 2)
        sheet = Image.new("L", self.size)
        for col in range(left // TILE, (left + width - 1) // TILE + 1):
            for row in range(max(0, top // TILE), min(2 ** ZOOM - 1, (top + height - 1) // TILE) + 1):
                data = download(TILES.format(ZOOM, col % 2 ** ZOOM, row), 1_000_000, NAME)
                with Image.open(io.BytesIO(data)) as tile:
                    sheet.paste(tile.convert("RGB").convert("L"), (col * TILE - left, row * TILE - top))
        dark = ImageOps.colorize(ImageOps.invert(sheet), "#0b1420", "#a9c0dc", mid="#2c3f57", midpoint=90)
        buf = io.BytesIO()
        dark.save(buf, "JPEG", quality=88)
        return buf.getvalue()
