"""The quiet line round the window while the open palm is seen. The desktop is a stand-in."""

import json, socket, tempfile, threading, time, unittest
from pathlib import Path
from unittest import mock
from athena import ROOT, carry, throw

PAGE = {"kind": "open file", "send": "files", "value": ["/a.pdf"]}
CTX = {"wm_class": "org.gnome.Evince", "title": "a.pdf", "windows": ["a.pdf"]}


class Desk:
    """card.js, as far as a line to it goes: what came, and which lines are still open."""

    def __init__(self, path):
        self.came, self.open = [], 0
        self.srv = socket.socket(socket.AF_UNIX)
        self.srv.bind(str(path))
        self.srv.listen()
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        while True:
            try:
                c, _ = self.srv.accept()
            except OSError:
                return
            self.open += 1
            threading.Thread(target=self.line, args=(c,), daemon=True).start()

    def line(self, c):
        with c, c.makefile("r") as f:
            for l in f:
                self.came.append(json.loads(l))
        self.open -= 1


class Palm(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.sock = Path(d.name) / "card.sock"
        p = mock.patch.object(carry, "CARD_SOCK", self.sock)
        p.start()
        self.addCleanup(p.stop)
        self.hint, self.g, self.shape = carry.Hint(), throw.Gesture(), throw.Shape()
        self.addCleanup(self.hint.leave)

    def desk(self):
        desk = Desk(self.sock)
        self.addCleanup(desk.srv.close)
        return desk

    def see(self, *shapes, items=(PAGE,), ctx=CTX):
        """One camera picture after the other, the way throw.py goes through them."""
        for s in shapes:
            steady = self.shape.feed(s)
            self.g.feed(s)
            self.hint.see(self.g, steady, items, ctx)
        return self.hint.on

    def until(self, what):
        end = time.monotonic() + 3
        while not what() and time.monotonic() < end:
            time.sleep(0.005)
        return what()

    def test_it_shows_at_the_open_palm(self):
        desk = self.desk()
        self.assertFalse(self.see("none", "none", "open"))
        self.assertTrue(self.see("open"))
        self.see("open", "open", "open")
        self.assertTrue(self.until(lambda: desk.came))
        self.assertEqual((desk.came, desk.open), ([{"do": "ready"}], 1))

    def test_a_fist_alone_shows_nothing(self):
        self.desk()
        self.assertFalse(self.see(*["fist"] * 9))

    def test_it_goes_at_the_fist(self):
        desk = self.desk()
        self.see("open", "open")
        self.assertTrue(self.see("between", "between"))  # the hand is only on its way
        self.assertFalse(self.see("fist", "fist"))
        self.assertTrue(self.until(lambda: desk.came and not desk.open))

    def test_it_goes_with_the_hand_and_comes_back(self):
        desk = self.desk()
        self.see("open", "open")
        self.assertTrue(self.see(*["none"] * 4))  # a few lost pictures
        self.assertFalse(self.see("none"))
        self.assertTrue(self.until(lambda: desk.came and not desk.open))
        self.assertTrue(self.see("open", "open"))
        self.assertTrue(self.until(lambda: len(desk.came) == 2))

    def test_it_waits_until_the_window_is_known(self):
        self.desk()
        self.assertFalse(self.see("open", "open", "open", items=None))
        self.assertTrue(self.see("open"))

    def test_only_when_the_window_itself_would_lift(self):
        """A copy, or a song in another tab, comes as a small card of its own; a private window
        stays. A line round the window would promise something else."""
        desk = self.desk()
        for item in (
            {"kind": "files", "send": "files", "value": ["/a", "/b"]},
            {"kind": "link", "send": "link", "value": "https://example.org"},
            {"kind": "private window", "send": "none", "value": [], "why": "private"},
        ):
            with self.subTest(item["kind"]):
                self.assertFalse(self.see("open", "open", items=[item, PAGE]))
        self.assertEqual(desk.came, [])

    def test_the_window_of_the_tab(self):
        """The same one as at the grab, also when another window is in front."""
        desk = self.desk()
        tab = {"active": True, "title": "News", "url": "https://example.org"}
        item = {"kind": "page", "send": "link", "value": "https://example.org", "tab": tab}
        ctx = {"wm_class": "foot", "title": "sh", "windows": ["sh", "News - Google Chrome"]}
        self.assertTrue(self.see("open", "open", items=[item], ctx=ctx))
        self.assertTrue(self.until(lambda: desk.came))
        self.assertEqual(desk.came, [{"do": "ready", "title": "News - Google Chrome"}])

    def test_without_a_desktop_that_draws(self):
        self.assertFalse(self.see(*["open"] * 5))  # nobody there
        self.sock.touch()
        self.assertFalse(self.see(*["open"] * 5))

    def test_a_desktop_that_hangs_holds_nothing_up(self):
        """It takes no lines and answers nothing. The camera's pictures go on all the same."""
        srv = socket.socket(socket.AF_UNIX)
        self.addCleanup(srv.close)
        srv.bind(str(self.sock))
        srv.listen(0)
        began = time.monotonic()
        for _ in range(5):
            self.see("open", "open", "fist", "fist")
            self.g = throw.Gesture()
        self.assertLess(time.monotonic() - began, 0.5)

    def test_the_add_on_knows_it(self):
        js = (ROOT / "shell-ext/card.js").read_text()
        self.assertIn("m.do === 'ready'", js)
        grab = js[js.index("\n  grab(m) {") :]
        self.assertLess(grab.index("this._unready()"), grab.index("this._picture("))


if __name__ == "__main__":
    unittest.main()
