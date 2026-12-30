"""Photos that family and friends send to a Telegram bot. Nothing on the Pi can be reached from
outside: it asks Telegram itself. Only people allowed on the screen can send; names and texts
are not trusted, and pictures are decoded and made again, without the place where they were taken."""
import json
import logging
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, deque
from datetime import datetime
from pathlib import Path

from .imaging import enlarge, prepare
from .memory import write_json
from .sources import Source, clean
from .telegram_texts import KEYS, TEXTS

API = "https://api.telegram.org"
BIG = 20_000_000  # Telegram gives bots no larger files
STEER = ("previous", "pause", "play", "next")
DAY = 86400
TROUBLES = {401: "token refused", 404: "token refused", 409: "used by another program"}  # by the code of Telegram
LATE = 60  # seconds; an older wish, from when the Pi was off, is not done any more


def plain(text):
    return "".join(c for c in text.lower() if c.isalpha())


def file_of(m):
    """The photo in a message, in the largest size, or a picture sent as a file; '' when there is none."""
    if m.get("photo"):
        return max(m["photo"], key=lambda p: p.get("width", 0) * p.get("height", 0))["file_id"]
    document = m.get("document") or {}
    return document["file_id"] if str(document.get("mime_type", "")).startswith("image/") else ""


class Refused(Exception):
    """Telegram said no; the message never contains the token."""

    def __init__(self, code, wait=0):
        super().__init__(f"Telegram answered {code}")
        self.code, self.wait = code, wait


