"""Where the card is drawn on the Mac: one see-through window over the whole screen that lets every
click through. The graphics chip bends and moves the sheets;
here is only said where their corners are."""

import time

import cv2
import numpy as np

from athena.laptop import motion
from athena.laptop.drawing import MARGIN, named, pill, rounded, shadow, words_in
from athena.mac import mainly, sheets, win

# how many dots of a picture there are for one of a window: every Mac of the last years has two
DENSE = 2
RATE = 1 / 120


def bend(size, corners):
    """The 16 numbers with which a flat sheet of this size gets its corners there (from the lower
    left, as the Mac counts). Both begin at the top left and go round."""
    w, h = size
    k = cv2.getPerspectiveTransform(
        np.float32([(0, h), (w, h), (w, 0), (0, 0)]), np.float32(corners)
    ).astype(float)
    return (
        k[0][0],
        k[1][0],
        0,
        k[2][0],
        k[0][1],
        k[1][1],
        0,
        k[2][1],
        0,
        0,
        1,
        0,
        k[0][2],
        k[1][2],
        0,
        k[2][2],
    )


class Surface:
    """Everything is done on the main thread; the one that asks waits for it."""

    def start(self):
        self.next = time.perf_counter()
        self.area, self.n = (0, 0, 1, 1), 0
        self.over, self.sign_, self.note, self.names_ = (
            mainly.now(lambda n=n: sheets.Over(n))
            for n in ("Athena card", "Athena sign", "Athena says", "Athena names")
        )
        self.trail = [mainly.now(self.over.sheet) for _ in motion.GHOSTS]
        self.soft, self.card = mainly.now(self.over.sheet), mainly.now(self.over.sheet)

    def pump(self):
        pass

    def sync(self):
        """The screen draws at most 120 times a second."""
        self.next = max(self.next + RATE, time.perf_counter() - RATE)
        time.sleep(max(0, self.next - time.perf_counter()))

    def _small(self, on, im, top):
        x, y, wide, high = win.screens()[0]
        w, h = im.shape[1] / DENSE, im.shape[0] / DENSE
        on.show_picture(im, (x + (wide - w) / 2, y + top, w, h))

    def sign(self, text, share):
        if not text:
            mainly.now(self.sign_.hide)
            return
        im = pill(text, share, DENSE)
        mainly.now(lambda: self._small(self.sign_, im, 40))

    def names(self, all=(), on=0):
        if not all:
            mainly.now(self.names_.hide)
            return
        im = named(all, on, DENSE)
        x, y, wide, high = self.area
        w, h = im.shape[1] / DENSE, im.shape[0] / DENSE
        mainly.now(
            lambda: self.names_.show_picture(im, (x + (wide - w) / 2, y + high * 0.93 - h, w, h))
        )

    def say(self, text):
        """A message under the sign, for as long as it takes to read it."""
        im = words_in(text, DENSE)
        self.n += 1
        mine = self.n

        def gone():
            time.sleep(min(12, 3 + len(text) / 14))
            if self.n == mine:
                mainly.now(self.note.hide)

        mainly.now(lambda: self._small(self.note, im, 92))
        import threading

        threading.Thread(target=gone, daemon=True).start()

    def lift(self, im, size, area):
        self.area, self.size = area, size
        card, soft = rounded(im, 12 * DENSE), shadow(*map(round, size))

        def do():
            self.over.cover(area)
            for s in (*self.trail, self.card):
                s.picture(card, size)
            self.soft.picture(soft, (size[0] + 2 * MARGIN, size[1] + 2 * MARGIN))

        mainly.now(do)

    def corners(self, spot, down=0):
        """From places on the screens to places in our window, where up is up."""
        x, y, _, high = self.area
        return [(a - x, high - (b - y + down)) for a, b in spot]

    def paint(self, all):
        """The last sheet is the card itself; those before it are its trail."""
        *trail, (x, y, wide, high, tilt, seen) = all
        k = MARGIN * wide / self.size[0]
        card = bend(self.size, self.corners(motion.corners(x, y, wide, high, tilt)))
        soft = bend(
            (self.size[0] + 2 * MARGIN, self.size[1] + 2 * MARGIN),
            self.corners(motion.corners(x, y, wide + 2 * k, high + 2 * k, tilt), 9),
        )
        behind = [
            (bend(self.size, self.corners(motion.corners(a, b, w, h, t))), s)
            for a, b, w, h, t, s in trail
        ]

        def do():
            with self.over.at_once():
                for i, s in enumerate(self.trail):
                    s.place(*behind[i]) if i < len(behind) else s.hide()
                self.soft.place(soft, seen)
                self.card.place(card, seen)
            self.over.show()

        mainly.now(do)

    def dim(self, much):
        mainly.now(lambda: self.over.dim(max(0, much) / 255))

    def hide(self):
        def do():
            with self.over.at_once():
                for s in (*self.trail, self.soft, self.card):
                    s.hide()

        mainly.now(do)

    def end(self):
        mainly.now(self.over.hide)
