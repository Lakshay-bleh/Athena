"""The hand that carries, and nothing else: another hand or a thing that keeps still never takes over what the phone holds."""
import random, unittest
import eyes

def hand_at(x, y, size=.12):
    """Just enough of a hand: the wrist, the knuckles and the middle finger's knuckle a palm's length apart."""
    p = [(x, y)] * 21; p[0] = (x, y + size / .75 * .5); p[9] = (x, y - size / .75 * .5); return p, [(0, 0, 0)] * 21

class Still(unittest.TestCase):
    def setUp(self): random.seed(3); self.m = eyes.Moving()
    def shake(self, v): return v + random.uniform(-.014, .014)
    def test_a_resting_hand_never_takes_over(self):
        """A real try: a hand trembled a little at one place in the laptop's picture for the whole way."""
        for i in range(30): self.m.pick([hand_at(.3 + i * .017, .5)], i * .04)   # it had moved there, so it counts as a hand
        self.m.elsewhere = True; got = [self.m.pick([hand_at(self.shake(.81), self.shake(.5))], 1.2 + i * .04) for i in range(150)]
        self.assertFalse(any(got[25:]))   # one second after it stopped
        self.m.elsewhere = False; self.assertFalse(any(self.m.pick([hand_at(self.shake(.81), self.shake(.5))], 7.3 + i * .04) for i in range(60)))   # also later, when the phone no longer sees its hand
    def test_the_one_that_arrives_is_followed(self):
        self.m.elsewhere = True
        for i in range(60): self.m.pick([hand_at(self.shake(.81), self.shake(.5))], i * .04)
        for i in range(20):
            new = hand_at(.02 + i * .02, .5); got = self.m.pick([hand_at(self.shake(.81), self.shake(.5), .16), new], 2.4 + i * .04)
        self.assertIs(got, new)
        self.m.elsewhere = False
        for i in range(60): new = hand_at(self.shake(.4), .5); got = self.m.pick([hand_at(self.shake(.81), .5, .16), new], 3.2 + i * .04)
        self.assertIs(got, new)   # it may rest there as long as it likes before it opens
    def test_a_hand_both_cameras_see_comes_back(self):
        """The phone stands beside the laptop. The hand waited in front of it, then goes to the laptop."""
        self.m.elsewhere = True
        for i in range(60): self.m.pick([hand_at(self.shake(.8), .5)], i * .04)
        got = [self.m.pick([hand_at(.8 - i * .02, .5)], 2.4 + i * .04) for i in range(15)]; self.assertTrue(got[-1])
    def test_before_the_grab_nothing_changes(self):
        for i in range(40): got = self.m.pick([hand_at(self.shake(.5), .5)], i * .04)
        self.assertTrue(got)

if __name__ == "__main__": unittest.main()
