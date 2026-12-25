"""How the Pi and its connections are doing, for the status screen."""
import shutil
import socket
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
            "internet": internet, "address": address(), "power_ok": power_ok(),
            "temperature": int(heat) / 1000 if heat else None,
            "memory_free": round(int(memory["MemAvailable"].split()[0]) / int(memory["MemTotal"].split()[0]) * 100),
            "disk_free": disk.free, "disk_total": disk.total, "running": int(time.monotonic() - started)}
