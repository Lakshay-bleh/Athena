"""A camera that comes loose in the middle of a throw. python -m unittest test_loose"""

import time, unittest
import numpy as np
from athena import eyes


class Film:
    """Gives some pictures, then none any more."""

    def __init__(self, good, shade):
        self.left, self.shade, self.closed = good, shade, False

    def read(self):
        time.sleep(0.005)
        self.left -= 1
        return (
            (True, np.full((48, 64, 3), self.shade, np.uint8)) if self.left >= 0 else (False, None)
        )

    def release(self):
        self.closed = True


class Loose(unittest.TestCase):
    def watch(self, cap, secs, until=lambda f: False):
        seen, end = [], time.time() + secs
        while time.time() < end:
            ok, f = cap.read()
            seen.append(int(f[0, 0, 0]) if ok else None)
            if until(seen[-1]):
                break
        return seen

    def test_it_comes_back(self):
        first, second = Film(20, 10), Film(9999, 200)
        cap = eyes.Newest(first, lambda stopped: time.sleep(0.3) or second)
        seen = self.watch(cap, 6, lambda v: v == 200)
        cap.release()
        self.assertEqual(seen[-1], 200)
        self.assertIn(110, seen)
        self.assertNotIn(None, seen)
        self.assertTrue(first.closed and second.closed)  # grey until it is back, never an error

    def test_it_stays_away(self):
        cap = eyes.Newest(Film(20, 10), lambda stopped: None)
        self.assertIsNone(self.watch(cap, 8, lambda v: v is None)[-1])
        cap.release()

    def test_a_broken_way_back(self):
        def no(stopped):
            raise OSError("gone")

        cap = eyes.Newest(Film(20, 10), no)
        self.assertIsNone(self.watch(cap, 8, lambda v: v is None)[-1])
        cap.release()

    def test_without_a_way_back(self):
        cap = eyes.Newest(Film(20, 10))
        self.assertIsNone(self.watch(cap, 4, lambda v: v is None)[-1])
        cap.release()

    def test_the_throw_is_over_meanwhile(self):
        told = []
        cap = eyes.Newest(
            Film(5, 10),
            lambda stopped: (
                [time.sleep(0.05) for _ in range(40) if not stopped()]
                and None
                or told.append(stopped())
            ),
        )
        self.watch(cap, 1.0)
        cap.release()
        time.sleep(0.3)
        self.assertEqual(told, [True])


if __name__ == "__main__":
    unittest.main()
