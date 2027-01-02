from athena import HERE, ROOT, hand

"""Run: .venv/bin/python -m unittest test_judge"""
import os, time, unittest

os.environ["ATHENA_APPS"] = "/nonexistent"  # your own apps have no part in the tests
from athena import phone

phone.address = lambda: None  # no test asks a real phone
from unittest import mock
from athena import asone, carry, later, pick
import atexit, pathlib, tempfile

AWAY = tempfile.TemporaryDirectory()
# your own waiting throws have no part in the tests either, and nothing is sent to a real phone
atexit.register(AWAY.cleanup)
later.HOME = pathlib.Path(AWAY.name)
later.FILE, later.BOX, later.start = (
    later.HOME / "waiting.json",
    later.HOME / "waiting",
    lambda: None,
)
asone.AT = pathlib.Path(AWAY.name) / "phone-at"  # a visitor in a test is not where your phone is


class FakeCard:
    stats = None

    def __init__(self):
        self.log = []

    def ask(self, **m):
        self.log.append(m["do"] + (" window" if m.get("window") else ""))
        return True

    def move(self, x, y):
        pass

    def leave(self):
        pass


class FakePhone:
    parcel = mock.Mock(why="")

    def __init__(self, *a):
        self.said, self.queue, self.over, self.state = [], [], False, "ready"

    def give(self, item, picture):
        pass

    def say(self, **m):
        self.said.append(m["t"])

    def event(self):
        return self.queue.pop(0) if self.queue else None

    def stop(self, cancel=False):
        self.said.append("cancel" if cancel else "bye")


TAB = {
    "id": 4,
    "url": "https://www.youtube.com/",
    "title": "(434) YouTube",
    "active": True,
    "audible": False,
    "focused": True,
    "alone": False,
    "sock": "x",
}
CTX = {
    "wm_class": "google-chrome",
    "title": "(435) YouTube - Google Chrome",
    "windows": ["(435) YouTube - Google Chrome"],
    "fresh": True,
}


