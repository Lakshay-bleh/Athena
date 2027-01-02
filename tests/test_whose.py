"""Whose hand it is: the rules of whose.py, what carry.py makes of them, and whole made-up throws.
Run: .venv/bin/python -m unittest test_whose"""

import json, os, pathlib, stat, sys, tempfile, unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).with_name("hands-test")))
from athena import carry, eyes, own, teach, throw, whose
import throws


def one(shape, x=0.5, y=0.4, side=0.98, size=0.15, points=1, still=False):
    """A hand whose fist points to the right (1) or the left (-1): its knuckles are that way of the
    palm's middle."""
    return dict(
        shape=shape,
        x=x,
        y=y,
        raw=x,
        size=size,
        side=side,
        still=still,
        knuckles=[(x + points * 0.03, y + d) for d in (-0.045, -0.015, 0.015, 0.045)],
    )


class Rules(unittest.TestCase):
    def setUp(self):
        self.w = whose.Whose()
        self.t = 100.0

    def see(self, camera, seconds, *hands, fps=20, old=False):
        """hands: a hand, or a function of the share of the time that is over."""
        for i in range(round(seconds * fps)):
            self.t += 1 / fps
            self.w.feed(
                camera,
                [h(i / (seconds * fps)) if callable(h) else h for h in hands],
                self.t,
                old=old,
                choose=camera == "phone",
            )

    def grab(self, side=0.98):
        self.see("laptop", 0.4, one("open", side=side))
        self.see("laptop", 0.4, one("fist", side=side))
        self.w.begin("laptop", self.t)

    def says(self, camera="phone"):
        return self.w.says(camera, self.t)

    def holders(self):
        return [k for l in self.w.tracks.values() for k in l if k.ok and self.t - k.t < 0.1]

    def test_the_same_hand(self):
        self.grab()
        self.see("phone", 0.4, one("fist"))
        self.assertEqual(self.says(), "same")

    def test_an_open_hand_that_shows_up(self):
        """Not while the right one is in a picture, nor when it is the other side. Else it is the
        right one, seen too late."""
        self.grab()
        self.see("phone", 0.2, one("open"))
        self.assertEqual(self.says(), "new")
        self.assertFalse(self.w.lets("phone", self.t))
        self.see("phone", 1.2, one("open"))
        self.assertTrue(self.w.lets("phone", self.t))
        self.setUp()
        self.grab()
        self.see("phone", 2, one("open", side=-0.98))
        self.assertFalse(self.w.lets("phone", self.t))

    def test_on_the_way_past_another_open_hand(self):
        """The right hand has left for the phone, and somebody else's is open at the laptop. That
        put it back before the phone could see the right one."""
        self.grab()
        self.see("laptop", 1.5, one("open", x=0.8))
        self.assertFalse(self.w.lets("laptop", self.t))
        self.see("laptop", 1, one("open", x=0.8))
        self.assertTrue(self.w.lets("laptop", self.t))  # nobody else came, so it is taken for it

    def test_beside_the_one_that_has_it(self):
        """No proper bump, but the second hand was right there and opens: that is what it came for.
        The first can't take it back."""
        self.grab()
        mine = one("fist", 0.3)
        self.see("phone", 0.8, mine)
        self.see("phone", 0.4, mine, one("open", 0.52, side=-0.98))
        self.assertEqual(self.w.gave[0], "phone")
        self.w.gave = None
        self.see("phone", 1, one("open", 0.3), one("fist", 0.52, side=-0.98))
        self.assertIsNone(self.w.gave)
        self.setUp()
        self.grab()
        self.see("phone", 0.8, mine)
        self.see("phone", 1, mine, one("open", 0.9, side=-0.98))
        self.assertIsNone(self.w.gave)  # far from it: no
        self.setUp()
        self.grab()
        self.see("phone", 0.8, mine)
        self.see("phone", 2, mine, one("open", 0.52, side=0.6))
        self.assertIsNone(self.w.gave)  # imagined
        self.setUp()
        self.grab()
        self.see("phone", 1, mine)
        self.see("phone", 2, mine, dict(one("open", 0.57, side=-0.98), sure=True))
        self.assertIsNone(self.w.gave)  # hung there all the time, found late
        self.setUp()
        self.grab()
        self.see("phone", 1, mine)
        self.w.brushed["phone"] = self.t
        self.see("phone", 1, mine, one("open", 0.57, side=-0.98))
        self.assertEqual(self.w.gave[0], "phone")  # something came up to the first one just before
        self.setUp()
        self.grab()
        self.see("phone", 0.8, mine)
        self.see("phone", 1, mine, dict(one("fist", 0.52, side=0.6)))
        self.see("phone", 1, mine, dict(one("open", 0.52, side=0.6), sure=True))
        self.assertEqual(self.w.gave[0], "phone")  # looked at twice
        self.setUp()
        self.grab()
        self.see("phone", 0.8, mine)
        self.see("phone", 1, mine, dict(one("open", 0.52, side=-0.98), sure=False))
        self.assertIsNone(self.w.gave)

    def test_the_other_hand(self):
        self.grab()
        self.see("phone", 0.4, one("fist", side=-0.98))
        self.assertEqual(self.says(), "other")
        self.assertFalse(self.w.lets("phone", self.t))

    def test_when_left_or_right_is_not_clear(self):
        self.grab()
        self.see("phone", 0.4, one("fist", side=-0.8))
        self.assertEqual(self.says(), "unsure")  # .8 is hardly better than a guess

    def test_much_later_is_a_doubt(self):
        self.grab()
        self.t += 30
        self.see("phone", 0.4, one("fist"))
        self.assertEqual(self.says(), "unsure")

    def test_closed_at_the_same_moment(self):
        """Both cameras saw it close, so it needn't be clear which side it is."""
        for shape in ("open", "fist"):
            for _ in range(10):
                self.see("laptop", 0.05, one(shape))
                self.see("phone", 0.05, one(shape, side=0.7))
        self.w.begin("laptop", self.t)
        self.see("phone", 0.1, one("fist", side=0.7))
        self.assertEqual(self.says(), "same")

    def test_a_short_gap_is_the_same_hand(self):
        self.grab()
        self.t += 0.7
        self.see("laptop", 0.1, one("open", 0.55))
        self.assertEqual(self.says("laptop"), "same")

    def test_a_long_gap_or_a_jump_is_not(self):
        self.grab()
        self.t += 1.2
        self.see("laptop", 0.3, one("open"))
        self.assertEqual(self.says("laptop"), "new")
        self.setUp()
        self.grab()
        self.see("laptop", 0.3, one("open", 0.95))
        self.assertEqual(self.says("laptop"), "new")

    def test_another_hand_beside_it_never_counts(self):
        self.grab()
        self.see("laptop", 1, one("fist", 0.9), one("fist", 0.5))
        self.assertEqual(self.says("laptop"), "other")

    def test_its_own_fist_is_still_closed_elsewhere(self):
        self.grab()
        self.see("phone", 0.4, one("fist"))
        for _ in range(6):
            self.see("laptop", 0.05, one("fist"))
            self.see("phone", 0.05, one("open"))
        self.assertTrue(self.w.waits("phone"))

    def test_an_old_phone_app(self):
        bare = lambda shape: dict(one(shape), knuckles=None)
        self.grab()
        self.see("phone", 0.4, bare("open"), old=True)
        self.assertEqual(self.says(), "new")
        self.see("phone", 0.4, bare("fist"), old=True)
        self.assertEqual(self.says(), "same")

    def bump(self, near, held=0.3, still=False, size=0.15, back=1):
        """The thing is in the hand on the left; the other comes from the right, stays for a while
        and goes again."""
        self.grab()
        mine = one("fist", 0.3)
        self.see("phone", 0.8, mine)
        self.assertEqual(self.says(), "same")
        at = lambda x: one("fist", x, side=-0.98, points=-1, still=still, size=size)
        self.see("phone", 0.4, mine, lambda s: at(0.8 - (0.8 - near) * s))
        self.see("phone", held, mine, at(near))
        self.see("phone", 0.4, mine, lambda s: at(near + back * (0.8 - near) * s))
        self.assertEqual(len(self.holders()), 1)
        return self.w.gave

    def test_a_fist_bump_gives_it(self):
        self.assertEqual(self.bump(0.42)[0], "phone")
        k = self.holders()[0]
        self.assertGreater(k.x, 0.5)
        self.see("phone", 0.5, one("fist", 0.3))
        self.assertEqual(self.says(), "other")  # the first one has lost it

    def test_what_is_no_fist_bump(self):
        for how in (dict(near=0.55), dict(near=0.42, back=-1.6), dict(near=0.42, size=0.31)):
            self.setUp()
            self.assertIsNone(self.bump(**how), how)

    def test_pinching_has_no_fist_bump(self):
        self.w = whose.Whose(True)
        self.assertIsNone(self.bump(0.42))
        self.w = whose.Whose(True)
        self.grab()
        self.see("phone", 0.4, one("fist"))
        self.assertEqual(self.says(), "same")  # its path, its side and the time

    def test_nothing_stays(self):
        self.grab()
        self.w.wipe()
        self.assertEqual(
            (self.w.known, self.w.main, sum(map(len, self.w.tracks.values()))), ({}, {}, 0)
        )

    def test_odd_messages(self):
        for e in (
            {},
            {"k": [1], "side": None, "more": [5, {"x": "a"}]},
            {"k": [None] * 8, "tall": 0, "size": -3},
        ):
            self.assertTrue(
                all(
                    isinstance(h["x"], float)
                    for h in carry.hands_of({"shape": "fist", "score": 1, **e})
                )
            )


