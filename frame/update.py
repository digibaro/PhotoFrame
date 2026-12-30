"""Gets a newer version from where this copy was cloned (git remote "origin"), only when somebody asks on
the screen. The new version is tried in a folder of its own first; the running one is replaced only when
that works. Own changes to the program are never overwritten."""
import logging
import os
import re
import subprocess
import sys
import tarfile
import tempfile
import threading
from pathlib import Path

from .sources import clean

# Two small programs, run by a Python of their own: getting the packages, and trying whether the new version starts
PIP = ("import frame, sys, runpy; sys.argv = ['pip', 'install', '-q', '-r', sys.argv[1]]; "
       "runpy.run_module('pip', run_name='__main__')")
TRY = "import sys; from frame.__main__ import load_config; load_config(sys.argv[1] or None)"


class Problem(Exception):
    """Something the screen has a text for."""


def home_page(base):
    """The public address of this program, for services that ask who made it; '' when it has none on GitHub."""
    try:
        r = subprocess.run(["git", "-C", str(base), "remote", "get-url", "origin"],
                           capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    found = re.search(r"github\.com[:/]([\w.-]+/[\w.-]+?)(?:\.git)?/?$", r.stdout.strip())
    return f"https://github.com/{found[1]}" if found else ""


class Update:
    def __init__(self, base, version, config=""):
        self.base, self.version, self.config = Path(base), version, str(config or "")
        self.lock, self.commit, self.restart = threading.Lock(), "", lambda: None
        self.now = {"busy": "", "problem": "", "version": "", "news": [], "checked": False}

    def git(self, *args, binary=False):
        r = subprocess.run(["git", "-C", str(self.base), *args], capture_output=True, stdin=subprocess.DEVNULL,
                           timeout=120, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
        if r.returncode:
            raise subprocess.CalledProcessError(r.returncode, args[0], stderr=r.stderr)
        return r.stdout if binary else r.stdout.decode("utf-8", "replace").strip()

    def older(self, a, b):
        """Whether commit `a` is part of the history of `b`."""
        try:
            self.git("merge-base", "--is-ancestor", a, b)
            return True
        except subprocess.CalledProcessError:
            return False

    def report(self):
        return dict(self.now)

    def start(self, what):
        """what: check or install. Returns False when that cannot be done now."""
        with self.lock:
            if self.now["busy"] or what == "install" and not self.commit:
                return False
            self.now = {**self.now, "busy": what, "problem": ""}
        threading.Thread(target=self.run, args=(what,), daemon=True).start()
        return True

    def run(self, what):
        result = {}
        try:
            result = self.check() if what == "check" else self.install()
        except Problem as exc:
            result = {"problem": str(exc), "version": ""}
        except Exception as exc:
            detail = (getattr(exc, "stderr", b"") or b"").decode("utf-8", "replace").strip()[-300:]
            logging.warning("update: %s: %s %s", what, type(exc).__name__, detail)
            result = {"problem": "not reachable" if what == "check" else "update failed", "version": ""}
        if result.get("problem"):
            self.commit = ""
        self.now = {**self.now, "busy": "", "checked": True, **result}

    def check(self):
        self.commit = ""
        try:
            branch = self.git("symbolic-ref", "--short", "HEAD")
            self.git("remote", "get-url", "origin")
        except (subprocess.CalledProcessError, OSError):
            raise Problem("no git copy") from None
        self.git("fetch", "--quiet", "origin", branch)
        new = self.git("rev-parse", "FETCH_HEAD")
        if self.older(new, "HEAD"):
            return {"version": "", "news": []}
        if self.git("status", "--porcelain", "--untracked-files=no") or not self.older("HEAD", new):
            raise Problem("own changes")
        found = re.search(r'^VERSION = "([\d.]{1,20})"', self.git("show", f"{new}:frame/__init__.py"), re.M)
        news = [clean(line, 90) for line in self.git("log", "--format=%s", "-n", "4", f"HEAD..{new}").splitlines()]
        self.commit = new
        return {"version": found[1] if found else new[:7], "news": news}

    def install(self):
        new = self.commit
        with tempfile.TemporaryDirectory() as folder:
            archive = Path(folder) / "new.tar"
            archive.write_bytes(self.git("archive", new, binary=True))
            fresh = Path(folder) / "new"
            with tarfile.open(archive) as tar:
                tar.extractall(fresh, filter="data")
            needs = fresh / "requirements.txt"
            if needs.read_bytes() != (self.base / "requirements.txt").read_bytes():
                self.python(PIP, needs, cwd=self.base, timeout=900)
            config = self.config or (self.base / "config.toml" if (self.base / "config.toml").exists() else "")
            self.python(TRY, config, cwd=fresh, timeout=120)
        if self.git("status", "--porcelain", "--untracked-files=no"):
            raise Problem("own changes")
        self.git("merge", "--ff-only", "--quiet", new)
        logging.info("update: from %s to %s", self.version, self.now["version"])
        self.restart()
        return {"busy": "restart"}

    def python(self, code, value, cwd, timeout):
        env = {**os.environ, "PYTHONPATH": str(cwd), "PYTHONDONTWRITEBYTECODE": "1"}
        subprocess.run([sys.executable, "-c", code, str(value)], cwd=cwd, env=env, check=True, timeout=timeout,
                       capture_output=True, stdin=subprocess.DEVNULL)
