"""Sunrise and sunset, calculated on the Pi itself (accurate to a few minutes)."""
import math
import time

SOFT = 1800  # the light changes from this many seconds before until as many after


def sun_times(spot, now):
    """(sunrise, sunset) of the local day of `now`, in seconds like time.time();
    None when the sun does not rise or set that day."""
    lat, lon = math.radians(spot[0]), spot[1]
    day = time.localtime(now)
    noon = time.mktime((day.tm_year, day.tm_mon, day.tm_mday, 12, 0, 0, 0, 0, -1))
    n = round((noon / 86400 + 2440587.5) - 2451545.0 + lon / 360)
    solar = n - lon / 360
    m = math.radians((357.5291 + 0.98560028 * solar) % 360)
    c = 1.9148 * math.sin(m) + 0.02 * math.sin(2 * m) + 0.0003 * math.sin(3 * m)
    way = math.radians((math.degrees(m) + c + 180 + 102.9372) % 360)
    top = solar + 0.0053 * math.sin(m) - 0.0069 * math.sin(2 * way)
    tilt = math.asin(math.sin(way) * math.sin(math.radians(23.4397)))
    angle = (math.sin(math.radians(-0.833)) - math.sin(lat) * math.sin(tilt)) / (math.cos(lat) * math.cos(tilt))
    if abs(angle) > 1:
        return None
    half = math.degrees(math.acos(angle)) / 360
    return tuple((top + part + 2451545.0 - 2440587.5) * 86400 for part in (-half, half))


def daylight(spot, now):
    """1 by day, 0 in the evening and at night, and in between around sunrise and sunset."""
    times = sun_times(spot, now)
    if not times:
        summer = 3 < time.localtime(now).tm_mon < 10
        return float(summer == (spot[0] > 0))
    rise, down = times
    return max(0.0, min(1.0, (now - rise + SOFT) / (2 * SOFT), (down + SOFT - now) / (2 * SOFT)))
