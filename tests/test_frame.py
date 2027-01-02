import calendar
import io
import json
import os
import re
import socket
import subprocess
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from PIL import Image

from frame import weather
from frame.browser import Browser
from frame.config import load_config
from frame.earth import FRAMES, STEP, Earth
from frame.folders import Folders
from frame.gallery import DAYS, Art, Feeds, Galleries, Kept, feed_pictures, orbit, read_quote
from frame.games import Games
from frame.imaging import FORMATS, date_from_name, description, enlarge, exif_date, header_date, logo, prepare, show
from frame.iss import look, passes, satellite
from frame.memory import OPTIONS, Bookmarks, Choices, Dates, Store
from frame.news import News, parse, public
from frame.maps import Maps, on_map
from frame.planes import Planes, simplify
from frame.power import power
from frame.remote import Remote
from frame.screen import Screen
from frame.status import reachable, read_wifi, status
from frame.ships import Ships, simplify as simplify_ships
from frame.sky import DATA, DARK, Spot, full_moon, moon, rises, sky_map
from frame.slideshow import Pool
from frame.stations import Stations, one_quality
from frame.sun import daylight, sun_times
from frame.sources import Samba, clean
from frame.telegram import Family, Refused
from frame.telegram_texts import KEYS
from frame.update import Update, home_page
from frame.web import Parts, make_handler


def picture(w, h, kind="JPEG", mode="RGB", exif=None):
    b = io.BytesIO()
    im = Image.new(mode, (w, h), "red")
    im.save(b, kind, **({"exif": exif} if exif else {}))
    return b.getvalue()


class Tests(unittest.TestCase):
    def test_sizes_and_formats(self):
        for args in ((4000, 3000), (3000, 4000), (100, 50), (1, 1), (5000, 200),
                     (900, 900, "PNG", "RGBA"), (900, 900, "GIF", "P"),
                     (640, 480, "HEIF"), (640, 480, "WEBP")):
            base, _ = prepare(picture(*args), 800, 480)
            for fit in ("auto", "whole", "fill"):
                with self.subTest(args, fit=fit):
                    self.assertEqual(Image.open(io.BytesIO(show(base, 800, 480, fit))).size, (800, 480))

    def test_fit(self):
        base, _ = prepare(picture(900, 1600), 800, 480)
        edge = lambda fit: Image.open(io.BytesIO(show(base, 800, 480, fit))).getpixel((20, 240))[0]
        self.assertGreater(edge("fill"), 240)
        self.assertLess(edge("whole"), 200)
        self.assertLess(edge("auto"), 200)

    def details(self):
        exif = Image.Exif()
        exif[274], exif[306], exif[270] = 6, "2024:05:06 10:00:00", "Opa en oma"
        exif.get_ifd(0x8769)[0x9003] = "2019:07:04 12:13:14"
        exif.get_ifd(0x8825).update({1: "S", 2: (33.0, 52.0, 12.0), 3: "E", 4: (151.0, 12.0, 0.0)})
        return exif

    def test_details(self):
        base, d = prepare(picture(800, 480, exif=self.details()), 800, 480)
        self.assertEqual(d, {"taken": "2019-07-04 12:13:14", "spot": [-33.87, 151.2], "text": "Opa en oma"})
        im = Image.open(io.BytesIO(base))
        self.assertLess(im.width, im.height)  # turned upright

    def test_date_from_first_part(self):
        data = picture(3000, 2000, exif=self.details())
        self.assertEqual(header_date(data[:2000]), "2019-07-04 12:13:14")

    def test_dates(self):
        self.assertEqual(exif_date("0000:00:00 00:00:00"), "")
        self.assertEqual(exif_date("2020:13:01 00:00:00"), "")
        self.assertEqual(date_from_name("IMG-20190704-WA0001.jpg"), "2019-07-04")
        self.assertEqual(date_from_name("2019-07-04 strand.jpg"), "2019-07-04")
        self.assertEqual(date_from_name("P1020190704123.jpg"), "")

    def test_camera_text_is_no_description(self):
        im = Image.new("RGB", (5, 5))
        for text, want in (("OLYMPUS DIGITAL CAMERA         ", ""), ("DSC_0012", ""), ("Zomer\0 1999", "Zomer 1999")):
            self.assertEqual(description(im, {270: text}), want)

    def test_broken(self):
        with self.assertRaises(Exception):
            prepare(b"not a picture", 800, 480)

    def test_clean(self):
        self.assertEqual(clean('<a href="x">Ann</a> &amp;  Bob'), "Ann & Bob")


class Entry:
    def __init__(self, name, folder):
        self.name, self.folder = name, folder
        self.smb_info = mock.Mock()
        self.smb_info.last_write_time.timestamp.return_value = 1_000_000_000

    def is_symlink(self):
        return False

    def is_dir(self):
        return self.folder


class Order(unittest.TestCase):
    ROOT = "\\\\srv\\s"
    SHARE = {"": ["b", "IMG_10.jpg", "img_2.jpg", "x.txt", "A", "é.jpg", "z.jpg"],
             "\\b": ["2.jpg", "1.jpg"], "\\A": ["c", "k.jpg"], "\\A\\c": ["q.jpg"]}
    SORTED = ["é", "img_2", "IMG_10", "z", "A\\k", "A\\c\\q", "b\\1", "b\\2"]
    LISTED = ["IMG_10", "img_2", "é", "z", "b\\2", "b\\1", "A\\k", "A\\c\\q"]

    def setUp(self):
        self.addCleanup(Samba.set_order, "shuffle", [])
        self.marks = Bookmarks(Path(tempfile.mkdtemp()) / "b.json")
        self.s = Samba({"samba": {"port": 445}}, "x", "//srv/s", "u", "p")

    def scandir(self, folder, port):
        return [Entry(n, "." not in n) for n in self.SHARE[folder.removeprefix(self.ROOT)]]

    def take(self, n):
        return [self.s.choose().removeprefix(self.ROOT + "\\").removesuffix(".jpg") for _ in range(n)]

    def scan(self):
        with mock.patch("frame.sources.smbclient.scandir", self.scandir):
            self.s.scan()

    def test_orders(self):
        self.scan()
        Samba.set_order("alphabetical", [])
        self.assertEqual(self.take(9), self.SORTED + self.SORTED[:1])
        Samba.set_order("share", [])
        self.assertEqual(self.take(9), self.LISTED + self.LISTED[:1])
        Samba.set_order("shuffle", [])
        self.assertEqual(sorted(self.take(8)), sorted(self.SORTED))

    def test_continues_after_rescan(self):
        Samba.set_order("alphabetical", [])
        self.scan()
        self.take(3)
        with mock.patch.dict(self.SHARE, {"": ["a.jpg", "IMG_10.jpg", "z.jpg"]}):
            self.scan()
        self.assertEqual(self.take(1), ["z"])

    def test_first_scan_is_never_out_of_order(self):
        for order, want in (("alphabetical", self.SORTED), ("share", self.LISTED)):
            Samba.set_order(order, [])
            self.setUp()
            seen = []

            def scandir(folder, port):
                self.s.scanning = True
                while p := self.s.choose():  # shows faster than the scan reads
                    seen.append(p)
                return self.scandir(folder, port)

            with mock.patch("frame.sources.smbclient.scandir", scandir):
                self.s.scan()
            seen += [self.s.choose() for _ in range(len(want) - len(seen))]
            self.assertEqual([p.removeprefix(self.ROOT + "\\").removesuffix(".jpg") for p in seen], want)


class Resume(Order):
    """After a restart the show goes on where it was."""
    test_orders = test_continues_after_rescan = test_first_scan_is_never_out_of_order = None

    def setUp(self):
        super().setUp()
        patch = mock.patch.object(Samba, "bookmarks", self.marks)
        patch.start()
        self.addCleanup(patch.stop)

    def mark(self, order, name):
        Samba.set_order(order, [])
        self.marks.set("samba:x", order, f"{self.ROOT}\\{name}.jpg")

    def test_after_complete_scan(self):
        self.mark("alphabetical", "IMG_10")
        self.scan()
        self.assertEqual(self.take(2), ["z", "A\\k"])

    def test_before_scan_has_found_it(self):
        self.mark("alphabetical", "b\\1")
        with mock.patch("frame.sources.smbclient.scandir", self.scandir):
            self.assertEqual(self.take(1), ["b\\2"])  # from its own folder, without any scan
            self.assertIsNone(self.s.choose())
        self.scan()
        self.assertEqual(self.take(2), self.SORTED[:2])

    def test_file_is_gone(self):
        self.mark("alphabetical", "IMG_5")
        self.scan()
        self.assertEqual(self.take(1), ["IMG_10"])

    def test_each_order_has_its_own_place(self):
        self.scan()
        self.mark("share", "z")
        self.mark("alphabetical", "z")
        self.assertEqual(self.take(1), ["A\\k"])
        Samba.set_order("share", [])
        self.assertEqual(self.take(1), ["b\\2"])

    def test_saved(self):
        self.marks.set("g", "share", "p")
        self.marks.save(now=True)
        self.assertEqual(Bookmarks(self.marks.path).get("g", "share"), "p")


