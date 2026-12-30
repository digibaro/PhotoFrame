"""The folders of the share that were chosen on the screen."""
import logging

from .sources import Samba


class Folders:
    """The folders chosen on the screen. Only shares named in config.toml can be opened."""

    def __init__(self, cfg, env, pool, choices):
        self.cfg, self.env, self.pool, self.choices = cfg, env, pool, choices
        self.shares = []
        for path in cfg["samba"].get("folders", {}).values():
            share = self.samba(path).share()
            if share and share.lower() not in [s.lower() for s in self.shares]:
                self.shares.append(share)

    most = 8  # chosen folders; the oldest makes room

    def samba(self, path, label="", deep=True):
        return Samba(self.cfg, label, path, self.env.get("FRAME_SMB_USER", ""),
                     self.env.get("FRAME_SMB_PASSWORD", ""), deep=deep)

    def valid(self, path):
        """Return the tidy path, or '' when it is not on an allowed share."""
        parts = [p for p in path.split("/") if p]
        strange = any(p.strip(". ") == "" or set(p) & set('\\:*?"<>|') or min(p) < " " for p in parts)
        if strange or len(path) > 1000 or len(parts) < 2:
            return ""
        allowed = "//" + "/".join(parts[:2]).lower() in [s.lower() for s in self.shares]
        return "//" + "/".join(parts) if allowed else ""

    def browse(self, path):
        if not path:  # the start: where the pictures come from now
            on = [s.path() for s in self.pool.sources if s.kind == "samba" and s.on]
            path = (on or self.shares or [""])[0]
        path = self.valid(path)
        if not path:
            return {"path": "", "shares": self.shares, "folders": [], "photos": 0, "problem": ""}
        reply = {"path": path, "shares": self.shares, "folders": [], "photos": 0, "problem": ""}
        source = self.samba(path)
        try:
            reply["folders"], reply["photos"] = source.browse()
        except Exception as exc:
            logging.warning("browse: %s: %s", type(exc).__name__, exc)
            reply["problem"] = source.problem(exc)
        return reply

    def add(self, path, deep=True, on=True):
        """Make a chosen folder a group of pictures."""
        source = self.samba(path, path.rsplit("/", 1)[-1], deep)
        source.id, source.on = "chosen:" + path, on
        with self.pool.lock:
            self.pool.sources = [s for s in self.pool.sources if not s.gone] + [source]
        return source

    def take_away(self, id_):
        with self.pool.lock:
            for s in self.pool.sources:
                if s.id == id_:
                    s.on, s.gone = False, True
            self.pool.sources = [s for s in self.pool.sources if not s.gone]
        self.choices.folders = [f for f in self.choices.folders if "chosen:" + f["path"] != id_]

    def forget(self, id_):
        self.take_away(id_)
        if self.pool.store:
            self.pool.store.drop(id_)
        if self.pool.bookmarks:
            self.pool.bookmarks.drop(id_)

    def save(self):
        self.choices.off = {s.id for s in self.pool.sources if not s.on}
        self.choices.save()

    def choose(self, *paths, deep=True):
        paths = list(dict.fromkeys(paths))
        for s in self.pool.sources:  # show only these folders
            s.on = False
        for path in paths:
            self.take_away("chosen:" + path)
        while len(self.choices.folders) + len(paths) > self.most:
            self.forget("chosen:" + self.choices.folders[0]["path"])
        self.choices.view = "photos"
        for path in paths:
            self.choices.folders.append({"path": path, "deep": deep})
            self.add(path, deep).start()
        self.save()

    def remove(self, id_):
        if id_ not in ["chosen:" + f["path"] for f in self.choices.folders]:
            return False
        self.forget(id_)
        self.keep_one_on()
        return True

    def remove_all(self):
        """Take all chosen folders off the list; those in config.toml stay."""
        for f in list(self.choices.folders):
            self.forget("chosen:" + f["path"])
        self.keep_one_on()

    def keep_one_on(self):
        if self.pool.sources and not any(s.on for s in self.pool.sources):  # something must be on
            next((s for s in self.pool.sources if s.kind == "samba"), self.pool.sources[0]).on = True
        self.save()