class Doubts(unittest.TestCase):
    """What carry.py does with an answer."""

    def test_nobody_is_asked(self):
        """Half a minute later and in another room it still simply lands: no key, no lock, no second
        try."""
        line, clock = throws.Line(), [1000.0]
        with (
            mock.patch.object(carry.time, "time", lambda: clock[0]),
            mock.patch.object(carry.time, "sleep"),
            mock.patch.object(carry.threading, "Thread", mock.Mock()),
        ):
            c = carry.Carry(
                {"kind": "file", "send": "text", "value": "x"},
                {},
                0.5,
                0.5,
                line,
                carry.Judge("laptop"),
                throws.Card(),
            )
            c.land_phone = lambda: "phone"
            w = c.whose = whose.Whose()
            line.queue.append({"t": "ready"})
            how = None
            for i in range(20):
                clock[0] += 0.05
                w.feed("laptop", [one("open" if i < 10 else "fist")], clock[0])
            w.begin("laptop", clock[0])
            clock[0] += 25
            for shape in ["fist"] * 12 + ["open"] * 12:
                clock[0] += 0.05
                line.queue.append(
                    {
                        "t": "see",
                        "shape": shape,
                        "score": 0.3,
                        "x": 0.5,
                        "y": 0.5,
                        "size": 0.15,
                        "side": 0.98,
                        "k": [0.5] * 8,
                        "tall": 1.33,
                    }
                )
                how = how or c.hand("none", 9, 0.5, 0.5)
            self.assertEqual(how, "phone")
            self.assertNotIn("sure", [m["t"] for m in line.said])

    def test_another_computer_is_not_home(self):
        """Letting go on another computer's spot sends it there, so the right hand must not be
        somewhere else."""
        for on, unsure in ((None, True), ({"id": "0" * 16, "name": "Shelf"}, False)):
            c = carry.Carry(
                {"kind": "file", "send": "text", "value": "x"},
                {},
                0.5,
                0.5,
                throws.Line(),
                carry.Judge("laptop"),
                throws.Card(),
            )
            c.row = mock.Mock()
            c.row.chosen.return_value = on
            c.whose = mock.Mock()
            c.whose.waits.return_value = c.whose.alone.return_value = False
            c.judge = mock.Mock()
            c.judge.opened.return_value = True
            c.whose.says.return_value = "unsure"
            self.assertEqual(c.may_land("laptop", "phone", 1), unsure)
            c.whose.says.return_value = "same"
            self.assertTrue(c.may_land("laptop", "phone", 1))


