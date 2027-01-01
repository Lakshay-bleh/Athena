"""Run: .venv/bin/python -m unittest test_control"""

import json, math, unittest
from pathlib import Path
from unittest import mock
from athena import control, signs, throw

# from photos: points in the picture, and in space (mm)
SHAPES = json.loads((Path(__file__).parent / "hands-test/shapes.json").read_text())


def turned(name, degrees=0, mirrored=False):
    """The hand turned in front of the camera; the shape in space stays as it is."""
    p, w = SHAPES[name]
    a = math.radians(degrees)
    cx, cy = p[9]
    m = -1 if mirrored else 1
    out = []
    for x, y in p:
        x, y = (x - cx) * m, y - cy
        out.append(
            (
                (x * math.cos(a) + y * math.sin(a)) / 640 + 0.5,
                (y * math.cos(a) - x * math.sin(a)) / 480 + 0.5,
            )
        )
    return out, [(x / 1000, y / 1000, z / 1000) for x, y, z in w]


class Reading(unittest.TestCase):
    def test_each_way(self):
        """Left and right are the person's own, for either hand. Turning by 90 to the left points at
        the picture's left, which is the person's right."""
        for m in (False, True):
            for name, word in (("point", "point"), ("two", "two")):
                for deg, at in ((0, "up"), (90, "right"), (180, "down"), (270, "left")):
                    for lean in (-12, 0, 12):
                        self.assertEqual(signs.read(*turned(name, deg + lean, m)), f"{word} {at}")
            self.assertEqual(signs.read(*turned("thumb", 0, m)), "thumb up")

    def test_in_between_says_nothing(self):
        for deg in (45, 135, 225, 315):
            self.assertEqual(signs.read(*turned("point", deg)), "")
        for deg in (90, 180, 270):
            self.assertEqual(signs.read(*turned("thumb", deg)), "")

    def test_grab_shapes_never_mean_anything(self):
        for name in ("fist", "open"):
            for deg in range(0, 360, 10):
                for m in (False, True):
                    self.assertEqual(signs.read(*turned(name, deg, m)), "")

    def test_no_sign_is_a_grab(self):
        """What throw.py sees in a sign is never the open hand a grab starts with."""
        for name in ("point", "two", "thumb"):
            self.assertNotEqual(throw.classify(turned(name)[1], False), "open")

    def test_finger_at_the_camera(self):
        p, w = turned("point")
        p[8] = p[6] = p[7] = p[5]
        self.assertEqual(signs.read(p, w), "")


def feed(plan, fps=15):
    s, t, out = signs.Signs(), 100.0, []
    for sign, secs in plan:
        for _ in range(round(secs * fps)):
            if do := s.feed(sign, t):
                out.append(do)
            t += 1 / fps
    return out


class Standing(unittest.TestCase):
    def test_once(self):
        self.assertEqual(feed([("point right", 5)]), ["next"])

    def test_again_after_letting_go(self):
        self.assertEqual(feed([("point right", 0.6), ("", 0.6)] * 3), ["next"] * 3)

    def test_a_lost_picture_is_not_letting_go(self):
        self.assertEqual(
            feed([("thumb up", 0.6), ("", 0.14), ("thumb up", 0.6), ("", 0.2), ("thumb up", 0.6)]),
            ["play"],
        )

    def test_passing_by(self):
        self.assertEqual(
            feed(
                [
                    ("", 0.4),
                    ("point up", 0.2),
                    ("", 0.4),
                    ("two up", 0.2),
                    ("point left", 0.2),
                    ("", 0.5),
                ]
            ),
            [],
        )

    def test_volume_goes_on(self):
        n = len(feed([("point up", 3)]))
        self.assertTrue(5 <= n <= 8, n)
        self.assertGreater(len(feed([("two down", 3)])), 12)

    def test_from_one_to_the_other(self):
        self.assertEqual(feed([("point right", 0.7), ("point left", 1)]), ["next", "previous"])

    def test_slow_laptop(self):
        self.assertEqual(feed([("point right", 1.2)], 10), ["next"])


class Frame:
    shape = (480, 640, 3)


class Desk(control.Desk):
    def __init__(self, ok=True):
        super().__init__()
        self.did, self.cards, self.ok = [], [], ok

    def show(self, text):
        self.cards.append(text)
        self.shown = text
        return True

    def do(self, what, t):
        if self.ok:
            self.did.append(what)
            self.show(control.WORDS[what])
            self.until = t + 1.2
        return self.ok


class Mode(unittest.TestCase):
    def run_it(self, look, read=lambda: Frame, desk=None):
        now = [1000.0]
        desk = desk or Desk()

        def clock():
            now[0] += 0.03
            return now[0]

        with mock.patch.object(control.time, "sleep", lambda s: None):
            why, did = control.follow(lambda f, ms: look(ms / 1000), read, desk, clock)
        return why, did, desk, now[0] - 1000

    def test_stops_without_a_hand(self):
        why, did, desk, secs = self.run_it(lambda t: None)
        self.assertEqual((why, did), ("no hand", {}))
        self.assertLess(secs, control.IDLE + 1)

    def test_a_resting_hand_never_keeps_it_on_for_ever(self):
        why, did, _, secs = self.run_it(lambda t: turned("open"))
        self.assertEqual((why, did), ("long enough", {}))
        self.assertLess(secs, throw.HARD_LIMIT)

    def test_card_says_what_was_understood(self):
        why, did, desk, _ = self.run_it(lambda t: turned("point", 90) if 2 < t < 3 else None)
        self.assertEqual((did, desk.did), ({"next": 1}, ["next"]))
        self.assertEqual(
            [c for i, c in enumerate(desk.cards) if not i or desk.cards[i - 1] != c],
            ["Hand control", "Next", "Hand control"],
        )

    def test_not_counted_when_the_laptop_refused(self):
        self.assertEqual(
            self.run_it(lambda t: turned("thumb") if t < 2 else None, desk=Desk(False))[1], {}
        )

    def test_camera_gone(self):
        self.assertEqual(self.run_it(lambda t: None, lambda: None)[0], "no picture")

    def test_every_sign_has_a_word(self):
        self.assertEqual(set(signs.DOES.values()), set(control.WORDS))

    def test_a_throw_takes_over(self):
        """The throw's shortcut ends hand mode and starts the throw; its own shortcut only ends
        it."""
        import os, signal, subprocess, sys, tempfile, time

        code = "import fcntl,os,signal,sys,time; f=open(sys.argv[1],'a+'); fcntl.flock(f,fcntl.LOCK_EX); f.write(str(os.getpid())+sys.argv[2]); f.flush(); signal.signal(signal.SIGUSR1, lambda *_: os._exit(0)); print(1,flush=True); time.sleep(20)"
        for word, takes in ((" hands", True), ("", False)):
            with tempfile.TemporaryDirectory() as d:
                p = subprocess.Popen(
                    [sys.executable, "-c", code, d + "/lock", word], stdout=subprocess.PIPE
                )
                p.stdout.readline()
                with open(d + "/lock", "a+") as f:
                    self.assertEqual(bool(throw.cancel_other(f)), takes)
                p.wait(5)
                p.stdout.close()


if __name__ == "__main__":
    unittest.main()
