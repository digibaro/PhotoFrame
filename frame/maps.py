"""Dark maps for the planes and the ships. Map: OpenStreetMap; buoys and shipping lanes: OpenSeaMap.
Each map is made into one picture and kept for a month, so the free map servers are asked very little."""
import io
import logging
import math
import threading
import time
from pathlib import Path

from PIL import Image, ImageOps

from .imaging import open_picture
from .news import download

TILES = "https://tile.openstreetmap.org/{}/{}/{}.png"
MARKS = "https://tiles.openseamap.org/seamark/{}/{}/{}.png"
NAME = {"User-Agent": "PhotoFrame/2026.12 (digital picture frame for Raspberry Pi)"}  # OpenStreetMap asks for a clear name
TILE, MONTH = 256, 30 * 86400


def on_map(lat, lon, zoom):
    """The place on the web map of the whole world, in pixels."""
    size = TILE * 2 ** zoom
    return (lon + 180) / 360 * size, (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * size


def spot_at(x, y, zoom):
    """The other way round: (latitude, longitude)."""
    size = TILE * 2 ** zoom
    return math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / size)))), x / size * 360 - 180


class Maps:
    def __init__(self, folder, width, height):
        self.folder, self.size, self.drawing = Path(folder), (width, height), threading.Lock()

    def edges(self, lat, lon, zoom):
        """(south, west, north, east) of the map around this place."""
        x, y = on_map(lat, lon, zoom)
        w, h = self.size[0] / 2, self.size[1] / 2
        south, west = spot_at(x - w, y + h, zoom)
        north, east = spot_at(x + w, y - h, zoom)
        return south, west, north, east

    def get(self, lat, lon, zoom, sea=False):
        path = self.folder / f"{zoom}-{lat:.2f}-{lon:.2f}{'-sea' if sea else ''}.jpg"
        with self.drawing:
            try:
                if time.time() - path.stat().st_mtime < MONTH:
                    return path.read_bytes()
            except OSError:
                pass
            try:
                body = self.draw(lat, lon, zoom, sea)
            except Exception as exc:
                logging.warning("map: %s: %s", type(exc).__name__, exc)
                return path.read_bytes() if path.exists() else None  # an old map is better than none
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(body)
            for old in sorted(path.parent.glob("*.jpg"), key=lambda f: f.stat().st_mtime)[:-40]:
                old.unlink()
            return body

    def draw(self, lat, lon, zoom, sea):
        width, height = self.size
        x, y = on_map(lat, lon, zoom)
        left, top = round(x - width / 2), round(y - height / 2)
        tiles = [(col, row) for col in range(left // TILE, (left + width - 1) // TILE + 1)
                 for row in range(max(0, top // TILE), min(2 ** zoom - 1, (top + height - 1) // TILE) + 1)]
        sheet = Image.new("L", self.size)
        for col, row in tiles:
            with open_picture(download(TILES.format(zoom, col % 2 ** zoom, row), 1_000_000, NAME)) as tile:
                sheet.paste(tile.convert("RGB").convert("L"), (col * TILE - left, row * TILE - top))
        dark = ImageOps.colorize(ImageOps.invert(sheet), "#0b1420", "#a9c0dc", mid="#2c3f57", midpoint=90)
        for col, row in tiles if sea else []:
            try:
                with open_picture(download(MARKS.format(zoom, col % 2 ** zoom, row), 1_000_000, NAME)) as tile:
                    marks = tile.convert("RGBA")
                dark.paste(marks, (col * TILE - left, row * TILE - top), marks)
            except Exception as exc:  # the map is useful without them
                logging.info("map: sea marks: %s", type(exc).__name__)
        buf = io.BytesIO()
        dark.save(buf, "JPEG", quality=88)
        return buf.getvalue()
