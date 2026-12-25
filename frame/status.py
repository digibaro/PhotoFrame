"""How the Pi and its connections are doing, for the status screen."""
import re
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path

INTERNET = ("commons.wikimedia.org", 443)


def read(path):
    try:
        return Path(path).read_text().strip()
    except OSError:
        return ""


def reachable(targets, wait=3):
    """Which of these (host, port) pairs answer; never takes much longer than `wait`."""
    answers = {}

    def ask(target):
        try:
            socket.create_connection(target, timeout=wait).close()
            answers[target] = True
        except OSError:
            pass

    threads = [threading.Thread(target=ask, args=(t,), daemon=True) for t in targets]
    for t in threads:
        t.start()
    end = time.monotonic() + wait
    for t in threads:
        t.join(max(0, end - time.monotonic()))
    return [t in answers for t in targets]


def address():
    """The Pi's own address. Nothing is sent: this only asks which way traffic would go."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))
            return s.getsockname()[0]
        except OSError:
            return ""


def wifi():
    """Channel, band in GHz and strength in dBm of the Wi-Fi; None when it is not connected."""
    for card in Path("/sys/class/net").glob("*/wireless"):
        try:
            text = subprocess.run(["/usr/sbin/iw", "dev", card.parent.name, "link"],
                                  capture_output=True, text=True, errors="replace", timeout=3).stdout
        except (OSError, subprocess.TimeoutExpired):
            continue
        found = read_wifi(text)
        if found:
            return found
    return None


def read_wifi(text):
    freq, signal = re.search(r"^\s*freq: (\d+)", text, re.M), re.search(r"^\s*signal: (-?\d+) dBm", text, re.M)
    if not freq or not signal:
        return None
    mhz, dbm = int(freq[1]), int(signal[1])
    band, start = ("2.4", 2407) if mhz < 2500 else ("5", 5000) if mhz < 5925 else ("6", 5950)
    return {"channel": 14 if mhz == 2484 else (mhz - start) // 5, "band": band, "dbm": dbm,
            "level": "good" if dbm >= -60 else "average" if dbm >= -70 else "bad"}


def power_ok():
    """False when the power supply is too weak now; None when unknown."""
    for name in Path("/sys/class/hwmon").glob("*/name"):
        if read(name) == "rpi_volt":
            return {"0": True, "1": False}.get(read(name.parent / "in0_lcrit_alarm"))
    return None


def status(servers, folder, started):
    """servers: (name, port) of the shares in use."""
    servers = list(dict.fromkeys(servers))
    *up, internet = reachable([*servers, INTERNET])
    heat = read("/sys/class/thermal/thermal_zone0/temp")
    memory = dict(line.split(":", 1) for line in read("/proc/meminfo").splitlines())
    disk = shutil.disk_usage(folder)
    return {"servers": [{"name": s[0], "ok": ok} for s, ok in zip(servers, up)],
            "internet": internet, "address": address(), "wifi": wifi(), "power_ok": power_ok(),
            "temperature": int(heat) / 1000 if heat else None,
            "memory_free": round(int(memory["MemAvailable"].split()[0]) / int(memory["MemTotal"].split()[0]) * 100),
            "disk_free": disk.free, "disk_total": disk.total, "running": int(time.monotonic() - started)}