class T(unittest.TestCase):
    def go(self, frames, item=None, ctx={}, bring=False):
        """frames: (laptop shape, score, phone shape, score, seconds)"""
        t = [1000.0]
        with (
            mock.patch.object(carry.time, "time", lambda: t[0]),
            mock.patch.object(carry.time, "sleep", lambda s: None),
        ):
            j = carry.Judge("phone" if bring else "laptop")
            c = (
                carry.Bring(FakePhone(), j, FakeCard())
                if bring
                else carry.Carry(
                    item or {"kind": "file", "send": "text", "value": "x"},
                    ctx,
                    0.5,
                    0.5,
                    FakePhone(),
                    j,
                    FakeCard(),
                )
            )
            gone = 0
            self.c = c
            if bring:
                c.shot = c.card_pic = "x"
                c.ready.set()
            c.phone.queue.append({"t": "ready"})
            for ls, lp, ps, pp, secs in frames:
                for _ in range(int(secs * 30)):
                    t[0] += 1 / 30
                    gone = gone + 1 if ls == "none" else 0
                    if ps != "none":
                        c.phone.queue.append({"t": "see", "shape": ps, "score": pp})
                    end = c.hand(ls, gone, 0.5, 0.5, lp)
                    if end:
                        return end
                    if c.opening:
                        return "phone"
        return c.at

    def test_both_facing_phone(self):
        self.assertEqual(
            self.go(
                [
                    ("fist", 0.2, "none", 0, 1),
                    ("fist", 0.1, "fist", 0.3, 1),
                    ("open", 0.3, "open", 0.3, 0.3),
                ]
            ),
            "phone",
        )

    def test_both_facing_laptop(self):
        self.assertEqual(
            self.go(
                [
                    ("fist", 0.2, "none", 0, 1),
                    ("fist", 0.3, "fist", 0.1, 1),
                    ("open", 0.3, "open", 0.4, 0.3),
                ]
            ),
            "back",
        )

    def test_laptop_sees_open_first(self):
        self.assertEqual(
            self.go(
                [
                    ("fist", 0.1, "fist", 0.3, 1),
                    ("open", 0.3, "fist", 0.3, 0.2),
                    ("open", 0.3, "open", 0.3, 0.2),
                ]
            ),
            "phone",
        )

    def test_phone_sees_open_first(self):
        self.assertEqual(
            self.go(
                [
                    ("fist", 0.3, "fist", 0.1, 1),
                    ("fist", 0.3, "open", 0.5, 0.2),
                    ("open", 0.3, "open", 0.5, 0.3),
                ]
            ),
            "back",
        )

    def test_no_flicker(self):
        self.go(
            [
                ("fist", 0.2, "fist", 0.21, 1),
                ("fist", 0.2, "fist", 0.19, 1),
                ("fist", 0.2, "fist", 0.22, 1),
            ]
        )
        self.assertEqual(self.c.phone.said, [])

    def test_turning_moves_it(self):
        self.assertEqual(
            self.go([("fist", 0.3, "fist", 0.1, 1), ("fist", 0.1, "fist", 0.3, 0.7)]), "phone"
        )

    def test_and_back(self):
        self.assertEqual(
            self.go([("fist", 0.1, "fist", 0.3, 1), ("fist", 0.3, "fist", 0.1, 1)]), "laptop"
        )
        self.assertEqual(self.c.phone.said, ["hold", "drop"])

    def test_only_phone(self):
        self.assertEqual(
            self.go(
                [
                    ("fist", 0.3, "none", 0, 1),
                    ("none", 0, "none", 0, 0.6),
                    ("none", 0, "fist", 0.1, 0.5),
                    ("none", 0, "open", 0.1, 0.3),
                ]
            ),
            "phone",
        )

    def test_closed_fist_never_opens(self):
        self.assertEqual(
            self.go([("fist", 0.1, "fist", 0.3, 1), ("open", 0.1, "fist", 0.3, 0.8)]), "phone"
        )
        self.assertNotIn("open", self.c.phone.said)

    def test_coming_back_half_seen(self):
        """Walks back from another room: the first pictures of the hand look open, but it is a
        fist."""
        self.assertEqual(
            self.go(
                [
                    ("fist", 0.3, "fist", 0.1, 0.5),
                    ("none", 0, "fist", 0.3, 20),
                    ("none", 0, "none", 0, 30),
                    ("open", 0.3, "none", 0, 0.3),
                    ("fist", 0.3, "none", 0, 1),
                    ("open", 0.3, "none", 0, 0.07),
                    ("fist", 0.3, "none", 0, 0.5),
                ]
            ),
            "laptop",
        )
        self.assertEqual(self.c.card.log, ["grab", "off", "on"])

    def test_one_screen_at_a_time(self):
        self.go([("fist", 0.3, "fist", 0.1, 1), ("fist", 0.1, "fist", 0.3, 0.2)])
        # still flying off here
        self.assertEqual((self.c.card.log[-1], self.c.phone.said), ("off", []))

    def test_opening_hides_the_hand_from_the_phone(self):
        """The phone loses the hand just as it opens; the laptop sees it from the side. It must open
        on the phone, not jump back."""
        self.assertEqual(
            self.go(
                [
                    ("fist", 0.02, "fist", 0.15, 2),
                    ("fist", 0.02, "none", 0, 0.15),
                    ("open", 0.02, "none", 0, 0.3),
                ]
            ),
            "phone",
        )

    def test_phone_blinks(self):
        """The S26 loses the hand for a second while the laptop sees it ten times worse. The window
        must stay on the S26."""
        self.go(
            [
                ("fist", 0.015, "fist", 0.14, 1.5),
                ("fist", 0.012, "none", 0, 1.2),
                ("fist", 0.012, "fist", 0.14, 1),
            ]
        )
        self.assertEqual(self.c.card.log.count("on"), 0)
        self.assertEqual(self.c.at, "phone")

    def test_leaves_the_phone_while_it_still_sees(self):
        """The hand is at the laptop, but the phone, close by, still sees it bigger. Each camera is
        judged by what it usually sees."""
        real = carry.Judge
        with (
            mock.patch.object(
                carry, "Judge", lambda now="laptop": real(now, {"laptop": 0.06, "phone": 0.14})
            ),
            mock.patch("athena.bring.show", return_value=(True, False)),
        ):
            self.assertEqual(
                self.go(
                    [
                        ("fist", 0.017, "fist", 0.15, 1),
                        ("fist", 0.061, "fist", 0.09, 0.5),
                        ("open", 0.06, "fist", 0.09, 0.4),
                    ],
                    bring=True,
                ),
                "opened",
            )

    def test_leaves_the_phone_view(self):
        with mock.patch("athena.bring.show", return_value=(True, False)):
            self.go([("none", 0, "fist", 0.3, 0.6), ("between", 0.25, "none", 0, 0.4)], bring=True)
            self.assertEqual(self.c.at, "laptop")  # blurred by the movement

    def grabs(self, rows, looks=True):
        """rows: (laptop shape, its score, phone shape, its score, seconds), before anything is
        held, 25 looks a second. Which screen is grabbed, and how long after its fist began."""
        j = carry.Judge()
        t = 0
        fist = {}
        for ls, lp, ps, pp, secs in rows:
            for _ in range(round(secs * 25)):
                t += 0.04
                for side, shape, score in (("laptop", ls, lp), ("phone", ps, pp)):
                    j.feed(side, shape, score, t)
                    # 0: it was open
                    fist[side] = (
                        0
                        if shape == "open"
                        else t
                        if shape == "fist" and fist.get(side) == 0
                        else fist.get(side)
                    )
                for side in ("phone", "laptop"):
                    if fist.get(side):
                        took = j.grab(side, t, looks or side == "phone")
                        if took:
                            return side, t - fist[side]
                        if took is False:
                            fist[side] = None
        return None, 0

    def test_the_screen_the_hand_is_at(self):
        """29 December, 16:35: the hand was in front of the phone, .53 there, and under the table
        for the laptop's camera, .33. The laptop saw it first, and its fist first."""
        for early in (0, 0.12, 0.4):  # how long the laptop saw it alone
            self.assertEqual(
                self.grabs(
                    [
                        ("open", 0.33, "none", 0, early),
                        ("open", 0.33, "open", 0.53, 0.4),
                        ("fist", 0.33, "open", 0.53, 0.2),
                        ("fist", 0.33, "fist", 0.53, 0.5),
                    ]
                )[0],
                "phone",
                early,
            )
        # the phone sees it better, and sees it open
        self.assertEqual(
            self.grabs([("open", 0.33, "open", 0.53, 0.4), ("fist", 0.33, "open", 0.53, 1)])[0],
            None,
        )
        # the phone finds it only a moment later: nothing wrong is lifted, and the next fist counts
        self.assertEqual(
            self.grabs(
                [
                    ("open", 0.33, "none", 0, 0.4),
                    ("fist", 0.33, "none", 0, 0.12),
                    ("fist", 0.33, "fist", 0.9, 0.6),
                ]
            )[0],
            None,
        )

    def test_a_grab_at_the_laptop_is_not_kept_waiting(self):
        """The scores of real grabs at the laptop, .41 to 1.56, with and without the phone seeing
        the hand too."""
        for mine in (0.41, 0.61, 0.81, 0.98, 1.56):
            for looks in (True, False):
                side, late = self.grabs(
                    [("open", mine, "none", 0, 0.4), ("fist", mine, "none", 0, 0.6)], looks
                )
                self.assertEqual(side, "laptop")
                self.assertLess(late, 0.05)
        side, late = self.grabs(
            [("open", 0.98, "open", 0.45, 0.4), ("fist", 0.98, "fist", 0.45, 0.6)]
        )
        self.assertEqual(side, "laptop")
        self.assertLess(late, 0.05)
        side, late = self.grabs([("open", 0.09, "none", 0, 0.4), ("fist", 0.09, "none", 0, 0.8)])
        self.assertEqual(side, "laptop")
        self.assertLess(late, 0.5)  # far away, and nobody sees it better: a short wait
        # the phone is away or locked: no wait
        self.assertLess(
            self.grabs([("open", 0.09, "none", 0, 0.4), ("fist", 0.09, "none", 0, 0.8)], False)[1],
            0.05,
        )

    def test_a_grab_at_the_phone(self):
        for mine, there in (
            (0.3, 1.21),
            (0.14, 1.13),
            (0.7, 0.95),
            (0.75, 0.97),
            (0, 0.46),
            (0, 1.33),
        ):
            side, late = self.grabs(
                [
                    ("open" if mine else "none", mine, "open", there, 0.4),
                    ("open" if mine else "none", mine, "fist", there, 0.6),
                ]
            )
            self.assertEqual(side, "phone")
            self.assertLess(late, 0.05)
        side, late = self.grabs(
            [
                ("none", 0, "open", 0.8, 0.4),
                ("open", 1, "fist", 0.8, 0.04),
                ("none", 0, "fist", 0.8, 0.8),
            ]
        )
        self.assertEqual(side, "phone")
        self.assertLess(late, 0.6)  # one wrong find at the laptop only holds it up for a moment

    def test_the_phone_compared_its_pictures_already(self):
        from athena import throw

        g = throw.Gesture(1)
        self.assertEqual(
            [g.feed(s) for s in ("fist", "open", "between", "fist")],
            ["show", "ready", "ready", "grabbed"],
        )
        g = throw.Gesture()
        self.assertEqual(
            [g.feed(s) for s in ("open", "open", "fist", "open", "fist", "fist")][-3:],
            ["ready", "ready", "grabbed"],
        )

    def test_a_flickering_hand_grabs_nothing(self):
        """Half-closed fingers are read as open and fist by turns. That was taken for a grab."""
        from athena import throw

        for way in (("open", "fist"), ("fist", "open"), ("open", "fist", "none")):
            g = throw.Gesture()
            self.assertNotIn("grabbed", [g.feed(s) for s in way * 20])
        g = throw.Gesture()
        for s in ("open", "open", "fist", "none"):
            g.feed(s)
        self.assertEqual(g.feed("fist"), "grabbed")  # one lost picture doesn't matter

    def test_only_the_hand_that_was_open_grabs(self):
        from athena import throw, whose

        def play(*looks):
            """looks: what each hand in the picture is and where, the followed one first."""
            g, who = throw.Gesture(), whose.Whose()
            for i, hands in enumerate(looks):
                all = [dict(shape=s, x=x, y=0.5, size=0.1) for s, x in hands]
                who.feed("laptop", all, 100 + i / 20)
                g.feed(hands[0][0], who.main["laptop"])
            return g.stage

        mine, other = ("open", 0.3), ("fist", 0.7)
        self.assertEqual(play(*[[mine, other]] * 5, *[[("fist", 0.3), other]] * 3), "grabbed")
        # the eyes go over to the fist beside it
        self.assertEqual(play(*[[mine, other]] * 5, *[[other, mine]] * 9), "ready")
        self.assertEqual(play(*[[mine]] * 5, *[[other]] * 9), "ready")
        # that one was open as well, so it means it
        self.assertEqual(play(*[[mine, ("open", 0.7)]] * 5, *[[other, mine]] * 3), "grabbed")

    def test_the_hand_that_closes_is_followed(self):
        """Two people: the open hand is easier to see, but the one that just closed means it."""
        from athena import eyes

        flat = [(i % 5 - 2, i % 3 - 1, 0) for i in range(21)]
        out, shut = list(flat), list(flat)
        for knuckle in (5, 9, 13, 17):
            out[knuckle + 3] = tuple(3 * v + 3 for v in flat[knuckle + 1])
            shut[knuckle + 3] = flat[knuckle]

        def find(x, w, size):
            way = lambda i: -size / 2 if i == 9 else size / 2 if i == 0 else 0
            return [(x, 0.5 + way(i)) for i in range(21)], w

        m = eyes.Moving()
        for i in range(20):
            x = i * 0.006
            m.pick([find(0.2 + x, out, 0.1), find(0.9 - x, out, 0.15)], i / 20)
        self.assertGreater(m.mine["x"], 0.5)
        for i in range(20, 25):
            x = i * 0.006
            closed, other = find(0.2 + x, shut, 0.1), find(0.9 - x, out, 0.15)
            self.assertIs(m.pick([closed, other], i / 20), closed)

    def test_a_loose_hand_is_no_grab(self):
        """The finger tips of a real fist lie at the knuckles; around a mug they don't."""
        from athena import hand as measure, throw

        hand = [[0.0, 0.0, 0.0] for _ in range(21)]
        for knuckle, x in ((5, -0.02), (9, 0.0), (13, 0.02), (17, 0.04)):
            hand[knuckle] = [x, 0.09, 0]
            hand[knuckle + 1] = [x, 0.11, 0.03]
            hand[knuckle + 3] = [x, 0.08, 0.02]
        self.assertEqual((throw.classify(hand, False), measure.tucked(hand)), ("fist", True))
        for knuckle in (5, 9, 13, 17):
            hand[knuckle + 3][1:] = [0.07, 0.07]
        self.assertEqual((throw.classify(hand, False), measure.tucked(hand)), ("fist", False))

    def test_seen_as_well_by_both(self):
        self.assertLess(
            self.grabs([("open", 0.8, "open", 0.85, 0.4), ("fist", 0.8, "open", 0.85, 1)])[1], 0.5
        )
        self.assertEqual(
            self.grabs([("open", 0.8, "open", 0.85, 0.4), ("fist", 0.8, "open", 0.85, 1)])[0],
            "laptop",
        )

    def test_the_carry_has_its_own_rule(self):
        """An open hand on either side still keeps the window where it is while it is carried."""
        j = carry.Judge()
        for i in range(30):
            j.feed("laptop", "fist", 0.3, i / 30)
            j.feed("phone", "open", 1, i / 30)
            self.assertEqual(j.owner(i / 30), "laptop")

    def test_one_hand_is_followed(self):
        """While something is carried only one hand is looked for, starting where it was. A second
        hand is still searched for now and then."""
        import numpy as np
        from athena import eyes
        from types import SimpleNamespace as N

        class R:
            pass

        def res(*at):
            r = R()
            pts = lambda x, y: [
                N(x=x, y=y - 0.05 if i == 9 else y + 0.05 if i == 0 else y, z=0) for i in range(21)
            ]
            r.hand_landmarks = r.hand_world_landmarks = [pts(*a) for a in at]
            return r

        said = []
        gone = []
        f = np.full((480, 640, 3), 200, np.uint8)
        video = lambda im, ms: (said.append("all"), res((0.3, 0.5), (0.8, 0.8)))[1]
        still = lambda im: res()

        def one(im, ms):
            said.append("one")
            self.covered = float((im[5, 5] == 110).mean())
            return res() if gone else res((0.3 + ms / 1e5, 0.5))

        e = eyes.Eyes(video, [still] * 4, one)
        [e.look(f, 33 * i) for i in range(1, 4)]
        e.moving.mine = min(e.moving.spots, key=lambda s: s["x"])
        e.moving.grabbed()
        e.moving.mine["alive"] = True
        e.last = (100, 150, 200, 200)
        e.holding = True
        said.clear()
        e.look(f, 140)
        self.assertEqual((said, self.covered), (["one"], 1))
        e.look(f, 173)
        # first only its own place, then the whole picture
        self.assertEqual((said, self.covered), (["one"] * 2, 0))
        gone.append(1)
        self.assertIsNotNone(e.look(f, 206))
        # lost: everything is searched, in the same picture
        self.assertEqual(said[-2:], ["one", "all"])
        e.pool.shutdown()

    def test_the_phone_tells(self):
        """The phone says that the room is dark and how quick it was. An old app says neither."""
        import json, struct, socket as so

        p = carry.Phone("x", "127.0.0.1", lambda text: None)
        p.start()
        c = so.create_connection(p.srv.getsockname())
        n = 0
        for m in (
            {"t": "ready", "tells": 1},
            {"t": "dark"},
            {"t": "pace", "looks": 24, "look": 18.4, "card": 9e9, "name": "x"},
            {"t": "see", "shape": "fist", "score": 1},
        ):
            q = p.box.encrypt(struct.pack(">IQ", 1, n), b"\0" + json.dumps(m).encode(), None)
            n += 1
            c.sendall(struct.pack(">I", len(q)) + q)
        end = time.time() + 3
        while p.events.qsize() < 2 and time.time() < end:
            time.sleep(0.01)
        self.assertTrue(p.dark)
        self.assertEqual(p.pace, {"looks": 24, "look": 18, "card": 99999})
        self.assertEqual([p.event()["t"], p.event()["t"]], ["ready", "see"])
        p.stop()
        c.close()

    def test_a_dark_room_that_does_not_look_so(self):
        """At night the camera makes its picture brighter, or sees a face in front of the lit
        screen."""
        import numpy as np
        from athena import eyes

        def p(dark, light, share):
            q = np.full((480, 640, 3), dark, np.uint8)
            q[:, : int(640 * share)] = light
            return [q] * 6

        self.assertTrue(eyes.too_dark(p(5, 230, 0.1)))  # a lit face, black around it
        self.assertFalse(eyes.too_dark(p(44, 60, 0.3)))
        # made brighter: only with the phone's word
        self.assertTrue(eyes.too_dark(p(44, 60, 0.3), True))
        for day in (p(17, 138, 0.3), p(15, 250, 0.2), p(88, 120, 0.3)):
            # a dark shirt by day, a window behind, a lamp: also when the phone lies on its face
            self.assertFalse(eyes.too_dark(day, True))
        self.assertEqual(eyes.room(p(44, 60, 0.5)), [52, 60, 0.0])
        self.assertIsNone(eyes.room([]))

    def test_things_that_keep_still(self):
        from athena import eyes

        flat = [(i % 5 - 2, i % 3 - 1, 0) for i in range(21)]

        def find(x, y, size):
            return (
                [(x, y - size / 2 if i == 9 else y + size / 2 if i == 0 else y) for i in range(21)],
                flat,
            )

        m = eyes.Moving()
        cloth, desk = find(0.04, 0.6, 0.035), find(0.4, 0.8, 0.12)
        for i in range(60):
            got = m.pick([cloth], i / 30)
        self.assertIsNone(got)
        v = eyes.Moving()
        for i in range(0, 90, 7):
            # seen only now and then, always in the same place
            v.pick([find(0.7, 0.3, 0.1)], i / 30)
        self.assertTrue(v.thing())
        for i in range(60, 100):
            got = m.pick([cloth, desk], i / 30)
        self.assertIs(got, desk)  # the only real hand, though it rests
        for i in range(100, 130):
            hand_ = find(0.9 - (i - 100) * 0.01, 0.5, 0.07)
            got = m.pick([desk, cloth, hand_], i / 30)
        self.assertIs(got, hand_)
        for i in range(130, 220):
            got = m.pick([desk, cloth, hand_], i / 30)
        self.assertIs(got, hand_)  # it stopped moving, but it is the one that carries
        for i in range(220, 420):
            m.pick([desk], i / 30)
        self.assertTrue(m.resting())  # so it cannot take the window from the phone

    def test_open_without_a_clear_fist(self):
        """The laptop never saw a good fist, only the open hand after it. Holding it open must be
        enough."""
        with mock.patch("athena.bring.show", return_value=(True, False)):
            self.assertEqual(
                self.go([("none", 0, "fist", 0.3, 0.6), ("open", 0.3, "none", 0, 1.2)], bring=True),
                "opened",
            )
        self.assertEqual(
            self.go(
                [
                    ("none", 0, "fist", 0.3, 0.6),
                    ("none", 0, "between", 0.3, 0.3),
                    ("none", 0, "open", 0.3, 1),
                ],
                bring=True,
            ),
            "back",
        )

    def test_one_glimpse_is_enough(self):
        self.go(
            [
                ("none", 0, "fist", 0.3, 0.6),
                ("none", 0, "none", 0, 0.6),
                ("fist", 0.3, "none", 0, 0.04),
                ("none", 0, "none", 0, 0.3),
            ],
            bring=True,
        )
        self.assertEqual(self.c.at, "laptop")

    def test_rushing_fist_is_not_open(self):
        j = carry.Judge()
        [j.feed("phone", "fist", 1, i / 30, 0.2) for i in range(10)]
        for i in range(10):
            j.feed("phone", "open", 1, (10 + i) / 30, 0.2 + i * 0.05)
            self.assertFalse(j.opened("phone", (10 + i) / 30))
        for i in range(12):
            j.feed("phone", "open", 1, (20 + i) / 30, 0.65)
        self.assertTrue(j.opened("phone", 31 / 30))

    def test_installed_web_app_is_a_window(self):
        """WhatsApp Web as its own app has no "Chrome" in its name; it must lift off as the window
        it is, not as a white card."""
        tab = {
            "url": "https://web.whatsapp.com/",
            "title": "WhatsApp",
            "active": True,
            "focused": True,
            "id": 1,
            "alone": True,
        }
        ctx = {
            "wm_class": "crx_hnpfjngllnobngcgfapefoaidbinmjnm",
            "title": "WhatsApp Web - WhatsApp",
            "windows": ["WhatsApp Web - WhatsApp"],
        }
        for title in ("WhatsApp Web - WhatsApp", "WhatsApp"):
            self.assertEqual(
                carry.style({"kind": "page", "tab": tab}, dict(ctx, title=title, windows=[title])),
                "window",
            )

    def test_silent_desktop(self):
        """The desktop told nothing: Chrome's own word is enough to lift the window instead of a
        plain card."""
        tab = {
            "url": "https://web.whatsapp.com/",
            "title": "(3) WhatsApp",
            "active": True,
            "focused": True,
            "id": 1,
            "alone": True,
        }
        self.assertEqual(carry.style({"kind": "page", "tab": tab}, {}), "window")
        self.assertEqual(carry.style({"kind": "page", "tab": dict(tab, focused=False)}, {}), "item")

    def test_window_titles(self):
        from athena import pick

        t = lambda s: {"title": s}
        self.assertTrue(pick.shows("(434) YouTube - Google Chrome", t("(435) YouTube")))
        self.assertTrue(pick.shows("Gmail - Inbox (3) - Gmail", t("Inbox (3) - Gmail")))
        self.assertFalse(pick.shows("Notes - Google Chrome", t("YouTube")))
        self.assertFalse(pick.shows("Notes", t("")))

    def test_app_list(self):
        from athena import pick, bring

        for a in pick.KNOWN:
            self.assertTrue(
                a["name"] and a["android"] and all("/" not in p and "." in p for p in a["android"]),
                a,
            )
            self.assertTrue(all("://" not in s for s in a.get("sites", ())), a)
        names = [a["name"] for a in pick.KNOWN]
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(bring.SITES["com.whatsapp"], "https://web.whatsapp.com/")

    def test_offer(self):
        """An app that isn't on the laptop is offered, once a month, and only from its own maker's
        page."""
        import tempfile, pathlib
        from athena import bring

        with tempfile.TemporaryDirectory() as d:
            bring.ASKED = pathlib.Path(d) / "offered.json"
            sig = {"app": "org.thoughtcrime.securesms", "label": "Signal"}
            shot = pathlib.Path(d) / "a.jpg"
            shot.write_bytes(b"x")
            text, acts = bring.offer(None, sig, shot)
            self.assertIn("install", acts)
            self.assertIn("Signal", text)
            self.assertIsNone(bring.offer(None, sig, shot))
            self.assertEqual(bring.offer(("app", "x"), sig, shot)[1], {})
            self.assertEqual(
                list(
                    bring.offer(
                        ("front", "https://instagram.com/"),
                        {"app": "com.instagram.android", "label": "Instagram"},
                        shot,
                    )[1]
                ),
                ["picture"],
            )
            self.assertIsNone(
                bring.offer(None, {"app": "com.sec.android.app.camera", "label": "Camera"}, None)
            )

    def test_phone_apps_on_the_laptop(self):
        from athena import bring

        keep = bring.laptop_app
        bring.laptop_app = lambda *a: None
        try:
            for app, kind in (
                ("com.whatsapp", "site"),
                ("com.instagram.android", "front"),
                ("com.google.android.keep", "site"),
                ("com.google.android.calendar", "site"),
                ("com.google.android.apps.photos", None),
                ("some.bank.app", None),
            ):
                self.assertEqual((bring.find({"app": app, "label": "x"}) or [None])[0], kind, app)
        finally:
            bring.laptop_app = keep

    def test_a_dark_room(self):
        import numpy as np
        from athena import eyes

        p = lambda v: np.full((480, 640, 3), v, np.uint8)
        self.assertTrue(eyes.too_dark([p(12)] * 6))
        self.assertFalse(eyes.too_dark([p(12)] * 5 + [p(60)]))
        # one bright picture: the camera was still getting used to it
        self.assertFalse(eyes.too_dark([p(12)]))

    def test_a_page_on_paper(self):
        """Printed text becomes a file to work with, anything else a picture seen from above. Before
        the picture is taken, nothing moves."""
        import cv2, tempfile, pathlib, numpy as np
        from athena import bring, page

        w = {"app": "in.grabthrow.helper", "label": "Page", "paper": "text", "text": "One\n\nTwo"}
        self.assertEqual(bring.find(w), ("paper", "text"))
        self.assertIsNone(bring.offer(("paper", "text"), w, None))
        with (
            tempfile.TemporaryDirectory() as d,
            mock.patch.object(pathlib.Path, "home", lambda: pathlib.Path(d)),
            mock.patch.object(page, "tell"),
            mock.patch.object(page, "reader", lambda: None),
        ):
            self.assertEqual(
                pathlib.Path(bring.keep_page("text", w, None)).read_text(), "One\n\nTwo\n"
            )
            im = np.full((1200, 900, 3), 60, np.uint8)
            q = np.array([[150, 120], [760, 160], [800, 1080], [90, 1040]])
            cv2.fillPoly(im, [q], (245, 245, 245))
            shot = pathlib.Path(d) / "s.png"
            cv2.imwrite(str(shot), im)
            self.assertLess(abs(page.corners(im) - q).max(), 12)
            flat = cv2.imread(bring.keep_page("picture", w, shot))
            self.assertGreater(flat[20:-20, 20:-20].min(), 200)
            self.assertIsNone(page.corners(np.full((900, 700, 3), 180, np.uint8)))
            (pathlib.Path(d) / "no.jpg").write_bytes(b"x")
            page.save(pathlib.Path(d) / "no.jpg", pathlib.Path(d) / "o.jpg")
            self.assertEqual((pathlib.Path(d) / "o.jpg").read_bytes(), b"x")
            self.assertTrue(bring.keep_page("text", dict(w, sure=0.9), shot).endswith(".odt"))
            self.assertTrue(bring.keep_page("text", dict(w, sure=0.4), shot).endswith(".jpg"))
            # unsure means handwriting: never nonsense as text
            self.assertIn("handwriting", page.tell.call_args[0][0])
        for say, words in (("none", "Take the picture"), ("reading", "still reading")):
            b = carry.Bring.__new__(carry.Bring)
            b.back = lambda why: why
            self.assertIn(words, b.heard({"t": "what", "paper": say}))

    def page_with_a_drawing(self):
        import cv2, numpy as np

        im = np.full((1400, 1000, 3), 235, np.uint8)
        for x in range(0, 1000, 40):
            cv2.line(im, (x, 0), (x, 1400), (190, 190, 190), 2)
        for y in range(0, 1400, 40):
            cv2.line(im, (0, y), (1000, y), (190, 190, 190), 2)  # squared paper
        for y in (150, 230, 1100, 1180):
            cv2.putText(im, "some words on a line", (100, y), 0, 1.6, (120, 40, 40), 4)
        cv2.rectangle(im, (350, 500), (700, 800), (120, 40, 40), 5)
        cv2.line(im, (350, 800), (700, 500), (120, 40, 40), 5)
        return im

    def test_drawings(self):
        """A drawing is cut out whole, though the model's box is only roughly right, and squared
        paper is no ink."""
        from athena import page

        im = self.page_with_a_drawing()
        self.assertLess(page.ink(im)[850:1000].mean(), 0.001)
        x1, y1, x2, y2 = page.around(im, (400, 540, 760, 860))
        self.assertTrue(
            330 <= x1 <= 350 and 480 <= y1 <= 500 and 700 <= x2 <= 725 and 800 <= y2 <= 825,
            (x1, y1, x2, y2),
        )
        self.assertEqual(len(page.figures(im, [(80, 100, 800, 250), (80, 1050, 800, 1200)])), 1)
        self.assertEqual(page.boxes("sorry", 100, 100), [])
        self.assertEqual(
            page.boxes(
                '```json\n[{"bbox_2d": [100, 100, 500, 400]}, {"bbox_2d": [0, 0, 1000, 1000]}, {"bbox_2d": "x"}, 3]\n```',
                1000,
                2000,
            ),
            [(100, 200, 500, 800)],
        )
        self.assertEqual(page.tidy("a\n[DRAWING 1]\nb\n" + "c\n" * 50)[:4], ["a", "b", "c", "c"])
        self.assertLess(len(page.tidy("a\nb\n" + "c\n" * 50)), 8)
        self.assertEqual(page.gap(["i. We assign", "weights here", "ii. Next"], 1), 0)
        answers = iter(['[{"bbox_2d": [400, 386, 760, 614]}]', "i. first\ngoes on", "ii. last"])
        with mock.patch.object(page, "ask", lambda *a: next(answers)):
            got = page.read(im, "m")
        with mock.patch.object(
            page,
            "ask",
            lambda *a: "[]" if a[3] == page.FIND else self.fail("asked about an empty page"),
        ):
            import numpy as np

            self.assertEqual(page.read(np.full((1400, 1000, 3), 240, np.uint8), "m"), [])
        self.assertEqual(
            [p for p in got if isinstance(p, str) and p], ["i. first", "goes on", "ii. last"]
        )
        self.assertEqual(sum(isinstance(p, tuple) for p in got), 1)

    def test_a_booklet(self):
        """Pages come through the door, in order, and only from the phone that has the key."""
        import cv2, hashlib, hmac, json, pathlib, socket, struct, tempfile, threading
        from athena import book, door
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        jpeg = cv2.imencode(".jpg", self.page_with_a_drawing())[1].tobytes()
        key, B = b"k" * 32, "0123456789abcdef"
        shown, started, turned = [], [], []

        def go(key, w, j=jpeg):
            with socket.create_connection(at) as c:
                x = AESGCM(
                    hmac.new(
                        key, b"athena door" + door.exact(c, 16) + b"p" * 16, hashlib.sha256
                    ).digest()
                )
                c.sendall(b"p" * 16)
                for i, m in enumerate(
                    (b"\0" + json.dumps({"t": "sheet", "book": B, **w}).encode(), b"\1" + j)
                ):
                    m = x.encrypt(struct.pack(">IQ", 1, i), m, None)
                    c.sendall(struct.pack(">I", len(m)) + m)
                (n,) = struct.unpack(">I", door.exact(c, 4))
                return json.loads(x.decrypt(struct.pack(">IQ", 0, 0), door.exact(c, n), None)[1:])

        with (
            tempfile.TemporaryDirectory() as d,
            mock.patch.object(pathlib.Path, "home", lambda: pathlib.Path(d)),
            mock.patch.object(book, "BOOKS", pathlib.Path(d) / "books"),
            mock.patch.object(book, "show", shown.append),
            mock.patch.object(book, "show_page", lambda f, n: turned.append(n)),
            mock.patch.object(book, "later", started.append),
            mock.patch.object(book, "QUIET", 0),
            mock.patch.object(book.shelf, "HOME", pathlib.Path(d) / "Athena/Notes"),
            mock.patch.object(book.page, "reader", lambda: None),
            mock.patch.object(book.page, "tell", lambda *a: None),
        ):
            srv = socket.create_server(("127.0.0.1", 0))
            at = srv.getsockname()
            with mock.patch.object(door, "print", lambda *a, **k: None, create=True):
                t = threading.Thread(target=door.serve, args=(srv, key, book.add, 3))
                t.start()
                self.assertEqual(
                    [go(key, {"page": n, "paper": "picture"}).get("pages") for n in (1, 3, 2, 3)],
                    [1, 2, 3, 3],
                )
                self.assertEqual(started, [])
                self.assertEqual(
                    go(
                        key,
                        {
                            "page": 4,
                            "paper": "text",
                            "text": "Hello there",
                            "sure": 0.95,
                            "boxes": [[0.1, 0.1, 0.9, 0.3]],
                            "texts": [[0.1, 0.1, 0.9, 0.3]],
                        },
                    )["pages"],
                    4,
                )
                self.assertEqual(started, [B])
                for bad in ({"book": "../../x", "page": 1}, {"page": 0}, {"page": "1"}):
                    self.assertEqual(go(key, bad)["t"], "failed")
                self.assertEqual(go(key, {"page": 5}, b"no picture")["t"], "failed")
                self.assertRaises((OSError, ValueError), go, b"x" * 32, {"page": 9})
                t.join()
            srv.close()
            self.assertEqual(sorted(turned), [1, 2, 3, 3, 4])
            (folder,) = (pathlib.Path(d) / "Athena/Notes").iterdir()
            shown.append(next(folder.glob("*.pdf")))
            self.assertEqual(
                sorted(p.name for p in folder.glob("*.jpg")),
                ["01.jpg", "02.jpg", "03.jpg", "04.jpg"],
            )
            self.assertEqual(shown[0].read_bytes().count(b"/Type/Page/"), 4)
            book.read(B)
            self.assertEqual(shown[1].suffix, ".odt")
            shown[1].write_bytes(b"my own words")
            os.utime(shown[1], (1, 1))
            book.read(B)
            self.assertNotEqual(shown[1], shown[2])
            self.assertEqual(shown[1].read_bytes(), b"my own words")  # what you wrote into it stays

    def test_neat_notes(self):
        """The pen comes out of a photo without squares, shadow and rings. A read line replaces its
        own ink, everything else stays."""
        import cv2, numpy as np
        from athena import neat

        im = np.full((1500, 1100, 3), (190, 200, 205), np.uint8)
        im = (im * np.linspace(1, 0.6, 1100)[None, :, None]).astype(np.uint8)
        for k in range(0, 1500, 50):
            cv2.line(im, (0, k), (1100, k), (150, 158, 162), 1)
        for y in range(100, 1500, 120):
            cv2.circle(im, (1080, y), 16, (20, 20, 20), -1)
        pen = (120, 30, 40)
        lines = [
            "the first line of my notes",
            "another line follows here",
            "and one more to be sure",
        ]
        for i, l in enumerate(lines):
            cv2.putText(
                im, l, (90, 300 + 120 * i), cv2.FONT_HERSHEY_SIMPLEX, 1.5, pen, 4, cv2.LINE_AA
            )
        cv2.circle(im, (500, 1000), 150, pen, 4, cv2.LINE_AA)
        mask, _ = neat.pen(im)
        self.assertGreater(mask[250:570, 80:900].sum(), 5000)
        self.assertGreater(mask[840:1160, 340:660].sum(), 2000)
        self.assertLess(mask[:, 1050:].sum(), 60)
        self.assertLess(mask[600:800].sum(), 60)
        seen = []

        def ask(picture, words):
            seen.append(picture)
            return (
                "1: "
                + lines[0]
                + "\n2: "
                + lines[1]
                + "\n3: something else altogether that is far too long for it"
            )

        rows = neat.read(im, ask)
        self.assertEqual((len(seen), rows[0], rows[1]), (1, lines[0], lines[1]))
        with mock.patch.object(neat, "known", lambda: {"model", "weights"}):
            self.assertTrue(neat.sound("model weights"))
            self.assertFalse(neat.sound("madbugs"))
        cute, much = neat.cute(im, rows)
        self.assertAlmostEqual(much, 2 / 3, places=2)
        clean = neat.clean(im)
        same = lambda a, b: np.abs(cute[a:b].astype(int) - clean[a:b]).max(2).__gt__(90).mean()
        self.assertGreater(same(250, 460), 0.02)
        self.assertLess(same(490, 560), 0.001)
        self.assertLess(same(840, 1160), 0.001)  # the third line and the circle are as they were

    def test_an_open_book(self):
        """Page 1 lies on the right. Every page is shown once, and the way to it ends where it
        shows."""
        from athena import booklet

        for n in (1, 2, 3, 7, 100):
            open_ = [booklet.shown(i, n) for i in range(len(booklet.leaves(n)) + 1)]
            self.assertEqual([p for two in open_ for p in two if p], list(range(1, n + 1)))
            self.assertEqual((open_[0], open_[-1], open_[1][1]), ((0, 0), (0, 0), 1))
            for p in range(1, n + 1):
                self.assertIn(p, open_[booklet.place(p)])
        for stiff in (False, True):
            self.assertEqual(
                [round(x, 6) for t in (0, 1) for x in booklet.edge(t, stiff)], [1, 0, -1, 0]
            )
            self.assertTrue(all(booklet.edge(i / 50, stiff)[1] >= -1e-9 for i in range(51)))
            back = booklet.reach(stiff, 0.1)
            for i in range(20, 81, 10):
                x, z = booklet.edge(i / 100, stiff)
                # the page stays under the pointer
                self.assertAlmostEqual(back(x / (1 - z * 0.1)), i / 100, delta=0.02)
        self.assertEqual(booklet.fit(200, 100, 0.5), (0, 0.375, 1, 0.25))
        self.assertEqual(booklet.aspect([(3, 4), (3, 4), (4, 3)]), 0.75)
        for a, b in ((0, 3), (3, 0), (1, 51), (51, 0)):
            way, over = booklet.plan(a, b)
            self.assertEqual(sorted(way + over), list(range(min(a, b), max(a, b))))
            self.assertLessEqual(len(way), 6)

    def test_paper_without_shadows(self):
        """A photo of a page gets even paper. Its ink stays, and a picture that isn't paper is left
        alone."""
        import numpy as np
        from athena import booklet

        a = np.zeros((600, 450, 3), np.uint8)
        a[:] = np.linspace(110, 230, 450)[None, :, None]
        a[100:110, 50:400] = (30, 30, 90)
        b = booklet.even(a)
        paper = b[300]
        self.assertLess(int(paper.max()) - int(paper.min()), 30)
        self.assertLess(b[105, 60:390].max(), 200)
        c = np.zeros((300, 300, 3), np.uint8)
        c[:] = (200, 40, 30)
        self.assertIs(booklet.even(c), c)

    def test_the_book_or_the_pdf(self):
        """An open book is told the page. Without one it is started, and if it can't start the PDF
        opens."""
        import pathlib, tempfile
        from athena import book

        with (
            tempfile.TemporaryDirectory() as d,
            mock.patch.object(book, "spread"),
            mock.patch.object(book, "show") as pdf,
            mock.patch.object(book.subprocess, "Popen") as run,
        ):
            (pathlib.Path(d) / "Notes.pdf").write_bytes(b"")
            run.return_value.poll.return_value = None
            with mock.patch.object(
                book.booklet, "say", lambda **m: {"ok": True, "window": "Notes"}
            ):
                self.assertEqual(book.show_page(d, 2), "Notes")
                run.assert_not_called()
            says = iter([None, None, {"ok": True, "window": "Notes"}])
            with mock.patch.object(book.booklet, "say", lambda **m: next(says)):
                self.assertEqual(book.show_page(d, 2), "Notes")
                self.assertEqual(run.call_args[0][0][3:], [d, "2"])
                pdf.assert_not_called()
            run.return_value.poll.return_value = 1
            with mock.patch.object(book.booklet, "say", lambda **m: None):
                self.assertIsNone(book.show_page(d, 2))
                pdf.assert_called_once()

    def test_a_paper_plane(self):
        """The plane is said before the page. With or without it, and with or without an add-on that
        knows it, the page arrives; a page that fails ends its plane."""
        import base64, cv2, hashlib, hmac, json, pathlib, socket, struct, tempfile, threading
        from athena import door
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        jpeg = cv2.imencode(".jpg", self.page_with_a_drawing())[1].tobytes()
        key, B = b"k" * 32, "0123456789abcdef"
        plane = {
            "t": "plane",
            "book": B,
            "page": 2,
            "speed": 1e9,
            "side": "x",
            "in": 300,
            "picture": base64.b64encode(jpeg).decode(),
        }

        def go(*said, key=key, answer=True):
            with socket.create_connection(at) as c:
                x = AESGCM(
                    hmac.new(
                        key, b"athena door" + door.exact(c, 16) + b"p" * 16, hashlib.sha256
                    ).digest()
                )
                c.sendall(b"p" * 16)
                for i, m in enumerate(said):
                    m = x.encrypt(
                        struct.pack(">IQ", 1, i),
                        m if isinstance(m, bytes) else b"\0" + json.dumps(m).encode(),
                        None,
                    )
                    c.sendall(struct.pack(">I", len(m)) + m)
                if answer:
                    (n,) = struct.unpack(">I", door.exact(c, 4))
                    return json.loads(
                        x.decrypt(struct.pack(">IQ", 0, 0), door.exact(c, n), None)[1:]
                    )

        sheet = {"t": "sheet", "book": B, "page": 2}
        page = b"\1" + jpeg
        log, knows, is_open = [], [True], [False]

        def add(b, n, w, j):
            if j == b"bad":
                raise ValueError("no picture")
            time.sleep(0.6)
            log.append("kept")
            return n

        def desk(srv, say):  # stands in for the add-on and for the open book
            def one(c):
                with c:
                    for l in c.makefile("r"):
                        m = json.loads(l)
                        log.append(m["do"])
                        a = say(m)
                        c.sendall((json.dumps(a) + "\n").encode())
                    log.append("line closed")

            while True:
                try:
                    c, _ = srv.accept()
                except OSError:
                    return
                threading.Thread(target=one, args=(c,), daemon=True).start()

        def card(m):
            if m["do"] == "plane":
                seen.append(
                    (m, cv2.imread(m["picture"]).shape, oct(os.stat(m["picture"]).st_mode)[-3:])
                )
            return {"ok": knows[0]}

        with (
            tempfile.TemporaryDirectory() as d,
            mock.patch.object(door, "RUN", pathlib.Path(d)),
            mock.patch.object(door, "print", lambda *a, **k: None, create=True),
        ):
            srv = socket.create_server(("127.0.0.1", 0))
            at = srv.getsockname()
            seen = []
            show = lambda folder, n: log.append(f"show {n}")
            load = lambda b: {"folder": "/x"}
            t = threading.Thread(
                target=door.serve,
                args=(srv, key, add, 3),
                kwargs={"there": lambda p, w: door.arrive(p, w, show, load)},
            )
            t.start()

            def look(*want, quiet=("where", "line closed")):
                end = time.time() + 5
                while [x for x in log if x not in quiet] != list(want) and time.time() < end:
                    time.sleep(0.02)
                time.sleep(0.15)
                self.assertEqual([x for x in log if x not in quiet], list(want))
                log.clear()

            self.assertEqual(go(plane, sheet, page)["t"], "kept")
            look("kept", "show 2")  # no add-on
            u = [socket.socket(socket.AF_UNIX) for _ in "12"]
            [(s.bind(d + n), s.listen()) for s, n in zip(u, ("/card.sock", "/book.sock"))]
            for s, say in zip(u, (card, lambda m: {"ok": True, "open": is_open[0]})):
                threading.Thread(target=desk, args=(s, say), daemon=True).start()
            go(plane, sheet, page)
            look("plane", "kept", "show 2", "planeland")
            m, size, mode = seen[0]
            self.assertTrue(
                m["left"] and m["side"] == 0 and m["speed"] == 6 and 0 <= m["in"] <= 300, m
            )
            self.assertEqual((size[1], mode), (620, "600"))
            is_open[0] = True
            go(plane, sheet, page)
            # the open book turns as the plane touches it
            look("plane", "kept", "planeland", "show 2")
            go(sheet, page)
            look("kept", "show 2")  # an older app on the phone
            self.assertEqual(go(plane, sheet, b"\1bad")["t"], "failed")
            look("plane", "line closed", quiet=("where",))
            go(plane, answer=False)
            time.sleep(0.5)
            look("plane", "line closed", quiet=("where",))
            knows[0] = False
            go(plane, sheet, page)
            look("plane", "kept", "show 2")  # an older add-on
            for bad in (
                {"picture": "?"},
                {"picture": base64.b64encode(b"no picture").decode()},
                {"picture": None},
            ):
                self.assertEqual(go({**plane, **bad}, sheet, page)["t"], "kept")
                look("kept", "show 2")
            self.assertRaises((OSError, ValueError), go, plane, sheet, page, key=b"x" * 32)
            look()
            self.assertEqual([f for f in os.listdir(d) if f.endswith(".png")], [])
            [s.close() for s in u]
            t.join()
            srv.close()

    def test_never_a_wrong_video(self):
        """Copies of a film share its title. The channel must match, or the length to the second;
        else no video opens, and no list of them."""
        from athena import bring

        row = lambda i, who, long: (i, "A Film", who, long)
        go = lambda rows, who="Maker", long=635: self.look(bring, rows, who, long)
        self.assertIn("v=good", go([row("copy", "Other", 316), row("good", "Maker", 635)]))
        self.assertIsNone(go([row("cut", "Other", 316), row("same", "Copier", 635)]))
        self.assertIn(
            "v=same", self.look(bring, [row("same", "Label", 634)], "Maker", 635, "music")
        )
        self.assertIsNone(go([row("copy", "Other", 316)]))
        self.assertIn("v=b", go([row("a", "Maker", 100), row("b", "Maker - Topic", 635)]))
        self.assertIsNone(go([row("copy", "Other", 316)], long=0))
        self.assertEqual(
            [bring.seconds(t) for t in ("10:35", "1:02:03", None, "LIVE")], [635, 3723, 0, 0]
        )

    def look(self, bring, rows, who, long, site="www"):
        with (
            mock.patch.object(bring, "ask", lambda *a: ""),
            mock.patch.object(bring, "videos", lambda p: rows),
        ):
            return bring.youtube("A Film", who, 0, site, long)

    def test_a_meeting(self):
        """The same meeting opens, not only Meet. Without a code the call stays on the phone."""
        from athena import bring

        m = {"app": "com.google.android.apps.tachyon", "label": "Meet"}
        self.assertEqual(
            bring.find(dict(m, meeting="abc-defg-hij")),
            ("page", "https://meet.google.com/abc-defg-hij"),
        )
        self.assertEqual(bring.find(dict(m, meeting="../evil"))[0], "site")
        z = {"app": "us.zoom.videomeetings", "label": "Zoom", "call": True}
        self.assertEqual(
            bring.find(dict(z, meeting="https://zoom.us/j/123456789")),
            ("page", "https://zoom.us/j/123456789"),
        )
        for bad in (
            "https://evil.example/j/1",
            "https://zoom.us.evil.example/j/1",
            "http://zoom.us/j/1",
        ):
            self.assertNotEqual((bring.find(dict(z, meeting=bad)) or ("", ""))[1], bad)

    def test_a_private_screen(self):
        """Only the app's name comes from a private screen: it opens the app, never a picture."""
        from athena import bring
        import tempfile
        from pathlib import Path

        keep, asked = bring.laptop_app, bring.ASKED
        bring.laptop_app = lambda *a: None
        bring.ASKED = Path(tempfile.mkdtemp()) / "offered.json"
        try:
            self.assertEqual(
                bring.find({"app": "com.whatsapp", "label": "WhatsApp", "private": True})[0], "site"
            )
            self.assertIsNone(
                bring.find({"app": "com.android.chrome", "label": "Chrome", "private": True})
            )
            self.assertNotIn(
                "picture",
                (
                    bring.offer(
                        ("front", "x"),
                        {"app": "com.instagram.android", "label": "Instagram", "private": True},
                        __file__,
                    )
                    or ("", {})
                )[1],
            )
        finally:
            bring.laptop_app, bring.ASKED = keep, asked

    def test_another_makers_app(self):
        """Gmail on the phone opens Gmail's website, not whatever mail program is here."""
        from athena import bring

        self.assertNotIn(
            "thunderbird",
            str(bring.find({"app": "com.google.android.gm", "label": "Gmail"})).lower(),
        )

    def test_a_slow_chrome_still_closes(self):
        """Chrome answered the first question too late; its answer must never pass for the answer to
        the next one."""
        import json, socket, struct, subprocess, tempfile, threading

        with tempfile.TemporaryDirectory() as d:
            p = subprocess.Popen(
                ["/usr/bin/python3", "-IS", str(HERE / "host.py")],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                env={"XDG_RUNTIME_DIR": d},
            )
            late = [3.2, 0, 1.8]

            def addon():
                while h := p.stdout.read(4):
                    m = json.loads(p.stdout.read(struct.unpack("=I", h)[0]))
                    time.sleep(late.pop(0))
                    a = json.dumps(
                        [{"id": 7}] if m == "tabs" else {"ok": True, "did": m["do"]}
                    ).encode()
                    p.stdin.write(struct.pack("=I", len(a)) + a)
                    p.stdin.flush()

            threading.Thread(target=addon, daemon=True).start()
            s = f"{d}/grab-throw/chrome-{p.pid}.sock"

            def ask(o):
                with socket.socket(socket.AF_UNIX) as c:
                    c.settimeout(8)
                    c.connect(s)
                    c.sendall(json.dumps(o).encode())
                    return json.loads(c.recv(65536))

            try:
                for _ in range(100):
                    if __import__("os").path.exists(s):
                        break
                    time.sleep(0.02)
                self.assertEqual(ask("tabs"), [])
                self.assertEqual(ask({"do": "lift"})["did"], "lift")
                self.assertEqual(ask({"do": "close"})["did"], "close")
            finally:
                p.kill()
                p.wait()
                p.stdin.close()
                p.stdout.close()

    def test_chrome_was_slow_at_the_grab(self):
        """The add-on said nothing at the grab, but answers by the time the phone has the page: then
        that very tab closes, without pressing keys."""
        tab = {k: v for k, v in TAB.items() if k in ("url", "title", "active", "focused")}
        item = pick.choices(CTX, [tab], [])[0]
        for now, log in (
            ([dict(TAB)], ["grab", "close"]),
            ([dict(TAB, alone=True)], ["grab", "close window"]),
            ([dict(TAB), dict(TAB, id=99)], ["grab", "close"]),
            ([], ["grab", "close"]),
        ):
            with (
                mock.patch.object(pick, "chrome_do", return_value=True) as do,
                mock.patch.object(pick, "chrome_tabs", return_value=now),
            ):
                self.go([("fist", 0.3, "none", 0, 0.1)], item, CTX)
                self.c.opened()
            self.assertEqual(self.c.card.log, log)
            self.assertEqual(
                [c.kwargs["do"] for c in do.call_args_list],
                ["close"]
                if len(now) == 1 and "alone" not in log[1] and not now[0].get("alone")
                else [],
            )

    def test_the_same_page_in_another_browser_stays(self):
        with mock.patch.object(pick, "chrome_tabs", return_value=[dict(TAB, browser=[50, 40])]):
            self.assertNotIn("id", pick.tab_again({"url": TAB["url"]}, TAB["url"], 99))
            self.assertEqual(pick.tab_again({"url": TAB["url"]}, TAB["url"], 40)["id"], 4)

    def test_web_app_window_closes(self):
        """An installed web app has no tabs, and its title starts with the app's own name, so its
        window closes."""
        ctx = dict(
            CTX,
            wm_class="chrome-hnpfjngllnobngcgfapefoaidbinmjnm-Profile_1",
            title="WhatsApp Web - WhatsApp",
        )
        item = pick.choices(
            ctx,
            [
                {
                    "url": "https://web.whatsapp.com/",
                    "title": "WhatsApp",
                    "active": True,
                    "focused": True,
                }
            ],
            [],
        )[0]
        with mock.patch.object(pick, "chrome_tabs", return_value=[]):
            self.go([("fist", 0.3, "none", 0, 0.1)], item, ctx)
            self.c.opened()
        self.assertEqual(self.c.card.log, ["grab", "close window"])

    def test_the_right_tab_closes(self):
        from athena import pick

        keep = pick.chrome_do, pick.chrome_tabs
        now, done = {}, []

        def do(sock, **o):
            if o["do"] == "close" and o["url"] == now.get("url"):
                done.append(o["url"])
                return True
            return o["do"] == "back"

        pick.chrome_do, pick.chrome_tabs = (
            do,
            lambda: (
                [
                    {"id": 7, "sock": "a", "url": now["url"]},
                    {"id": 7, "sock": "other Chrome", "url": "https://x.com/"},
                ]
                if now
                else []
            ),
        )
        try:
            for url, closes in (
                ("https://maps.com/@1", True),
                ("https://maps.com/@2?z=3#k", True),
                ("https://bank.com/@1", False),
            ):
                now["url"] = url
                done.clear()
                self.assertEqual(
                    pick.close_tab({"id": 7, "sock": "a"}, "https://maps.com/@1"), closes, url
                )
                self.assertEqual(done, [url] if closes else [])
            now.clear()
            self.assertFalse(pick.close_tab({"id": 7, "sock": "a"}, "https://maps.com/@1"))
        finally:
            pick.chrome_do, pick.chrome_tabs = keep

    def test_pinch(self):
        import json
        from athena import throw
        from pathlib import Path

        hands = [
            h["world"]
            for h in json.loads(
                Path(__file__).with_name("hands-test").joinpath("hands.json").read_text()
            )["hands"]
        ]
        self.assertEqual(
            (throw.classify(hands[0], True), throw.classify(hands[-1], True)), ("open", "fist")
        )
        # with the fist setting it is still an open hand
        self.assertEqual(throw.classify(hands[-1], False), "open")

    def test_same_place(self):
        """The phone turns some website addresses into the app's own, so the same chat opens."""
        import re
        from athena import pick

        go = lambda name, url: next(
            (
                re.sub(p, re.sub(r"\$(\d)", r"\\\1", to), url)
                for a in pick.KNOWN
                if a["name"] == name
                for p, to in a.get("links", ())
                if re.fullmatch(p.strip("^$"), url)
            ),
            None,
        )
        self.assertEqual(
            go("Telegram", "https://web.telegram.org/k/#@durov"), "tg://resolve?domain=durov"
        )
        self.assertIsNone(go("Telegram", "https://web.telegram.org/k/#-1001234"))
        self.assertEqual(
            go("WhatsApp", "https://web.whatsapp.com/send?phone=15550100&text=hi"),
            "https://wa.me/15550100",
        )
        self.assertIsNone(go("WhatsApp", "https://web.whatsapp.com/"))
        self.assertEqual(
            go("Slack", "https://app.slack.com/client/T0ABC/C0DEF/thread/1"),
            "slack://channel?team=T0ABC&id=C0DEF",
        )

    def test_moment(self):
        from athena import pick

        p = [
            {"name": "totem", "at": 61.5, "url": "", "title": ""},
            {"name": "vlc", "at": 9, "url": "file:///home/a/My%20film.mp4", "title": "x"},
        ]
        self.assertEqual(pick.moment("/home/a/b.mp4", p, "totem"), 61.5)
        self.assertEqual(pick.moment("/home/a/My film.mp4", p, "vlc"), 9)
        self.assertEqual(pick.moment("/home/a/c.pdf", p, "evince"), 0)

    def test_phone_has_the_same_rules(self):
        """Hand.java on the phone and hand.py here must judge the same hands alike, or the two
        cameras fight over them."""
        import json, math, shutil, subprocess, tempfile
        from athena import eyes, hand, throw
        from pathlib import Path

        if not shutil.which("javac"):
            self.skipTest("needs Java")
        here = Path(__file__).resolve().parent
        ex = json.loads((here / "hands-test/hands.json").read_text())
        ask, mine = [], []
        for h in ex["hands"]:
            p = h["image"]
            x, y = throw.palm(p)
            x = 1 - x
            size = math.hypot((p[0][0] - p[9][0]) * 640, (p[0][1] - p[9][1]) * 480) / 640
            ask.append(["hand", *sum(h["world"], []), *sum(p, []), h["face"]])
            mine.append(
                [
                    *(
                        {"between": 1, "fist": 2, "open": 3}[throw.classify(h["world"], pinch)]
                        for pinch in (False, True)
                    ),
                    x,
                    y,
                    size,
                    hand.score(size, x, y, hand.facing(h["world"]), h["face"]),
                    eyes.shown(p, h["world"]),
                ]
            )
        for f in ex["faces"]:
            ask.append(["face", *f])
            mine.append([hand.face(f[:2], f[2:4], f[4:])])
        smooth, follow, real = hand.Smooth(), hand.Follow(0.5), hand.Real()
        for ms, x, y in ex["path"]:
            ask.append(["path", ms, x, y])
            mine.append([int(real(x, y, ms / 1000)), follow(smooth(x, ms / 1000, 0.045))])
        with tempfile.TemporaryDirectory() as d:
            subprocess.run(
                [
                    "javac",
                    "-d",
                    d,
                    str(ROOT / "phone-app/app/src/main/java/in/grabthrow/helper/Hand.java"),
                    *map(str, (here / "hands-test").rglob("*.java")),
                ],
                check=True,
            )
            out = subprocess.run(
                ["java", "-cp", d, "in.grabthrow.helper.Check"],
                input="\n".join(" ".join(map(str, a)) for a in ask),
                capture_output=True,
                text=True,
                check=True,
            ).stdout.splitlines()
        self.assertEqual(len(out), len(mine))
        # every shape is among the examples
        self.assertEqual({m[0] for m in mine[: len(ex["hands"])]}, {1, 2, 3})
        for a, line, m in zip(ask, out, mine):
            for p, q in zip(map(float, line.split()), m, strict=True):
                self.assertAlmostEqual(
                    p, q, delta=0.002, msg=f"{a[:4]}: the phone says {line}, the laptop {m}"
                )

    def test_range_follows_the_hand(self):
        for start in (0.12, 0.5, 0.9):
            f = hand.Follow(0.5)
            f(start)
            a = [f(start + d) for d in (0, 0.1, 0.3, 0.2, 0.1, 0, -0.1)]
            self.assertTrue(
                a[1] >= a[0]
                and a[3] < a[2]
                and a[4] < a[3]
                and a[5] < a[4]
                and all(-1e-9 <= v <= 1 + 1e-9 for v in a),
                a,
            )

    def test_wrong_find_is_skipped(self):
        r = hand.Real()
        self.assertTrue(r(0.2, 0.5, 0))
        self.assertFalse(r(0.8, 0.5, 0.03))
        self.assertTrue(r(0.22, 0.5, 0.06))
        self.assertEqual([r(0.8, 0.5, 0.1 + i / 30) for i in range(5)][-1], True)

    def test_side_is_learned(self):
        c = carry.Held()
        c.begin("laptop", 0.5, FakePhone(), carry.Judge())
        c.where = 0
        c.places["laptop"], c.raw = 0.4, 0.15
        c.way("phone")
        self.assertEqual(c.side, "left")
        c.places["phone"], c.raw = 0.1, 0.4
        c.way("laptop")
        self.assertEqual(c.side, "left")

    def test_bring_to_laptop(self):
        with mock.patch("athena.bring.show", return_value=(True, False)):
            self.assertEqual(
                self.go(
                    [
                        ("none", 0, "fist", 0.3, 0.5),
                        ("fist", 0.3, "none", 0, 1),
                        ("open", 0.3, "none", 0, 0.4),
                    ],
                    bring=True,
                ),
                "opened",
            )
        self.assertEqual(self.c.card.log, ["grab", "land"])
        self.assertEqual(self.c.phone.said, ["grab", "drop", "landed", "bye"])

    def test_bring_and_put_back(self):
        self.assertEqual(
            self.go(
                [
                    ("none", 0, "fist", 0.3, 0.5),
                    ("fist", 0.3, "none", 0, 1),
                    ("none", 0, "fist", 0.3, 1),
                    ("none", 0, "open", 0.3, 0.4),
                ],
                bring=True,
            ),
            "back",
        )
        self.assertEqual(self.c.phone.said, ["grab", "drop", "hold", "stay", "bye"])

    def test_calls(self):
        """A meeting others can join opens by its address. Any other call moves as it is; when that
        can't be, it stays on the phone."""

        def land(what, found, good=True):
            c = carry.Bring(FakePhone(), carry.Judge("phone"), FakeCard())
            c.ready.set()
            c.what, c.found = what, found
            with (
                mock.patch.object(carry.time, "sleep", lambda s: None),
                mock.patch("athena.bring.show", return_value=(True, False)) as show,
                mock.patch("athena.bring.ask_later"),
                mock.patch(
                    "athena.call.move", return_value=(good, "" if good else "it stays")
                ) as move,
            ):
                how = c.land_laptop()
            return how, "landed" in c.phone.said, move.called, show.called

        for what, found in (
            ({"app": "com.whatsapp", "call": True}, ("app", "x.desktop")),
            ({"app": "com.whatsapp", "call": True, "private": True}, None),
            (
                {"app": "org.telegram.messenger", "call": True},
                ("page", "https://web.telegram.org/"),
            ),
        ):
            self.assertEqual(land(what, found), ("opened", True, True, False))
            self.assertEqual(land(what, found, False), ("it stays", False, True, False))
        self.assertIn(
            "meeting's code",
            land({"app": carry.MEET[0], "call": True}, ("site", "https://meet.google.com/"))[0],
        )
        for what in (
            {"app": carry.MEET[0], "call": True, "meeting": "abc-defg-hij"},
            {"app": "com.whatsapp"},
        ):
            self.assertEqual(
                land(what, ("page", "https://meet.google.com/abc-defg-hij")),
                ("opened", True, False, True),
            )

    def test_the_copy_or_the_window(self):
        """Just copied: the copy. Another window opened by accident: still the copy. Stayed there,
        put it back, or thrown already: the window."""
        from athena import pick

        def first(age, there=None, thrown=None):
            got = pick.choices(
                {
                    "wm_class": "x",
                    "title": "Notes",
                    "clip_text": "milk",
                    "clip_age": age,
                    "copy_id": "7",
                    "front_age": there,
                },
                [],
                [],
                thrown,
            )
            return bool(got) and got[0]["kind"] == "copied text"

        self.assertTrue(first(3, 60))
        self.assertTrue(first(12, 2))
        self.assertTrue(first(3))
        self.assertTrue(first(18, 40))
        self.assertFalse(first(18, 9))
        self.assertFalse(first(21, 60))
        self.assertFalse(first(3, 60, "7"))

    def test_copied_on_the_phone(self):
        """Copied text lands on the clipboard, a link opens too, a file opens, and the app it was
        copied in stays where it is."""
        from athena import bring

        def land(what, shows=True, takes=True, file=None):
            card = FakeCard()
            asked = []
            card.ask = lambda **m: (asked.append(m), takes or m["do"] != "copy")[1]
            c = carry.Bring(FakePhone(), carry.Judge("phone"), card)
            c.what = dict(what, app="in.grabthrow.helper", label="Copy")
            c.found = bring.find(c.what)
            c.ready.set()
            c.phone.parcel = mock.Mock(
                why="", **{"wait.return_value": True, "keep.return_value": file}
            )
            with (
                mock.patch.object(carry.time, "sleep", lambda s: None),
                mock.patch("athena.bring.show", return_value=(shows, False)) as show,
                mock.patch("athena.bring.ask_later"),
                mock.patch("athena.bring.tell") as tell,
                mock.patch.object(c, "close_there") as close,
            ):
                how = c.land_laptop()
            self.assertFalse(close.called)
            return (
                how,
                [m["text"] for m in asked if m["do"] == "copy"],
                show.call_args and show.call_args[0][0],
                "landed" in c.phone.said,
                tell.called,
            )

        self.assertEqual(
            land({"copied": "text", "text": "milk, eggs"}),
            ("opened", ["milk, eggs"], None, True, True),
        )
        self.assertEqual(
            land({"copied": "text", "text": " https://example.com/a "}),
            ("opened", [" https://example.com/a "], ("page", "https://example.com/a"), True, False),
        )
        self.assertEqual(
            land({"copied": "file", "file": "cat.png", "size": 9}, file="/x/cat.png"),
            ("opened", [], ("file", "/x/cat.png"), True, False),
        )
        # the others are not lost without a word
        self.assertTrue(
            land({"copied": "file", "file": "cat.png", "size": 9, "more": 2}, file="/x/cat.png")[4]
        )
        for bad in (
            land({"copied": "text", "text": "milk"}, takes=False),
            land({"copied": "file"}),
        ):
            self.assertNotEqual(bad[0], "opened")
            self.assertFalse(bad[3])

    def test_private_app_with_nothing_here(self):
        for found, opens in ((None, True), (("site", "https://example.com/"), False)):
            c = carry.Bring(FakePhone(), carry.Judge("phone"), FakeCard())
            c.ready.set()
            c.what, c.found = {"app": "com.phonepe.app", "label": "PhonePe", "private": True}, found
            with (
                mock.patch.object(carry.time, "sleep", lambda s: None),
                mock.patch("athena.bring.show", return_value=(opens, False)),
            ):
                self.assertIn("PhonePe keeps this screen private", c.land_laptop())

    def test_apps_of_the_phone(self):
        """The list is kept in one file only this user can read. Nonsense changes nothing."""
        import json, tempfile
        from pathlib import Path

        with (
            tempfile.TemporaryDirectory() as d,
            mock.patch.object(carry, "PHONE_APPS", Path(d) / "a/phone-apps.json"),
        ):
            carry.keep_apps([{"package": "com.a", "label": "A"}, {"package": "com.b"}])
            f = carry.PHONE_APPS
            good = [{"package": "com.a", "label": "A"}, {"package": "com.b", "label": ""}]
            self.assertEqual((json.loads(f.read_text()), f.stat().st_mode & 0o777), (good, 0o600))
            for bad in (None, 5, "x", [1], [{}], {"a": 1}):
                carry.keep_apps(bad)
            self.assertEqual(
                (json.loads(f.read_text()), [p.name for p in f.parent.iterdir()]), (good, [f.name])
            )

    def test_screens(self):
        """What the phone makes of 30 screens, real apps and stand-ins: the one thing that is open,
        what was searched for, or nothing when it can't be sure."""
        import shutil, subprocess, tempfile
        from pathlib import Path

        if not shutil.which("javac"):
            self.skipTest("needs Java")
        here = Path(__file__).resolve().parent
        want = {
            "chat": ("Asha Example",),
            "maps-place": ("Gateway Of India Mumbai", "Gateway of India Mumbai"),
            "maps-search": (None, "pizza"),
            "news-article": (
                "Scientists map the deepest trench in the Indian Ocean in full detail for the first time",
            ),
            "page-in-an-app": ("How tides work",),
            "place": ("Cubbon Park",),
            "podcast": ("Planet Money",),
            "reader-article": ("2.26.0 released",),
            "shop-plain": ("Handmade Oak Desk Lamp",),
            "shop-product": ("Nike Revolution 7 Road Running Shoes", "running shoes"),
            "shop-results": (None, "steel water bottle"),
            "store-app": ("AntennaPod - Podcast Player",),
            "unknown-browser": (
                "Example Domain",
                None,
                "https://example.com/",
                "https://example.com/",
            ),
            "wikipedia-article": ("Banyan",),
            "wikipedia-search": (None, "neem"),
            "youtube-channel": ("Brenda Won",),
            "youtube-search": (None, "lofi beats"),
        }
        files = sorted((here / "screen-test/screens").glob("*.tsv"))
        self.assertEqual(len(files), 30)
        with tempfile.TemporaryDirectory() as d:
            subprocess.run(
                [
                    "javac",
                    "-d",
                    d,
                    str(ROOT / "phone-app/app/src/main/java/in/grabthrow/helper/Page.java"),
                    str(here / "screen-test/Screens.java"),
                ],
                check=True,
            )
            out = subprocess.run(
                [
                    "java",
                    "-Dstdout.encoding=UTF-8",
                    "-cp",
                    d,
                    "in.grabthrow.helper.Screens",
                    *map(str, files),
                ],
                capture_output=True,
                text=True,
                check=True,
            ).stdout.splitlines()
        self.assertEqual(len(out), 30)
        for line in out:
            name, *said = line.split("\t")
            name = name[:-4]
            self.assertEqual(
                said,
                [str(v or "null") for v in (*want.get(name, ()), None, None, None, None)[:4]],
                name,
            )

    def test_lost(self):
        self.assertEqual(
            self.go([("fist", 0.3, "fist", 0.1, 1), ("none", 0, "none", 0, 14)]), "back"
        )

    def test_front_tab_is_real_window(self):
        item = pick.choices(CTX, [TAB], [])[0]
        self.assertEqual((item["value"], carry.style(item, CTX)), (TAB["url"], "window"))
        with mock.patch.object(pick, "chrome_do") as do:
            self.go([("fist", 0.3, "none", 0, 0.1)], item, CTX)
            self.c.opened()
        self.assertEqual(do.call_args.kwargs["do"], "close")
        self.assertEqual(self.c.card.log, ["grab", "close"])

    def test_last_tab_closes_window(self):
        item = pick.choices(CTX, [dict(TAB, alone=True)], [])[0]
        self.go([("fist", 0.3, "none", 0, 0.1)], item, CTX)
        self.c.opened()
        self.assertEqual(self.c.card.log, ["grab", "close window"])

    def test_desktop_silent(self):
        self.assertEqual(pick.choices({}, [TAB], [])[0]["value"], TAB["url"])

    def test_song_in_window_behind(self):
        c = dict(CTX, wm_class="kitty", title="~")
        i = pick.choices(c, [dict(TAB, audible=True, focused=False)], [])[0]
        self.assertEqual(carry.style(i, c), "window")

    def test_out_of_view_stays(self):
        self.assertEqual(
            self.go([("fist", 0.3, "none", 0, 0.5), ("none", 0, "none", 0, 5)]), "laptop"
        )
        self.assertEqual(self.c.card.log, ["grab", "rest"])

    def test_the_card_rests_until_the_hand_is_back(self):
        self.assertEqual(
            self.go([("fist", 0.3, "none", 0, 0.5), ("none", 0, "none", 0, 1)]), "laptop"
        )
        self.assertEqual(self.c.card.log, ["grab"])  # a short miss of the camera
        self.assertEqual(
            self.go(
                [
                    ("fist", 0.3, "none", 0, 0.5),
                    ("none", 0, "none", 0, 4),
                    ("fist", 0.3, "none", 0, 0.5),
                    ("none", 0, "none", 0, 4),
                ]
            ),
            "laptop",
        )
        self.assertEqual(self.c.card.log, ["grab", "rest", "rest"])
        self.assertEqual(
            self.go([("fist", 0.3, "none", 0, 0.5), ("none", 0, "none", 0, 14)]), "back"
        )
        self.assertEqual(self.c.card.log, ["grab", "rest", "back"])

    def test_it_leaves_the_phone_before_it_is_back(self):
        c = carry.Carry(
            {"kind": "text", "send": "text", "value": "hi"},
            {},
            0.5,
            0.5,
            FakePhone(),
            carry.Judge(),
            FakeCard(),
        )
        c.at = "phone"
        with mock.patch.object(carry.time, "sleep", lambda s: None):
            self.assertEqual(c.back(), "back")
        self.assertEqual((c.phone.said, c.card.log), (["drop", "cancel"], ["grab", "back"]))

    def test_no_addon(self):
        t = {"url": TAB["url"], "title": "YouTube", "active": True, "focused": True}
        with mock.patch.object(pick, "from_history", lambda *_, **k: t):
            i = pick.choices(CTX, [], [])[0]
        self.assertEqual((i["value"], carry.style(i, CTX)), (TAB["url"], "window"))

    def sent(self, item, picture=b"jpg"):
        """What really goes over the line to the phone for this item."""
        import json

        p = carry.Phone.__new__(carry.Phone)
        out = []
        p.conn, p.state, p.over, p.item, p.picture = object(), "ready", False, item, picture
        p.events = __import__("queue").Queue()
        p.uploaded = None
        p._send = lambda kind, body: out.append(
            (kind, json.loads(body) if kind == carry.JSON else body)
        )
        p._upload()
        return out, p

    def test_everything_reaches_the_phone(self):
        """A tab, chosen the real way, arrives with its address, its picture and the word that this
        was all."""
        doc = __file__
        for item, key, value in (
            (pick.choices(CTX, [TAB], [])[0], "url", TAB["url"]),
            (dict(pick.file_item("open file", [doc]), page=4), "page", 4),
            ({"kind": "text", "send": "text", "value": "hi"}, "text", "hi"),
        ):
            out, _ = self.sent(item)
            self.assertEqual(
                (out[0][1]["t"], out[0][1][key], out[1], out[-1][1]),
                ("item", value, (carry.CARD, b"jpg"), {"t": "all"}),
            )

    def test_silent_phone(self):
        """The phone has everything but never says that it opened: the window comes back after
        seconds, not minutes. A big file still on its way is not that."""

        class P:
            uploaded = None

        c = carry.Carry.__new__(carry.Carry)
        c.item = {"send": "files"}
        c.phone, c.let_go = P(), 100
        self.assertFalse(c.stuck(200))
        P.uploaded = 99
        self.assertFalse(c.stuck(107))
        self.assertTrue(c.stuck(108.5))
        P.uploaded = 150
        self.assertFalse(c.stuck(157))

    def test_broken_upload_is_told(self):
        """Whatever goes wrong while sending, the window comes back at once and says so."""

        def bad():
            raise ValueError("x")

        _, p = self.sent(pick.choices(CTX, [TAB], [])[0], bad)
        self.assertEqual(p.event()["t"], "failed")

    def test_firefox(self):
        """Firefox says its own address. A page that is open in Chrome is never taken for it, and a
        private window gives no address."""
        c = dict(CTX, wm_class="firefox", title="(3) Example \u2014 Mozilla Firefox", windows=[])
        no = lambda *_, **k: None
        with (
            mock.patch.object(pick, "from_history", no),
            mock.patch.object(pick, "inside", lambda *_: {"url": "https://example.com/"}),
        ):
            i = pick.choices(c, [TAB], [])[0]
            self.assertEqual(
                (i["value"], i["title"], carry.style(i, c)),
                ("https://example.com/", "Example", "window"),
            )
            self.assertNotIn("id", i["tab"])
            self.assertEqual(
                [
                    x
                    for x in pick.choices(
                        dict(c, title="Example \u2014 Mozilla Firefox Private Browsing"), [TAB], []
                    )
                    if x["send"] == "link"
                ],
                [],
            )
        with (
            mock.patch.object(pick, "from_history", no),
            mock.patch.object(pick, "inside", lambda *_: {}),
        ):
            self.assertEqual([x for x in pick.choices(c, [TAB], []) if x["send"] == "link"], [])

    def box(self):
        """An empty place for this test's own files, so nothing of the real desktop is touched."""
        import tempfile, pathlib

        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        b = pathlib.Path(d.name)
        for k, v in (("RUN", b / "run"), ("ZIPS", b / "zips")):
            m = mock.patch.object(pick, k, v)
            m.start()
            self.addCleanup(m.stop)
        e = mock.patch.dict("os.environ", {"XDG_DATA_HOME": str(b / "data")})
        e.start()
        self.addCleanup(e.stop)
        return b

    def first(self, cls, title, said={}, tabs=(), players=(), **more):
        with (
            mock.patch.object(pick, "inside", lambda *_: dict(said)),
            mock.patch.object(pick, "from_history", lambda *_, **k: None),
            mock.patch.object(pick, "real_site", lambda u, e: "xpui" not in u),
        ):
            return (
                pick.choices(
                    {"wm_class": cls, "title": title, "fresh": True, "windows": [title], **more},
                    list(tabs),
                    list(players),
                )
                or [None]
            )[0]

    def test_any_browser_says_its_page(self):
        """Without the add-on: Chromium from the Snap store, Brave, Edge. Another browser's tab with
        the same title is not touched."""
        for cls, name in (
            ("chromium", "Chromium"),
            ("brave-browser", "Brave"),
            ("microsoft-edge", "Microsoft\u200b Edge"),
            ("firefox_firefox", "Mozilla Firefox"),
            ("librewolf", "LibreWolf"),
        ):
            i = self.first(
                cls,
                "YouTube - " + name,
                {"url": "https://example.com/a"},
                [dict(TAB, browser=[11, 12])],
                pid=99,
            )
            self.assertEqual(i["value"], "https://example.com/a", cls)
            self.assertNotIn("id", i["tab"])
        i = self.first(
            "google-chrome", "YouTube - Google Chrome", {}, [dict(TAB, browser=[11, 99])], pid=99
        )
        self.assertEqual(i["tab"]["id"], 4)

    def test_private_windows(self):
        """Nothing of them leaves the laptop: no address, no picture, and not the normal tab with
        the same page."""
        url = {"url": "https://example.com/secret"}
        for cls, title, name in (
            ("google-chrome", "YouTube - Google Chrome", "YouTube - Google Chrome (Incognito)"),
            ("chromium", "A - Chromium", "A - Chromium (Inkognito)"),
            ("brave-browser", "A - Brave", "A - Brave (Private)"),
            ("google-chrome", "A - Google Chrome", "A - Google Chrome (Guest)"),
            ("microsoft-edge", "A - [InPrivate] - Microsoft Edge", ""),
            ("firefox", "A \u2014 Mozilla Firefox Private Browsing", ""),
            ("firefox", "A \u2014 Mozilla Firefox (Privates Fenster)", ""),
            ("firefox", "Mozilla Firefox Private Browsing", ""),
        ):
            i = self.first(cls, title, dict(url, name=name), [TAB], shot=__file__)
            self.assertEqual((i["kind"], i["send"]), ("private window", "none"), title)
        for cls, title, name in (
            ("google-chrome", "How incognito works (Private) - Google Chrome", ""),
            ("firefox", "Private Browsing explained \u2014 Mozilla Firefox", ""),
            ("google-chrome", "A - Google Chrome", "A - Google Chrome - Work"),
        ):
            self.assertEqual(
                self.first(cls, title, dict(url, name=name or title))["send"], "link", title
            )

    def test_the_file_in_the_title(self):
        """The very file, not one of the same name somewhere else."""
        b = self.box()
        for f in ("a/cv.pdf", "b/cv.pdf", "a/my cv.pdf", "a/report (1).pdf", "a/x - y.txt"):
            (b / f).parent.mkdir(exist_ok=True)
            (b / f).write_text(f)
        self.assertEqual(
            pick.open_document({"title": f"cv.pdf ({b}/b) - Viewer"})["value"], [f"{b}/b/cv.pdf"]
        )
        self.assertEqual(
            pick.open_document({"title": f"x - y.txt ({b}/a) - Text Editor"})["value"],
            [f"{b}/a/x - y.txt"],
        )
        self.assertEqual(
            pick.open_document({"title": f"report (1).pdf ({b}/a)"})["value"],
            [f"{b}/a/report (1).pdf"],
        )
        import subprocess

        p = subprocess.Popen(
            [
                "python3",
                "-c",
                "import sys, time; f = open(sys.argv[1]); print(flush=True); time.sleep(20)",
                str(b / "b/cv.pdf"),
            ],
            stdout=subprocess.PIPE,
        )
        p.stdout.readline()
        try:
            self.assertEqual(
                pick.open_document({"title": "cv.pdf", "pid": p.pid})["value"], [f"{b}/b/cv.pdf"]
            )
            self.assertEqual(
                pick.open_document({"title": "Its own title", "pid": p.pid})["value"],
                [f"{b}/b/cv.pdf"],
            )
            (b / "b/next.pdf").write_text("n")
            # the next picture in the same folder
            self.assertEqual(
                pick.open_document({"title": "next.pdf", "pid": p.pid})["value"],
                [f"{b}/b/next.pdf"],
            )
        finally:
            p.kill()
            p.wait()
            p.stdout.close()
        self.assertEqual(
            pick.spans("a - b.txt (~/x) - Editor") & {"a - b.txt", "b.txt"}, {"a - b.txt", "b.txt"}
        )

    def test_unsaved_work(self):
        """What is on the screen goes, and the editor stays open. When it can't be read, the person
        hears that the file is older."""
        b = self.box()
        f = b / "notes.md"
        f.write_text("one\ntwo\n")
        title = f"notes.md ({b}) - Text Editor"
        i = self.first("org.gnome.TextEditor", title, {"text": "one\ntwo"})
        self.assertEqual((i["value"], i.get("stay")), ([str(f)], None))
        i = self.first("org.gnome.TextEditor", title, {"text": "one\ntwo\nthree"})
        self.assertTrue(i["stay"])
        self.assertEqual(
            (
                i["value"][0].rsplit("/")[-1],
                __import__("pathlib").Path(i["value"][0]).read_text(),
                f.read_text(),
            ),
            ("notes.md", "one\ntwo\nthree", "one\ntwo\n"),
        )
        i = self.first("org.gnome.TextEditor", title, {"text": "one", "cut": True, "tabs": 1})
        self.assertEqual(i["value"], [str(f)])
        i = self.first("kate", "*" + title)
        self.assertEqual((i["value"], i["stay"]), ([str(f)], True))
        self.assertIn("saved", i["say"])
        i = self.first("libreoffice-writer", title, {"undo": True})
        self.assertTrue(i["stay"])
        self.assertIn("saved", i["say"])
        i = self.first("org.gnome.TextEditor", title, {"text": "one\ntwo", "tabs": 2})
        self.assertTrue(i["stay"])  # the other tabs
        for t in (
            "\u25cf a.py - x",
            "*a.txt - Mousepad",
            "a.txt* - Kate",
            "a.txt + (~/x) - VIM",
            "a.svg [modified]",
        ):
            self.assertTrue(pick.unsaved(t), t)
        for t in ("a.py - x", "C++ (~/x)", "a*b.txt - x", "2 + 2"):
            self.assertFalse(pick.unsaved(t), t)

    def test_code_editor(self):
        """Unsaved text comes from the editor's own notes. Of several files with one name, the one
        it had open last, and it says so."""
        import json, sqlite3

        b = self.box()
        own = b / "cfg/Code"
        pro = b / "proj"
        for d in "ab":
            (pro / d).mkdir(parents=True)
            (pro / d / "index.js").write_text(d)
        (pro / "one.py").write_text("old")
        w = own / "User/workspaceStorage/1"
        w.mkdir(parents=True)
        (own / "User/globalStorage").mkdir()
        (w / "workspace.json").write_text(json.dumps({"folder": pro.as_uri()}))

        def put(f, k, v):
            db = sqlite3.connect(f)
            db.execute("create table if not exists ItemTable (key text, value text)")
            db.execute("insert into ItemTable values (?, ?)", (k, json.dumps(v)))
            db.commit()
            db.close()

        put(
            own / "User/globalStorage/state.vscdb",
            "history.recentlyOpenedPathsList",
            {"entries": [{"folderUri": pro.as_uri()}]},
        )
        go = lambda t: pick.code_file({"title": t}, b / "cfg")
        self.assertIsNone(go("index.js - proj - Visual Studio Code"))
        put(
            w / "state.vscdb",
            "history.entries",
            [{"editor": {"resource": (pro / "b/index.js").as_uri()}}],
        )
        i = go("index.js - proj - Visual Studio Code")
        self.assertEqual((i["value"], i["stay"]), ([str(pro / "b/index.js")], True))
        self.assertIn("in b.", i["say"])
        i = go("\u25cf one.py - proj - Visual Studio Code")
        self.assertEqual((i["value"], i["old"]), ([str(pro / "one.py")], True))
        k = own / "Backups/1/file"
        k.mkdir(parents=True)
        (k / "x").write_text((pro / "one.py").as_uri() + ' {"mtime":1}\nnew')
        self.assertEqual(
            __import__("pathlib")
            .Path(go("\u25cf one.py - proj - Visual Studio Code")["value"][0])
            .read_text(),
            "new",
        )
        self.assertIsNone(go("one.py - proj [SSH: box] - Visual Studio Code"))

    def test_other_apps(self):
        b = self.box()
        app = lambda *a, **k: (lambda i: (i["kind"], bool(i.get("stay"))))(
            self.first(*a, shot=__file__, **k)
        )
        self.assertEqual(
            self.first("slack", "Slack", {"url": "https://app.slack.com/client/T1/C1"})["value"],
            "https://app.slack.com/client/T1/C1",
        )
        with mock.patch.object(
            pick, "inside", lambda *_: {"url": "https://xpui.app.spotify.com/index.html"}
        ):
            self.assertEqual(
                pick.choices({"wm_class": "spotify", "title": "Spotify"}, [], [])[0]["kind"], "app"
            )
        self.assertEqual(
            app(
                "Signal",
                "Signal",
                {
                    "url": "file:///snap/signal-desktop/1/resources/app.asar/background.html",
                    "text": "",
                },
            ),
            ("app", False),
        )
        self.assertEqual(app("signal", "Signal", {"text": "half a message"}), ("app", False))
        self.assertEqual(app("org.gnome.Calculator", "Calculator"), ("app", True))
        self.assertEqual(app("some-app", "Some App"), ("app", True))
        self.assertEqual(app("org.gnome.Logs", "Logs", {"tool": True}), ("screenshot", False))
        self.assertEqual(
            app("gnome-terminal-server", "me@box: ~", {"terminal": True, "text": "$ ls\na b"}),
            ("text", False),
        )
        i = self.first(
            "thunderbird", "Lunch - Mozilla Thunderbird", {"mail": True, "text": "At one?"}
        )
        self.assertTrue(i["value"][0].endswith("/Lunch.txt"))
        s = b / "song.mp3"
        s.write_text("x")
        i = self.first(
            "rhythmbox",
            "Song",
            players=[{"name": "rhythmbox", "url": s.as_uri(), "at": 12.5, "title": "Song"}],
        )
        self.assertEqual((i["value"], i["at"], i["stay"], i["pause"]), ([str(s)], 12.5, True, True))
        # everything is minimised: nothing is in front
        self.assertIsNone(self.first("", "", tabs=[TAB], windows=[]))
        # not the song in another tab
        self.assertEqual(
            self.first(
                "google-chrome",
                "New Tab - Google Chrome",
                tabs=[dict(TAB, active=False, focused=False, audible=True)],
                shot=__file__,
            )["kind"],
            "screenshot",
        )

    def test_password_apps(self):
        """No picture, no text and not the file: only the same app, or nothing."""
        i = self.first("Bitwarden", "Vault", {"text": "secret"}, shot=__file__)
        self.assertEqual(
            (i["send"], i["secret"], i["stay"], i.get("shot")), ("app", True, True, None)
        )
        self.assertIsNone(carry.picture(i, {"shot": __file__}, "window"))
        for cls in ("org.gnome.seahorse.Application", "KeePassXC"):
            self.assertEqual(
                self.first(cls, "x.kdbx", {"text": "secret", "file": __file__}, shot=__file__)[
                    "send"
                ],
                "none",
                cls,
            )
        for cls in ("Bitwarden", "google-chrome", "firefox"):
            self.assertIsNone(pick.unasked({"wm_class": cls, "shot": __file__}), cls)
        self.assertEqual(
            pick.unasked({"wm_class": "some-app", "shot": __file__})["kind"], "screenshot"
        )

    def test_files_that_cannot_go(self):
        import os

        b = self.box()
        f = b / "a.txt"
        f.write_text("x")
        f.chmod(0)
        self.assertEqual(
            pick.file_item("selected file", [str(f)])["send"], "none" if os.getuid() else "files"
        )
        f.chmod(0o600)
        self.assertEqual(pick.file_item("selected file", [str(f), str(b / "gone")])["send"], "none")
        self.assertIsNone(pick.file_item("open file", [str(b / "gone")]))
        d = b / "trip"
        d.mkdir()
        self.assertIsNone(pick.folder_item(str(d)))
        (d / "1.jpg").write_text("x")
        self.assertEqual(pick.folder_item(str(d))["value"], [str(d)])
        self.assertIsNone(pick.folder_item(str(d), most=0))
        self.assertIsNone(pick.folder_item(str(pick.Path.home())))
        self.assertTrue(pick.zipped(str(d)).endswith("/trip.zip"))
        with mock.patch.object(pick.shutil, "make_archive", side_effect=OSError(28, "full")):
            self.assertRaises(OSError, pick.zipped, str(d))
        self.assertEqual(len(list(pick.ZIPS.glob("zip-*"))), 1)  # half a zip is cleared away

    def test_every_failure_is_told(self):
        """A file that is gone or can't be read, a full disk, a folder that is too big: the window
        comes back at once and says why."""
        b = self.box()
        f = b / "a.txt"
        f.write_text("x")
        d = b / "d"
        d.mkdir()
        item = pick.file_item("open file", [str(f)])
        f.unlink()
        self.assertIn("not there", self.sent(item)[1].event()["why"])
        whole = pick.file_item("open file", [str(d)])
        for e, words in (
            (OSError(28, "full"), "disk is full"),
            (PermissionError(13, "no"), "may not read"),
            (pick.TooBig("That folder is too big to throw"), "too big"),
        ):
            with mock.patch.object(pick, "zipped", side_effect=e):
                self.assertIn(words, self.sent(whole)[1].event()["why"])
        # no picture is no reason to stop
        self.assertIsNone(
            carry.picture({"send": "files", "value": [str(b)]}, {"shot": str(b)}, "window")
        )
        self.go([("fist", 0.3, "none", 0, 0.1)])
        self.c.answered = False
        self.c.phone.queue.append({"t": "gone"})
        self.assertIn("didn't answer", self.c.hand("fist", 0, 0.5, 0.5, 0.3))
        self.assertEqual(self.c.card.log[-1], "back")

    def test_big_file_takes_its_time(self):
        class P:
            uploaded = None
            moved = 1000

        c = carry.Carry.__new__(carry.Carry)
        c.item = {"send": "link"}
        c.phone, c.let_go, c.start = P(), 100, 90
        self.assertFalse(c.stuck(1050))
        self.assertTrue(c.stuck(1061))

    def test_no_wifi(self):
        """By key, without any connection: it waits, or a message at once when it can't wait, and
        nothing is lifted."""
        from athena import throw

        told = []
        item = {"kind": "page", "send": "link", "value": "https://example.com/"}
        with (
            mock.patch.object(throw, "problem", lambda t, *_: told.append(t) or t),
            mock.patch.object(throw.phone, "address", lambda: None),
            mock.patch.object(carry, "CARD_SOCK", __import__("pathlib").Path(__file__)),
        ):
            with (
                mock.patch.object(
                    carry, "Phone", side_effect=OSError(101, "Network is unreachable")
                ),
                mock.patch.object(throw.subprocess, "run"),
            ):
                self.assertEqual(
                    throw.by_key("send", {}, lambda: [item], lambda *a, **k: None)[0], "waits"
                )
                self.assertEqual(told, [])
                self.assertEqual(
                    [i["item"]["value"] for i in later.json.loads(later.FILE.read_text())],
                    [item["value"]],
                )
                with mock.patch.object(later, "put", return_value=False):
                    throw.by_key("send", {}, lambda: [item], lambda *a, **k: None)
                    self.assertIn("same Wi-Fi", told.pop())
            line = mock.Mock()
            with (
                mock.patch.object(carry, "Phone", return_value=line),
                mock.patch.object(carry, "Carry", side_effect=OSError("no card")),
            ):
                throw.by_key("send", {}, lambda: [item], lambda *a, **k: None)
                self.assertIn("stays here", told.pop())
                line.stop.assert_called_once()
            throw.by_key(
                "send",
                {},
                lambda: [{"kind": "private window", "send": "none", "value": [], "why": "private"}],
                None,
            )
            self.assertEqual(told, ["private"])

    def test_what_stays(self):
        """Closes only what the phone really has now."""
        for item, log in (
            ({"kind": "app", "stay": True}, "back"),
            ({"kind": "app"}, "close window"),
            ({"kind": "open file"}, "close window"),
            ({"kind": "open file", "stay": True}, "back"),
            ({"kind": "open folder", "stay": True}, "back"),
            ({"kind": "page in app"}, "back"),
        ):
            self.go(
                [("fist", 0.3, "none", 0, 0.1)],
                dict(item, send="app", value="x", name="x"),
                {"wm_class": "x", "title": "x"},
            )
            self.c.opened()
            self.assertEqual(self.c.card.log[-1], log, item)

    def test_page_names(self):
        for end in (
            "Google Chrome",
            "Chromium",
            "Mozilla Firefox",
            "Brave",
            "Vivaldi",
            "Opera",
            "Microsoft\u200b Edge",
        ):
            for dash in "-\u2014":
                self.assertEqual(pick.page_name(f"(2) A - B {dash} {end}"), "A - B")

    def test_video_goes_on(self):
        t = dict(TAB, url="https://www.youtube.com/watch?v=abc&t=3s", title="(4) A film - YouTube")
        i = pick.choices(
            dict(CTX, title="A film - YouTube - Google Chrome"),
            [t],
            [{"title": "A film", "at": 450.7}],
        )[0]
        self.assertEqual(
            (i["value"], i["address"]), ("https://www.youtube.com/watch?v=abc&t=450s", t["url"])
        )


