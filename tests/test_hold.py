"""The hand that carries, and nothing else: another hand or a thing that keeps still never takes
over what the phone holds."""

import random, unittest
from athena import eyes


def hand_at(x, y, size=0.12):
    """Just enough of a hand: the wrist, the knuckles and the middle finger's knuckle a palm's
    length apart."""
    p = [(x, y)] * 21
    p[0] = (x, y + size / 0.75 * 0.5)
    p[9] = (x, y - size / 0.75 * 0.5)
    return p, [(0, 0, 0)] * 21


class Still(unittest.TestCase):
    def setUp(self):
        random.seed(3)
        self.m = eyes.Moving()

    def shake(self, v):
        return v + random.uniform(-0.014, 0.014)

    def test_a_resting_hand_never_takes_over(self):
        """A real try: a hand trembled a little at one place in the laptop's picture for the whole
        way."""
        for i in range(30):
            # it had moved there, so it counts as a hand
            self.m.pick([hand_at(0.3 + i * 0.017, 0.5)], i * 0.04)
        self.m.elsewhere = True
        got = [
            self.m.pick([hand_at(self.shake(0.81), self.shake(0.5))], 1.2 + i * 0.04)
            for i in range(150)
        ]
        self.assertFalse(any(got[25:]))  # one second after it stopped
        self.m.elsewhere = False
        # also later, when the phone no longer sees its hand
        self.assertFalse(
            any(
                self.m.pick([hand_at(self.shake(0.81), self.shake(0.5))], 7.3 + i * 0.04)
                for i in range(60)
            )
        )

    def test_the_one_that_arrives_is_followed(self):
        self.m.elsewhere = True
        for i in range(60):
            self.m.pick([hand_at(self.shake(0.81), self.shake(0.5))], i * 0.04)
        for i in range(20):
            new = hand_at(0.02 + i * 0.02, 0.5)
            got = self.m.pick(
                [hand_at(self.shake(0.81), self.shake(0.5), 0.16), new], 2.4 + i * 0.04
            )
        self.assertIs(got, new)
        self.m.elsewhere = False
        for i in range(60):
            new = hand_at(self.shake(0.4), 0.5)
            got = self.m.pick([hand_at(self.shake(0.81), 0.5, 0.16), new], 3.2 + i * 0.04)
        self.assertIs(got, new)  # it may rest there as long as it likes before it opens

    def test_a_hand_both_cameras_see_comes_back(self):
        """The phone stands beside the laptop. The hand waited in front of it, then goes to the
        laptop."""
        self.m.elsewhere = True
        for i in range(60):
            self.m.pick([hand_at(self.shake(0.8), 0.5)], i * 0.04)
        got = [self.m.pick([hand_at(0.8 - i * 0.02, 0.5)], 2.4 + i * 0.04) for i in range(15)]
        self.assertTrue(got[-1])

    def test_before_the_grab_nothing_changes(self):
        for i in range(40):
            got = self.m.pick([hand_at(self.shake(0.5), 0.5)], i * 0.04)
        self.assertTrue(got)


class Quick(unittest.TestCase):
    def test_a_quick_hand_stays_the_same_one(self):
        """Few pictures a second: it is half a picture further in the next one, and then keeps still
        until it opens."""
        m = eyes.Moving()
        m.elsewhere = True
        for i, x in enumerate((0.02, 0.09, 0.16, 0.5)):
            m.pick([hand_at(x, 0.5)], i * 0.07)
        m.elsewhere = False
        for i in range(25):
            got = m.pick([hand_at(0.5, 0.5)], 0.28 + i * 0.07)
            self.assertTrue(got)
            self.assertFalse(m.thing())

    def test_a_thing_is_no_hand_because_one_was_there(self):
        m = eyes.Moving()
        for i in range(8):
            m.pick([hand_at(0.2 + i * 0.02, 0.5)], i * 0.04)
        for i in range(8, 40):
            m.pick([hand_at(0.34, 0.5), hand_at(0.75, 0.6)], i * 0.04)
        self.assertFalse(next(s for s in m.spots if s["x"] > 0.6)["ours"])

    def test_it_may_wait_where_it_arrived(self):
        """The laptop sees it only from the side, so it takes a while until the thing comes over."""
        m = eyes.Moving()
        m.elsewhere = True
        for i in range(15):
            m.pick([hand_at(0.05 + i * 0.03, 0.5)], i * 0.04)
        for i in range(45):
            got = m.pick([hand_at(0.5, 0.5)], 0.6 + i * 0.04)
        self.assertTrue(got)


class Shown(unittest.TestCase):
    FLAT = [(i % 5 - 2, i % 3 - 1, 0) for i in range(21)]

    def test_a_raised_hand_before_a_hanging_one(self):
        up = hand_at(0.3, 0.4, 0.09)[0], self.FLAT
        down = [(x, 1.5 - y) for x, y in hand_at(0.7, 0.75, 0.12)[0]], self.FLAT
        self.assertGreater(eyes.shown(*up), 0.9)
        self.assertEqual(eyes.shown(*down), 0)
        m = eyes.Moving()
        for i in range(25):
            got = m.pick(
                [([(x + i * 0.01, y) for x, y in down[0]], self.FLAT)]
                + ([up := (hand_at(0.3 + i * 0.01, 0.4, 0.09)[0], self.FLAT)] if i > 4 else []),
                i * 0.04,
            )
            i == 3 and self.assertTrue(m.doubtful())
        self.assertIs(got, up)
        self.assertFalse(m.doubtful())

    def test_the_carrying_hand_may_turn(self):
        """Once it holds something it is followed, however it is turned, also past a hand that is
        held up better."""
        m = eyes.Moving()
        mine = lambda i: (hand_at(0.2 + i * 0.012, 0.5)[0], self.FLAT)
        for i in range(12):
            m.pick([mine(i)], i * 0.04)
        m.grabbed()
        for i in range(12, 40):
            p = mine(i)
            low = [(x, 1 - y) for x, y in p[0]], self.FLAT
            got = m.pick([low, (hand_at(0.9, 0.3)[0], self.FLAT)], i * 0.04)
        self.assertIs(got, low)


if __name__ == "__main__":
    unittest.main()
