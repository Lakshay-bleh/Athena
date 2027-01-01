import json, math, random, tempfile, unittest
from pathlib import Path
from unittest import mock
import numpy as np
from athena import control, mine, signs
from tests.test_control import SHAPES, Desk, Frame, turned

PALM = [0, 5, 9, 13, 17]


def mixed(*from_):
    """A hand with each finger (thumb first) taken from one of the photographed hands, laid palm on
    palm."""
    to = np.array(SHAPES["open"][1], float)
    out = to.copy()
    for finger, name in enumerate(from_):
        w = np.array(SHAPES[name][1], float)
        a, b = w[PALM], to[PALM]
        k = np.linalg.norm(b - b.mean(0)) / np.linalg.norm(a - a.mean(0))
        u, _, v = np.linalg.svd((a - a.mean(0)).T @ (b - b.mean(0)))
        u[:, -1] *= np.sign(np.linalg.det(u @ v))
        out[1 + 4 * finger : 5 + 4 * finger] = ((w - a.mean(0)) @ (u @ v) * k + b.mean(0))[
            1 + 4 * finger : 5 + 4 * finger
        ]
    return [tuple(x / 1000) for x in out]


HORNS, CALL, THREE = (
    mixed("fist", "open", "fist", "fist", "open"),
    mixed("open", "fist", "fist", "fist", "open"),
    mixed("fist", "open", "open", "open", "fist"),
)
FLAT = [(x, y) for x, y in turned("open")[0]]


def shaky(w, r, by=0.02):
    """What the hand finder makes of the same hand from picture to picture."""
    palm = math.dist(w[0], w[9])
    return [tuple(c + r.gauss(0, by * palm) for c in p) for p in w]


def spun(w, r):
    """Any way round in space, and as the other hand."""
    q, _ = np.linalg.qr(np.array([[r.gauss(0, 1) for _ in range(3)] for _ in range(3)]))
    return [tuple(p) for p in np.array(w) @ q * r.uniform(0.8, 1.2)]


def taught(w, name="Horns", do="play", have=()):
    l, r, t = mine.Learn(list(have)), random.Random(1), 0
    while t < 5:
        share, done, why = l.feed(shaky(w, r), t)
        t += 1 / 15
        if done:
            return {"name": name, "do": do, "is": done}, t
        if why:
            return why, t
    return None, t