class ByDate(Order):
    test_orders = test_continues_after_rescan = test_first_scan_is_never_out_of_order = None

    def test_order_and_index(self):
        dates = Dates(Path(tempfile.mkdtemp()) / "d.db")
        taken = {"z": "1999-01-01 00:00:00", "b\\1": "1950-05-05 00:00:00", "é": "2030-01-01 00:00:00"}
        read = []

        def read_date(path):
            name = path.removeprefix(self.ROOT + "\\").removesuffix(".jpg")
            read.append(name)
            return taken.get(name, "")

        with mock.patch.object(Samba, "dates", dates):
            Samba.set_order("date", [])
            self.assertIsNone(self.s.choose())  # nothing before the scan is complete
            self.scan()
            self.s.read_date = read_date
            self.s.read_dates()
            want = ["b\\1", "z", "IMG_10", "img_2"]
            got = self.take(8)
            self.assertEqual((got[:2], got[-1], len(read)), (want[:2], "é", 8))
            read.clear()
            again = Samba({"samba": {"port": 445}}, "x", "//srv/s", "u", "p")
            again.read_date, self.s = read_date, again
            self.scan()
            self.assertEqual(self.take(8), got)
            again.read_dates()
            self.assertEqual(read, [])  # remembered on disk

    def test_without_subfolders(self):
        Samba.set_order("alphabetical", [])
        self.s.deep = False
        self.scan()
        self.assertEqual(self.take(5), self.SORTED[:4] + self.SORTED[:1])


class NewsFeeds(unittest.TestCase):
    RSS = b"""<?xml version="1.0"?><rss xmlns:m="http://search.yahoo.com/mrss/"><channel><title>Site</title>
      <item><title>Een &lt;b&gt;kop&lt;/b&gt;</title><description>Tekst &amp;amp; meer</description>
        <pubDate>Fri, 25 Dec 2026 10:00:00 +0100</pubDate><enclosure type="image/jpeg" url="https://x.nl/a.jpg"/></item>
      <item><title></title></item>
      <item><title>Geluid</title><enclosure type="audio/mpeg" url="https://x.nl/a.mp3"/><pubDate>nonsense</pubDate></item>
      </channel></rss>"""
    ATOM = b"""<feed xmlns="http://www.w3.org/2005/Atom"><title>S</title><entry><title>Atoom</title>
      <summary>Kort</summary><updated>2026-12-25T09:30:00Z</updated></entry></feed>"""

    def test_parse(self):
        a, b = parse(self.RSS, "S")
        self.assertEqual((a["title"], a["text"], a["time"], a["url"]),
                         ("Een kop", "Tekst & meer", 1798189200, "https://x.nl/a.jpg"))
        self.assertEqual((b["title"], b["time"], b["picture"]), ("Geluid", 0, ""))
        self.assertEqual([(i["title"], i["text"], i["time"]) for i in parse(self.ATOM, "S")], [("Atoom", "Kort", 1798191000)])
        with self.assertRaises(Exception):
            parse(b"<html>no feed", "S")

    def test_mixed_and_one_feed_away(self):
        n = News({"feeds": {"A": "https://a", "B": "https://b"}})
        answers = {"https://a": self.RSS, "https://b": self.ATOM}
        with mock.patch("frame.news.download", side_effect=lambda url, most: answers[url]):
            n.load()
            self.assertEqual([i["title"] for i in n.items()], ["Atoom", "Een kop", "Geluid"])
            del answers["https://b"]
            n.load()
            n.next_try = float("inf")
            got = n.get()
        self.assertEqual((len(got["items"]), got["failed"]), (3, True))  # keeps the old headlines
        self.assertNotIn("url", got["items"][0])

    def test_only_pictures_of_headlines(self):
        n = News({"feeds": {"A": "https://a"}})
        n.found = {"A": parse(self.RSS, "A")}
        id_ = n.items()[0]["picture"]
        with mock.patch("frame.news.download", return_value=picture(900, 600)) as get:
            self.assertEqual(Image.open(io.BytesIO(n.picture(id_))).size, (512, 341))
            n.picture(id_)
            get.assert_called_once()
            self.assertEqual([n.picture(x) for x in ("", "abc")], [None, None])
        n.pictures.clear()
        with mock.patch("frame.news.download", return_value=b"<html>"):
            self.assertIsNone(n.picture(id_))

    def test_no_addresses_at_home(self):
        for url in ("http://127.0.0.1/", "http://192.168.1.1/x", "http://[::1]/", "file:///etc/passwd", "ftp://x/", "x"):
            with self.assertRaises(ValueError, msg=url):
                public(url)
        public("https://8.8.8.8/")

    def test_no_feeds(self):
        self.assertEqual(News({}).get()["items"], [])


class GalleryScreens(unittest.TestCase):
    FEED = b"""<rss xmlns:c="http://purl.org/rss/1.0/modules/content/"><channel>
      <item><title>Strip</title><c:encoded>&lt;p&gt;&lt;img src="https://x.nl/a.png?a=1&amp;amp;b=2" title="Grap &amp;amp; meer"&gt;</c:encoded>
        <enclosure type="image/png" url="https://x.nl/big.png"/><pubDate>Fri, 25 Dec 2026 10:00:00 +0100</pubDate></item>
      <item><title>Foto</title><description>Tekst</description><enclosure type="image/jpeg" url="https://x.nl/b.jpg"/></item>
      <item><title>Film</title><description>&lt;img src="/thumb.jpg"&gt;</description><enclosure type="video/mp4" url="https://x.nl/c.mp4"/></item>
      </channel></rss>"""

    def test_feed(self):
        a, b = feed_pictures(self.FEED, "S")
        self.assertEqual((a["url"], a["note"], a["time"]), ("https://x.nl/a.png?a=1&b=2", "Grap & meer", 1798189200))
        self.assertEqual((b["title"], b["url"], b["note"]), ("Foto", "https://x.nl/b.jpg", ""))
        a, b = feed_pictures(self.FEED, "S", attached=True)  # ESO has only a small preview in the text
        self.assertEqual((a["url"], a["note"], b["url"]), ("https://x.nl/big.png", "Grap & meer", "https://x.nl/b.jpg"))

    def test_one_feed_away(self):
        f = Feeds({"A": "https://a", "B": "https://b"})
        answers = {"https://a": self.FEED}
        with mock.patch("frame.gallery.download", side_effect=lambda url, most: answers[url]):
            self.assertEqual([i["title"] for i in f.load()], ["Strip", "Foto"])
            answers.clear()
            with self.assertRaises(ValueError):
                f.load()

    def test_quote(self):
        q = read_quote("<style>.x{}</style><td>“</td><td><i>Be <a href='x'>kind</a> , always <br/> &amp; now .</i></td><td>”</td><p>~ <a>A. Writer</a> ~</p>")
        self.assertEqual(q, {"text": "Be kind, always & now.", "author": "A. Writer"})
        self.assertLess(len(read_quote("“ " + "word " * 300 + "” — B")["text"]), 425)
        with self.assertRaises(ValueError):
            read_quote("nothing here")

    def test_kept_keeps_old_value(self):
        answers = ["a"]
        k = Kept("x", lambda: answers.pop(), 0)
        k.renew(None)
        k.renew(None)
        self.assertEqual((k.value, k.failed), ("a", True))

    def test_art_of_earlier_days(self):
        def rijks(rng):
            return {"title": "R", "url": f"https://x.nl/{rng.randrange(40)}"}

        def met(rng):
            if away:
                raise OSError
            return {"title": "M", "url": f"https://y.nl/{rng.randrange(40)}"}
        rijks.__name__, met.__name__, away = "rijks", "met", True
        with tempfile.TemporaryDirectory() as d, mock.patch("frame.gallery.rijks", rijks), mock.patch("frame.gallery.met", met), \
                mock.patch("frame.gallery.quote", side_effect=lambda day: {"text": day, "author": "A"}) as quotes:
            a = Art(Path(d) / "art.json")
            a.pause = 0
            with self.assertRaises(ValueError):  # one museum away: keep what there is and try again
                a.load("2026-12-25")
            self.assertEqual((len(a.items()), a.items()[0]["day"]), (DAYS, "2026-12-25"))
            away = False
            self.assertTrue(a.load("2026-12-25"))
            items = Art(Path(d) / "art.json").items()  # is saved
            self.assertEqual(len({i["id"] for i in items}), 2 * DAYS)  # nothing twice
            self.assertTrue(all(i["quote"]["text"] == i["day"] for i in items))
            asked = quotes.call_count
            a.load("2026-12-26")
            self.assertEqual((quotes.call_count, len(a.items()), a.items()[-1]["day"]), (asked + 1, 2 * DAYS, "2026-12-13"))

    def test_answers(self):
        g = Galleries({"data": "/nonexistent"}, lambda: "Utrecht", {"Utrecht": [52.09, 5.12]})
        now = time.time()
        for part, value, key in ((g.comic_feeds, feed_pictures(self.FEED, "S"), None), (g.launches, [{"time": now - 5}, {"time": now + 5}], None),
                                 (g.space_feeds, [], None), (g.orbit, {}, None),
                                 (g.passes, {"place": "Elders", "passes": [{"end": now + 9}]}, "Utrecht")):
            part.value, part.key, part.next_try = value, key, float("inf")
        self.assertNotIn("url", g.get("comics")["items"][0])
        space = g.get("space")
        self.assertEqual((space["launch"]["time"], space["pass"], space["known"]), (now + 5, None, False))  # not of another town
        with mock.patch("frame.gallery.download", return_value=picture(2000, 1000)) as get:
            self.assertEqual(Image.open(io.BytesIO(g.picture(g.comic_feeds.value[0]["id"]))).size, (1600, 800))
            self.assertIsNone(g.picture("https://other"))
            get.assert_called_once()


