#!/usr/bin/python3 -I
"""Shows PhotoFrame full screen in Chromium, and starts the browser again when it hangs.

Used in two ways:
- by frame/__main__.py, when PhotoFrame runs under your own account;
- as the command /usr/local/bin/photoframe, when PhotoFrame runs as a service under its own user. That user
  cannot reach the desktop, so this part runs under yours. tools/install_service.sh puts a copy there that
  only root can change. So this file must not import anything else of PhotoFrame.
"""
import fcntl
import json
import logging
import os
import signal
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

SERVICE = "photoframe.service"
PORT = 8080


def start_chromium(port, profile):
    env = dict(os.environ)
    env.setdefault("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    env.setdefault("WAYLAND_DISPLAY", "wayland-0")
    return subprocess.Popen(
        ["chromium", "--kiosk", "--ozone-platform=wayland", "--no-first-run",
         "--noerrdialogs", "--disable-pinch", "--overscroll-history-navigation=0",
         "--password-store=basic", "--disk-cache-size=1000000", "--disable-sync",
         "--disable-accelerated-video-decode",  # with the video chip of the Pi some TV channels freeze or stay black
         "--disable-features=Translate",  # otherwise it offers to translate the page
         f"--user-data-dir={profile}", f"http://127.0.0.1:{port}/"],
        env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class Browser:
    """Keeps the page on the screen. Chromium sometimes hangs on a white window,
    for example at boot, so it is restarted when the page stops reporting."""
    first_limits = (40, 60, 90, 120)  # seconds for the page to appear, per attempt
    silent_limit = 60                 # the page reports every 10 seconds

    def __init__(self, port, profile, last_report):
        """last_report: a function that gives when the page last asked for something (time.monotonic), or None."""
        self.port, self.profile, self.last_report, self.attempt = port, profile, last_report, 0
        self.start()

    def start(self):
        self.started = time.monotonic()
        self.loaded = False
        self.process = start_chromium(self.port, self.profile)

    def stop(self):
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(8)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(8)

    def check(self):
        """Restart the browser if needed; return False when it was closed normally."""
        now, report, code = time.monotonic(), self.last_report(), self.process.poll()
        if report and report < self.started:  # from the browser before this one
            report = None
        if report and not self.loaded:
            self.loaded, self.attempt = True, 0
            logging.info("browser: page shown after %d s", report - self.started)
        if code == 0 and self.loaded:
            return False
        if code is not None:
            why = f"stopped with code {code}"
        elif report and now - report > self.silent_limit:
            why = "the page stopped responding"
        elif not report and now - self.started > self.first_limits[min(self.attempt, 3)]:
            why = "the page did not appear"
        else:
            return True
        logging.warning("browser: %s; starting it again", why)
        self.stop()
        if code is not None:
            time.sleep(min(30, 2 + 5 * self.attempt))  # do not spin if it cannot start
        self.attempt += 1
        self.start()
        return True


# ---- the command photoframe ----

class Service:
    """The part of PhotoFrame that runs under its own user."""

    def __init__(self, port):
        self.port, self.report, self.answers = port, None, False

    def ask(self):
        """Ask when the page last reported. The last answer stays while the service starts again."""
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/api/alive", timeout=5) as r:
                seconds = json.loads(r.read(1000))["page_seconds_ago"]
            self.answers = True
            if seconds is not None:
                self.report = time.monotonic() - seconds
        except (OSError, ValueError, KeyError):
            self.answers = False

    def stopped(self):
        state = subprocess.run(["systemctl", "is-active", SERVICE], capture_output=True, text=True).stdout.strip()
        return state in ("inactive", "failed")


def systemctl(action):
    return subprocess.run(["systemctl", "--no-ask-password", action, SERVICE]).returncode


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    if sys.argv[1:] == ["stop"]:
        return systemctl("stop")
    if sys.argv[1:]:
        print("Use:  photoframe        start PhotoFrame\n      photoframe stop   stop it")
        return 2
    lock = open(Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}") / "photoframe.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print("PhotoFrame is already running.")
        return 0
    if systemctl("start"):
        return 1
    stop = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())
    service = Service(PORT)
    for _ in range(60):  # the browser would show an error when it is too early
        service.ask()
        if service.answers or stop.wait(1):
            break
    profile = Path.home() / ".local/share/photoframe/chromium"
    profile.mkdir(parents=True, exist_ok=True)
    browser = Browser(PORT, profile, lambda: service.report)
    try:
        while not stop.wait(1):
            service.ask()
            if not service.answers and service.stopped():  # closed on the screen, or with: photoframe stop
                break
            if not browser.check():  # the window was closed
                systemctl("stop")
                break
    finally:
        browser.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