class Signs(unittest.TestCase):
    def test_taught_in_a_few_seconds_and_known_again(self):
        r = random.Random(2)
        for w in (HORNS, CALL, THREE):
            s, took = taught(w)
            self.assertIsInstance(s, dict, s)
            self.assertLess(took, 2.5)
            hands = mine.Own([s])
            self.assertEqual(hands.does, {"own 0": "play"})
            self.assertGreater(
                sum(hands.read(FLAT, shaky(spun(w, r), r)) == "own 0" for _ in range(100)), 90
            )

    def test_the_built_in_signs_stay_as_they_are(self):
        """With every own sign taught, each known hand says the same as without."""
        hands = mine.Own(
            [taught(w, n)[0] for n, w in (("Horns", HORNS), ("Call", CALL), ("Three", THREE))]
        )
        r = random.Random(3)
        for name in SHAPES:
            for deg in range(0, 360, 15):
                for m in (False, True):
                    p, w = turned(name, deg, m)
                    self.assertEqual(hands.read(p, w), signs.read(p, w), (name, deg))
                    for _ in range(3):
                        j = shaky(w, r)
                        self.assertIn(hands.read(p, j), (signs.read(p, j),), (name, deg))
        for h in json.loads((Path(__file__).parent / "hands-test/hands.json").read_text())["hands"]:
            self.assertFalse(
                hands.read(FLAT, h["world"]).startswith("own") and signs.shape(h["world"])
            )

    def test_too_much_like_a_built_in_one(self):
        for name, word in (
            ("point", "pointing"),
            ("two", "two fingers"),
            ("thumb", "the thumb"),
            ("open", "open hand"),
            ("fist", "fist"),
        ):
            self.assertIn(
                word, taught([tuple(c / 1000 for c in p) for p in SHAPES[name][1]])[0], name
            )

    def test_too_much_like_one_of_yours(self):
        horns = taught(HORNS)[0]
        self.assertIn("“Horns”", taught(HORNS, have=[horns])[0])
        self.assertIsInstance(taught(CALL, have=[horns])[0], dict)

    def test_moving_or_changing_is_not_learned(self):
        l, r = mine.Learn([]), random.Random(4)
        for i in range(60):
            # half a second each
            self.assertIsNone(l.feed(shaky(HORNS if i // 8 % 2 else CALL, r), i / 15)[1])
        for i in range(40):
            self.assertIsNone(mine.Learn([]).feed(None, i)[1])
        l = mine.Learn([])
        self.assertFalse(any(l.feed(shaky(HORNS, r, 0.12), i / 15)[1] for i in range(60)))

    def test_between_two_of_yours_says_nothing(self):
        n = mine.numbers(HORNS)
        near = [round(x + 0.2, 3) for x in n]
        hands = mine.Own(
            [
                {"name": "a", "do": "play", "is": [x - 0.1 for x in n]},
                {"name": "b", "do": "next", "is": [x + 0.1 for x in n]},
            ]
        )
        self.assertEqual(hands.read(FLAT, HORNS), "")
        self.assertEqual(mine.Own([{"name": "b", "do": "next", "is": near}]).read(FLAT, HORNS), "")


class Kept(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        p = mock.patch.object(mine, "FILE", Path(d.name) / "grab-throw/signs.json")
        p.start()
        self.addCleanup(p.stop)

    def test_only_numbers(self):
        self.assertEqual(mine.load(), [])
        s = taught(HORNS)[0]
        mine.store([s])
        self.assertEqual(mine.load(), [s])
        self.assertEqual(mine.FILE.stat().st_mode & 0o777, 0o600)
        self.assertLess(mine.FILE.stat().st_size, 400)
        for bad in ("{", '{"a": 1}', json.dumps([{**s, "do": "shut down"}, {**s, "is": [1]}, 3])):
            mine.FILE.write_text(bad)
            self.assertEqual(mine.load(), [])

    def test_the_whole_way(self):
        """Learned from pictures, then used in hand control."""
        now, said, r = [0.0], [], random.Random(5)

        def clock():
            now[0] += 0.03
            return now[0]

        done = mine.learn(
            lambda f, ms: (FLAT, shaky(HORNS, r)) if ms > 1000 else None,
            lambda: Frame,
            said.append,
            [],
            clock,
        )
        self.assertEqual(len(done), 22)
        self.assertEqual(said[-1]["t"], "learned")
        self.assertLess(now[0], 6)
        self.assertTrue(all(set(m) <= {"t", "share", "at", "why", "is"} for m in said))
        mine.store([{"name": "Horns", "do": "screenshot", "is": done}])
        desk = Desk()
        now[0] = 100.0
        with mock.patch.object(control.time, "sleep", lambda s: None):
            _, did = control.follow(
                lambda f, ms: (
                    (FLAT, shaky(HORNS, r))
                    if 2000 < ms < 4000
                    else turned("point", 90)
                    if 6000 < ms < 7000
                    else None
                ),
                lambda: Frame,
                desk,
                clock,
            )
        self.assertEqual(did, {"screenshot": 1, "next": 1})

    def test_no_hand_and_no_picture(self):
        for read, look in ((lambda: Frame, lambda f, ms: None), (lambda: None, None)):
            now, said = [0.0], []

            def clock():
                now[0] += 0.05
                return now[0]

            with mock.patch.object(mine.time, "sleep", lambda s: None):
                self.assertIsNone(mine.learn(look, read, said.append, [], clock))
            self.assertEqual(said[-1]["t"], "no")

    def test_every_action_has_words(self):
        self.assertLessEqual(set(signs.DOES.values()), set(mine.WORDS))


if __name__ == "__main__":
    unittest.main()
