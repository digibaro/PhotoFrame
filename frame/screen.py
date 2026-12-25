"""Brightness of the screen: following the sun, and dimming or switching off at night."""
import logging
import time
from pathlib import Path

from .sun import daylight, sun_times

CLOCK_SET = Path("/run/systemd/timesync/synchronized")  # exists once internet time was received


class Screen:
    awake = 120      # seconds after a touch at night
    example = 3      # seconds to show a brightness while it is being chosen
    grace = 15       # seconds to wait until the page knows that it gets dark

    def __init__(self, choices, root="/sys/class/backlight", spot=lambda: None):
        self.choices, self.level = choices, None
        self.awake_until, self.told, self.waiting = 0.0, "", None
        self.example_until = 0.0
        self.spot = spot  # gives the [latitude, longitude] of the chosen town
        self.device = next(iter(sorted(Path(root).glob("*/brightness"))), None)
        self.top = int((self.device.parent / "max_brightness").read_text()) if self.device else 0

    @staticmethod
    def sure():
        """Just after the start the time can still be wrong."""
        return CLOCK_SET.exists() or time.monotonic() > 300

    def daytime(self, now=None):
        """The brightness outside the night hours; with the sun it goes down gradually."""
        c, spot = self.choices, self.spot()
        if c.sun == "off" or not spot or not self.sure():
            return c.brightness
        low = min(c.evening, c.brightness)
        return round(low + (c.brightness - low) * daylight(spot, now or time.time()))

    def sun(self):
        """Today's sunrise and sunset in minutes of the day, for the page."""
        times = self.spot() and sun_times(self.spot(), time.time())
        return [t.tm_hour * 60 + t.tm_min for t in map(time.localtime, times)] if times else None

    def night(self, now=None):
        c = self.choices
        if c.night == "off" or c.night_from == c.night_to:
            return False
        if not self.sure():
            return False
        now = now or time.localtime()
        minute = now.tm_hour * 60 + now.tm_min
        if c.night_from < c.night_to:
            return c.night_from <= minute < c.night_to
        return minute >= c.night_from or minute < c.night_to

    def touched(self):
        self.awake_until = time.monotonic() + self.awake

    def wanted(self):
        """'' for normal, or 'dim' or 'dark'."""
        return self.choices.night if self.night() and time.monotonic() > self.awake_until else ""

    def report(self):
        """For the page. It must know first, so that a touch in the dark only wakes the screen."""
        self.told = self.wanted()
        return self.told

    def preview(self, percent):
        self.example_until = time.monotonic() + self.example
        self.set(percent)

    def tick(self):
        if time.monotonic() < self.example_until:
            return
        wanted = self.wanted()
        if wanted and self.told != wanted:
            self.waiting = self.waiting or time.monotonic()
            if time.monotonic() - self.waiting < self.grace:
                return
        self.waiting = None
        self.set({"": self.daytime(), "dim": self.choices.dim_level, "dark": 0}[wanted])

    def set(self, percent):
        if not self.device or percent == self.level:
            return
        try:
            self.device.write_text(str(round(self.top * percent / 100)))
            self.level = percent
        except OSError as exc:
            logging.warning("screen: %s", exc)
            self.device = None