class Eyes(unittest.TestCase):
    def test_left_and_right(self):
        """The laptop's camera gives a plain picture, and there the finder names the hand
        rightly."""
        from types import SimpleNamespace as N

        pts = [N(x=0.5, y=0.5, z=0)] * 21
        (f,) = eyes.Eyes.read(
            N(
                hand_landmarks=[pts],
                hand_world_landmarks=[pts],
                handedness=[[N(category_name="Right", score=0.9)]],
            ),
            0,
            0,
            1,
            1,
            1,
            1,
        )
        self.assertEqual(f.side, 0.9)
        p, w = f
        self.assertEqual(len(p), 21)

    def test_it_follows_the_hand_that_got_it(self):
        from tests.test_hold import hand_at

        m = eyes.Moving()
        a = b = None
        for i in range(20):
            a, b = eyes.Find(hand_at(0.2 + i * 0.01, 0.5)), eyes.Find(hand_at(0.8 - i * 0.01, 0.5))
            got = m.pick([a, b], i * 0.04)
        m.give(*(q := (0.61, 0.5)) if got is a else (0.39, 0.5))
        a, b = eyes.Find(hand_at(0.39, 0.5)), eyes.Find(hand_at(0.61, 0.5))
        self.assertIs(m.pick([a, b], 0.84), b if q == (0.61, 0.5) else a)


