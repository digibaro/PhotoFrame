"""When the space station passes over, calculated on the Pi itself from its orbit."""
import math

from sgp4 import omm
from sgp4.api import Satrec

LOW = 10          # degrees above the horizon; lower is behind houses and trees
EARTH, FLAT = 6378.137, 1 / 298.257223563


def satellite(elements):
    sat = Satrec()
    omm.initialize(sat, {k: str(v) for k, v in elements.items()})
    return sat


def sun(days):
    """Direction of the sun; `days` since the start of 2000."""
    g = math.radians(357.529 + 0.98560028 * days)
    way = math.radians(280.459 + 0.98564736 * days + 1.915 * math.sin(g) + 0.02 * math.sin(2 * g))
    tilt = math.radians(23.439 - 0.00000036 * days)
    return math.cos(way), math.cos(tilt) * math.sin(way), math.sin(tilt) * math.sin(way)


def look(sat, spot, when):
    """(degrees above the horizon, compass direction, can be seen in the dark sky)"""
    jd = when / 86400 + 2440587.5
    error, r, _ = sat.sgp4(math.floor(jd), jd % 1)
    if error:
        raise ValueError("the orbit is too old")
    days = jd - 2451545.0
    lat, turn = math.radians(spot[0]), math.radians((280.46061837 + 360.98564736629 * days + spot[1]) % 360)
    n = EARTH / math.sqrt(1 - FLAT * (2 - FLAT) * math.sin(lat) ** 2)
    up = math.cos(lat) * math.cos(turn), math.cos(lat) * math.sin(turn), math.sin(lat)
    here = n * up[0], n * up[1], n * (1 - FLAT) ** 2 * up[2]
    to = [a - b for a, b in zip(r, here)]
    dot = lambda a, b: sum(x * y for x, y in zip(a, b))
    height = math.degrees(math.asin(dot(to, up) / math.sqrt(dot(to, to))))
    east = -math.sin(turn) * to[0] + math.cos(turn) * to[1]
    north = -math.sin(lat) * (math.cos(turn) * to[0] + math.sin(turn) * to[1]) + math.cos(lat) * to[2]
    light = sun(days)
    along = dot(r, light)
    lit = along > 0 or dot(r, r) - along ** 2 > EARTH ** 2
    return height, math.degrees(math.atan2(east, north)) % 360, lit and dot(up, light) < math.sin(math.radians(-6))


def passes(sat, spot, start, days=5):
    """The passes that can be seen, or all when none can be seen in these days."""
    found, part = [], []
    for i in range(int(days * 2880)):
        when = start + i * 30
        if look(sat, spot, when)[0] > LOW:
            part.append(when)
        elif part:
            fine = [(t, *look(sat, spot, t)) for t in range(int(part[0]) - 30, int(part[-1]) + 31, 5)]
            fine = [p for p in fine if p[1] > LOW]
            seen = [p for p in fine if p[3]]
            good = len(seen) >= 12  # a minute
            use = seen if good else fine
            compass = lambda p: ("N", "NE", "E", "SE", "S", "SW", "W", "NW")[round(p[2] / 45) % 8]
            found.append({"start": use[0][0], "end": use[-1][0], "from": compass(use[0]), "to": compass(use[-1]),
                          "height": round(max(p[1] for p in use)), "visible": good})
            part = []
    return [p for p in found if p["visible"]] or found
