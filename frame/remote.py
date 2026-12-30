"""Passes on what somebody asks with the phone to the page. The page waits for it, so it comes at once."""
import threading
import time


class Remote:
    late = 15  # seconds; an older wish is no longer done

    def __init__(self):
        self.change, self.number, self.wish, self.when = threading.Condition(), 0, "", 0.0

    def send(self, wish):
        with self.change:
            self.number, self.wish, self.when = self.number + 1, wish, time.monotonic()
            self.change.notify_all()

    def wait(self, after, patience=25):
        """The first wish after number `after`; a page that just started has -1 and only hears the number."""
        with self.change:
            if after >= 0:
                self.change.wait_for(lambda: self.number != after, patience)
            new = 0 <= after != self.number and time.monotonic() - self.when < self.late
            return {"id": self.number, "wish": self.wish if new else ""}
