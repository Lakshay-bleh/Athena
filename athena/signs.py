"""Reads what a hand says in hand mode, see control.py. Only shapes with one or two fingers or the
thumb out mean something.
An open hand and a fist never do: those belong to the grab. Both hands together can make one more: a
frame."""

import collections, math

FINGERS = ((8, 6, 5), (12, 10, 9), (16, 14, 13), (20, 18, 17))  # tip, middle joint, knuckle
# degrees a finger may lean from straight up, down or sideways; between two ways it says nothing
WAY = 27
FLAT = 0.5  # a finger seen shorter than this, against the palm, points at the camera and so nowhere


def way(a, b, lean=WAY):
    """Where the line from a to b points, as the person sees it: a camera that faces somebody swaps
    left and right. "" when it is in between."""
    turn = math.degrees(math.atan2(a[1] - b[1], a[0] - b[0]))  # 0: to the person's right, 90: up
    for name, at in (("right", 0), ("up", 90), ("left", 180), ("down", -90)):
        if abs((turn - at + 180) % 360 - 180) <= lean:
            return name
    return ""


def shape(w):
    """Which of the known shapes a hand has, whatever way it points: "point", "two", "thumb",
    "open", "fist" or ""."""
    d = lambda i, j: math.dist(w[i], w[j])
    palm = d(0, 9) or 1
    out = [d(0, t) > 1.22 * d(0, m) and d(t, k) > 0.62 * palm for t, m, k in FINGERS]
    shut = [d(0, t) < 1.02 * d(0, m) and d(t, k) < 0.62 * palm for t, m, k in FINGERS]
    if all(shut):
        return "thumb" if d(4, 6) > 0.55 * palm and d(4, 5) > 0.52 * palm else "fist"
    return (
        "open"
        if all(out)
        else "point"
        if out[0] and all(shut[1:])
        else "two"
        if out[0] and out[1] and all(shut[2:])
        else ""
    )


def read(p, w, W=640, H=480):
    """p: the hand's 21 points in the picture, 0..1. w: the same in space. Returns the sign's name
    or ""."""
    p = [(x * W, y * H) for x, y, *_ in p]
    far = lambda i, j: math.dist(p[i], p[j])
    is_, flat = shape(w), max(far(0, 9), far(5, 17) * 1.2, 1)
    if is_ == "point" and far(8, 5) > FLAT * flat:
        at = way(p[5], p[8])
        return at and f"point {at}"
    if is_ == "two" and far(8, 5) > FLAT * flat and far(12, 9) > FLAT * flat:
        at = way(
            [(p[5][i] + p[9][i]) / 2 for i in (0, 1)], [(p[8][i] + p[12][i]) / 2 for i in (0, 1)]
        )
        return at and f"two {at}"
    if is_ == "thumb" and far(4, 2) > 0.4 * flat and way(p[2], p[4], 42) == "up":
        return "thumb up"
    return ""


def corner(p, w):
    """The two ways a hand points that has its finger and thumb out like the corner of a frame, else
    None. p: in the picture's own dots."""
    if shape(w) != "point" or math.dist(w[4], w[5]) < 0.6 * (math.dist(w[0], w[9]) or 1):
        return None
    a, b = way(p[5], p[8], 35), way(p[2], p[4], 35)
    return {a, b} if a and b and (a in ("up", "down")) != (b in ("up", "down")) else None


def pair(hands, W=640, H=480):
    """hands: every one in the picture. "frame", or "" when two corners are there that don't make
    one yet, or None when it is not about two hands."""
    l = [(q, c) for p, w in hands if (c := corner(q := [(x * W, y * H) for x, y, *_ in p], w))]
    if len(l) < 2:
        return None
    (a, one), (b, two) = sorted(
        sorted(l, key=lambda h: -math.dist(h[0][0], h[0][9]))[:2], key=lambda h: h[0][5][0]
    )
    size = [math.dist(q[0], q[9]) or 1 for q in (a, b)]
    # each points at the other; the picture's left is the person's right
    return (
        "frame"
        if max(size) < 1.8 * min(size)
        and b[5][0] - a[5][0] > 1.2 * max(size)
        and "left" in one
        and "right" in two
        else ""
    )


DOES = {
    "point right": "next",
    "point left": "previous",
    "point up": "louder",
    "point down": "quieter",
    "two up": "scroll up",
    "two down": "scroll down",
    "two left": "screenshot",
    "two right": "screenshot",
    "thumb up": "play",
    "frame": "mirror",
}
# seconds until it goes on while the hand stays; the others happen once
AGAIN = {
    "louder": 0.4,
    "quieter": 0.4,
    "scroll up": 0.12,
    "scroll down": 0.12,
}


class Signs:
    """A sign counts once it has stood still for a moment. One that happens once has to be let go
    before it can happen again."""

    HOLD, GO = 0.35, 0.4  # seconds it must stand; and be gone

    def __init__(self, more=None):
        """more: your own signs and what they do, see mine.py."""
        self.does = {**(more or {}), **DOES}
        self.seen = collections.deque()
        self.now, self.last, self.next = "", 0, 0

    def feed(self, sign, t):
        """Called for every picture. Returns what to do, or None."""
        do = self.does.get(sign, "")
        self.seen.append((t, do))
        while t - self.seen[0][0] > self.HOLD * 1.6:
            self.seen.popleft()
        if self.now:
            if do == self.now:
                self.last = t
            elif t - self.last > self.GO:
                self.now = ""
            elif not self._stands(do, t):
                return None
            if do == self.now and self.now in AGAIN and t >= self.next:
                self.next = t + AGAIN[self.now]
                return do
            if do == self.now or not self._stands(do, t):
                return None
        if not self._stands(do, t):
            return None
        self.now, self.last, self.next = do, t, t + max(0.5, AGAIN.get(do, 0))
        return do

    def _stands(self, do, t):
        if not do:
            return False
        lately = [d == do for at, d in self.seen if t - at <= self.HOLD]
        first = next((at for at, d in self.seen if d == do), t)
        return (
            len(lately) >= 4 and sum(lately) >= 0.8 * len(lately) and t - first >= self.HOLD * 0.85
        )
