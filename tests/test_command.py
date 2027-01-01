"""The command athena, how the parts are started, and the small files left in the old places."""

import os, subprocess, sys, tempfile, unittest
from unittest import mock
from athena import ELSEWHERE, HERE, ROOT, data, ready, update
from athena.__main__ import WORDS


class Command(unittest.TestCase):
    def athena(self, *a, folder="athena"):
        with tempfile.TemporaryDirectory() as d:
            return subprocess.run(
                [sys.executable, str(ROOT / folder), *a],
                env={"HOME": d, "PATH": "/usr/bin:/bin", "ATHENA_ALONE": "1"},
                cwd=d,  # from any folder
                capture_output=True,
                text=True,
                timeout=60,
            )

    def test_each_word(self):
        said = self.athena("--help").stdout
        for w, (part, *_) in WORDS.items():
            self.assertTrue((HERE / part).is_file(), part)
            self.assertIn(f"  athena {w} ", said)
        self.assertIn("athena send FILE", self.athena("send", "--help").stdout)
        r = self.athena("sned")
        self.assertEqual((r.returncode, "doesn't know the word sned" in r.stderr), (1, True))

    def test_a_part_gets_what_it_is_told(self):
        for r in (
            self.athena("booklet.py", "/nowhere"),
            self.athena("/nowhere", folder="booklet.py"),
        ):
            self.assertEqual((r.returncode, r.stdout), (1, "No booklet found.\n"), r.stderr)

    def test_what_comes_along(self):
        for f in ("hand_landmarker.task", "face.tflite", "sounds/on.wav", "athena.png"):
            self.assertTrue(data(f).is_file(), f)
        for f in ("apps/apps.json", "font/patrick_hand.ttf", "iphone/page.js", *ELSEWHERE):
            self.assertTrue(data(f).exists(), f)

    def test_a_running_part_is_recognised(self):
        """Started the new way, or the old one by an add-on from before."""
        import re

        for line in (f"python {HERE} throw.py send", f"python {ROOT}/throw.py"):
            self.assertRegex(line, ready.part("throw"))
            self.assertRegex(line, ready.part("(throw|heal)"))
        self.assertIsNone(re.search(ready.part("throw"), f"python {HERE} post.py throw.py"))

    def test_the_page_for_the_iphone_follows_the_move(self):
        from pathlib import Path

        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            unit = d / "athena-iphone.service"
            old, new = f'"p" "{d}/iphone.py" serve', f'"p" "{d}/athena" iphone.py serve'
            unit.write_text(old)
            with mock.patch.multiple(update, ROOT=d, UNITS=d):
                (d / "athena").mkdir()
                (d / "athena/__main__.py").write_text("")
                update.units()
                self.assertEqual(unit.read_text(), new)
                os.rename(d / "athena/__main__.py", d / "gone")
                update.units()
                self.assertEqual(unit.read_text(), old)


if __name__ == "__main__":
    unittest.main()