class Bring(unittest.TestCase):
    """What a throw from the phone opens. No network, no window, no notification."""

    def setUp(self):
        import tempfile
        from athena import bring
        from pathlib import Path

        self.b, self.dir = bring, Path(tempfile.mkdtemp())
        for name, value in (
            ("laptop_app", lambda *a: None),
            ("ASKED", self.dir / "offered.json"),
            ("ask", mock.Mock(side_effect=OSError)),
        ):
            p = mock.patch.object(bring, name, value)
            p.start()
            self.addCleanup(p.stop)

    def go(self, app, **w):
        return self.b.find(dict(w, app=app, label=w.get("label", "x")))

    def test_the_order(self):
        amazon = "in.amazon.mShop.android.shopping"
        all_ = {
            "url": "amazon.in/dp/B1",
            "link": "https://amazon.in/dp/B2",
            "meeting": "abc-defg-hij",
            "title": "Blue shoes",
            "search": "red hat",
        }
        self.assertEqual(self.go(amazon, **all_), ("page", "https://amazon.in/dp/B1"))
        del all_["url"]
        self.assertEqual(self.go(amazon, **all_), ("page", "https://amazon.in/dp/B2"))
        del all_["link"]
        self.assertEqual(self.go(amazon, **all_)[1], "https://meet.google.com/abc-defg-hij")
        del all_["meeting"]
        self.assertEqual(self.go(amazon, **all_), ("front", "https://amazon.in/"))
        del all_["title"]
        self.assertEqual(self.go(amazon, **all_), ("page", "https://www.amazon.in/s?k=red%20hat"))
        self.assertEqual(self.go(amazon), ("front", "https://amazon.in/"))

    def test_the_address_of_the_page_itself(self):
        self.assertEqual(
            self.go("com.android.chrome", url="example.com", link="https://www.example.com/a/b"),
            ("page", "https://www.example.com/a/b"),
        )
        self.assertEqual(
            self.go("com.android.chrome", url="example.com", link="https://other.org/a"),
            ("page", "https://example.com"),
        )
        for url in ("blue shoes", "shoes", "javascript:alert(1)", "file:///etc/passwd"):
            self.assertIsNone(self.go("com.android.chrome", url=url), url)

    def test_media(self):
        song = {"app": "com.jio.media.jiobeats", "title": "Kesariya", "artist": "Arijit Singh"}
        # its address isn't known, and a list of songs isn't the song
        self.assertEqual(
            self.go(song["app"], media=song, title="Now playing"),
            ("front", "https://jiosaavn.com/"),
        )
        self.assertEqual(
            self.go(
                "com.soundcloud.android",
                media={
                    "app": "com.soundcloud.android",
                    "title": "x",
                    "uri": "https://soundcloud.com/a/b",
                },
            ),
            ("page", "https://soundcloud.com/a/b"),
        )
        self.assertEqual(
            self.go(
                "com.soundcloud.android",
                media={
                    "app": "com.soundcloud.android",
                    "title": "arijit",
                    "uri": "https://evil.example/a",
                },
            ),
            ("front", "https://soundcloud.com/"),
        )
        # another app's music is not it
        self.assertIn(
            "Blue%20shoes", self.go("com.etsy.android", media=song, title="Blue shoes")[1]
        )
        self.assertEqual(
            self.go("com.spotify.music", title="Kesariya"), ("front", "https://open.spotify.com/")
        )
        # typed there: the list is what was open
        self.assertEqual(
            self.go("com.spotify.music", search="Kesariya"),
            ("page", "https://open.spotify.com/search/Kesariya"),
        )

    def test_the_site_before_an_app_that_cannot_be_told(self):
        with mock.patch.object(self.b, "laptop_app", lambda *a: "steam.desktop"):
            self.assertEqual(
                self.go("com.valvesoftware.android.steam.community", title="Portal 2"),
                ("page", "https://store.steampowered.com/search/?term=Portal%202"),
            )
            self.assertEqual(
                self.go("com.valvesoftware.android.steam.community"), ("app", "steam.desktop")
            )
            self.assertEqual(
                self.go("org.telegram.messenger", title="Asha"), ("app", "steam.desktop")
            )

    def test_chats_open_the_app(self):
        for app in (
            "com.whatsapp",
            "com.whatsapp.w4b",
            "org.telegram.messenger",
            "com.discord",
            "com.Slack",
            "com.facebook.orca",
            "com.google.android.apps.messaging",
        ):
            self.assertEqual(self.go(app, title="Asha", search="Asha")[0], "site", app)
        self.assertIsNone(self.go("org.thoughtcrime.securesms", title="Asha"))

    def test_navigation(self):
        self.assertIn(
            "/dir/?api=1&destination=India%20Gate",
            self.go("com.google.android.apps.maps", title="India Gate", route=True)[1],
        )
        self.assertIn(
            "/search/?api=1&query=India%20Gate",
            self.go("com.google.android.apps.maps", title="India Gate")[1],
        )

    def test_odd_titles(self):
        t = lambda s, *n: self.b.thing(s, set(n))
        self.assertEqual(
            t("(3) Blue\nshoes \U0001f45f\ufe0f | Amazon.in", "amazon in"), "Blue shoes"
        )
        self.assertEqual(t("Amazon.in: Blue shoes", "amazon in"), "Blue shoes")
        self.assertEqual(t("A film - YouTube", "youtube"), "A film")
        self.assertEqual(t("Spider-Man: No Way Home"), "Spider-Man: No Way Home")
        self.assertEqual(t("\u201cDune\u201d"), "Dune")
        self.assertEqual(t('Say "hi"'), 'Say "hi"')
        self.assertEqual(
            t("\u0d28\u0d28\u0d4d\u200d \u092e\u0947\u0930\u093e"),
            "\u0d28\u0d28\u0d4d\u200d \u092e\u0947\u0930\u093e",
        )
        for s in (
            "",
            None,
            "  ",
            "12:45",
            "\u20b9499",
            "\U0001f600\U0001f600",
            "YouTube",
            "!!!",
            "\ud800",
        ):
            self.assertEqual(t(s, "youtube"), "", repr(s))
        self.assertEqual(self.b.thing("1984", letters=False), "1984")
        long = t("shoe " * 80)
        self.assertTrue(len(long) <= 120 and long.endswith("shoe"))
        self.assertEqual(len(t("x" * 500)), 120)
        self.assertEqual(
            self.go("com.flipkart.android", search='a&b=c #1 "d"')[1],
            "https://www.flipkart.com/search?q=a%26b%3Dc%20%231%20%22d%22",
        )
        self.assertEqual(
            self.go("com.myntra.android", search="Shirt 1/2 sleeve")[1],
            "https://www.myntra.com/Shirt%201%202%20sleeve",
        )
        self.assertEqual(self.go("com.flipkart.android", title="12:45")[0], "front")
        self.assertEqual(self.go("com.flipkart.android", search="501")[0], "page")

    def test_private_screens_and_apps(self):
        everything = {
            "url": "https://a.com/x",
            "link": "https://a.com/y",
            "title": "Secret thing",
            "search": "secret",
            "subject": "secret",
            "name": "secret",
            "meeting": "abc-defg-hij",
        }
        for w in (
            dict(everything, app="com.flipkart.android", private=True),
            dict(everything, app="com.phonepe.app"),
            dict(everything, app="com.sbi.lotusintouch"),
            dict(everything, app="com.google.android.gm", private=True),
        ):
            found = self.b.find(dict(w, label="x"))
            self.assertIn(found[0], ("front", "site"), w["app"])
            self.assertNotIn("ecret", found[1])
        shot = self.dir / "a.jpg"
        shot.write_bytes(b"x")
        for w in (
            {"app": "com.phonepe.app", "title": "Secret thing"},
            {"app": "com.flipkart.android", "private": True, "title": "Secret"},
        ):
            self.assertIsNone(self.b.offer(("front", "https://x/"), dict(w, label="x"), shot))
        with (
            mock.patch.object(self.b, "keep_picture") as keep,
            mock.patch.object(self.b.subprocess, "Popen") as run,
        ):
            self.assertEqual(self.b.show(None, {"app": "com.phonepe.app"}, shot), (False, True))
            keep.assert_not_called()
            run.assert_not_called()

    def test_an_app_that_is_not_in_the_list(self):
        import json

        links = json.dumps(
            [{"target": {"namespace": "android_app", "package_name": "com.acme.shop"}}]
        )
        self.assertIsNone(self.go("com.acme.shop", title="Lamp"))
        with mock.patch.object(self.b, "ask", return_value=links) as ask:
            self.assertEqual(self.go("com.acme.shop", title="Lamp"), ("front", "https://acme.com/"))
            # no other ending: anybody could own that
            self.assertEqual(
                {c.args[0] for c in ask.call_args_list},
                {f"https://{h}/.well-known/assetlinks.json" for h in ("acme.com", "www.acme.com")},
            )
            self.assertIsNone(self.go("com.acme.other"))
            ask.reset_mock()  # the site does not name it
            self.assertIsNone(self.go("com.acme.shop", private=True))
            self.assertIsNone(self.go("com.google.thing"))
            ask.assert_not_called()
        self.assertEqual(self.b.level("com.acme.shop"), "front page")
        shot = self.dir / "a.jpg"
        shot.write_bytes(b"x")
        w = {"app": "com.other.shop", "label": "Other", "title": "Red lamp"}
        for _ in range(2):
            acts = self.b.offer(None, w, shot)[1]
            self.assertIn("q=Red%20lamp", acts["search"][1][-1])  # about this throw, so every time
        self.assertIn("search", self.b.offer(("app", "x"), w, shot)[1])
        self.assertIsNone(self.b.offer(("app", "x"), dict(w, title=""), shot))
        self.assertNotIn(
            "search",
            self.b.offer(None, dict(w, private=True), shot)[1]
            if self.b.offer(None, dict(w, private=True), shot)
            else {},
        )

    def test_a_no_is_remembered(self):
        with mock.patch.object(self.b, "ask", return_value="[]") as ask:
            for _ in range(2):
                self.assertIsNone(self.b.own_site("com.acme.none"))
            self.assertEqual(ask.call_count, 2)  # two hosts, once
        with mock.patch.object(
            self.b, "ask", side_effect=OSError
        ) as ask:  # without a network nothing is learned
            for _ in range(2):
                self.assertIsNone(self.b.own_site("com.acme.later"))
            self.assertEqual(ask.call_count, 4)

    def test_installed_web_pages(self):
        app = "org.chromium.webapk.a0_v2"
        self.assertEqual(
            self.go(app, site="https://notes.example.com/start?a=1"),
            ("site", "https://notes.example.com/start?a=1"),
        )
        self.assertEqual(
            self.go("com.android.chrome", site="https://notes.example.com/"),
            ("site", "https://notes.example.com/"),
        )
        self.assertEqual(
            self.go(app, site="https://notes.example.com/", url="https://notes.example.com/7"),
            ("page", "https://notes.example.com/7"),
        )
        for bad in ("http://a.com/", "javascript:alert(1)", "https://localhost/", "", None, 5):
            self.assertIsNone(self.go(app, site=bad), bad)
        self.assertIsNone(self.go(app, site="https://notes.example.com/", private=True))
        self.assertEqual(self.b.level(app, "Notes", site="https://notes.example.com/"), "own app")
        self.assertEqual(self.b.level(app, "Notes"), "picture only")

    def test_sites_are_asked_once_and_never_for_personal_apps(self):
        import contextlib, io, json

        f = self.dir / "p.json"
        f.write_text(
            json.dumps(
                [
                    {"package": p, "label": l}
                    for p, l in (
                        ("com.acme.shop", "Acme"),
                        ("com.acme.dating", "Acme Two"),
                        ("com.other.thing", "Period diary"),
                        ("com.flipkart.android", "Flipkart"),
                        ("com.phonepe.app", "PhonePe"),
                    )
                ]
            )
        )
        with (
            mock.patch.object(
                self.b,
                "own_site",
                side_effect=lambda app, fetch=True: "https://acme.com/" if fetch else None,
            ) as ask,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(self.b.sites(f), 0)
        self.assertEqual(
            [c.args for c in ask.call_args_list if len(c.args) == 1], [("com.acme.shop",)]
        )

    def test_your_own_apps(self):
        import contextlib, io, json

        public = [
            {
                "name": "Shop",
                "android": ["com.shop"],
                "sites": ["shop.com"],
                "find": "https://shop.com/%s",
            },
            {"name": "Bank", "android": ["com.bank"], "sites": ["bank.com"], "private": True},
        ]
        f = self.dir / "mine.json"

        def go(text):
            f.write_text(text)
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                return pick.merged(public, f), err.getvalue()

        self.assertEqual(pick.merged(public, self.dir / "none.json"), public)
        for broken in ("{", '{"name": "x"}', "5"):
            got, said = go(broken)
            self.assertEqual(got, public)
            self.assertIn("left out", said)
        got, said = go(
            json.dumps(
                [
                    {"name": "Club", "android": ["org.club"], "web": "https://club.org/"},
                    {"name": "Bad", "android": "org.bad"},
                    7,
                    {"name": "No", "android": ["org.no"], "sites": [5]},
                    {"name": "My shop", "android": ["com.shop"], "web": "https://my.shop.com/"},
                    {"name": "Bank", "android": ["com.bank"], "private": False},
                ]
            )
        )
        self.assertEqual([a["name"] for a in got], ["Club", "My shop", "Bank"])
        self.assertEqual(said.count("left out"), 3)
        self.assertEqual(
            got[1],
            {
                "name": "My shop",
                "android": ["com.shop"],
                "sites": ["shop.com"],
                "find": "https://shop.com/%s",
                "web": "https://my.shop.com/",
            },
        )
        self.assertTrue(got[2]["private"])
        self.assertNotIn("web", public[0])

    def test_what_each_app_reaches(self):
        import contextlib, io, json

        f = self.dir / "apps.json"
        f.write_text(
            json.dumps(
                [
                    {"package": p, "label": p}
                    for p in (
                        "com.google.android.youtube",
                        "com.flipkart.android",
                        "com.whatsapp",
                        "com.phonepe.app",
                        "x.y",
                    )
                ]
            )
        )
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(self.b.coverage(f), 0)
        self.assertIn(
            "exact: 1, search: 1, own app: 1, front page: 1, picture only: 1", out.getvalue()
        )

    def test_the_list_is_sound(self):
        from athena import check_apps, pick

        self.assertEqual(check_apps.check(pick.KNOWN), [])
        bad = check_apps.check(
            [
                {
                    "name": "A",
                    "android": ["a b"],
                    "sites": ["https://a.com"],
                    "find": "http://a.com/%s%s",
                    "private": True,
                    "colour": "red",
                }
            ]
        )
        self.assertEqual(len(bad), 5, bad)


class Fetching(unittest.TestCase):
    """The file a viewer on the phone was only showing."""

    def setUp(self):
        import tempfile

        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)

    def test_a_file_that_is_not_there_is_said(self):
        from athena import bring

        w = {"app": "com.google.android.apps.docs", "name": "Unit 3.pdf", "lost": "gone"}
        self.assertIn("didn't find", bring.offer(("page", "https://drive.google.com/"), w, None)[0])
        self.assertIsNone(
            bring.offer(("page", "https://drive.google.com/"), {**w, "lost": None}, None)
        )

    def parcel(self, *parts):
        from athena import parcel

        p = parcel.Parcel(self.dir.name)
        for part in parts:
            p.add(part)
        return p

    def test_it_arrives_whole(self):
        p = self.parcel(b"%PDF", b"-1.7")
        p.end()
        self.assertTrue(p.wait(8))
        first = p.keep("Unit 3.pdf")
        self.assertEqual(__import__("pathlib").Path(first).read_bytes(), b"%PDF-1.7")
        # the same file again, then another one with that name
        for data, name in (
            (b"%PDF-1.7", "Unit 3.pdf"),
            (b"another", "Unit 3 (2).pdf"),
        ):
            p = self.parcel(data)
            self.assertEqual(os.path.basename(p.keep("Unit 3.pdf")), name)
        self.assertEqual(sorted(os.listdir(self.dir.name)), ["Unit 3 (2).pdf", "Unit 3.pdf"])

    def test_nothing_half_stays(self):
        from athena import parcel

        p = self.parcel(b"half")
        p.end()
        self.assertFalse(p.wait(8))
        with mock.patch.object(parcel, "STALLED", 0.1):
            self.assertFalse(self.parcel(b"half").wait(8))
        self.assertEqual(os.listdir(self.dir.name), [])

    def test_names_stay_in_their_folder(self):
        from athena import parcel

        for bad in ("../../.bashrc", "/etc/passwd", ".hidden", "", "a\nb.pdf"):
            name = parcel.safe(bad)
            self.assertTrue(
                name and "/" not in name and "\n" not in name and not name.startswith("."), name
            )
        self.assertLessEqual(len(parcel.safe("ü" * 300 + ".pdf").encode()), 200)
        self.assertTrue(parcel.safe("ü" * 300 + ".pdf").endswith(".pdf"))

    def test_only_documents_are_opened(self):
        from athena import parcel

        self.assertEqual(parcel.order("/x/run.sh"), ["xdg-open", "/x"])
        self.assertEqual(parcel.order("/x/a.PDF"), ["xdg-open", "/x/a.PDF"])

    def test_two_drawings_side_by_side(self):
        from athena import page

        self.assertEqual(page.gap(["a", (1, 2, 3, 4), "b"], 1), 1)