class Radio(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.s = Stations({"radio": {"stations": {
            "Een": ["https://een/mp3", "https://een/logo.png"], "Twee": "http://twee", "Fout": "file:///etc/passwd"}}}, folder.name)

    def test_list(self):
        with self.assertLogs(level="WARNING"):
            Stations({"tv": {"channels": {"Fout": "javascript:alert(1)"}}}, "/nowhere")
        found = self.s.get("radio")["stations"]
        self.assertEqual([(s["name"], s["url"], s["logo"]) for s in found], [("Een", "https://een/mp3", ""), ("Twee", "http://twee", "")])
        self.assertEqual(self.s.get("tv")["stations"], [])

    def test_one_quality_for_the_screen(self):
        part = lambda height, more="": f'#EXT-X-STREAM-INF:BANDWIDTH={height}000,RESOLUTION=9x{height}{more}\n{height}/a.m3u8\n'
        text = ('#EXTM3U\n#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="a",URI="a.m3u8"\n#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="b",URI="b.m3u8"\n'
                + part(240) + part(1080) + part(480, ',AUDIO="b",SUBTITLES="s"') + part(720))
        self.assertEqual(one_quality(text, "https://tv/live/index.m3u8", 480).splitlines(), [
            "#EXTM3U", '#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="b",URI="https://tv/live/b.m3u8"',
            '#EXT-X-STREAM-INF:BANDWIDTH=480000,RESOLUTION=9x480,AUDIO="b"', "https://tv/live/480/a.m3u8"])
        self.assertIn("https://tv/240/a.m3u8", one_quality(part(240) + part(144), "https://tv/", 480))
        self.assertTrue(one_quality("#EXTM3U\n#EXTINF:4,\n1.ts", "https://tv/x.m3u8", 480).endswith("\nhttps://tv/x.m3u8\n"))

    def test_only_streams_of_the_list(self):
        with mock.patch("frame.stations.download_from") as get:
            self.assertIsNone(self.s.stream("tv", "https://other"))
            get.assert_not_called()

    def test_logo_is_got_once(self):
        stop = threading.Event()
        with mock.patch("frame.stations.download_from", return_value=(picture(300, 300), "https://een/logo.png")) as get:
            self.s.run(stop)
            self.s.run(stop)
            get.assert_called_once()
        logo_id = self.s.get("radio")["stations"][0]["logo"]
        self.assertEqual(Image.open(io.BytesIO(self.s.picture(logo_id))).size, (288, 160))
        for strange in ("", "../state", "0" * 16):
            self.assertIsNone(self.s.picture(strange))

    def test_logo_that_fails(self):
        stop = threading.Event()
        stop.set()
        for answer in ({"side_effect": OSError}, {"return_value": (picture(300, 300), "https://i.imgur.com/removed.png")}):
            with mock.patch("frame.stations.download_from", **answer):
                self.s.run(stop)
            self.assertEqual((self.s.get("radio")["busy"], self.s.get("radio")["stations"][0]["logo"]), (False, ""))

    def test_white_logo_gets_something_dark_behind_it(self):
        for colour, light in (((255, 255, 255, 255), False), ((200, 0, 0, 255), True)):
            im = Image.new("RGBA", (100, 50), (0, 0, 0, 0))
            im.paste(colour, (20, 10, 80, 40))
            buf = io.BytesIO()
            im.save(buf, "PNG")
            corner = Image.open(io.BytesIO(logo(buf.getvalue()))).convert("L").getpixel((1, 1))
            self.assertEqual(corner > 128, light)


class Config(unittest.TestCase):
    def test_change_minutes(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "c.toml"
            path.write_text("[change_minutes]\nart = 0\nspace = 0.01\n")
            self.assertEqual(load_config(path)["change_seconds"], {"space": 6, "art": 0, "comics": 300})
            path.write_text('screens = ["news", "status", "nothing", "news"]')  # as in settings of before 2027
            self.assertEqual(load_config(path)["screens"], ["photos", "news"])


class Stars(unittest.TestCase):
    HOME, NOW = [52.09, 5.12], 1798220000  # 25 December 2026, 17:33 in UTC

    def test_places(self):  # compared with Skyfield and the DE421 tables of NASA
        here = Spot(self.HOME, self.NOW)
        self.assertAlmostEqual(here.sky(37.95, 89.26, today=False)[0], 52.09, delta=0.8)  # the pole star
        for name, wanted in (("Moon", 1.0), ("Saturn", 39)):
            self.assertAlmostEqual(here.body(name)[0], wanted, delta=0.7)
        self.assertAlmostEqual(full_moon(self.NOW), 1800620243, delta=600)
        for name, up, down in (("Jupiter", 9028, 61143), ("Venus", 36186, 70890)):
            found = rises(name, self.HOME, self.NOW)
            self.assertAlmostEqual(found[0] - self.NOW, up, delta=90)
            self.assertAlmostEqual(found[1] - self.NOW, down, delta=90)

    def test_map(self):
        data = json.loads(DATA.read_text())
        for spot in (self.HOME, [70, 20], [-33.9, 151.2]):
            for now in (self.NOW, self.NOW + 43200, self.NOW + 180 * 86400):
                m = sky_map(spot, now, data)
                self.assertTrue(now <= m["time"] <= now + 86400)
                points = [s[:2] for s in m["stars"]] + [p for line in m["lines"] for p in line]
                self.assertGreater(len(points), 300)
                self.assertTrue(all(x * x + y * y <= 1.001 for x, y in points))
        self.assertTrue(sky_map(self.HOME, self.NOW, data)["now"])
        later = sky_map(self.HOME, self.NOW - 21600, data)  # by day: the coming evening
        self.assertFalse(later["now"])
        self.assertLess(Spot(self.HOME, later["time"]).sun(), DARK)


class EarthFilm(unittest.TestCase):
    def test_each_picture_once_and_old_ones_go(self):
        earth, stop = Earth(), mock.Mock(wait=lambda s: False)
        clock = 1798220000
        with mock.patch("frame.earth.time.time", side_effect=lambda: clock), \
                mock.patch("frame.earth.download", return_value=picture(80, 48)) as get:
            earth.load(stop)
            earth.load(stop)
            self.assertEqual(get.call_count, 2 * FRAMES)
            clock += STEP
            earth.load(stop)
            self.assertEqual(get.call_count, 2 * FRAMES + 2)
            answer = earth.get()
            self.assertEqual([len(f) for f in answer["films"].values()], [FRAMES, FRAMES])
            self.assertFalse(answer["busy"] or answer["failed"])
            self.assertTrue(earth.picture("world", answer["films"]["world"][0]))
            self.assertIsNone(earth.picture("other", 1))
            clock += 10 * STEP
            get.side_effect = OSError
            get.reset_mock()
            earth.load(stop)
            self.assertEqual((get.call_count, earth.get()["failed"]), (6, True))  # not all of them
            self.assertEqual(len(earth.get()["films"]["europe"]), FRAMES - 10)


class FamilyPhotos(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.said, self.number, self.photo = [], 0, picture(1200, 900)
        self.f = self.family()

    def family(self, **more):
        f = Family({"width": 800, "height": 480, "telegram": more}, "SECRET", self.dir.name)
        f.call = self.call
        f.open = lambda address, most, body=None, timeout=20: self.photo
        return f

    def call(self, method, patience=20, /, **values):
        if method == "sendMessage":
            self.said.append((values["chat_id"], values["text"]))
        return {"file_path": "photos/a.jpg"}

    def send(self, person=7, **message):
        self.number += 1
        self.f.take({"update_id": self.number, "message": {"from": {"id": person, "first_name": "<b>Oma", "language_code": "nl"},
                    "chat": {"type": "private"}, "date": 1798220000, **message}})

    PHOTO = {"photo": [{"file_id": "s", "width": 90, "height": 60}, {"file_id": "l", "width": 1280, "height": 960}]}

    def test_only_after_permission(self):
        self.send(**self.PHOTO)
        self.send(**self.PHOTO)
        self.assertEqual((len(self.said), self.f.book["photos"]), (1, []))
        self.assertEqual([p["name"] for p in self.f.report()["waiting"]], ["Oma"])
        self.assertFalse(self.f.allow("8"))
        self.assertTrue(self.f.allow("7"))
        self.send(**self.PHOTO, caption="Hoi <i>allemaal</i>")
        pool = Pool([self.f])
        for n in (1, 2):
            pool.add({"key": str(n), "group": self.f.id})
        pic = pool.next(1)  # before all others, also after going back
        self.assertEqual(pic["info"], {"by": "Oma", "text": "Hoi allemaal", "taken": "2026-12-25", "photo": 1})
        self.assertEqual(self.f.report()["news"]["name"], "Oma")
        again = self.family()  # after a restart
        self.assertEqual((len(again.book["photos"]), again.book["next"], list(again.book["people"])), (1, 4, ["7"]))

    def test_refused_and_removed(self):
        self.send()
        self.f.deny("7")
        self.send(**self.PHOTO)
        self.assertEqual((self.f.report()["waiting"], self.f.book["photos"]), ([], []))
        self.send(8)
        self.f.allow("8")
        self.send(8, **self.PHOTO)
        pool = Pool([self.f])
        self.f.dropped = lambda: pool.forget_family(self.f)
        pool.next(0)
        self.f.deny("8")
        self.assertEqual((list(Path(self.dir.name).glob("*.jpg")), list(pool.shown), self.f.report()["people"]), ([], [], []))

    def test_asked_for_with_a_tap(self):
        self.send()
        self.f.allow("7")
        self.f.on = False
        for _ in range(3):
            self.send(**self.PHOTO)
        other = mock.Mock(on=True, kind="samba", id="g", status="ok", turn=0)
        other.ready.empty.return_value = True
        pool = Pool([other, self.f])
        self.assertEqual(self.f.report()["news"]["id"], 3)  # announced, also when the group is off
        self.assertIsNone(pool.next(0))
        self.assertTrue(self.f.show("2"))
        self.assertEqual(pool.next(0)["info"]["photo"], 2)
        self.assertIsNone(pool.next(pool.last))
        self.assertFalse(self.f.show("9") or self.f.show("x"))
        self.send(text="/undo")
        self.assertIsNone(self.f.report()["news"])

    def test_delete_one_and_all(self):
        self.send()
        self.f.allow("7")
        for _ in range(3):
            self.send(**self.PHOTO)
        files = lambda: sorted(p.name for p in Path(self.dir.name).glob("*.jpg"))
        pool = Pool([self.f])
        self.f.dropped = lambda: pool.forget_family(self.f)
        pool.next(0)
        self.assertTrue(self.f.delete("1"))
        self.assertFalse(self.f.delete("1") or self.f.delete("../x"))
        self.assertEqual((files(), list(pool.shown)), (["2.jpg", "3.jpg"], []))
        self.f.clear()
        self.assertEqual((files(), list(self.f.book["people"]), self.f.status), ([], ["7"], "no photos yet"))
        self.send(**self.PHOTO)
        self.assertEqual(files(), ["4.jpg"])  # numbers are not used again

    def test_trouble_is_over_at_once(self):
        asked, stop = [], threading.Event()

        def call(method, patience=20, /, **values):
            if method == "getMe":
                return {"username": "bot"}
            asked.append((values["timeout"], self.f.trouble))
            if len(asked) == 1:
                raise OSError
            if len(asked) == 3:
                stop.set()
            return []
        self.f.call = call
        with mock.patch.object(stop, "wait"):
            self.f.poll(stop)
        self.assertEqual(asked, [(50, ""), (0, "not reachable"), (50, "")])

    def test_groups_and_floods(self):
        self.send(chat={"type": "group"})
        for person in range(20, 40):
            self.send(person)
        self.assertEqual(len(self.f.book["waiting"]), 5)
        next(iter(self.f.book["waiting"].values()))["time"] -= 90_000  # more than a day ago: makes room
        first = next(iter(self.f.book["waiting"]))
        self.f.message({"chat": {"type": "private"}, "from": {"id": 987654, "first_name": "New"}, "text": "hi"})
        self.assertEqual((len(self.f.book["waiting"]), first in self.f.book["waiting"], "987654" in self.f.book["waiting"]), (5, False, True))

    def test_undo_limit_and_bad_files(self):
        self.f = self.family(most=2)
        self.send()
        self.f.allow("7")
        for _ in range(3):
            self.send(**self.PHOTO)
        self.assertEqual(sorted(p.name for p in Path(self.dir.name).glob("*.jpg")), ["2.jpg", "3.jpg"])
        self.send(text="/weg")
        self.assertEqual([p["id"] for p in self.f.book["photos"]], [2])
        self.photo = b"not a picture"
        self.send(document={"file_id": "d", "mime_type": "image/png"})
        self.send(document={"file_id": "d", "mime_type": "video/mp4"})
        self.assertIn("20 MB", self.said[-2][1])
        self.assertIn("Alleen", self.said[-1][1])
        self.assertEqual(self.f.book["next"], self.number + 1)

    def test_network_trouble_keeps_the_message(self):
        self.send()
        self.f.allow("7")
        self.f.open = mock.Mock(side_effect=OSError)
        with self.assertRaises(OSError):
            self.send(**self.PHOTO)
        self.assertEqual(self.f.book["next"], 2)

    def test_place_is_removed_and_token_stays_secret(self):
        exif = Image.Exif()
        exif.get_ifd(0x8825).update({1: "N", 2: (52.0, 5.0, 0.0), 3: "E", 4: (5.0, 7.0, 0.0)})
        self.photo = picture(900, 600, exif=exif)
        self.send()
        self.f.allow("7")
        self.send(document={"file_id": "d", "mime_type": "image/jpeg"})
        self.assertFalse(dict(Image.open(Path(self.dir.name) / "1.jpg").getexif()))
        self.assertNotIn("SECRET", str(Refused(401)) + (Path(self.dir.name) / "family.json").read_text())


class PhoneControl(unittest.TestCase):
    family, send = FamilyPhotos.family, FamilyPhotos.send

    def call(self, *args, **values):
        return {}

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.photo, self.number = b"", 0
        self.f = self.family()
        self.f.screens, self.wishes, self.markup = ["clock", "photos", "planes"], [], []
        self.f.remote = self.wishes.append
        self.f.call = lambda method, patience=20, /, **v: self.markup.append(v.get("reply_markup")) or {}
        self.f.book["people"] = {i: {"name": "x", "user": "", "language": "nl"} for i in ("7", "8")}

    def wait(self, n):
        for _ in range(200):
            if len(self.markup) >= n:
                return
            time.sleep(0.01)

    def test_control(self):
        now = int(time.time())
        self.send(text="Vliegtuigen", date=now)
        self.assertEqual(self.wishes, [])  # not without permission
        self.assertFalse(self.f.control("99"))
        self.assertTrue(self.f.control("7"))
        self.wait(2)
        self.assertIn("Vliegtuigen", sum(self.markup[-1]["keyboard"], []))
        for text in ("Vliegtuigen", "Volgende ⏩", "pauze", "Foto's"):
            self.send(text=text, date=now)
        self.assertEqual(self.wishes, ["planes", "next", "pause", "photos"])
        self.send(text="Nieuws", date=now)  # that screen is left out
        self.send(text="Terug", date=now - 3600)  # sent while the Pi was off
        self.send(8, text="Terug", date=now)  # somebody else
        self.assertEqual(len(self.wishes), 4)
        self.assertEqual([p["control"] for p in self.f.report()["people"]], [True, False])
        self.assertTrue(self.family().book["people"]["7"]["control"])  # kept
        self.f.control("7")
        self.send(text="Terug", date=now)
        self.assertEqual(len(self.wishes), 4)

    def test_keys_differ(self):
        self.assertEqual(KEYS["nl"].keys(), KEYS["en"].keys())
        for keys in KEYS.values():
            self.assertEqual(len(set(keys.values())), len(keys))

    def test_passing_on(self):
        r = Remote()
        r.send("next")
        self.assertEqual(r.wait(-1), {"id": 1, "wish": ""})  # a page that just started
        threading.Timer(0.05, r.send, ["pause"]).start()
        self.assertEqual(r.wait(1, 5), {"id": 2, "wish": "pause"})
        self.assertEqual(r.wait(2, 0.01), {"id": 2, "wish": ""})
        r.when -= 60
        self.assertEqual(r.wait(1, 0.01)["wish"], "")  # too late


class PlanesNearby(unittest.TestCase):
    SPOT = [52.09, 5.12]

    def test_strange_answers(self):
        good = {"hex": "abc", "flight": "KLM12  ", "desc": "<b>BOEING", "lat": 52.2, "lon": 5.1, "alt_baro": 10000, "gs": 400, "track": 90, "seen_pos": 1}
        raw = {"ac": [{**good, "lat": 53}, good, {**good, "alt_baro": "ground"}, {**good, "lat": "x"}, {"hex": "1"}, {**good, "flight": "<i>", "r": None, "gs": None, "track": "n"}]}
        found = simplify(raw, self.SPOT)
        self.assertEqual([p["flight"] for p in found], ["KLM12", "", "KLM12"])
        self.assertEqual((found[0]["height"], found[0]["speed"], found[0]["type"]), (3048, 741, "BOEING"))
        self.assertAlmostEqual(found[0]["km"], 12.3, delta=0.2)
        self.assertEqual(simplify({}, self.SPOT), [])

    def test_only_flights_on_the_map(self):
        p = Planes({"Utrecht": self.SPOT}, None)
        p.planes = [{"flight": "KLM12"}]
        answer = {"response": {"flightroute": {"origin": {"municipality": "Rome"}, "destination": {"name": "Schiphol"}, "airline": None}}}
        with mock.patch("frame.planes.download", return_value=json.dumps(answer).encode()) as get:
            self.assertEqual(p.route("KLM99"), {})
            self.assertEqual(p.route("../x"), {})
            self.assertEqual(get.call_count, 0)
            self.assertEqual(p.route("KLM12"), {"from": "Rome", "to": "Schiphol", "airline": ""})
            p.route("KLM12")
            self.assertEqual(get.call_count, 1)

    def test_map_is_kept(self):
        p = Planes({"Utrecht": self.SPOT}, Maps(tempfile.mkdtemp(), 800, 480))
        with mock.patch("frame.maps.download", return_value=picture(256, 256, "PNG")) as get:
            body = p.map("Utrecht")
            asked = get.call_count
            self.assertEqual(Image.open(io.BytesIO(body)).size, (800, 480))
            self.assertLessEqual(asked, 15)
            self.assertEqual(p.map("Utrecht"), body)
            self.assertEqual(get.call_count, asked)
            self.assertNotEqual(get.call_args.args[2]["User-Agent"], "PhotoFrame/0.1")
        self.assertEqual([round(n) for n in on_map(0, 0, 9)], [65536, 65536])


class ShipsNearby(unittest.TestCase):
    def ship(self, **more):
        return {"geometry": {"coordinates": [4.1, 51.9]}, "properties": {"mmsi": 244, "name": "<b>ANNA", "type": 71, "sog": 10, "cog": 90, "flag": "NL", "length": 110, "kind": "vessel", **more}}

    def ships(self):
        return Ships({"Utrecht": [52.09, 5.12]}, {"Haven": [51.9, 4.1, 11], "Zee": [52, 4]}, Maps(tempfile.mkdtemp(), 800, 480), "Test/1 (x)")

    def test_strange_answers(self):
        raw = {"features": [self.ship(), self.ship(length=300, type=80, destination="@@ROTTERDAM  @@", flag="<i>"), self.ship(kind="aton"), {"properties": None}, {**self.ship(), "geometry": {"coordinates": ["x", 1]}},
                            self.ship(length="long", type=None, cog=None, heading=511, sog=None, name=None)]}
        found = simplify_ships(raw)
        self.assertEqual([(s["name"], s["kind"], s["length"]) for s in found], [("ANNA", "tanker", 300), ("ANNA", "cargo", 110), ("", "other", None)])
        self.assertEqual((found[0]["to"], found[0]["flag"], found[1]["speed"], found[2]["way"]), ("ROTTERDAM", "", 19, None))
        self.assertEqual(simplify_ships({}), [])

    def test_area(self):
        s = self.ships()
        self.assertEqual([s.valid(a) for a in ("Haven", "@town", "Elders")], [True, True, False])
        south, west, north, east = s.maps.edges(51.9, 4.1, 11)
        self.assertTrue(south < 51.9 < north and west < 4.1 < east)
        self.assertAlmostEqual(east - west, 0.549, places=2)
        with mock.patch("frame.ships.download", return_value=json.dumps({"features": [self.ship()]}).encode()) as get:
            for area in ("Haven", "Haven", "@town"):
                for _ in range(100):
                    if s.get(area, "Utrecht")["ships"]:
                        break
                    time.sleep(0.01)
            self.assertEqual(get.call_count, 2)  # one question for each area
            self.assertEqual(get.call_args.args[2], {"User-Agent": "Test/1 (x)"})

    def test_map_without_sea_marks(self):
        def get(url, most, headers):
            if "seamark" in url:
                raise OSError
            return picture(256, 256, "PNG")
        with mock.patch("frame.maps.download", side_effect=get):
            self.assertEqual(Image.open(io.BytesIO(self.ships().map("Haven", "Utrecht"))).size, (800, 480))


class GamePhotos(unittest.TestCase):
    def setUp(self):
        self.pool = Pool([])
        self.g = Games(self.pool, {"width": 800, "height": 480})
        self.g.wake = lambda: None
        self.base, _ = prepare(picture(900, 600), 800, 480)

    def stock(self, *infos):
        self.g.stock = [{"base": self.base, "info": i, "key": str(n), "group": "a"} for n, i in enumerate(infos)]

    def test_quiz(self):
        for _ in range(60):
            self.stock({"taken": "", "town": ""}, {"taken": "2025-03-02", "town": "Rome", "country": "IT"})
            q = self.g.get("quiz", 0, "nl")
            texts = [o["text"] for o in q["options"]]
            self.assertEqual(len(set(texts)), 4)
            self.assertEqual(texts[q["answer"]], "2025" if q["ask"] == "year" else "Rome")
            self.assertLessEqual(max(t for t in texts if t.isdecimal()) if q["ask"] == "year" else "", str(time.localtime().tm_year))
            self.assertEqual(len(self.g.stock), 1)

    def test_quiz_without_dates(self):
        for _ in range(3):
            self.stock(*[{}] * 12)
            r = self.g.get("quiz", 0)
        self.assertTrue(r["failed"] and not r["ready"])

    def test_memory_and_puzzle(self):
        self.stock(*[{}] * 7)
        r = self.g.get("memory", 6)
        self.assertEqual(len({p["id"] for p in r["photos"]}), 6)
        self.assertFalse(self.g.get("memory", 6)["ready"])
        pic = self.pool.add({"base": self.base, "info": {"text": "now"}, "group": "a"})
        shown = self.g.get("puzzle", pic["id"])["photo"]
        self.assertEqual(shown["info"]["text"], "now")
        self.assertEqual(Image.open(io.BytesIO(self.g.picture(shown["id"], "board"))).size, (600, 440))
        self.assertIsNone(self.g.picture(999, "board"))

    def test_slideshow_does_not_skip(self):
        class Folder:
            kind, on, id, tree = "samba", True, "a", {"\\\\s\\f": (["1.jpg"], [], [0])}
            original = staticmethod(lambda key: picture(900, 600))
            describe = staticmethod(lambda info, details, key: info)
        self.pool.sources = [Folder]
        self.assertEqual(self.g.take()["info"], {"folder": "f"})
        self.g.recent = [("a", "\\\\s\\f\\1.jpg")]
        self.assertIsNone(self.g.take())


class Safety(unittest.TestCase):
    """What keeps strangers out. When one of these fails, do not deliver that version."""

    def setUp(self):
        parts = {name: mock.MagicMock() for name in ("pool", "choices", "folders", "weather", "news", "galleries", "earth", "sky", "planes",
                                                     "ships", "stations", "games", "family", "remote", "update", "screen", "on_exit")}
        self.pool, self.folders, self.on_exit = parts["pool"], parts["folders"], parts["on_exit"]
        self.pool.beat = None
        self.folders.browse.return_value = {"folders": ["Zomer"]}
        cfg = {"port": 0, "width": 800, "height": 480, "screens": ["photos"], "change_seconds": {}}
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), mock.MagicMock())
        cfg["port"] = self.port = self.server.server_address[1]
        self.server.RequestHandlerClass = make_handler(Parts(cfg=cfg, **parts))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def ask(self, path, method="GET", **headers):
        request = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", method=method,
                                         headers={k.replace("_", "-"): v for k, v in headers.items()})
        try:
            with urllib.request.urlopen(request, timeout=5) as r:
                return r.status, r.read(), r.headers
        except urllib.error.HTTPError as exc:
            with exc:
                return exc.code, exc.read(), exc.headers

    def test_other_address_is_refused(self):  # a website that pretends to be on this Pi
        for method in ("GET", "POST"):
            self.assertEqual(self.ask("/api/alive", method, Host="evil.example", X_Frame_App="1")[0], 403)

    def test_changes_need_the_header_of_the_page(self):
        self.assertEqual(self.ask("/api/exit", "POST")[0], 403)
        self.on_exit.assert_not_called()
        self.assertEqual(self.ask("/api/exit", "POST", X_Frame_App="1")[0], 200)
        self.on_exit.assert_called_once()
        self.assertEqual(self.ask("/api/browse")[0], 403)
        self.assertEqual(self.ask("/api/browse", X_Frame_App="1")[0], 200)

    def test_only_the_files_of_the_page(self):
        code, _, headers = self.ask("/")
        self.assertEqual((code, headers["Content-Security-Policy"]), (200, "default-src 'self'; media-src 'self' http: https: blob:"))
        for path in ("/.env", "/../.env", "/%2e%2e/.env", "/config.toml", "/data/state.json"):
            self.assertNotEqual(self.ask(path)[0], 200, path)

    def test_browser_part_hears_from_the_page(self):
        self.assertEqual(json.loads(self.ask("/api/alive")[1]), {"page_seconds_ago": None})
        self.ask("/", X_Frame_App="1")
        self.assertLess(json.loads(self.ask("/api/alive")[1])["page_seconds_ago"], 5)

    def test_only_normal_picture_formats(self):
        with mock.patch("subprocess.check_call") as program:
            for kind in ("EPS", "PCX", "TGA", "PPM"):
                with self.assertRaises(OSError, msg=kind):
                    enlarge(picture(50, 50, kind))
            program.assert_not_called()
        for kind in (*FORMATS, "MPO"):  # MPO: a JPEG with a second picture in it, from some phones
            self.assertTrue(enlarge(picture(50, 50, kind)), kind)

    def test_every_picture_is_opened_safely(self):
        for file in (Path(__file__).parent.parent / "frame").glob("*.py"):
            self.assertEqual(file.read_text().count("Image.open("), 1 if file.name == "imaging.py" else 0, f"{file.name}: use open_picture()")


