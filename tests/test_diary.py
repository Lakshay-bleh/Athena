"""The diary for finding faults: short, readable by nobody else, and never in the way of a throw."""

import json, tempfile, unittest
from pathlib import Path
from unittest import mock

from athena import diary


class Diary(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = Path(d.name)
        self.at = self.home / ".cache/grab-throw"
        diary.FINGERS.clear()
        self.addCleanup(diary.FINGERS.clear)
        # it writes nothing while tests run, so here it is told that none do
        for p in (
            mock.patch.object(diary.Path, "home", lambda: self.home),
            mock.patch.object(diary.sys, "argv", ["throw.py"]),
        ):
            p.start()
            self.addCleanup(p.stop)

    def lines(self, name="diary.log"):
        return (self.at / name).read_text().splitlines()

    def test_what_happened(self):
        diary.note("thrown", kind="page", good=True, where=Path("/x"))
        line = self.lines()[0]
        self.assertRegex(line, r"^\d\d \w+ \d\d:\d\d:\d\d thrown \{")
        self.assertEqual(
            json.loads(line[line.index("{") :]), {"kind": "page", "good": True, "where": "/x"}
        )
        self.assertEqual(self.at.stat().st_mode & 0o077, 0, "only the person can look in")

    def test_the_last_300(self):
        self.at.mkdir(parents=True)
        (self.at / "diary.log").write_text("".join(f"old {i}\n" for i in range(400)))
        diary.note("new")
        all = self.lines()
        self.assertEqual((len(all), all[0]), (300, "old 101"))
        self.assertIn(" new {}", all[-1])

    def test_tests_write_nothing(self):
        with mock.patch.object(diary.sys, "argv", ["/usr/lib/python3/unittest/__main__.py"]):
            diary.note("thrown")
            diary.FINGERS.append([1])
            diary.fingers("thrown")
        self.assertFalse(self.at.exists())
        self.assertEqual(diary.FINGERS, [])

    def test_no_place_to_write(self):
        """A full disk or a file in the way must not stop a throw."""
        (self.home / ".cache").write_text("a file, where the folder should be")
        diary.note("thrown")
        diary.FINGERS.append([1])
        diary.fingers("thrown")
        with mock.patch.object(diary.Path, "write_text", side_effect=OSError(28, "No space left")):
            diary.note("thrown")

    def test_a_damaged_diary(self):
        self.at.mkdir(parents=True)
        (self.at / "diary.log").write_bytes(b"\xff\xfe\n")
        diary.note("thrown")

    def test_a_hand_as_numbers(self):
        hand = [(0, 0, 0)] * 21
        for knuckle, tip, out in ((6, 8, 2), (10, 12, 1), (14, 16, 0.5), (18, 20, 0)):
            hand[knuckle], hand[tip] = (1, 0, 0), (out, 0, 0)
        diary.finger(1.234, "open", (0.123, 0.456), 0.98765, hand)
        self.assertEqual(diary.FINGERS, [[1.23, "open", 0.12, 0.46, 0.988, 2, 1, 0.5, 0, 0.88]])
        diary.finger(2, None, (0, 0), 0, [(0, 0, 0)] * 21)
        self.assertEqual(diary.FINGERS[1][5:], [0] * 5, "a hand in one point is no reason to stop")

    def test_a_long_carry_stays_small(self):
        for i in range(3100):
            diary.finger(i, "fist", (0, 0), 0, [(0, 0, 0)] * 21)
        self.assertEqual(len(diary.FINGERS), 3000)

    def test_the_last_ten_throws(self):
        self.at.mkdir(parents=True)
        for i in range(12):
            diary.FINGERS.append([i])
            diary.fingers(i)
        all = [json.loads(l) for l in self.lines("fingers.log")]
        self.assertEqual(
            [(t["how"], t["hand"]) for t in all], [(str(i), [[i]]) for i in range(2, 12)]
        )
        self.assertEqual((self.at / "fingers.log").stat().st_mode & 0o077, 0)
        diary.fingers("nothing was seen")
        self.assertEqual(len(self.lines("fingers.log")), 10)

    def test_a_chat_is_not_named(self):
        self.assertEqual(
            diary.chat_facts({"id": "49123@c.us", "name": "Mum", "seen": ["hi", "ok"]}),
            {"id": True, "seen": 2},
        )
        self.assertEqual(diary.chat_facts({}), {"id": False, "seen": 0})
        self.assertIsNone(diary.chat_facts(None))


if __name__ == "__main__":
    unittest.main()