class Family(Source):
    kind = "family"
    most_waiting, most_people = 5, 50
    again = 1800  # seconds before the same photo comes back, while other groups are on

    def __init__(self, cfg, token, folder, language=lambda: "nl", alone=lambda: False):
        super().__init__(cfg, "Sent photos")
        self.token, self.folder, self.language, self.alone = token, Path(folder), language, alone
        self.most = max(1, int(cfg.get("telegram", {}).get("most", 500)))
        self.lock, self.name, self.trouble, self.dropped = threading.RLock(), "", "", lambda: None
        self.screens, self.remote = list(cfg.get("screens", [])), lambda wish: None
        self.wanted = None  # asked for on the screen, with a tap on the notice
        self.fresh, self.news, self.seen, self.thanked = deque(), None, {}, deque(maxlen=50)
        self.book = {"next": 0, "last": 0, "people": {}, "waiting": {}, "blocked": [], "photos": []}
        try:
            saved = json.loads((self.folder / "family.json").read_text())
            if all(type(saved.get(k)) is type(v) for k, v in self.book.items()):
                self.book = saved
            else:
                logging.warning("ignored a damaged family.json")
        except FileNotFoundError:
            pass
        except (ValueError, AttributeError):
            logging.warning("ignored a damaged family.json")
        self.status = "ok" if self.book["photos"] else "no photos yet"

    def save(self):
        write_json(self.folder / "family.json", self.book)
        (self.folder / "family.json").chmod(0o600)

    # ---- Telegram ----

    def open(self, address, most, body=None, timeout=20):
        headers = {"User-Agent": "PhotoFrame/0.1", "Content-Type": "application/json"}
        req = urllib.request.Request(f"{API}/{address}", body, headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = r.read(most + 1)
        except urllib.error.HTTPError as exc:
            wait = 0
            try:
                wait = int(json.loads(exc.read(10_000))["parameters"]["retry_after"])
            except Exception:
                pass
            raise Refused(exc.code, wait) from None
        if len(data) > most:
            raise ValueError("too large")
        return data

    def call(self, method, patience=20, /, **values):
        answer = self.open(f"bot{self.token}/{method}", 5_000_000, json.dumps(values).encode(), patience)
        return json.loads(answer)["result"]

    def say(self, person, text, language="nl", **more):
        try:
            self.call("sendMessage", chat_id=person, text=TEXTS[language][text], **more)
        except Exception as exc:
            logging.info("telegram: could not answer: %s", type(exc).__name__)

    def poll(self, stop):
        failed = 0
        while not stop.is_set():
            wait = 0
            try:
                self.name = self.name or clean(self.call("getMe")["username"], 40)
                patience = 0 if self.trouble else 50  # after trouble: hear at once that it works again
                updates = self.call("getUpdates", 65, offset=self.book["next"], limit=20, timeout=patience,
                                    allowed_updates=["message"])
                for update in updates:
                    self.take(update)
                failed, self.trouble = 0, ""
                continue
            except Refused as exc:
                self.trouble = TROUBLES.get(exc.code, "not reachable")
                logging.warning("%s", exc)
                wait = exc.wait
            except Exception as exc:  # only the kind: a message could contain the token
                self.trouble = "not reachable"
                logging.warning("telegram: %s", type(exc).__name__)
            failed += 1
            stop.wait(max(wait, min(300, 5 * 2 ** min(failed, 6))))

    # ---- messages ----

    def take(self, update):
        try:
            self.message(update.get("message") or {})
        except (Refused, OSError) as exc:
            if isinstance(exc, Refused) and exc.code in (400, 404):  # the file is gone or too large
                self.answer_failed(update)
            else:
                raise  # Telegram gives the message again later
        except Exception as exc:
            logging.warning("telegram: a message was skipped: %s", type(exc).__name__)
            self.answer_failed(update)
        with self.lock:
            self.book["next"] = update["update_id"] + 1
            self.save()

    def answer_failed(self, update):
        person = str(((update.get("message") or {}).get("from") or {}).get("id"))
        if person in self.book["people"]:
            self.say(person, "failed", self.book["people"][person]["language"])

    def message(self, m):
        sender, chat = m.get("from") or {}, m.get("chat") or {}
        if chat.get("type") != "private" or sender.get("is_bot") or not isinstance(sender.get("id"), int):
            return
        person = str(sender["id"])
        if person in self.book["blocked"]:
            return
        language = "nl" if str(sender.get("language_code") or self.language()).startswith("nl") else "en"
        known = self.book["people"].get(person)
        text, file = str(m.get("text") or ""), file_of(m)
        if not known:
            self.ask_to_join(person, sender, language)
        elif text.split("@")[0].strip().lower() in ("/weg", "/undo"):
            self.undo(person, language)
        elif text and known.get("control"):
            self.steer(person, known["language"], text, int(m.get("date") or 0))
        elif not file:
            self.say(person, "welcome" if text.startswith("/") else "only", language)
        else:
            self.receive(person, known["name"], m, file)
            album = m.get("media_group_id")
            if not album or album not in self.thanked:  # once for photos sent together
                self.thanked.append(album)
                self.say(person, "thanks", language)

    def ask_to_join(self, person, sender, language):
        """Somebody new comes on the list of the screen, where they are allowed or refused."""
        with self.lock:
            waiting = self.book["waiting"]
            if person in waiting:
                return
            if len(waiting) >= self.most_waiting:  # requests of more than a day old make room
                for old in [i for i, w in waiting.items() if time.time() - w.get("time", 0) > DAY]:
                    del waiting[old]
            if len(waiting) >= self.most_waiting:
                return
            name = " ".join(str(sender.get(k) or "") for k in ("first_name", "last_name"))
            waiting[person] = {"time": int(time.time()), "name": clean(name, 30) or "?",
                               "user": clean(sender.get("username") or "", 32), "language": language}
        self.say(person, "ask", language)

    def undo(self, person, language):
        mine = [p for p in self.book["photos"] if p["person"] == person]
        if mine:
            self.drop([mine[-1]["id"]])
        self.say(person, "gone" if mine else "none", language)

    def steer(self, person, language, text, sent):
        """A tap on one of the buttons on the phone; for any other text the buttons are sent again."""
        keys = KEYS[language]
        wish = next((k for k in (*STEER, *self.screens) if plain(keys[k]) == plain(text)), "")
        if not wish:
            self.say(person, "remote", language, reply_markup=self.keyboard(language))
        elif time.time() - sent <= LATE:
            self.remote(wish)
            self.say(person, "done")

    def receive(self, person, name, m, file):
        """Get a photo from Telegram and keep it, made again as a new JPEG."""
        path = self.call("getFile", file_id=file)["file_path"]
        if not re.fullmatch(r"[\w./-]+", path) or ".." in path:
            raise ValueError("strange file name")
        data = self.open(f"file/bot{self.token}/{path}", BIG, timeout=60)
        try:
            body = enlarge(data, 2000)
        except Exception as exc:  # Pillow's is also an OSError, and those are tried again
            raise ValueError("not a picture") from exc
        self.keep(person, name, clean(m.get("caption") or "", 200), int(m.get("date") or time.time()), body)

    # ---- photos ----

    def file(self, id_):
        return self.folder / f"{int(id_)}.jpg"

    def keep(self, person, name, text, when, body):
        with self.lock:
            self.book["last"] += 1
            photo = {"id": self.book["last"], "person": person, "name": name, "text": text, "time": when}
            self.folder.mkdir(parents=True, exist_ok=True)
            self.folder.chmod(0o700)
            self.file(photo["id"]).write_bytes(body)
            self.book["photos"].append(photo)
            extra = [p["id"] for p in self.book["photos"][:-self.most]]
            if self.on:
                self.fresh.append(photo["id"])
            self.news = {"id": photo["id"], "name": name}
            self.status = "ok"
        if extra:
            self.drop(extra)
        self.save()

    def drop(self, ids):
        with self.lock:
            self.book["photos"] = [p for p in self.book["photos"] if p["id"] not in ids]
            self.turn += 1  # also those prepared already
            self.fresh = deque(i for i in self.fresh if i not in ids)
            if self.news and self.news["id"] in ids:
                self.news = None
            self.save()
            for i in ids:
                self.file(i).unlink(missing_ok=True)
            if not self.book["photos"]:
                self.status = "no photos yet"
        self.dropped()

    def has(self, key):
        return any(str(p["id"]) == key for p in self.book["photos"])

    def make(self, photo):
        turn = self.turn  # first: the photo can be taken away meanwhile
        base, _ = prepare(self.file(photo["id"]).read_bytes(), self.cfg["width"], self.cfg["height"])
        self.seen[photo["id"]] = time.monotonic()
        day = datetime.fromtimestamp(photo["time"]).date().isoformat()
        info = {"by": photo["name"], "text": photo["text"], "taken": day, "photo": photo["id"]}
        return {"base": base, "info": info, "key": str(photo["id"]), "group": self.id, "turn": turn, "order": "",
                "local": True}

    def first(self):
        """A photo asked for with a tap, also when the group is off, or one that just came in: before all others."""
        while self.wanted or self.on and self.fresh:
            id_, self.wanted = self.wanted or self.fresh.popleft(), None
            photo = next((p for p in self.book["photos"] if p["id"] == id_), None)
            try:
                if photo:
                    return self.make(photo)
            except Exception as exc:
                logging.warning("family: skipped a picture: %s", type(exc).__name__)

    def run(self):
        while not self.gone:
            time.sleep(0.5)
            with self.lock:
                photos = [p for p in self.book["photos"] if p["id"] not in self.fresh]
            if not self.on or not photos or not self.ready.empty():
                continue
            photo = min(photos, key=lambda p: self.seen.get(p["id"], float("-inf")))
            if not self.alone() and time.monotonic() - self.seen.get(photo["id"], float("-inf")) < self.again:
                continue  # a few photos must not come back all the time
            try:
                self.ready.put(self.make(photo))
            except Exception as exc:
                logging.warning("family: skipped a picture: %s", type(exc).__name__)
                self.seen[photo["id"]] = time.monotonic()
                time.sleep(5)

    def show(self, id_):
        with self.lock:
            if not self.has(id_):
                return False
            self.wanted = int(id_)
            self.fresh = deque(i for i in self.fresh if i != self.wanted)
            return True

    def delete(self, id_):
        with self.lock:
            if not self.has(id_):
                return False
            self.drop([int(id_)])
            return True

    def clear(self):
        """All photos away; the people stay."""
        with self.lock:
            self.drop([p["id"] for p in self.book["photos"]])

    def original(self, key):
        return self.file(key).read_bytes()

    # ---- people ----

    def keyboard(self, language):
        keys, screens = KEYS[language], [KEYS[language][s] for s in self.screens]
        return {"keyboard": [[keys[k] for k in STEER], *(screens[i:i + 4] for i in range(0, len(screens), 4))],
                "resize_keyboard": True, "is_persistent": True}

    def control(self, person):
        """Let somebody control the frame with the phone, or not any more."""
        with self.lock:
            found = self.book["people"].get(person)
            if not found:
                return False
            found["control"] = on = not found.get("control")
            self.save()
        text, language = "remote" if on else "no remote", found["language"]
        markup = self.keyboard(language) if on else {"remove_keyboard": True}
        threading.Thread(target=self.say, args=(person, text, language), kwargs={"reply_markup": markup},
                         daemon=True).start()
        return True

    def report(self):
        with self.lock:
            photos = Counter(photo["person"] for photo in self.book["photos"])
            waiting = [{"id": id_, "name": p["name"], "user": p["user"]} for id_, p in self.book["waiting"].items()]
            people = [{"id": id_, "name": p["name"], "user": p["user"], "photos": photos[id_],
                       "control": bool(p.get("control"))} for id_, p in self.book["people"].items()]
            return {"bot": self.name, "trouble": self.trouble, "news": self.news, "waiting": waiting, "people": people}

    def allow(self, person):
        with self.lock:
            if person not in self.book["waiting"] or len(self.book["people"]) >= self.most_people:
                return False
            self.book["people"][person] = found = self.book["waiting"].pop(person)
            self.save()
        threading.Thread(target=self.say, args=(person, "welcome", found["language"]), daemon=True).start()
        return True

    def deny(self, person):
        """Somebody who asks is ignored from now on. Somebody who could send loses that, with the photos,
        and can ask again."""
        with self.lock:
            if person not in self.book["waiting"] and person not in self.book["people"]:
                return False
            if self.book["waiting"].pop(person, None):
                self.book["blocked"] = [*self.book["blocked"], person][-1000:]
            self.book["people"].pop(person, None)
            self.drop([p["id"] for p in self.book["photos"] if p["person"] == person])
        return True
