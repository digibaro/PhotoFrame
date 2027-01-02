"""Prepare photos: read their details, and make a JPEG of exactly the screen size."""
import io
import math
import re

from PIL import Image, ImageEnhance, ImageFilter, ImageOps, IptcImagePlugin
from pillow_heif import register_heif_opener

register_heif_opener()
Image.MAX_IMAGE_PIXELS = 120_000_000

# Only these are opened. Pillow knows many more, and for EPS it even starts another program (Ghostscript).
FORMATS = ("JPEG", "PNG", "WEBP", "GIF", "BMP", "TIFF", "HEIF", "AVIF")

FITS = ("auto", "whole", "fill")
MAX_CROP = 0.25  # "auto" fills the screen when at most this part would be cut off
CAMERA_TEXT = re.compile(r"\W*(olympus|sony dsc|dcim|digital camera|samsung|minolta|konica|kodak|"
                         r"exif|default|untitled|screenshot|(img|dsc|dscn|p|pict)[_-]?\d+)", re.I)
NAME_DATE = re.compile(r"(?<!\d)((?:19|20)\d\d)[-_.]?(0[1-9]|1[0-2])[-_.]?(0[1-9]|[12]\d|3[01])(?!\d)")


def open_picture(data):
    """Every picture from a share, the internet or a phone must be opened with this."""
    return Image.open(io.BytesIO(data), formats=FORMATS)


def exif_date(value):
    m = re.match(r"\s*(\d{4})[:\-/.](\d\d)[:\-/.](\d\d)(?:[ T](\d\d):(\d\d)(?::(\d\d))?)?", str(value))
    if not m or not (1826 <= int(m[1]) <= 2200 and 1 <= int(m[2]) <= 12 and 1 <= int(m[3]) <= 31):
        return ""
    return f"{m[1]}-{m[2]}-{m[3]} {m[4] or '00'}:{m[5] or '00'}:{m[6] or '00'}"


def date_from_name(name):
    m = NAME_DATE.search(name)
    return "-".join(m.groups()) if m else ""


def taken(exif):
    inner = exif.get_ifd(0x8769)
    for value in (inner.get(0x9003), inner.get(0x9004), exif.get(306)):
        if value and (found := exif_date(value)):
            return found
    return ""


def position(exif):
    gps = exif.get_ifd(0x8825)
    try:
        spot = []
        for ref, key, negative, limit in ((1, 2, "S", 90), (3, 4, "W", 180)):
            d, m, s = (float(x) for x in gps[key])
            value = (d + m / 60 + s / 3600) * (-1 if str(gps[ref]).strip().upper() == negative else 1)
            if not math.isfinite(value) or abs(value) > limit:
                return None
            spot.append(round(value, 4))
        return spot if any(abs(v) > 0.001 for v in spot) else None
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        return None


def description(im, exif):
    """The text somebody wrote with the photo, not what cameras put there."""
    found = [exif.get(270)]
    try:
        found.append((IptcImagePlugin.getiptcinfo(im) or {}).get((2, 120)))
    except Exception:
        pass
    for text in found:
        if isinstance(text, list):
            text = text[0] if text else ""
        if isinstance(text, str):
            try:
                text = text.encode("latin-1").decode("utf-8")
            except UnicodeError:
                pass
        elif isinstance(text, bytes):
            text = text.decode("utf-8", "replace")
        text = " ".join(str(text or "").replace("\0", " ").split())[:150]
        if text and not CAMERA_TEXT.match(text):
            return text
    return ""


def load(data, size, behind="black"):
    """Return (the upright picture, its details). Large JPEGs may come smaller, but not below `size`."""
    with open_picture(data) as im:
        if im.width * im.height > Image.MAX_IMAGE_PIXELS:
            raise ValueError("picture is too large")
        details = {"taken": "", "spot": None, "text": ""}
        try:
            exif = im.getexif()
            details = {"taken": taken(exif), "spot": position(exif), "text": description(im, exif)}
        except Exception:  # damaged details; the picture itself can still be good
            pass
        im.draft("RGB", size)
        im = ImageOps.exif_transpose(im)
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            im = Image.alpha_composite(Image.new("RGBA", im.size, behind), im)
        return im.convert("RGB"), details


def enlarge(data, most=3200, behind="black"):
    """The picture with much more detail, to zoom in on."""
    im, _ = load(data, (most, most), behind)
    im.thumbnail((most, most), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=88)
    return buf.getvalue()


def logo(data, width=288, height=160):
    """A logo in the middle of a tile, as PNG. Around it: the colour of its corner, or what it is best seen on."""
    im = open_picture(data)
    im.draft("RGB", (width, height))
    im = im.convert("RGBA")
    corner, opposite = im.getpixel((0, 0)), im.getpixel((im.width - 1, im.height - 1))
    if min(corner[3], opposite[3]) == 255 and all(abs(a - b) < 12 for a, b in zip(corner, opposite)):
        behind, room = corner[:3], 0
    else:
        seen = [grey for grey, alpha in zip(im.convert("L").resize((40, 40)).tobytes(),
                                            im.getchannel("A").resize((40, 40)).tobytes()) if alpha > 128]
        white = sum(grey > 235 for grey in seen) > 0.6 * len(seen)  # a white logo needs something dark behind it
        behind, room = (35, 44, 55) if white else (255, 255, 255), 12
    front = ImageOps.contain(im, (width - 2 * room, height - 2 * room), Image.Resampling.LANCZOS)
    tile = Image.new("RGB", (width, height), behind)
    tile.paste(front, ((width - front.width) // 2, (height - front.height) // 2), front)
    buf = io.BytesIO()
    tile.save(buf, "PNG")
    return buf.getvalue()


def prepare(data, width, height):
    """Return (a smaller upright JPEG that still covers the screen, the photo's details)."""
    im, details = load(data, (width * 2, height * 2))
    scale = min(1, max(width / im.width, height / im.height) * 1.1, 4000 / max(im.size))
    if scale < 1:
        im = im.resize((max(1, round(im.width * scale)), max(1, round(im.height * scale))),
                       Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=88)
    return buf.getvalue(), details


def show(base, width, height, fit="auto"):
    """Make the picture for the screen from what prepare() returned."""
    im = open_picture(base).convert("RGB")
    screen, ratio = width / height, im.width / im.height
    cut = 1 - min(screen, ratio) / max(screen, ratio)
    if fit == "fill" or (fit == "auto" and cut <= MAX_CROP):
        # a little above the middle: heads are usually in the upper part
        out = ImageOps.fit(im, (width, height), Image.Resampling.LANCZOS, centering=(0.5, 0.4))
    else:  # whole picture over a dark, blurred copy of itself
        small = ImageOps.fit(im, (width // 8, height // 8))
        back = small.filter(ImageFilter.GaussianBlur(5)).resize((width, height))
        out = ImageEnhance.Brightness(back).enhance(0.45)
        front = ImageOps.contain(im, (width, height), Image.Resampling.LANCZOS)
        out.paste(front, ((width - front.width) // 2, (height - front.height) // 2))
    buf = io.BytesIO()
    out.save(buf, "JPEG", quality=88)
    return buf.getvalue()


def header_date(data):
    """The date taken from (the first part of) a file; '' if it has none."""
    return taken(open_picture(data).getexif())
