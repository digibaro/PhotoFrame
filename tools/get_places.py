"""Make data/places.db: towns of the world with 500 or more inhabitants, for the
place names under photos. Source: GeoNames.org, licence CC BY 4.0. Run once:
    .venv/bin/python tools/get_places.py [cities500.zip]"""
import io
import sqlite3
import sys
import urllib.request
import zipfile
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
from frame.geo import cell  # noqa: E402

URL = "https://download.geonames.org/export/dump/cities500.zip"
DUTCH = {("The Hague", "NL"): "Den Haag"}

if len(sys.argv) > 1:
    raw = Path(sys.argv[1]).read_bytes()
else:
    req = urllib.request.Request(URL, headers={"User-Agent": "PhotoFrame/0.1"})
    raw = urllib.request.urlopen(req, timeout=60).read(60_000_000)
rows = []
with zipfile.ZipFile(io.BytesIO(raw)).open("cities500.txt") as f:
    for line in io.TextIOWrapper(f, "utf-8"):
        c = line.rstrip("\n").split("\t")
        if c[6] != "P" or c[7] in ("PPLX", "PPLH", "PPLQ", "PPLW"):  # districts, former towns
            continue
        lat, lon = float(c[4]), float(c[5])
        rows.append((cell(lat, lon), lat, lon, DUTCH.get((c[1], c[8]), c[1])[:60], c[8]))
target = BASE / "data" / "places.db"
target.parent.mkdir(exist_ok=True)
tmp = target.with_suffix(".tmp")
tmp.unlink(missing_ok=True)
db = sqlite3.connect(tmp)
db.execute("CREATE TABLE towns (cell INTEGER, lat REAL, lon REAL, name TEXT, cc TEXT)")
db.executemany("INSERT INTO towns VALUES (?,?,?,?,?)", sorted(rows))
db.execute("CREATE INDEX by_cell ON towns (cell)")
db.commit()
db.close()
tmp.replace(target)
print(f"{len(rows)} towns, {target.stat().st_size // 1_000_000} MB")
