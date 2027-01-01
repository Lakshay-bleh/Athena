"""Run: .venv/bin/python -m unittest test_mirror"""

import os, subprocess, sys, tempfile, time, unittest
from pathlib import Path
from unittest import mock
from athena import control, mirror, signs
from tests.test_control import Desk, Frame, turned


def ell(up=True, right=True, x=0.3, y=0.5, big=1.0):
    """A hand with the finger up or down and the thumb out to the right or left of the picture. Made
    from the photo of a pointing hand."""
    p, w = turned("point")
    w = [list(q) for q in w]
    way = 1 if right else -1
    long = 1.0
    for q in (p, w):
        a, b = q[2], q[9]
        palm = ((q[0][0] - b[0]) ** 2 * (1.78 if q is p else 1) + (q[0][1] - b[1]) ** 2) ** 0.5
        for i, k in ((3, 0.55), (4, long)):
            q[i] = (a[0] + way * k * palm * (0.75 if q is p else 1), a[1], *a[2:])
    cx, cy = p[9]
    v = 1 if up else -1
    return [((a - cx) * big + x, (b - cy) * big * v + y) for a, b in p], [tuple(q) for q in w]


class Frames(unittest.TestCase):
    def test_a_frame(self):
        # the corners across, and both fingers up
        for one, two in (
            (True, False),
            (False, True),
            (True, True),
        ):
            self.assertEqual(signs.pair([ell(one, True, 0.3), ell(two, False, 0.7)]), "frame")
            self.assertEqual(signs.pair([ell(two, False, 0.7), ell(one, True, 0.3)]), "frame")

    def test_no_frame(self):
        # the thumbs away from each other
        self.assertEqual(signs.pair([ell(True, False, 0.3), ell(True, True, 0.7)]), "")
        # somebody further back
        self.assertEqual(signs.pair([ell(True, True, 0.3), ell(True, False, 0.7, big=0.4)]), "")
        # the same hand, found twice
        self.assertEqual(signs.pair([ell(True, True, 0.3), ell(True, False, 0.32)]), "")
        self.assertIsNone(signs.pair([ell()]))
        for a in ("point", "two", "thumb", "open", "fist"):
            for b in ("point", "two", "thumb", "open", "fist"):
                for deg in range(0, 360, 30):
                    self.assertNotEqual(
                        signs.pair(
                            [
                                turned(a, deg),
                                ([(x + 0.4, y) for x, y in turned(b, -deg)[0]], turned(b)[1]),
                            ]
                        ),
                        "frame",
                    )

    def follow(self, plan):
        now, desk = [1000.0], Desk()

        def clock():
            now[0] += 0.03
            return now[0]

        with mock.patch.object(control.time, "sleep", lambda s: None):
            state = {}

            def look(_f, ms):
                state["l"] = plan(ms / 1000)
                return state["l"][0] if state["l"] else None

            control.follow(
                look, lambda: Frame, desk, clock, control.mine.Own([]), lambda: state["l"]
            )
        return desk.did

    def test_one_frame_is_one_time_and_never_the_volume(self):
        both = [ell(True, True, 0.3), ell(True, False, 0.7)]
        self.assertEqual(signs.read(*both[0]), "point up")  # alone it would be louder
        self.assertEqual(self.follow(lambda t: both if 2 < t < 5 else []), ["mirror"])
        # one hand is lost for a moment
        self.assertEqual(
            self.follow(lambda t: both[:1] if 3 < t < 3.6 else both if 2 < t < 6 else []),
            ["mirror"],
        )
        self.assertEqual(
            self.follow(lambda t: both if 2 < t < 3 or 5 < t < 6 else []), ["mirror"] * 2
        )


class Window(unittest.TestCase):
    """With a stand-in for scrcpy. No phone is looked for."""

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = Path(d.name)
        self.said = []
        (self.dir / "known").touch()
        for p in (
            mock.patch.object(mirror.pick, "RUN", self.dir / "run"),
            mock.patch.object(mirror, "tell", lambda t: self.said.append(t) or t),
            mock.patch.object(mirror.direct, "KNOWN", self.dir / "known"),
            mock.patch.object(mirror.own, "SCRCPY", Path(sys.executable)),
            mock.patch.object(mirror.signal, "signal"),
            mock.patch.object(mirror.locked, "now", lambda: False),
        ):
            p.start()
            self.addCleanup(p.stop)

    def test_never_wakes_or_switches_on(self):
        with (
            mock.patch.object(mirror.direct, "serial", return_value=None) as s,
            mock.patch.object(mirror.subprocess, "Popen") as p,
        ):
            mirror.main()
        s.assert_called_once_with()
        p.assert_not_called()
        self.assertIn("Switch Wireless debugging on", self.said[0])
        c = mirror.command("10.0.0.5:4000")
        for flag in ("--no-audio", "--no-power-on", "--no-clipboard-autosync"):
            self.assertIn(flag, c)

    def test_not_allowed_yet(self):
        with (
            mock.patch.object(mirror.direct, "KNOWN", self.dir / "none"),
            mock.patch.object(mirror.direct, "serial") as s,
        ):
            mirror.main()
        s.assert_not_called()
        self.assertIn("Connect a device", self.said[0])

    def test_it_says_when_nothing_opened(self):
        for code, words in ("1", 1), ("0", 0):
            self.said.clear()
            with (
                mock.patch.object(mirror.direct, "serial", return_value="x"),
                mock.patch.object(
                    mirror, "command", lambda s: [sys.executable, "-c", f"raise SystemExit({code})"]
                ),
            ):
                mirror.main()
            self.assertEqual(len(self.said), words)

    def test_the_second_time_ends_it(self):
        code = (
            "import sys, pathlib; from athena import mirror; d = pathlib.Path(sys.argv[1]); mirror.pick.RUN = d / 'run'; mirror.direct.KNOWN = d / 'known'; mirror.own.SCRCPY = pathlib.Path(sys.executable)\n"
            "mirror.direct.serial = lambda: 'x'; mirror.command = lambda s: [sys.executable, '-c', \"import os, sys, time; open(sys.argv[1], 'w').write(str(os.getpid())); time.sleep(20)\", str(d / 'window')]\nprint(mirror.main())"
        )
        go = lambda: subprocess.Popen(
            [sys.executable, "-c", code, str(self.dir)],
            cwd=Path(__file__).parents[1],
            stdout=subprocess.PIPE,
            text=True,
        )
        one = go()
        end = time.time() + 8
        while time.time() < end and not (
            (self.dir / "window").exists() and (self.dir / "window").read_text()
        ):
            time.sleep(0.02)
        pid = int((self.dir / "window").read_text())
        self.assertEqual(go().communicate(timeout=8)[0].strip(), "off")
        one.communicate(timeout=5)
        for _ in range(100):
            if (
                not Path(f"/proc/{pid}").exists()
                or "Z" in Path(f"/proc/{pid}/stat").read_text().split(")")[1][:3]
            ):
                break
            time.sleep(0.02)
        else:
            self.fail("the window is still there")


if __name__ == "__main__":
    unittest.main()