class Page(unittest.TestCase):
    """Finds typing mistakes in the page, that you would otherwise only see on the screen."""
    WEB = Path(__file__).parent.parent / "web"

    def setUp(self):
        self.html = (self.WEB / "index.html").read_text()
        self.scripts = {p.name: p.read_text() for p in (self.WEB / "js").glob("*.js")}

    def texts(self, language):
        """The names of the texts in one language."""
        body = self.scripts["texts.js"].split(f"\n  {language}: {{", 1)[1].split("\n  },", 1)[0]
        without_texts = re.sub(r"`[^`]*`|\"[^\"]*\"", "''", body)
        return re.findall(r"\b([a-z]\w*):", without_texts)  # with a capital: translations of names

    def test_imports_exist(self):
        for name, text in self.scripts.items():
            for wanted, file in re.findall(r"import \{([^}]*)\} from \"\./(\w+\.js)\"", text):
                self.assertIn(file, self.scripts, name)
                exported = re.findall(r"^export (?:async )?(?:function|const|let) (\w+)", self.scripts[file], re.M)
                for item in re.findall(r"\w+", wanted):
                    self.assertIn(item, exported, f"{name} imports it from {file}")
                    used = re.sub(r"(?s)import \{.*?\} from .*?;", "", text)
                    self.assertRegex(used, rf"(?<![\w.]){re.escape(item)}\b", f"{name} does not use it")

    def test_every_button_does_something(self):
        actions = self.scripts["buttons.js"]
        by_id = re.findall(r"^  \"([\w-]+)\":", actions, re.M)
        by_data = re.findall(r"^  (\w+): ", actions.split("const byData", 1)[1], re.M)
        for button in re.findall(r"<button[^>]*>", self.html):
            id_ = re.search(r"\bid=\"([\w-]+)\"", button)
            data = re.findall(r"data-(\w+)=", button)
            self.assertTrue(id_ and id_[1] in by_id or set(data) & set(by_data), button)
        for id_ in by_id:
            self.assertIn(f'id="{id_}"', self.html)

    def test_ids_exist(self):
        ids = re.findall(r"\bid=\"([\w-]+)\"", self.html)
        self.assertEqual(len(ids), len(set(ids)))
        for name, text in self.scripts.items():
            for id_ in re.findall(r"\$\(\"#([\w-]+)", text):
                self.assertIn(id_, ids, name)

    def test_texts_exist_in_both_languages(self):
        dutch, english = self.texts("nl"), self.texts("en")
        self.assertGreater(len(dutch), 100)
        self.assertEqual(set(dutch) ^ set(english), set())
        for name in re.findall(r"data-t=\"(\w+)\"", self.html):
            self.assertIn(name, dutch)

    def test_every_screen_is_known_everywhere(self):
        screens = set(OPTIONS["view"])
        table = self.scripts["screens.js"].split("const SCREENS = {", 1)[1].split("\n};", 1)[0]
        self.assertEqual(set(re.findall(r"^  (\w+): \{", table, re.M)), screens)
        for screen in screens - {"photos"}:
            self.assertIn(f'id="{screen}"', self.html)
        for language in KEYS.values():
            self.assertLessEqual(screens - {"status"}, set(language))  # the status is only in the settings


