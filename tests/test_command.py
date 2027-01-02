"""The command athena, how the parts are started, and the small files left in the old places."""

import os, subprocess, sys, tempfile, unittest
from unittest import mock
from athena import ELSEWHERE, HERE, ROOT, __main__, data, home, ready, update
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

    def test_every_page_has_its_word(self):
        started = {(part, *told) for part, told, *_ in WORDS.values()}
        for page in home.PAGES:
            word = "scan" if page == "android" else page
            self.assertIn(word, WORDS)
        for page in ("android", "connect", "check"):
            self.assertIn(("home.py", "--page", page), started)

    def test_without_a_word_it_is_the_window(self):
        for words, more in (
            ([], ["home.py"]),
            (["check"], ["home.py", "--page", "check"]),
            (["setup"], ["home.py", "--page", "android"]),
        ):
            with (
                mock.patch.object(sys, "argv", ["athena", *words]),
                mock.patch.object(sys, "platform", "linux"),
                mock.patch.object(os, "execv", side_effect=SystemExit) as start,
                self.assertRaises(SystemExit),
            ):
                __main__.main()
            start.assert_called_once_with(
                "/usr/bin/python3", ["/usr/bin/python3", str(HERE), *more]
            )

    def test_a_part_gets_what_it_is_told(self):
        for r in (
            self.athena("booklet.py", "/nowhere"),
            self.athena("/nowhere", folder="booklet.py"),
        ):
            self.assertEqual((r.returncode, r.stdout), (1, "No booklet found.\n"), r.stderr)

    def test_what_comes_along(self):
        for f in (
            "hand_landmarker.task",
            "face.tflite",
            "sounds/on.wav",
            "stickers/bell.svg",
            "athena.png",
        ):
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

    def test_going_back_takes_what_that_version_does_not_know(self):
        """And nothing that starts an Athena in another folder."""
        from pathlib import Path

        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            files = d / "athena-command", d / "in.grabthrow.Athena.desktop", d / "Athena.desktop"
            with (
                mock.patch.multiple(update, ROOT=d, COMMAND=files[0], APPS=d),
                mock.patch.object(update, "desktop", return_value=d),
            ):
                for where, there in ((d, False), ("/elsewhere", True)):
                    for f in files:
                        f.write_text(f'/usr/bin/python3 "{where}/athena"')
                    update.not_known()
                    self.assertEqual([f.exists() for f in files], [there] * 3)
                # it knows the command, but not the one window
                (d / "athena").mkdir()
                (d / "athena/__main__.py").write_text("")
                for f in files:
                    f.write_text(f'/usr/bin/python3 "{d}/athena"')
                update.not_known()
                self.assertEqual([f.exists() for f in files], [True, False, False])


if __name__ == "__main__":
    unittest.main()
