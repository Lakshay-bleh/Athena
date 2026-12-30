"""Two hands close to each other, with made-up finders: the carrying one stays the one that is followed."""
import unittest
import numpy as np
import eyes
from test_hold import hand_at

class Result:
    def __init__(self, *at):
        from types import SimpleNamespace as N
        f = [hand_at(*a) for a in at]; self.hand_landmarks = [[N(x=x, y=y, z=0) for x, y in p] for p, _ in f]; self.hand_world_landmarks = [[N(x=a, y=b, z=c) for a, b, c in w] for _, w in f]; self.handedness = []

class Two(unittest.TestCase):
    def setUp(self):
        self.mine, self.other, self.slips = (.4, .5), None, False
        one = lambda im, ms: Result(self.other if self.slips and self.other else self.mine)
        self.e = eyes.Eyes(lambda im, ms: Result(self.mine, *([self.other] if self.other else [])), [lambda im: Result(*([self.other] if self.other else []))] * 4, one); self.e.pairs = True; self.im, self.ms = np.full((480, 640, 3), 120, np.uint8), 0; self.addCleanup(self.e.pool.shutdown)
        for i in range(10): self.mine = (.3 + i * .01, .5); self.see()
        self.e.holding = True; self.e.moving.grabbed()
    def see(self):
        self.ms += 33; got = self.e.look(self.im, self.ms); self.e.wide and self.e.wide.result(); return got and eyes.Eyes.middle(got)[0]
    def test_the_other_never_takes_over(self):
        for i in range(60): self.other = (.95 - min(i, 40) * .01, .5); self.assertAlmostEqual(self.see(), self.mine[0], delta=.03)
        self.assertGreater(len(self.e.all) + len((self.see(), self.e.all)[1]), 2)   # it is known all the same
    def test_waiting_is_not_resting(self):
        for i in range(200): self.other = (.8 + .1 * np.sin(i / 5), .5); self.assertAlmostEqual(self.see(), self.mine[0], delta=.03)
    def test_after_a_bump_the_other_is_followed(self):
        for i in range(20): self.other = (.8 - i * .005, .5); self.see()
        self.assertTrue(self.e.give(*eyes.Eyes.middle(self.e.other))); self.mine, self.other = self.other, self.mine; self.see(); self.assertAlmostEqual(self.see(), self.mine[0], delta=.03)
    def test_painted_over(self):
        im = np.full((480, 640, 3), 10, np.uint8); out = eyes.Eyes.without(im, hand_at(.4, .5), 640, 480, True); self.assertEqual(tuple(out[240, 256]), (110, 110, 110)); self.assertEqual(im.max(), 10); self.assertEqual(out[20, 20, 0], 10)

if __name__ == "__main__": unittest.main()
