#!/usr/bin/python3
"""Restarts the driver of the 7 inch touchscreen when it is stuck after a boot.

At the start the Linux driver ignores all touches with as many fingers as the chip
reports at that moment, until that number changes. When the chip wrongly reports a
finger, a normal touch does nothing. See README.md."""
import argparse
import ctypes
import fcntl
import os
import struct
import subprocess
import sys
import time
from pathlib import Path

DRIVER = Path("/sys/bus/i2c/drivers/edt_ft5x06")
SETTINGS = {"TOUCH_WAIT": (30, 1, 120), "TOUCH_SETTLE": (3, 1, 60), "TOUCH_TRIES": (3, 0, 10)}  # default, lowest, highest
SIZE = 800, 480
MOST = 10  # fingers; the chip reports 15 until the first touch after its start, and that blocks nothing


def settings(env):
    found = {}
    for name, (default, low, high) in SETTINGS.items():
        try:
            found[name] = min(high, max(low, int(env.get(name, default))))
        except ValueError:
            print(f"{name} is not a number; using {default}")
            found[name] = default
    return found


class Message(ctypes.Structure):
    _fields_ = [("addr", ctypes.c_uint16), ("flags", ctypes.c_uint16), ("len", ctypes.c_uint16), ("buf", ctypes.POINTER(ctypes.c_uint8))]


class Transfer(ctypes.Structure):
    _fields_ = [("messages", ctypes.POINTER(Message)), ("count", ctypes.c_uint32)]


class Touch:
    """The touch chip and its driver."""

    def device(self):
        return next((d.name for d in DRIVER.glob("*-0038")), None)

    def event(self):
        name = self.device()
        found = sorted((DRIVER / name).glob("input/input*/event*")) if name else []
        return Path("/dev/input") / found[0].name if found else None

    def wait(self, seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            path = self.event()
            if path and path.exists():
                return True
            time.sleep(0.2)
        return False

    def linux_felt(self):
        """Did Linux process a touch since the driver started? Then the driver is not stuck."""
        with open(self.event(), "rb") as f:
            place = []
            for axis in (0, 1):
                data = bytearray(24)
                fcntl.ioctl(f, 0x80184540 + axis, data)
                place.append(struct.unpack("6i", data)[0])
        return any(place)

    def frame(self):
        """(fingers, x, y) as the chip reports them; only reads. None when that fails."""
        name = self.device()
        with open(f"/dev/i2c-{name.split('-')[0]}", "rb+", buffering=0) as f:
            for _ in range(5):
                ask, answer = (ctypes.c_uint8 * 1)(0), (ctypes.c_uint8 * 7)()
                both = (Message * 2)(Message(0x38, 0, 1, ask), Message(0x38, 1, 7, answer))
                try:
                    fcntl.ioctl(f, 0x0707, Transfer(both, 2))
                except OSError:  # the driver uses the same wires at this moment
                    time.sleep(0.03)
                    continue
                d = bytes(answer)
                # the screen is mounted upside down, so the chip counts from the other corner
                return d[2] & 15, SIZE[0] - 1 - ((d[3] & 15) << 8 | d[4]), SIZE[1] - 1 - ((d[5] & 15) << 8 | d[6])

    def restart(self):
        """Let go of the chip and take it again: the driver then also resets it."""
        name = self.device()
        (DRIVER / "unbind").write_text(name)
        time.sleep(0.5)
        for left in (2, 1, 0):  # it must come back, or there is no touch at all
            try:
                (DRIVER / "bind").write_text(name)
                return
            except OSError as exc:
                print(f"the driver did not start: {exc}")
                if not left:
                    raise
                time.sleep(2)


def look(touch, pause=0.5, times=6):
    """('ok' | 'stuck' | 'no answer', a text for the log)"""
    frames = []
    for i in range(times):
        if i:
            time.sleep(pause)
        if touch.linux_felt():
            return "ok", "Linux receives touches"
        frames.append(touch.frame())
        if frames[-1] and not 0 < frames[-1][0] <= MOST:
            return "ok", "the chip reports no finger" if not frames[-1][0] else "not touched since the start"
    good = [f for f in frames if f]
    if len(good) < 2:
        return "no answer", "the chip does not answer"
    count, x, y = good[-1]
    where = f"{count} finger(s), the first at {x}, {y} (from the left and the top)"
    return "stuck", f"the chip keeps reporting {where}, and Linux ignores all touches"


def repair(touch, wait, settle, tries):
    if not touch.wait(wait):
        print(f"no touchscreen found within {wait} s")
        return 1
    for attempt in range(tries + 1):
        time.sleep(settle)
        result, text = look(touch)
        print(f"{result}: {text}")
        if result == "ok":
            if attempt:
                print(f"repaired after {attempt} restart(s) of the driver")
            return 0
        if attempt < tries:
            print(f"restarting the touch driver, {attempt + 1} of {tries}")
            touch.restart()
            if not touch.wait(10):
                print("the touchscreen did not come back")
                return 1
    print("not repaired; does something press on the screen at that place?")
    return 1


def main():
    ap = argparse.ArgumentParser(description="Checks the touchscreen, and restarts its driver when it is stuck.")
    ap.add_argument("--check", action="store_true", help="only look")
    ap.add_argument("--force", action="store_true", help="restart the driver now, also when it is not stuck")
    args = ap.parse_args()
    sys.stdout.reconfigure(line_buffering=True)
    s, touch = settings(os.environ), Touch()
    if args.check:
        if not touch.wait(1):
            print("no touchscreen found")
            return 1
        result, text = look(touch)
        print(f"{result}: {text}")
        return int(result != "ok")
    if os.geteuid():
        print("this needs sudo")
        return 1
    if args.force:
        if not touch.wait(1):
            print("no touchscreen found")
            return 1
        print("restarting the touch driver")
        touch.restart()
    code = repair(touch, s["TOUCH_WAIT"], s["TOUCH_SETTLE"], s["TOUCH_TRIES"])
    subprocess.run(["journalctl", "--sync"], check=False)  # also kept when the power is pulled now
    return code


if __name__ == "__main__":
    sys.exit(main())
