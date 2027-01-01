"""The small files in the old places: an installation from before the package still asks there."""

import subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

from athena import HERE, ROOT, moved


def old():
    """Every small file that passes on, as it is called in the repository."""
    at = [ROOT, *(ROOT / d for d in ("desks", "windows", "mac"))]
    files = [f for d in at for f in sorted(d.glob("*.py"))]
    passes = ("moved.on(", "runpy.run_path(")  # host.py runs without the package, for speed
    return [
        f.relative_to(ROOT).as_posix() for f in files if any(p in f.read_text() for p in passes)
    ]


class Moved(unittest.TestCase):
    def test_each_leads_somewhere(self):
        self.assertIn("throw.py", old())
        for f in old():
            self.assertTrue((HERE / f).is_file(), f"{f} passes on to a part that isn't there")

    def test_none_is_missing(self):
        """What moved.py says somebody still asks for."""
        said = moved.__doc__.split("run:\n")[1].split("An update runs")[0]
        words = {w for line in said.splitlines() for w in line[41:].replace(",", "").split()}
        for w in words & {f.stem for f in HERE.glob("*.py")}:
            self.assertIn(f"{w}.py", old())
        for f in ("desks/__main__.py", "desks/ask.py", "windows/__main__.py", "mac/__main__.py"):
            self.assertIn(f, old())

    def test_started_as_a_program(self):
        with (
            mock.patch("athena.__main__.run") as run,
            mock.patch.object(sys, "argv", ["desks/ask.py", "press", "keys"]),
        ):
            moved.on("__main__", str(ROOT / "desks/ask.py"))
        run.assert_called_once_with("desks/ask.py", "press", "keys")

    def test_through_a_link_to_the_folder(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "link").symlink_to(ROOT)
            with (
                mock.patch("athena.__main__.run") as run,
                mock.patch.object(sys, "argv", ["throw.py"]),
            ):
                moved.on("__main__", f"{d}/link/throw.py")
        run.assert_called_once_with("throw.py")

    def test_imported_by_the_older_update(self):
        """It gets the part itself, not a second copy with a state of its own."""
        say = (
            "import importlib\n"
            "for n in 'carry door heal later ready throw'.split():\n"
            "    old, new = importlib.import_module(n), importlib.import_module('athena.' + n)\n"
            "    print(n, old is new)\n"
        )
        r = subprocess.run(
            [sys.executable, "-c", say], cwd=ROOT, capture_output=True, text=True, timeout=60
        )
        self.assertEqual(r.stdout.count("True"), 6, r.stdout + r.stderr)

    def test_a_file_from_elsewhere(self):
        with self.assertRaises(ValueError):
            moved.on("throw", "/nowhere/throw.py")


if __name__ == "__main__":
    unittest.main()
