"""The noise of a cheap webcam in the evening is smoothed away before the hand is looked for, and
only then."""

import unittest
import cv2, numpy as np
from athena import eyes


def scene(noise, bars=0):
    """A soft room with an edge in it, with grain, and with flat bars beside it."""
    x, y = np.meshgrid(np.linspace(0, 1, 640), np.linspace(0, 1, 480))
    g = 90 + 60 * x + 30 * np.sin(5 * y)
    g[150:330, 250:400] += 50
    im = np.dstack([g] * 3) + np.random.default_rng(1).normal(0, noise, (480, 640, 3))
    im = np.clip(im, 0, 255).astype(np.uint8)
    if bars:
        im[:, :bars] = im[:, -bars:] = 40
    return im


class Grain(unittest.TestCase):
    def test_told_from_a_clean_picture(self):
        self.assertLess(eyes.grain(scene(0)), eyes.GRAINY)
        for noise in (5, 12, 22):
            self.assertGreater(eyes.grain(scene(noise)), eyes.GRAINY)

    def test_flat_bars_dont_hide_it(self):
        self.assertGreater(eyes.grain(scene(12, bars=120)), eyes.GRAINY)

    def test_nothing_to_measure(self):
        for im in (np.zeros((480, 640, 3), np.uint8), np.zeros((10, 10, 3), np.uint8)):
            self.assertEqual(eyes.grain(im), 0)

    def test_calm_keeps_the_edge(self):
        im = eyes.calm(scene(22)).astype(float)
        self.assertLess(eyes.grain(im.astype(np.uint8)), 3)
        self.assertGreater(im[200:280, 262:280].mean() - im[200:280, 220:238].mean(), 35)

    def test_only_grainy_pictures_are_changed(self):
        for noise, changed in ((0, False), (22, True)):
            seen = []
            e = eyes.Eyes(
                lambda im, ms: seen.append(im) or self.none(), [lambda im: self.none()] * 4
            )
            e.moving.doubtful = lambda: False
            im = scene(noise)
            e.look(im, 33)
            e.wide and e.wide.result()
            e.pool.shutdown()
            plain = cv2.LUT(im, eyes.SHADOWS) if e.dim else im
            self.assertEqual(not np.array_equal(seen[0], plain), changed)

    @staticmethod
    def none():
        from types import SimpleNamespace as N

        return N(hand_landmarks=[], hand_world_landmarks=[], handedness=[])


if __name__ == "__main__":
    unittest.main()
