"""The earth as the weather satellite Meteosat saw it in the past hours, as a short film.
Pictures: EUMETSAT. They are kept in memory only, and each one is asked once."""
import io
import logging
import threading
import time
import urllib.parse

from .imaging import load
from .news import download

ADDRESS = "https://view.eumetsat.int/geoserver/wms?"
STEP, FRAMES = 1200, 36  # a picture every 20 minutes, 12 hours in all
READY = 900              # seconds before a picture can be asked
EDGES = (-2900000, 4200000, 4100000, 8400000)  # Europe, in metres on the web map
AREAS = {
    "europe": {"crs": "EPSG:3857", "bbox": ",".join(map(str, EDGES)), "width": 800, "height": 480},
    "world": {"crs": "AUTO:97004,9001,0,0", "bbox": "-5500000,-5500000,5500000,5500000", "width": 480, "height": 480},
}


def address(area, when):
    return ADDRESS + urllib.parse.urlencode({
        "service": "WMS", "version": "1.3.0", "request": "GetMap", "layers": "mtg_fd:rgb_geocolour", "styles": "",
        "format": "image/jpeg", "bgcolor": "0x000000", **AREAS[area],
        "time": time.strftime("%Y-%m-%dT%H:%M:00Z", time.gmtime(when))})


def picture(area, when):
    im, _ = load(download(address(area, when), 3_000_000), (AREAS[area]["width"], AREAS[area]["height"]))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=85)
    return buf.getvalue()


class Earth:
    pause = 0.5  # seconds between two questions

    def __init__(self):
        self.films, self.lock = {a: {} for a in AREAS}, threading.Lock()
        self.busy, self.failed = True, False

    def wanted(self):
        last = int((time.time() - READY) // STEP) * STEP
        return [last - i * STEP for i in range(FRAMES)]  # the newest first

    def load(self, stop):
        """Get what is missing. A picture that is not there is tried again next time."""
        missed, wanted = 0, self.wanted()
        self.busy = True
        for when in wanted:
            for area in AREAS:
                if when in self.films[area]:
                    continue
                if missed >= 6 or stop.wait(self.pause):  # not now
                    break
                try:
                    body = picture(area, when)
                except Exception as exc:
                    logging.info("earth: %s: %s", type(exc).__name__, exc)
                    missed += 1
                    continue
                with self.lock:
                    self.films[area][when] = body
        with self.lock:
            for area, film in self.films.items():
                self.films[area] = {t: b for t, b in film.items() if t >= wanted[-1]}
        self.busy, self.failed = False, missed >= 6
        if self.failed:
            logging.warning("earth: satellite pictures not available now")

    def run(self, stop):
        while not stop.is_set():
            self.load(stop)
            stop.wait(120 if self.failed else 300)

    def get(self):
        with self.lock:
            return {"films": {area: sorted(film) for area, film in self.films.items()}, "edges": EDGES,
                    "busy": self.busy, "failed": self.failed}

    def picture(self, area, when):
        with self.lock:
            return self.films.get(area, {}).get(when)
