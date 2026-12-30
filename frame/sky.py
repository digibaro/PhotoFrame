"""The sky above the chosen town: stars, planets and the moon, calculated on the Pi itself.
Positions of the planets after P. Schlyter; good to about a tenth of a degree."""
import json
import math
import threading
import time
from pathlib import Path

from .iss import sun as sun_direction

DATA = Path(__file__).with_name("stars.json")
DARK = -8  # degrees of the sun, when the bright stars are out
# node, slope, perihelion, distance, eccentricity, mean anomaly: (at the start of 2000, change per day)
PLANETS = {
    "Mercury": ((48.3313, 3.24587e-5), (7.0047, 5e-8), (29.1241, 1.01444e-5),
                (0.387098, 0), (0.205635, 5.59e-10), (168.6562, 4.0923344368)),
    "Venus": ((76.6799, 2.4659e-5), (3.3946, 2.75e-8), (54.891, 1.38374e-5),
              (0.72333, 0), (0.006773, -1.302e-9), (48.0052, 1.6021302244)),
    "Mars": ((49.5574, 2.11081e-5), (1.8497, -1.78e-8), (286.5016, 2.92961e-5),
             (1.523688, 0), (0.093405, 2.516e-9), (18.6021, 0.5240207766)),
    "Jupiter": ((100.4542, 2.76854e-5), (1.303, -1.557e-7), (273.8777, 1.64505e-5),
                (5.20256, 0), (0.048498, 4.469e-9), (19.895, 0.0830853001)),
    "Saturn": ((113.6634, 2.3898e-5), (2.4886, -1.081e-7), (339.3939, 2.97661e-5),
               (9.55475, 0), (0.055546, -9.499e-9), (316.967, 0.0334442282)),
}
MOON = ((125.1228, -0.0529538083), (5.1454, 0), (318.0634, 0.1643573223),
        (60.2666, 0), (0.0549, 0), (115.3654, 13.0649929509))
sin = lambda a: math.sin(math.radians(a))
cos = lambda a: math.cos(math.radians(a))
turned = lambda y, x: math.degrees(math.atan2(y, x)) % 360


def ellipse(elements, d):
    """Place in the orbit: (x, y, z), and the elements on that day."""
    node, slope, peri, size, e, mean = (a + b * d for a, b in elements)
    part = mean + math.degrees(e * sin(mean) * (1 + e * cos(mean)))
    for _ in range(6):
        part -= (part - math.degrees(e * sin(part)) - mean) / (1 - e * cos(part))
    x, y = size * (cos(part) - e), size * math.sqrt(1 - e * e) * sin(part)
    r, u = math.hypot(x, y), turned(y, x) + peri
    return (r * (cos(node) * cos(u) - sin(node) * sin(u) * cos(slope)),
            r * (sin(node) * cos(u) + cos(node) * sin(u) * cos(slope)), r * sin(u) * sin(slope)), node, peri, mean


def sun_place(d):
    """(longitude, distance) as seen from the earth."""
    peri, e, mean = 282.9404 + 4.70935e-5 * d, 0.016709 - 1.151e-9 * d, 356.047 + 0.9856002585 * d
    part = mean + math.degrees(e * sin(mean) * (1 + e * cos(mean)))
    x, y = cos(part) - e, math.sqrt(1 - e * e) * sin(part)
    return turned(y, x) + peri, math.hypot(x, y)


def to_equator(x, y, z, d):
    tilt = 23.4393 - 3.563e-7 * d
    y, z = y * cos(tilt) - z * sin(tilt), y * sin(tilt) + z * cos(tilt)
    return turned(y, x), math.degrees(math.atan2(z, math.hypot(x, y)))


def moon(d):
    """(right ascension, declination, distance in earth radii, degrees past new moon)"""
    (x, y, z), node, peri, mean = ellipse(MOON, d)
    way, up, r = turned(y, x), math.degrees(math.atan2(z, math.hypot(x, y))), math.sqrt(x * x + y * y + z * z)
    ms = 356.047 + 0.9856002585 * d
    f = mean + peri                                  # from the node
    e = f + node - (ms + 282.9404 + 4.70935e-5 * d)  # from the sun
    way += (-1.274 * sin(mean - 2 * e) + 0.658 * sin(2 * e) - 0.186 * sin(ms) - 0.059 * sin(2 * mean - 2 * e)
            - 0.057 * sin(mean - 2 * e + ms) + 0.053 * sin(mean + 2 * e) + 0.046 * sin(2 * e - ms)
            + 0.041 * sin(mean - ms) - 0.035 * sin(e) - 0.031 * sin(mean + ms) - 0.015 * sin(2 * f - 2 * e)
            + 0.011 * sin(mean - 4 * e))
    up += (-0.173 * sin(f - 2 * e) - 0.055 * sin(mean - f - 2 * e) - 0.046 * sin(mean + f - 2 * e)
           + 0.033 * sin(f + 2 * e) + 0.017 * sin(2 * mean + f))
    r += -0.58 * cos(mean - 2 * e) - 0.46 * cos(2 * e)
    ra, dec = to_equator(cos(way) * cos(up), sin(way) * cos(up), sin(up), d)
    return ra, dec, r, (way - sun_place(d)[0]) % 360


