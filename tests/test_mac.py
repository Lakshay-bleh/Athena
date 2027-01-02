"""The tests of the Mac version are in on_mac.py and run in a Python of their own. They put Athena's
Mac parts in the place of the Linux ones, and that stays so until the program ends: every test after
them would ask for a phone that only the Mac version knows."""

import subprocess, sys, unittest
from pathlib import Path


class Mac(unittest.TestCase):
    def test_in_a_python_of_its_own(self):
        r = subprocess.run(
            [sys.executable, "-m", "unittest", "-v", "tests.on_mac"],
            cwd=Path(__file__).parents[1],
            capture_output=True,
            text=True,
            timeout=300,
        )
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
