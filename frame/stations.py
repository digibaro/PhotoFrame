"""The stations for radio and TV. The page plays them itself; this gives the list, and keeps the logos on the Pi."""
import hashlib
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urljoin

from .imaging import logo
from .news import clean, download_from

MOST = 60  # stations in one list


def read(own):
    """From config.toml: name = "address", or name = ["address", "address of the logo"]."""
    found = []
    for name, value in list(own.items())[:MOST]:
        address, picture, *_ = [*value, ""] if isinstance(value, list) else [value, ""]
        if str(address).startswith(("http://", "https://")):
            picture = str(picture)
            found.append({"name": clean(name, 40), "url": str(address), "picture": picture,
                          "logo": hashlib.sha256(picture.encode()).hexdigest()[:16] if picture else ""})
        else:
            logging.warning("stations: %s has no address that starts with http", clean(name, 40))
    return found


def one_quality(text, address, height):
    """A list of a TV stream with only the quality that fits the screen best. Browsers start with the lowest and change
    while playing; the picture can freeze then. Also, more than the screen can show is only work for the Pi."""
    lines, found = text.splitlines(), []
    for line, following in zip(lines, lines[1:]):
        size, speed = re.search(r"RESOLUTION=\d+x(\d+)", line), re.search(r"[:,]BANDWIDTH=(\d+)", line)
        if line.startswith("#EXT-X-STREAM-INF") and size and speed and not re.search(r"hvc1|hev1", line):
            found.append((int(size[1]), int(speed[1]), line, urljoin(address, following.strip())))
    if not found:  # there is only one already
        return f"#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=2000000\n{address}\n"
    enough = [quality for quality in found if quality[0] >= 0.9 * height]
    _, _, line, stream = min(enough) if enough else max(found)
    media = []
    if sound := re.search(r'AUDIO=("[^"]*")', line):  # sometimes the sound is apart
        for other in lines:
            if other.startswith("#EXT-X-MEDIA:TYPE=AUDIO") and f"GROUP-ID={sound[1]}" in other:
                media.append(re.sub(r'URI="([^"]*)"', lambda uri: f'URI="{urljoin(address, uri[1])}"', other))
    line = re.sub(r',(SUBTITLES|CLOSED-CAPTIONS|VIDEO)=("[^"]*"|NONE)', "", line)
    return "\n".join(["#EXTM3U", *media, line, stream, ""])


class Stations:
    def __init__(self, cfg, folder):
        self.height = cfg.get("height", 480)
        self.lists = {"radio": read(cfg.get("radio", {}).get("stations", {})),
                      "tv": read(cfg.get("tv", {}).get("channels", {}))}
        self.folder, self.busy = Path(folder), False

    def file(self, logo_id):
        return self.folder / f"{logo_id}.png"

    def get(self, kind):
        """A logo is only named when it is here already, so that the page never waits for it."""
        return {"busy": self.busy, "stations": [
            {"name": s["name"], "url": s["url"], "logo": s["logo"] if self.file(s["logo"]).exists() else ""}
            for s in self.lists[kind]]}

    def picture(self, logo_id):
        known = any(s["logo"] == logo_id for stations in self.lists.values() for s in stations)
        file = self.file(logo_id)
        return file.read_bytes() if logo_id and known and file.exists() else None

    def stream(self, kind, name):
        """The list for the browser, of a stream that is in config.toml."""
        url = next((s["url"] for s in self.lists[kind] if s["name"] == name), None)
        if not url:
            return None
        try:
            text, address = download_from(url, 300_000)
            return one_quality(text.decode("utf-8", "replace"), address, self.height).encode()
        except Exception as exc:  # let the browser try it
            logging.info("stations: %s: %s: %s", name, type(exc).__name__, exc)
            return one_quality("", url, self.height).encode()

    def missing(self):
        wanted = {s["logo"]: s["picture"] for stations in self.lists.values() for s in stations if s["logo"]}
        return {logo_id: address for logo_id, address in wanted.items() if not self.file(logo_id).exists()}

    def load(self, logo_id, address):
        try:
            data, found_at = download_from(address, 3_000_000)
            if found_at.endswith("/removed.png"):  # imgur sends a picture with "no longer available"
                raise ValueError("removed")
            body = logo(data)
            self.folder.mkdir(parents=True, exist_ok=True)
            part = self.file(logo_id).with_suffix(".part")
            part.write_bytes(body)
            part.replace(self.file(logo_id))
        except Exception as exc:  # the page shows the name then
            logging.info("stations: logo %s: %s: %s", address[:80], type(exc).__name__, exc)

    def run(self, stop):
        """Gets the logos once; those that fail again after a minute, and then every six hours."""
        for patience in (60, *[6 * 3600] * 10_000):
            missing = self.missing()
            self.busy = bool(missing)
            with ThreadPoolExecutor(4) as pool:
                list(pool.map(lambda item: self.load(*item), missing.items()))
            self.busy = False
            if not self.missing() or stop.wait(patience):
                return
