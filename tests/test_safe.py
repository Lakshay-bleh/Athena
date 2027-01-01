"""The tests of Athena leave the pairing on this computer alone."""

import subprocess, sys, unittest
from pathlib import Path
from athena import door

REAL = Path.home() / ".config/grab-throw"


class Safe(unittest.TestCase):
    def test_not_the_real_pairing(self):
        self.assertNotIn(REAL, door.NOTE.parents)
        out = subprocess.run(
            [sys.executable, "-c", "from athena import door; print(door.NOTE)"],
            cwd=Path(door.__file__).parent,
            capture_output=True,
            text=True,
        ).stdout
        self.assertNotIn(str(REAL), out)
        self.assertTrue(out.strip())


if __name__ == "__main__":
    unittest.main()