class BrowserPart(unittest.TestCase):
    def setUp(self):
        self.process, self.report = mock.Mock(**{"poll.return_value": None}), None
        patch = mock.patch("frame.browser.start_chromium", return_value=self.process)
        self.started = patch.start()
        self.addCleanup(patch.stop)
        self.b = Browser(1, "x", lambda: self.report)

    def test_shown_then_closed(self):
        self.report = time.monotonic()
        self.assertTrue(self.b.check())
        self.process.poll.return_value = 0
        self.assertFalse(self.b.check())

    def test_starts_again(self):
        self.report = self.b.started - 100  # from the browser before
        self.assertTrue(self.b.check())
        self.assertFalse(self.b.loaded)
        self.b.started -= 45
        self.assertTrue(self.b.check())  # no page after 40 seconds
        self.assertEqual(self.started.call_count, 2)
        self.b.started, self.report = time.monotonic() - 100, time.monotonic() - 70
        self.b.check()  # the page is silent
        self.assertEqual(self.started.call_count, 3)

    def test_power(self):
        no, yes = mock.Mock(returncode=1, stderr="no"), mock.Mock(returncode=0)
        with mock.patch("frame.power.subprocess.run", side_effect=[no, yes]) as run:
            self.assertTrue(power("reboot"))
        self.assertEqual([c.args[0][0] for c in run.call_args_list], ["systemctl", "systemd-run"])
        with mock.patch("frame.power.subprocess.run", return_value=no):
            self.assertFalse(power("reboot"))


