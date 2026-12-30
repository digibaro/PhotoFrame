import contextlib
import io
import unittest
from unittest import mock

import touch_repair as t


class Fake:
    """A chip that reports `frames`; each restart goes on to the next list."""

    def __init__(self, *lists, felt=False):
        self.lists, self.felt, self.restarts = list(lists), felt, 0

    def wait(self, seconds):
        return bool(self.lists)

    def linux_felt(self):
        return self.felt

    def frame(self):
        now = self.lists[0]
        return now.pop(0) if len(now) > 1 else now[0]

    def restart(self):
        self.restarts += 1
        if len(self.lists) > 1:
            self.lists.pop(0)


STUCK, FREE = (1, 788, 83), (0, 788, 83)


@mock.patch("touch_repair.time.sleep", lambda s: None)
class Tests(unittest.TestCase):
    def run_it(self, fake, tries=3):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = t.repair(fake, 1, 1, tries)
        return code, fake.restarts, out.getvalue()

    def test_healthy_is_left_alone(self):
        self.assertEqual(self.run_it(Fake([FREE]))[:2], (0, 0))
        self.assertEqual(self.run_it(Fake([STUCK], felt=True))[:2], (0, 0))  # somebody touches, and it works

    def test_not_touched_yet(self):  # registers full of ones, as after every start
        self.assertEqual(self.run_it(Fake([(15, -3296, -3616)]))[:2], (0, 0))

    def test_short_touch_at_boot(self):
        self.assertEqual(self.run_it(Fake([STUCK, STUCK, FREE]))[:2], (0, 0))

    def test_repaired(self):
        code, restarts, text = self.run_it(Fake([STUCK], [STUCK], [FREE]))
        self.assertEqual((code, restarts), (0, 2))
        self.assertIn("788, 83", text)

    def test_gives_up(self):
        self.assertEqual(self.run_it(Fake([STUCK]))[:2], (1, 3))
        self.assertEqual(self.run_it(Fake([STUCK]), tries=0)[:2], (1, 0))

    def test_no_answer(self):
        self.assertEqual(self.run_it(Fake([None], [FREE]))[:2], (0, 1))
        self.assertEqual(self.run_it(Fake())[0], 1)

    def test_settings(self):
        with contextlib.redirect_stdout(io.StringIO()):
            s = t.settings({"TOUCH_WAIT": "x", "TOUCH_TRIES": "99"})
        self.assertEqual(s, {"TOUCH_WAIT": 30, "TOUCH_SETTLE": 3, "TOUCH_TRIES": 10})


if __name__ == "__main__":
    unittest.main()
