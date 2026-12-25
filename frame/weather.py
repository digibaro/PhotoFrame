"""Weather forecast from open-meteo.com: free, no account. Only the coordinates
of the chosen town are sent, and only while the clock is on the screen."""
import json
import logging
import threading
import time
import urllib.parse
import urllib.request

PLACES = {
    "Amsterdam": [52.37, 4.90], "Rotterdam": [51.92, 4.48], "Den Haag": [52.08, 4.31],
    "Utrecht": [52.09, 5.12], "Eindhoven": [51.44, 5.48], "Groningen": [53.22, 6.57],
    "Leeuwarden": [53.20, 5.80], "Assen": [52.99, 6.56], "Zwolle": [52.52, 6.09],
    "Enschede": [52.22, 6.89], "Arnhem": [51.98, 5.91], "Lelystad": [52.52, 5.47],
    "Den Bosch": [51.69, 5.30], "Breda": [51.59, 4.78], "Middelburg": [51.50, 3.61],
    "Maastricht": [50.85, 5.69],
}
DEFAULT = "Utrecht"
SHOWN = 16  # buttons that fit on the screen


def places(own):
    """The towns from config.toml first, then the built-in ones."""
    both = {str(k): [float(v[0]), float(v[1])] for k, v in own.items()}
    for name, spot in PLACES.items():
        both.setdefault(name, spot)
    return dict(list(both.items())[:SHOWN])


def simplify(raw):
    now, d = raw["current"], raw["daily"]
    rain = d.get("precipitation_probability_max") or [None] * len(d["time"])
    return {
        "now": {"temp": now["temperature_2m"], "feels": now["apparent_temperature"],
                "code": now["weather_code"], "day": bool(now["is_day"]), "wind": now["wind_speed_10m"]},
        "days": [{"date": day, "code": code, "max": high, "min": low, "rain": chance}
                 for day, code, high, low, chance in zip(
                     d["time"], d["weather_code"], d["temperature_2m_max"], d["temperature_2m_min"], rain)],
    }


class Weather:
    fresh, retry = 20 * 60, 60  # seconds

    def __init__(self, spots):
        self.spots, self.lock = spots, threading.Lock()
        self.place, self.data, self.when, self.next_try, self.failed = None, None, 0.0, 0.0, False

    def get(self, place):
        """Return what is known now; renew it in the background when it is old."""
        with self.lock:
            now = time.monotonic()
            if place != self.place:
                self.place, self.data, self.next_try, self.failed = place, None, 0.0, False
            if now >= self.next_try:
                self.next_try = now + self.retry
                threading.Thread(target=self.load, args=(place,), daemon=True).start()
            return {"place": place, "data": self.data, "failed": self.failed,
                    "age": int(now - self.when) if self.data else None}

    def fetch(self, place):
        lat, lon = self.spots[place]
        url = "https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode({
            "latitude": lat, "longitude": lon, "timezone": "auto", "forecast_days": 6,
            "current": "temperature_2m,apparent_temperature,weather_code,is_day,wind_speed_10m",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max"})
        req = urllib.request.Request(url, headers={"User-Agent": "PhotoFrame/0.1"})
        with urllib.request.urlopen(req, timeout=15) as r:
            return simplify(json.loads(r.read(200_000)))

    def load(self, place):
        try:
            data = self.fetch(place)
        except Exception as exc:
            logging.warning("weather: %s: %s", type(exc).__name__, exc)
            data = None
        with self.lock:
            if place != self.place:  # another town was chosen meanwhile
                return
            self.failed = data is None
            if data:
                self.data, self.when = data, time.monotonic()
                self.next_try = self.when + self.fresh