class Updating(unittest.TestCase):
    def git(self, folder, *args):
        return subprocess.run(["git", "-C", str(folder), "-c", "user.name=t", "-c", "user.email=t@t", *args], check=True, capture_output=True, text=True).stdout.strip()

    def setUp(self):
        self.top = Path(tempfile.mkdtemp())
        self.theirs, self.mine = self.top / "theirs", self.top / "mine"
        (self.theirs / "frame").mkdir(parents=True)
        self.git(self.theirs, "init", "-q", "-b", "main")
        (self.theirs / "requirements.txt").write_text("")
        self.publish("2026.01.01", "def load_config(path): pass\n")
        subprocess.run(["git", "clone", "-q", str(self.theirs), str(self.mine)], check=True)
        self.u, self.restarted = Update(self.mine, "2026.01.01"), []
        self.u.restart = lambda: self.restarted.append(1)

    def publish(self, version, main):
        (self.theirs / "frame/__init__.py").write_text(f'VERSION = "{version}"\n')
        (self.theirs / "frame/__main__.py").write_text(main)
        self.git(self.theirs, "add", ".")
        self.git(self.theirs, "commit", "-q", "-m", f"{version}: <b>news")

    def do(self, what):
        self.u.now["busy"] = what
        self.u.run(what)
        return self.u.report()

    def version(self):
        return (self.mine / "frame/__init__.py").read_text()

    def test_update(self):
        r = self.do("check")
        self.assertEqual((r["version"], r["problem"], r["checked"]), ("", "", True))
        self.assertFalse(self.u.start("install"))  # nothing to install
        self.publish("2026.01.02", "def load_config(path): pass\n")
        r = self.do("check")
        self.assertEqual((r["version"], r["news"]), ("2026.01.02", ["2026.01.02: news"]))
        self.assertIn("01.01", self.version())  # looking changes nothing
        self.assertEqual((self.do("install")["busy"], self.restarted), ("restart", [1]))
        self.assertIn("01.02", self.version())

    def test_broken_version_is_not_installed(self):
        self.publish("2026.01.02", "import nothing_like_this\n")
        self.do("check")
        self.assertEqual(self.do("install")["problem"], "update failed")
        self.assertIn("01.01", self.version())
        self.assertEqual(self.restarted, [])

    def test_own_changes_stay(self):
        self.publish("2026.01.02", "def load_config(path): pass\n")
        (self.mine / "requirements.txt").write_text("mine")
        self.assertEqual(self.do("check")["problem"], "own changes")
        self.git(self.mine, "commit", "-q", "-a", "-m", "mine")
        self.assertEqual(self.do("check")["problem"], "own changes")
        self.assertEqual((self.mine / "requirements.txt").read_text(), "mine")

    def test_home_page(self):
        for address, page in (("git@github.com:a/B.git", "https://github.com/a/B"), ("https://name:secret@github.com/a/B", "https://github.com/a/B"), ("/tmp/x", "")):
            self.git(self.mine, "remote", "set-url", "origin", address)
            self.assertEqual(home_page(self.mine), page)

    def test_no_internet_and_no_git(self):
        self.git(self.mine, "remote", "set-url", "origin", str(self.top / "gone"))
        self.assertEqual(self.do("check")["problem"], "not reachable")
        self.assertEqual(Update(self.top, "1").run("check"), None)
        u = Update(self.top, "1")
        u.run("check")
        self.assertEqual(u.report()["problem"], "no git copy")


