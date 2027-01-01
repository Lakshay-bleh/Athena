"""How the card moves: it follows the hand like a sheet of paper. The same springs as in
shell-ext/card.js, so a throw feels the same on both desktops."""

import math

WIDTH, GROW, PULL = 0.30, 0.42, 55  # share of the screen; seconds; how tightly it follows
DRIFT = 8  # and without a hand
# shadows of itself: so long ago, and how visible
GHOSTS = (
    (0.034, 0.37),
    (0.068, 0.21),
    (0.102, 0.11),
)


def clamp(v, a, b):
    return min(b, max(a, v))


def ease(t):
    """Fast first, then slower and slower."""
    return 1 if t >= 1 else 1 - 2 ** (-10 * t)


class Motion:
    """area: (x, y, width, height) of the screen. home: (x, y, width, height) where it lifts off."""

    def __init__(self, area, home, small, scale=1.0, now=0.0):
        self.area, self.size, self.small = area, home[2:], small
        ax, ay, aw, ah = area
        self.x, self.y, self.scale = home[0] + home[2] / 2, home[1] + home[3] / 2, scale
        self.home = self.x, self.y
        self.goal = [ax + aw / 2, ay + ah / 2, small]
        self.v, self.vscale = [0.0, 0.0], -1.2
        self.tilt, self.spin = [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]
        self.last, self.heard, self.pace, self.way = now, None, 0.033, None
        self.track = []
        self.pull = PULL

    def to(self, x, y, now):
        """Where the hand is, 0..1 across the whole screen. The camera says it 30 times a second and
        the screen draws more often, so the goal glides in between."""
        ax, ay, aw, ah = self.area
        w, h = self.size[0] * self.small * 0.4, self.size[1] * self.small * 0.4
        to = ax + w + (aw - 2 * w) * clamp(x, 0, 1), ay + h + (ah - 2 * h) * clamp(y, 0, 1)
        took = clamp(now - self.heard, 0.02, 0.25) if self.heard else 0.033
        self.heard, self.pace = now, 0.6 * self.pace + 0.4 * took
        self.way = [self.goal[0], self.goal[1], *to, 0.0]

    def aim(self, x, y, scale):
        self.way, self.goal, self.pull = None, [x, y, scale], PULL

    def rest(self, side):
        """No hand holds it: it drifts to this edge and waits there, a strip of it still in
        sight."""
        ax, _, aw, _ = self.area
        w = self.size[0] * self.small * 0.32
        self.aim(ax - w if side == "left" else ax + aw + w, self.goal[1], self.goal[2])
        self.pull = DRIFT

    def step(self, now):
        left, self.last = min(0.1, now - self.last), now
        while left > 0:
            self._step(min(0.004, left))
            left -= 0.004
        self.track.append((now, self.x, self.y, self.scale, tuple(self.tilt)))
        while len(self.track) > 2 and now - self.track[0][0] > 0.2:
            self.track.pop(0)

    def _step(self, dt):
        if self.way:
            self.way[4] = min(self.pace, self.way[4] + dt)
            p = self.way[4] / self.pace
            self.goal[0] = self.way[0] + (self.way[2] - self.way[0]) * p
            self.goal[1] = self.way[1] + (self.way[3] - self.way[1]) * p
        k = math.exp(-dt * self.pull)
        for i, at in enumerate((self.x, self.y)):  # a spring without bounce
            off = at - self.goal[i]
            push = (self.v[i] + self.pull * off) * dt
            self.v[i] = (self.v[i] - self.pull * push) * k
            at = self.goal[i] + (off + push) * k
            if i:
                self.y = at
            else:
                self.x = at
        self.vscale += (190 * (self.goal[2] - self.scale) - 17 * self.vscale) * dt
        self.scale = max(0.03, self.scale + self.vscale * dt)
        aims = (
            clamp(-self.v[1] / 210, -9, 9),
            clamp(self.v[0] / 210, -13, 13),
            clamp(self.v[0] / 700, -4, 4),
        )
        for i in range(3):  # it hangs from the hand, and settles with a wobble
            self.spin[i] += (150 * (aims[i] - self.tilt[i]) - 13 * self.spin[i]) * dt
            self.tilt[i] += self.spin[i] * dt

    def ghosts(self, now):
        """[(x, y, scale, tilt, how visible)], only while it moves fast."""
        fast = clamp((math.hypot(*self.v) - 500) / 2600, 0, 1)
        if fast < 0.05 or not self.track:
            return []
        out = []
        for ago, seen in GHOSTS:
            p = next((q for q in reversed(self.track) if now - q[0] >= ago), self.track[0])
            out.append((*p[1:], seen * fast))
        return out

    def out_of_sight(self):
        half = self.size[0] * self.scale / 2
        return self.x + half < self.area[0] or self.x - half > self.area[0] + self.area[2]


def corners(x, y, w, h, tilt, far=1400):
    """The four corners on the screen of a sheet of this size, turned by tilt (degrees round x, y
    and z) and seen from a little way off."""
    a, b, c = (math.radians(t) for t in tilt)
    out = []
    for px, py in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)):
        px, py = px * math.cos(c) - py * math.sin(c), px * math.sin(c) + py * math.cos(c)
        z = -px * math.sin(b)
        px = px * math.cos(b)
        py, z = py * math.cos(a) - z * math.sin(a), py * math.sin(a) + z * math.cos(a)
        k = far / max(far / 3, far - z)
        out.append((x + px * k, y + py * k))
    return out