class BusyPhone(unittest.TestCase):
    """During a call or a film the phone must still answer, and a video call keeps its camera."""

    def carry(self):
        p = FakePhone()
        p.blind = True
        card = mock.Mock()
        clock = [1000.0]
        with (
            mock.patch.object(carry, "style", lambda *a: "window"),
            mock.patch.object(carry, "picture", lambda *a: None),
        ):
            c = carry.Carry(
                {"kind": "page", "send": "link", "value": "https://example.com/"},
                {},
                0.5,
                0.5,
                p,
                carry.Judge(),
                card,
            )
        c.start = c.since = clock[0]
        return p, c, clock

    def play(self, c, clock, shape, raw, seconds):
        for _ in range(round(seconds * 30)):
            clock[0] += 1 / 30
            with mock.patch.object(carry.time, "time", lambda: clock[0]):
                how = c.hand(shape, 0 if shape != "none" else 9, 0.5, 0.5, 0.1, raw)
            if how or c.opening:
                return how or "opens there"

    def test_out_of_the_picture_goes_to_the_phone(self):
        p, c, clock = self.carry()
        self.assertIsNone(self.play(c, clock, "fist", 0.5, 0.6))
        self.assertIsNone(self.play(c, clock, "fist", 0.92, 0.3))
        self.assertEqual(self.play(c, clock, "none", None, 1.5), "opens there")
        self.assertEqual(p.said, ["hold", "open"])

    def test_a_short_blink_keeps_it_here(self):
        p, c, clock = self.carry()
        self.play(c, clock, "fist", 0.5, 0.6)
        self.play(c, clock, "none", None, 0.5)
        self.play(c, clock, "fist", 0.5, 0.3)
        self.assertEqual((c.at, p.said), ("laptop", []))

    def test_opened_here_stays_here(self):
        p, c, clock = self.carry()
        self.play(c, clock, "fist", 0.5, 0.6)
        with mock.patch.object(carry.time, "sleep"):
            self.assertEqual(self.play(c, clock, "open", 0.5, 1), "back")

    def test_direct_line(self):
        """The laptop calls the phone itself. Without the right key nobody is heard."""
        import hashlib, hmac, json, socket, struct, tempfile, threading
        from athena import door
        from pathlib import Path
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        key = "ab" * 32
        got = []
        srv = socket.create_server(("127.0.0.1", 0))

        def phone():
            c, _ = srv.accept()
            mine = os.urandom(16)
            c.sendall(mine)
            theirs = door.exact(c, 16)
            box = AESGCM(
                hmac.new(
                    bytes.fromhex(key), b"athena line" + mine + theirs, hashlib.sha256
                ).digest()
            )
            try:
                got.append(
                    json.loads(
                        box.decrypt(
                            struct.pack(">IQ", 0, 0),
                            door.exact(c, struct.unpack(">I", door.exact(c, 4))[0]),
                            None,
                        )[1:]
                    )
                )
            except Exception:
                c.close()
                return
            for n, t in enumerate(("heard", "up")):
                b = box.encrypt(
                    struct.pack(">IQ", 1, n), b"\0" + json.dumps({"t": t}).encode(), None
                )
                c.sendall(struct.pack(">I", len(b)) + b)
            c.close()

        with tempfile.TemporaryDirectory() as d:
            note, line = Path(d) / "door.json", Path(d) / "line"
            line.write_text(str(srv.getsockname()[1]))
            heard = []
            for k, want in ((key, "up"), ("cd" * 32, None)):
                note.write_text(json.dumps({"key": k, "port": 1}))
                t = threading.Thread(target=phone)
                t.start()
                with (
                    mock.patch.object(door, "NOTE", note),
                    mock.patch.object(door, "LINE", line),
                    mock.patch("builtins.print"),
                ):
                    self.assertEqual(door.ring("127.0.0.1", "GT1 x", lambda: heard.append(1)), want)
                t.join()
        srv.close()
        self.assertEqual((got, heard), ([{"call": "GT1 x"}], [1]))


if __name__ == "__main__":
    unittest.main()
