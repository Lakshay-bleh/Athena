"""Two hands close to each other, with made-up finders: the carrying one stays the one that is
followed."""

import unittest
import numpy as np
from athena import eyes
from tests.test_hold import hand_at
import json
from pathlib import Path

OPEN = json.loads((Path(__file__).parent / "hands-test/hands.json").read_text())["hands"][0][
    "world"
]


class Result:
    def __init__(self, *at):
        from types import SimpleNamespace as N

        f = [hand_at(*a) for a in at]
        self.hand_landmarks = [[N(x=x, y=y, z=0) for x, y in p] for p, _ in f]
        self.hand_world_landmarks = [[N(x=a, y=b, z=c) for a, b, c in w] for _, w in f]
        self.handedness = []


class Two(unittest.TestCase):
    def setUp(self):
        self.mine, self.other, self.slips = (0.4, 0.5), None, False
        one = lambda im, ms: Result(self.other if self.slips and self.other else self.mine)
        self.e = eyes.Eyes(
            lambda im, ms: Result(self.mine, *([self.other] if self.other else [])),
            [lambda im: Result(*([self.other] if self.other else []))] * 4,
            one,
        )
        self.e.pairs = True
        self.im, self.ms = np.full((480, 640, 3), 120, np.uint8), 0
        self.addCleanup(self.e.pool.shutdown)
        for i in range(10):
            self.mine = (0.3 + i * 0.01, 0.5)
            self.see()
        self.e.holding = True
        self.e.moving.grabbed()

    def see(self):
        self.ms += 33
        got = self.e.look(self.im, self.ms)
        self.e.wide and self.e.wide.result()
        return got and eyes.Eyes.middle(got)[0]

    def test_the_other_never_takes_over(self):
        for i in range(60):
            self.other = (0.95 - min(i, 40) * 0.01, 0.5)
            self.assertAlmostEqual(self.see(), self.mine[0], delta=0.03)
        # it is known all the same
        self.assertGreater(len(self.e.all) + len((self.see(), self.e.all)[1]), 2)

    def test_waiting_is_not_resting(self):
        for i in range(200):
            self.other = (0.8 + 0.1 * np.sin(i / 5), 0.5)
            self.assertAlmostEqual(self.see(), self.mine[0], delta=0.03)

    def test_after_a_bump_the_other_is_followed(self):
        for i in range(20):
            self.other = (0.8 - i * 0.005, 0.5)
            self.see()
        self.assertTrue(self.e.give(*eyes.Eyes.middle(self.e.other)))
        self.mine, self.other = self.other, self.mine
        self.see()
        self.assertAlmostEqual(self.see(), self.mine[0], delta=0.03)

    def test_painted_over(self):
        im = np.full((480, 640, 3), 10, np.uint8)
        out = eyes.Eyes.without(im, hand_at(0.4, 0.5), 640, 480, True)
        self.assertEqual(tuple(out[240, 256]), (110, 110, 110))
        self.assertEqual(im.max(), 10)
        self.assertEqual(out[20, 20, 0], 10)

    def test_movement_beside_the_hand(self):
        """A second fist too blurred to be found is still seen moving, but only right beside the
        first."""
        f = hand_at(0.4, 0.5)
        x, y = eyes.Eyes.middle(f)
        p = np.array(f[0]) * (640, 480)
        long = float(np.linalg.norm(p[0] - p[9]))

        def moved(far):
            self.e.near = None
            a = np.full((480, 640, 3), 90, np.uint8)
            b = a.copy()
            c = int(x * 640 + far * long)
            b[int(y * 480) - 40 : int(y * 480) + 40, c : c + 80] = 200
            self.assertFalse(self.e.brush(a, f, 640, 480))
            return self.e.brush(b, f, 640, 480)

        self.assertTrue(moved(0.9))
        self.assertFalse(moved(2.5))
        self.e.near = None
        still = np.full((480, 640, 3), 90, np.uint8)
        self.assertFalse(self.e.brush(still, f, 640, 480))
        self.assertFalse(self.e.brush(still, f, 640, 480))

    def test_looked_at_twice(self):
        """Only an open hand in the middle of the close-up makes it a real one."""
        f = hand_at(0.4, 0.5)
        mx, my = eyes.Eyes.middle(f)
        near = lambda dx: hand_at(0.4 + 0.5 - mx + dx, 0.5 + 0.5 - my)
        for what, right in ((near(0), True), (near(0.3), False), (None, False)):
            r = Result()
            r.hand_landmarks, r.hand_world_landmarks, r.handedness = [], [], []
            if what:
                from types import SimpleNamespace as N

                r.hand_landmarks, r.hand_world_landmarks = (
                    [[N(x=a, y=b, z=0) for a, b in what[0]]],
                    [[N(x=a, y=b, z=c) for a, b, c in OPEN]],
                )
            self.e.strict = lambda im, r=r: r
            self.assertEqual(self.e.twice(f, self.im, 640, 480), right, what and right)


if __name__ == "__main__":
    unittest.main()
