"""Makes a short film of a hand for the tests: open, closed, carried across the picture and out of
it. The photos are MediaPipe's own samples,
downloaded when the tests run. python -m athena.laptop.film <folder with the photos> <where to>"""

import sys
from pathlib import Path

import cv2
import numpy as np

WIDE, HIGH, RATE = 640, 480, 30


def cut(folder, name, box, tall):
    im = cv2.imread(str(Path(folder) / name))
    h, w = im.shape[:2]
    x0, y0, x1, y1 = (int(v * s) for v, s in zip(box, (w, h, w, h)))
    im = im[y0:y1, x0:x1]
    return cv2.resize(
        im, (round(tall * im.shape[1] / im.shape[0]), tall), interpolation=cv2.INTER_AREA
    )


def frame(hand, x, y, seed):
    """The photo with the hand in the middle at x, y; around it a plain wall with the noise of a
    camera."""
    out = np.full((HIGH, WIDE, 3), 150, np.int16)
    h, w = hand.shape[:2]
    a, b = round(x * WIDE - w / 2), round(y * HIGH - h / 2)
    x0, y0, x1, y1 = max(0, a), max(0, b), min(WIDE, a + w), min(HIGH, b + h)
    if x1 > x0 and y1 > y0:
        out[y0:y1, x0:x1] = hand[y0 - b : y1 - b, x0 - a : x1 - a]
    return np.clip(out + np.random.default_rng(seed).integers(-4, 5, out.shape), 0, 255).astype(
        np.uint8
    )


def film(folder, to, stay=False, begin=4.0):
    """stay: the hand opens again here instead of leaving, so the window must come back. begin: so
    long the open hand waits, because a camera never starts in the same moment."""
    opened, closed = (
        cut(folder, "woman_hands.jpg", (0, 0, 0.5, 1), 400),
        cut(folder, "fist.jpg", (0, 0, 1, 1), 400),
    )
    out = cv2.VideoWriter(str(to), cv2.VideoWriter_fourcc(*"MJPG"), RATE, (WIDE, HIGH))
    n = 0

    def play(hand, seconds, way):
        nonlocal n
        for i in range(round(seconds * RATE)):
            out.write(frame(hand, *way(i / (seconds * RATE)), n))
            n += 1

    play(opened, begin, lambda t: (0.5 + 0.06 * np.sin(12 * t), 0.5))
    play(closed, 1.6, lambda t: (0.5 + 0.1 * np.sin(6 * t), 0.5 + 0.08 * np.sin(9 * t)))
    if stay:
        play(opened, 3, lambda t: (0.5 + 0.05 * np.sin(8 * t), 0.5))
    else:
        play(closed, 0.9, lambda t: (0.5 - 0.95 * t, 0.5))
        play(closed, 12, lambda t: (-2, 0.5))
    out.release()


if __name__ == "__main__":
    film(sys.argv[1], sys.argv[2], "stay" in sys.argv)
