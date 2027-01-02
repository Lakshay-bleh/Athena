"""How directly a hand (and the face behind it) looks at this camera, and a filter that takes the
shake out of its path. The S26 app has the same rules in Hand.java."""

import math


def facing(w):
    """1: the palm or the back of the hand looks straight into the camera. 0: seen from the side. w:
    world landmarks."""
    a, b = [w[5][i] - w[0][i] for i in range(3)], [w[17][i] - w[0][i] for i in range(3)]
    n = (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
    return abs(n[2]) / (math.hypot(*n) or 1)


# palms between a finger's tip and its knuckle, on average. On photos 214 of 223 people could still
# grab with a fist (218 without this), and 28 of 208 with a hand half closed or around a mug (111)
TUCKED = 0.5


def tucked(w):
    """Whether the finger tips lie at their own knuckles, as in a real fist. A hand around a mug or
    half closed also has its tips nearer to the wrist than the middle joints, so it counts as a fist
    while something is carried. To grab, that is not enough."""
    tips = ((8, 5), (12, 9), (16, 13), (20, 17))
    return sum(math.dist(w[a], w[b]) for a, b in tips) / 4 <= TUCKED * math.dist(w[0], w[9])


def face(eye1, eye2, nose):
    """1: the face looks straight here, with the nose halfway between the eyes. 0: turned away. In
    pixels."""
    d = math.dist(eye1, eye2)
    if d < 1:
        return 0
    along = (
        ((nose[0] - eye1[0]) * (eye2[0] - eye1[0]) + (nose[1] - eye1[1]) * (eye2[1] - eye1[1]))
        / d
        / d
    )
    return max(0, 1 - abs(along - 0.5) * 2)


def score(size, x, y, facing, face):
    """size: wrist to middle knuckle, as a share of the picture's long side. x, y: 0..1."""
    middle = 1 - 0.4 * min(1, math.hypot(x - 0.5, y - 0.5) / 0.7)
    return size * middle * (0.3 + 0.7 * facing**2) * (0.85 + 0.3 * face)


class Follow:
    """Turns the place in the camera picture into a place on the screen. Its range starts around the
    hand, wherever the person sits, and slides along when
    the hand goes past its end, so turning back always moves the window at once."""

    def __init__(self, span):
        self.span, self.low = span, None

    def __call__(self, v):
        if self.low is None:
            self.low = min(max(v - self.span / 2, 0.02), 0.98 - self.span)
        self.low = min(max(self.low, v - self.span), v)
        return (v - self.low) / self.span


class Real:
    """A hand cannot be on the other side of the picture a moment later: that is a wrong find, or
    the other hand."""

    def __init__(self):
        self.last, self.odd = None, 0

    def __call__(self, x, y, t):
        if (
            self.last
            and t - self.last[2] < 0.3
            and math.hypot(x - self.last[0], y - self.last[1]) > 0.22
            and self.odd < 4
        ):
            self.odd += 1
            return False
        self.last, self.odd = (x, y, t), 0
        return True


class Smooth:
    """One Euro filter: calm when the hand is still, quick when it moves."""

    def __init__(self, calm=1.3, quick=9.0):
        self.calm, self.quick, self.v, self.d, self.t = calm, quick, None, 0, 0

    def __call__(self, v, t, ahead=0):
        """ahead: seconds to look forward along the path, to make up for the camera's delay."""
        if self.v is None or t - self.t > 0.3:
            self.v, self.d, self.lead, self.t = v, 0, 0, t
            return v
        dt = max(1e-3, t - self.t)
        a = lambda hz: 1 / (1 + 1 / (2 * math.pi * hz * dt))
        self.d += ((v - self.v) / dt - self.d) * a(3)
        self.v += (v - self.v) * a(self.calm + self.quick * abs(self.d))
        self.t = t
        if (v - self.v) * self.lead < 0:
            self.lead *= 0.4  # it turned round: don't push on the old way
        self.lead += ((self.d if abs(self.d) > 0.12 else 0) * ahead - self.lead) * a(5)
        return self.v + self.lead