class Throws(unittest.TestCase):
    """A few of each kind. hands-test/throws.py plays thousands."""

    N = 12

    def share(self, kind):
        c, _ = throws.count(kind, self.N)
        return c["landed"], self.N - c["void"], c

    def test_the_right_hand(self):
        for kind in ("same hand", "two people in view"):
            good, all, c = self.share(kind)
            self.assertGreaterEqual(good, all - 1, (kind, c))

    def test_the_wrong_hand(self):
        for kind in ("stranger opens there", "my other hand", "giver opens after the bump"):
            good, all, c = self.share(kind)
            self.assertEqual(good, 0, (kind, c))

    def test_a_fist_bump(self):
        good, all, c = self.share("fist bump")
        self.assertGreaterEqual(c["bumped"], all // 2, c)


class Teach(unittest.TestCase):
    def rows(self, open_, fist, seed=1, noise=0.03, fps=15):
        r = throws.np.random.default_rng(seed)
        out = []
        for i, (want, _) in enumerate(teach.STEPS):
            for n in range(int(teach.LONG * fps)):
                t = n / fps
                s = min(1, max(0, (t - 1) / 1.5))
                mid = (
                    open_
                    if want == "open"
                    else fist
                    if want == "fist"
                    else fist + (open_ - fist) * s
                )
                out.append((i, t, [float(v) for v in r.normal(mid, noise, 4)]))
        return out

    def test_a_hand_that_opens_little(self):
        """A stiff hand whose open fingers stay below the built-in limit."""
        limits, good, all = teach.fit(self.rows(1.12, 0.8))
        self.assertNotEqual(limits, teach.BUILT_IN)
        self.assertGreater(good / all, 0.97)
        self.assertIn(f"{good} of {all} right", teach.said((limits, good, all), "The laptop"))

    def test_an_ordinary_hand_keeps_the_usual_limits(self):
        self.assertEqual(teach.fit(self.rows(1.6, 0.75))[0], teach.BUILT_IN)

    def test_nothing_worth_learning(self):
        self.assertEqual(teach.fit(self.rows(1.0, 1.0, noise=0.1))[0], teach.BUILT_IN)
        self.assertIsNone(teach.fit(self.rows(1.6, 0.75)[:40]))

    def test_the_halves_share_no_moment(self):
        a, b = teach.parts([(0, t / 10, t) for t in range(42)])
        self.assertTrue(a and b)
        self.assertFalse({f for _, f in a} & {f for _, f in b})

    def test_kept_for_you_alone(self):
        with (
            tempfile.TemporaryDirectory() as d,
            mock.patch.object(own, "MY_HAND", pathlib.Path(d) / "x/my-hand.json"),
        ):
            teach.keep((1.1, 1.05))
            self.assertEqual(stat.S_IMODE(own.MY_HAND.stat().st_mode), 0o600)
            self.assertEqual(own._hand(), (1.1, 1.05))
            for bad in ("", "{}", '{"up": 9, "down": 1}', '{"up": 1.0, "down": 1.2}', "[1]"):
                own.MY_HAND.write_text(bad)
                self.assertEqual(own._hand(), (1.15, 1.15), bad)
            teach.forget()
            self.assertFalse(own.MY_HAND.exists())

    def test_the_poses_in_turn(self):
        clock = [0.0]
        shown = []
        rows = teach.guide(
            lambda: [1, 1, 1, 1],
            shown.append,
            lambda: clock[0],
            lambda: clock.__setitem__(0, clock[0] + 0.1),
        )
        self.assertEqual(len(shown), len(teach.STEPS))
        self.assertEqual({r[0] for r in rows}, set(range(len(teach.STEPS))))
        self.assertLess(clock[0], 32)


if __name__ == "__main__":
    unittest.main()
