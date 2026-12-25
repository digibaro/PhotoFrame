"""The nearest town for a photo's position. Uses only a list on this Pi
(made by tools/get_places.py), so positions never leave the house."""
import math
import sqlite3
import threading


def cell(lat, lon):
    return (math.floor(lat * 2) + 180) * 1000 + math.floor(lon * 2) + 360


class Towns:
    max_km = 20

    def __init__(self, path):
        self.lock, self.db = threading.Lock(), None
        if path.exists():
            self.db = sqlite3.connect(f"file:{path}?mode=ro", uri=True, check_same_thread=False)

    def nearest(self, spot):
        """Return (town, country code), or ('', '')."""
        if not spot or not self.db:
            return "", ""
        lat, lon = spot
        cells = [cell(lat + dy / 2, lon + dx / 2) for dy in (-1, 0, 1) for dx in (-1, 0, 1)]
        try:
            with self.lock:
                rows = self.db.execute("SELECT lat, lon, name, cc FROM towns WHERE cell IN "
                                       "(?,?,?,?,?,?,?,?,?)", cells).fetchall()
        except sqlite3.Error:
            return "", ""
        wide = math.cos(math.radians(lat))
        best = min(rows, default=None, key=lambda r: (r[0] - lat) ** 2 + ((r[1] - lon) * wide) ** 2)
        if not best or 111 * math.hypot(best[0] - lat, (best[1] - lon) * wide) > self.max_km:
            return "", ""
        return best[2], best[3]