class SpaceStation(unittest.TestCase):
    ORBIT = {"OBJECT_NAME": "ISS (ZARYA)", "OBJECT_ID": "1998-067A", "EPOCH": "2026-12-25T04:28:58.967040", "MEAN_MOTION": 15.499865,
             "ECCENTRICITY": 0.0006737, "INCLINATION": 51.6324, "RA_OF_ASC_NODE": 74.7365, "ARG_OF_PERICENTER": 165.0456,
             "MEAN_ANOMALY": 195.0733, "EPHEMERIS_TYPE": 0, "CLASSIFICATION_TYPE": "U", "NORAD_CAT_ID": 25544, "ELEMENT_SET_NO": 999,
             "REV_AT_EPOCH": 1, "BSTAR": 0.0001, "MEAN_MOTION_DOT": 0.0001, "MEAN_MOTION_DDOT": 0}

    def test_orbit_is_not_asked_again_soon(self):
        with tempfile.TemporaryDirectory() as d, mock.patch("frame.gallery.download", return_value=json.dumps([self.ORBIT]).encode()) as get:
            path = Path(d) / "iss.json"
            self.assertEqual((orbit(path), orbit(path)), (self.ORBIT, self.ORBIT))
            get.assert_called_once()
            os.utime(path, (time.time() - 90000,) * 2)
            get.side_effect = OSError("403")
            self.assertEqual(orbit(path), self.ORBIT)  # refused: the old one still helps
            path.unlink()
            with self.assertRaises(OSError):
                orbit(path)

    def test_passes(self):
        sat, spot = satellite(self.ORBIT), [52.09, 5.12]
        found = passes(sat, spot, 1798180000, 2)
        self.assertTrue(found)
        for p in found:
            self.assertTrue(10 < p["height"] <= 90 and 60 <= p["end"] - p["start"] < 480, p)
            self.assertAlmostEqual(look(sat, spot, p["start"])[0] > 10, True)