def planet(name, d):
    x, y, z = ellipse(PLANETS[name], d)[0]
    way, r = sun_place(d)
    return to_equator(x + r * cos(way), y + r * sin(way), z, d)


class Spot:
    """A town at a moment: turns places among the stars into places in the sky."""

    def __init__(self, spot, when):
        self.days = when / 86400 + 2440587.5 - 2451545.0  # since noon on 1 January 2000
        self.d = self.days + 1.5  # Schlyter counts from the last day of 1999
        self.lat, self.turn = spot[0], 280.46061837 + 360.98564736629 * self.days + spot[1]
        self.drift = self.days / 365.25

    def sky(self, ra, dec, today=True):
        """(degrees high, compass direction). `today` is False for places as they were in 2000."""
        if not today:  # the axis of the earth turns slowly
            slope = math.tan(math.radians(max(-89, min(89, dec))))
            ra, dec = (ra + self.drift * (0.012813 + 0.005567 * sin(ra) * slope),
                       dec + self.drift * 0.005567 * cos(ra))
        h = self.turn - ra
        high = math.degrees(math.asin(sin(self.lat) * sin(dec) + cos(self.lat) * cos(dec) * cos(h)))
        return high, turned(-cos(dec) * sin(h), sin(dec) * cos(self.lat) - cos(dec) * cos(h) * sin(self.lat))

    def sun(self):
        x, y, z = sun_direction(self.days)
        return self.sky(turned(y, x), math.degrees(math.asin(z)))[0]

    def moon(self):
        ra, dec, r, _ = moon(self.d)
        high, way = self.sky(ra, dec)
        return high - math.degrees(math.asin(cos(high) / r)), way  # we stand on the earth, not in its centre

    def body(self, name):
        return self.moon() if name == "Moon" else self.sky(*planet(name, self.d))


def tonight(spot, now):
    """Now when it is dark, otherwise the first dark moment, or the darkest in a light summer night."""
    if Spot(spot, now).sun() < DARK:
        return now
    ahead = [now + i * 300 for i in range(1, 289)]
    suns = [Spot(spot, t).sun() for t in ahead]
    return next((t for t, s in zip(ahead, suns) if s < DARK), ahead[suns.index(min(suns))])


def rises(name, spot, start, hours=24):
    """The next (rising, setting) after `start`; None when it does not happen."""
    low = -0.833 if name == "Moon" else -0.567  # the air bends the light
    up, found = None, [None, None]
    for i in range(hours * 12 + 1):
        t = start + i * 300
        was, up = up, Spot(spot, t).body(name)[0] > low
        if was is not None and up != was and found[was] is None:
            early, late = t - 300, t
            while late - early > 30:
                middle = (early + late) / 2
                early, late = (middle, late) if (Spot(spot, middle).body(name)[0] > low) == was else (early, middle)
            found[was] = round(late)
    return found


def full_moon(now):
    past = lambda t: moon(Spot((0, 0), t).d)[3]
    t = now + ((180 - past(now)) % 360) / 12.19 * 86400
    for _ in range(6):
        t += ((180 - past(t) + 180) % 360 - 180) / 12.19 * 86400
    return round(t)


def sky_map(spot, now, data):
    when = tonight(spot, now)
    here = Spot(spot, when)

    def point(ra, dec, lowest=0):
        high, way = here.sky(ra, dec, today=False)
        return None if high < lowest else flat(high, way)

    def flat(high, way):  # the whole sky as a circle: straight up in the middle, east on the left
        r = (90 - high) / 90
        return [round(-r * sin(way), 4), round(-r * cos(way), 4)]

    lines = []
    for line in data["lines"]:
        part = []
        for p in [point(*p) for p in line] + [None]:
            if p:
                part.append(p)
            else:
                if len(part) > 1:
                    lines.append(part)
                part = []
    planets = []
    for name in PLANETS:
        high, way = here.body(name)
        up, down = rises(name, spot, when)
        planets.append({"name": name, "at": flat(high, way) if high > 0 else None,
                        "high": round(high), "way": round(way), "rise": up, "set": down})
    high, way = here.moon()
    age = moon(here.d)[3]
    up, down = rises("Moon", spot, when, 25)
    return {"time": round(when), "now": when == now,
            "stars": [[*p, *s[2:]] for s in data["stars"] if (p := point(s[0], s[1]))], "lines": lines,
            "names": [[name, rank, *p] for name, rank, ra, dec in data["names"] if (p := point(ra, dec, 12))],
            "planets": planets,
            "moon": {"at": flat(high, way) if high > 0 else None, "high": round(high), "way": round(way),
                     "age": round(age, 1), "lit": round(50 * (1 - cos(age))), "rise": up, "set": down,
                     "full": full_moon(now)}}


class Sky:
    def __init__(self, spots):
        self.spots, self.data, self.lock = spots, None, threading.Lock()
        self.key, self.answer = None, None

    def get(self, place):
        with self.lock:
            key = place, int(time.time() // 120)
            if key != self.key:
                self.data = self.data or json.loads(DATA.read_text())
                self.answer, self.key = {**sky_map(self.spots[place], time.time(), self.data), "place": place}, key
            return self.answer
