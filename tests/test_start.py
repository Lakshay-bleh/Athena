"""The finder loads without what it doesn't need, and what is loaded at the same time comes back in
order."""

import subprocess, sys, time, unittest
from athena import eyes


class Start(unittest.TestCase):
    def test_no_chart_library(self):
        code = """import sys; from athena import eyes
mp, options, vision = eyes.finder(); assert vision.HandLandmarker and mp.Image and options
assert not [m for m in ("matplotlib", "matplotlib.pyplot", "sounddevice") if m in sys.modules], "left behind"
assert eyes.finder()[2] is vision
import matplotlib.pyplot; assert matplotlib.pyplot.figure"""
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr[-800:])

    def test_together_keeps_the_order(self):
        slow = lambda n: lambda: time.sleep((3 - n) * 0.03) or n
        self.assertEqual(
            eyes.together(*[slow(n) for n in range(4) if n < 3], lambda: 3), [0, 1, 2, 3]
        )

    def test_a_fault_is_not_hidden(self):
        with self.assertRaises(ZeroDivisionError):
            eyes.together(lambda: 1, lambda: 1 / 0)


if __name__ == "__main__":
    unittest.main()