class Reading(unittest.TestCase):
    def setUp(self):
        self.s = Samba({"samba": {"port": 445}}, "x", "//srv/s", "u", "p")

    def test_in_parts_and_few_at_once(self):
        now, most, lock, asked = 0, 0, threading.Lock(), []

        class File(io.BytesIO):
            def __enter__(f):
                nonlocal now, most
                with lock:
                    now += 1
                    most = max(most, now)
                time.sleep(0.02)
                return f

            def __exit__(f, *_):
                nonlocal now
                with lock:
                    now -= 1

            def read(f, n):
                asked.append(n)
                return super().read(n)

        got = []
        with mock.patch("frame.sources.smbclient.open_file", side_effect=lambda *a, **k: File(b"ab" * 1_250_000)):
            threads = [threading.Thread(target=lambda: got.append(self.s.read("p"))) for _ in range(8)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
        self.assertEqual((len(got), set(got)), (8, {b"ab" * 1_250_000}))
        self.assertLessEqual(most, 2)
        self.assertLessEqual(max(asked), 1_000_000)

    def test_busy_moment_keeps_the_connection(self):
        with mock.patch("frame.sources.smbclient.reset_connection_cache") as reset:
            self.s.problem(OSError("Request requires 1 credits but only 0 credits are available"))
            reset.assert_not_called()
            self.s.problem(OSError("connection lost"))
            reset.assert_called_once()


class Offline(unittest.TestCase):
    def pic(self, n, group="g"):
        return {"base": b"x" * n, "info": {"folder": str(n)}, "key": str(n), "group": group, "turn": 0, "order": ""}

    def store(self, limit):
        return Store(Path(tempfile.mkdtemp()) / "s.db", limit)

    def test_limit_and_slow_replacing(self):
        s = self.store(3)
        for n in range(1, 8):
            s.add(self.pic(n))
        s.add(self.pic(1))
        self.assertEqual(s.count(), 3)
        kept = {s.pick(["g"])["info"]["folder"] for _ in range(60)}
        self.assertEqual(kept, {"2", "3", "4"})  # one replaced; the next only after a pause
        s.drop("g")
        self.assertIsNone(s.pick(["g"]))
        s.set_limit(0)
        s.add(self.pic(1))
        self.assertEqual(s.count(), 0)

    def test_deleted_photos_leave_the_file(self):
        s = self.store(100)
        inside = lambda: any(b"SECRETPHOTO" in f.read_bytes() for f in s_dir.iterdir())
        s_dir = Path(s.db.execute("PRAGMA database_list").fetchone()[2]).parent
        for remove in (lambda: s.drop("g"), lambda: s.set_limit(0)):
            for n in range(1, 30):
                s.add({**self.pic(n), "base": b"SECRETPHOTO" * 5000})
            self.assertTrue(inside())
            remove()
            self.assertFalse(inside())

    def test_used_when_share_is_away(self):
        import queue
        src = mock.Mock(id="g", on=True, status="not reachable", ready=queue.Queue(), turn=0)
        s = self.store(10)
        s.add(self.pic(1))
        s.add(self.pic(2, "other"))
        p = Pool([src], s)
        for _ in range(4):
            got = p.next(p.last)
            self.assertEqual((got["group"], got["info"]["offline"]), ("g", True))
        src.status = "ok"
        p.hungry = None
        self.assertIsNone(p.next(p.last))  # only slow: wait a little
        src.ready.put(self.pic(5))
        self.assertNotIn("offline", p.next(p.last)["info"])


class Sun(unittest.TestCase):
    def test_known_times(self):  # in UTC, from published tables; within 4 minutes
        for spot, day, rise, down in (([52.08, 4.31], (2026, 6, 21), 3 * 60 + 22, 20 * 60 + 7),
                                      ([52.08, 4.31], (2026, 12, 21), 7 * 60 + 48, 15 * 60 + 32),
                                      ([51.48, 0.0], (2026, 3, 20), 6 * 60 + 4, 18 * 60 + 14)):
            times = sun_times(spot, calendar.timegm((*day, 12, 0, 0)))
            for t, want in zip(times, (rise, down)):
                got = time.gmtime(t)
                self.assertEqual(got[:3], day)
                self.assertAlmostEqual(got.tm_hour * 60 + got.tm_min, want, delta=4)

    def test_no_sunset(self):
        june, december = (calendar.timegm((2026, m, 21, 12, 0, 0)) for m in (6, 12))
        self.assertIsNone(sun_times([78.2, 15.6], june))
        self.assertEqual([daylight([78.2, 15.6], t) for t in (june, december)], [1, 0])


class Zoom(unittest.TestCase):
    def test_sharp(self):
        source = mock.Mock(id="g")
        source.original.return_value = picture(4000, 3000)
        p = Pool([source])
        p.add({"group": "g", "key": "k"})
        p.add({"group": "g"})  # kept on the Pi
        p.add({"group": "g", "key": "gone"})
        for _ in range(2):
            self.assertEqual(Image.open(io.BytesIO(p.sharp(1))).size, (3200, 2400))
        source.original.assert_called_once_with("k")
        source.original.side_effect = OSError
        self.assertEqual([p.sharp(n) for n in (2, 3, 99)], [None, None, None])

    def test_upright(self):
        exif = Image.Exif()
        exif[274] = 6
        im = Image.open(io.BytesIO(enlarge(picture(1000, 500, exif=exif))))
        self.assertEqual(im.size, (500, 1000))


class Status(unittest.TestCase):
    def test_reachable(self):
        with socket.create_server(("127.0.0.1", 0)) as s, socket.create_server(("127.0.0.1", 0)) as closed:
            free = closed.getsockname()
            closed.close()
            self.assertEqual(reachable([s.getsockname(), free]), [True, False])

    def test_wifi(self):
        read = lambda mhz, dbm: read_wifi(f"Connected to x\n\tSSID: freq: 1\n\tfreq: {mhz}.0\n\tsignal: {dbm} dBm\n")
        self.assertEqual(read(2437, -62), {"channel": 6, "band": "2.4", "dbm": -62, "level": "average"})
        self.assertEqual([read(m, -50)["channel"] for m in (2412, 2472, 2484, 5180, 5825, 5955)], [1, 13, 14, 36, 165, 1])
        self.assertEqual([read(2412, d)["level"] for d in (-60, -61, -70, -71)], ["good", "average", "average", "bad"])
        self.assertIsNone(read_wifi("Not connected.\n"))

    def test_slow_one_is_not_waited_for(self):
        with mock.patch("socket.create_connection", side_effect=lambda *a, **k: time.sleep(2) or mock.Mock()):
            start = time.monotonic()
            self.assertEqual(reachable([("a", 1), ("b", 1)], wait=0.2), [False, False])
            self.assertLess(time.monotonic() - start, 1)

    def test_all(self):
        with mock.patch("frame.status.reachable", return_value=[True, False]):
            s = status([("srv", 445), ("srv", 445)], ".", time.monotonic() - 60)
        self.assertEqual((s["servers"], s["internet"], s["running"]), ([{"name": "srv", "ok": True}], False, 60))


class Night(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        (self.root / "x").mkdir()
        (self.root / "x/brightness").write_text("255")
        (self.root / "x/max_brightness").write_text("255")
        self.c = Choices(self.root / "s.json")
        self.s = Screen(self.c, self.root)
        patch = mock.patch("frame.screen.CLOCK_SET", self.root)  # exists
        patch.start()
        self.addCleanup(patch.stop)

    def light(self):
        return int((self.root / "x/brightness").read_text())

    def test_hours(self):
        at = lambda h, m=0: self.s.night(time.struct_time((2026, 1, 1, h, m, 0, 0, 1, 0)))
        self.assertFalse(at(23))
        self.c.night = "dark"
        self.assertEqual([at(22, 59), at(23), at(3), at(6, 59), at(7)], [False, True, True, True, False])
        self.c.night_from, self.c.night_to = 60, 300
        self.assertEqual([at(0), at(1), at(5)], [False, True, False])

    def test_dark_only_after_page_knows_and_touch_wakes(self):
        self.c.night = "dark"
        with mock.patch.object(Screen, "night", return_value=True):
            self.s.awake_until = -1
            self.s.tick()
            self.assertEqual(self.light(), 255)
            self.assertEqual(self.s.report(), "dark")
            self.s.tick()
            self.assertEqual(self.light(), 0)
            self.s.touched()
            self.assertEqual(self.s.report(), "")
            self.s.tick()
            self.assertEqual(self.light(), 255)

    def test_brightness(self):
        self.c.brightness = 40
        self.s.tick()
        self.assertEqual(self.light(), 102)

    def test_night_brightness(self):
        self.c.night, self.c.dim_level = "dim", 20
        self.s.preview(20)
        self.s.tick()
        self.assertEqual(self.light(), 51)  # an example, also by day
        self.s.example_until = 0
        with mock.patch.object(Screen, "night", return_value=False):
            self.s.tick()
        self.assertEqual(self.light(), 255)
        with mock.patch.object(Screen, "night", return_value=True):
            self.s.awake_until = -1
            self.s.report()
            self.s.tick()
        self.assertEqual(self.light(), 51)
        self.c.save()
        self.assertEqual(Choices(self.c.path).dim_level, 20)
        self.assertFalse(Choices.allowed("dim_level", 0))

    def test_follows_the_sun(self):
        at = lambda h, m=0: time.mktime((2026, 12, 25, h, m, 0, 0, 0, -1))
        self.assertEqual(self.s.daytime(at(20)), 100)
        self.c.sun = "on"
        self.assertEqual(self.s.daytime(at(20)), 100)  # no town known
        self.s.spot = lambda: [52.08, 4.31]
        rise, down = sun_times([52.08, 4.31], at(20))
        self.assertEqual([self.s.daytime(t) for t in (at(0, 1), at(12), at(20), at(23, 59), down, rise)],
                         [40, 100, 40, 40, 70, 70])
        levels = [self.s.daytime(down + n) for n in range(-2000, 2000, 10)]
        self.assertEqual(levels, sorted(levels, reverse=True))
        self.assertLessEqual(max(a - b for a, b in zip(levels, levels[1:])), 1)
        self.c.brightness = 20
        self.assertEqual(self.s.daytime(at(20)), 20)  # never brighter in the evening

    def test_time_not_sure_yet(self):
        self.c.night, self.c.night_from, self.c.night_to = "dark", 0, 1410
        with mock.patch("frame.screen.CLOCK_SET", self.root / "no"), mock.patch("time.monotonic", return_value=50):
            self.assertFalse(self.s.night())


class Chosen(unittest.TestCase):
    CFG = {"width": 8, "height": 8, "samba": {"port": 445, "rescan_minutes": 60,
           "folders": {"A": "//srv/pics/a", "B": "//SRV/pics/b", "C": "//srv/other"}}}

    def setUp(self):
        self.file = Path(tempfile.mkdtemp()) / "state.json"
        self.choices = Choices(self.file, 30)
        self.pool = Pool([])
        self.f = Folders(self.CFG, {}, self.pool, self.choices)

    def test_only_configured_shares(self):
        self.assertEqual(self.f.shares, ["//srv/pics", "//srv/other"])
        self.assertEqual(self.f.valid("//srv/pics/x/- y é/"), "//srv/pics/x/- y é")
        for bad in ("", "//srv", "//srv/secret/x", "//evil/pics", "//srv/pics/../secret", "//srv/pics/.",
                    "//srv/pics/a\\..\\b", "//srv/pics/a\0b", "//srv/pics/a:b", "//srv/pics/" + "a" * 1000):
            self.assertEqual(self.f.valid(bad), "", bad)

    def test_several_at_once(self):
        with mock.patch("frame.sources.Samba.start"):
            for n in range(7):
                self.f.choose(f"//srv/pics/{n}")
            self.f.choose("//srv/pics/a", "//srv/pics/0", "//srv/pics/a", "//srv/other/b", deep=False)
        self.assertEqual([(s.label, s.on, s.deep) for s in self.pool.sources],
                         [(str(n), False, True) for n in range(2, 7)]
                         + [("a", True, False), ("0", True, False), ("b", True, False)])
        self.assertEqual(len(Choices(self.file).folders), 8)

    def test_choose_remove_and_is_saved(self):
        with mock.patch("frame.sources.Samba.start"):
            self.f.choose("//srv/pics/one")
            first = self.pool.sources[0]
            self.f.choose("//srv/pics/two", deep=False)
            self.assertEqual([(s.label, s.on, s.deep) for s in self.pool.sources], [("one", False, True), ("two", True, False)])
            self.f.choose("//srv/pics/one", deep=False)
            self.assertTrue(first.gone)
            self.assertEqual([(s.label, s.on) for s in self.pool.sources], [("two", False), ("one", True)])
            self.assertTrue(self.f.remove("chosen://srv/pics/one"))
            self.assertFalse(self.f.remove("samba:A"))
            self.assertEqual([(s.label, s.on) for s in self.pool.sources], [("two", True)])
            for n in range(12):
                self.f.choose(f"//srv/pics/{n}")
        self.assertEqual(len(self.pool.sources), 8)
        self.assertEqual([f["path"][-2:] for f in Choices(self.file).folders][-1], "11")

    def test_remove_all(self):
        fixed = mock.Mock(id="samba:A", kind="samba", on=False, gone=False)
        self.pool.sources.append(fixed)
        with mock.patch("frame.sources.Samba.start"):
            for n in range(3):
                self.f.choose(f"//srv/pics/{n}")
        fixed.on = False
        self.f.remove_all()
        self.assertEqual((self.pool.sources, fixed.on), ([fixed], True))  # from config.toml: stays, and something must be on
        self.assertEqual(Choices(self.file).folders, [])
        self.f.remove_all()

    def test_old_state_file(self):
        self.file.write_text('{"seconds": 15, "off": ["samba:Family"], "order": "alphabetical", "folder": "//srv/pics/x",'
                             '"captions": "off", "brightness": 7, "fit": "bad"}')
        c = Choices(self.file, 30)
        self.assertEqual((c.folders, c.captions, c.brightness, c.fit),
                         ([{"path": "//srv/pics/x", "deep": True}], "off", 100, "auto"))
        self.assertEqual((c.language, c.view, c.seconds, c.order, c.overlay), ("nl", "photos", 15, "alphabetical", "off"))


class Forecast(unittest.TestCase):
    RAW = {"current": {"temperature_2m": 1.5, "apparent_temperature": -1, "weather_code": 3, "is_day": 0,
                       "wind_speed_10m": 9}, "daily": {"time": ["2026-01-01"], "weather_code": [71],
           "temperature_2m_max": [2], "temperature_2m_min": [-3], "precipitation_probability_max": [None]}}

    def wait(self, w, place):
        for _ in range(100):
            r = w.get(place)
            if r["data"] or r["failed"]:
                return r
            time.sleep(0.01)

    def test_keeps_old_data_when_offline(self):
        w = weather.Weather(weather.places({"Dorp": [52.1, 5.3]}))
        with mock.patch.object(w, "fetch", return_value=weather.simplify(self.RAW)) as fetch:
            self.assertEqual(self.wait(w, "Dorp")["data"]["days"][0]["min"], -3)
            w.get("Dorp")
            self.assertEqual(fetch.call_count, 1)  # still fresh
        w.next_try = 0
        with mock.patch.object(w, "fetch", side_effect=OSError("offline")):
            w.get("Dorp")
            time.sleep(0.05)
            r = w.get("Dorp")
        self.assertTrue(r["failed"] and r["data"])
        with mock.patch.object(w, "fetch", side_effect=OSError("offline")):
            self.assertIsNone(self.wait(w, "Utrecht")["data"])  # never another town's weather

    def test_air(self):
        hours = lambda n: [n] * 24 + [999]  # only today counts
        r = weather.air({"current": {"european_aqi": 61}, "hourly": {"birch_pollen": hours(70), "grass_pollen": hours(3), "alder_pollen": [None] * 24}})
        self.assertEqual(r, {"air": 3, "pollen": 3, "kinds": ["birch"]})
        self.assertEqual([weather.air({"current": {"european_aqi": n}})["air"] for n in (0, 20, 21, 100, 101, None)], [0, 0, 1, 4, 5, None])
        self.assertEqual(weather.air({"hourly": {"grass_pollen": hours(0)}}), {"air": None, "pollen": 0, "kinds": []})
        self.assertEqual(weather.air({}), {"air": None, "pollen": None, "kinds": []})

    def test_own_places_first(self):
        p = list(weather.places({"Dorp": [52.1, 5.3]}))
        self.assertEqual((p[0], len(p)), ("Dorp", 16))


if __name__ == "__main__":
    unittest.main()
