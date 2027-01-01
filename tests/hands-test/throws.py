"""Whole throws with made-up hands, through the real rules: classify, Moving, Judge, Held and Whose.
No camera, no phone, no window.
It counts what falls into the wrong hand, what the right hand is refused, and how much later it
lands than without whose.py.
The hands are the bones of hands.json, bent and turned. How often left is taken for right was
measured on photos; noise, lost pictures and the ways hands go are guesses, written
down in World below. So this finds mistakes in the rules; it can't say how often a real camera is
wrong.
Run: python tests/hands-test/throws.py [throws of each kind] [how much worse than the guesses, 1 as they
are]"""

import collections, json, math, os, random, sys
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.environ["ATHENA_CONFIG"] = "/nonexistent"
import numpy as np
from athena import carry, eyes, hand, own, throw, whose

FINGERS = ((5, 6, 7, 8), (9, 10, 11, 12), (13, 14, 15, 16), (17, 18, 19, 20))
# Left or right on 3980 photos: how sure the finder is, how often it is that sure, and how often it
# is wrong then. For a fist and for an open hand
SURE = {
    True: (
        (0.6, 0.016, 0.5),
        (0.8, 0.035, 0.30),
        (0.93, 0.045, 0.22),
        (0.98, 0.23, 0.04),
        (1.0, 0.674, 0.003),
    ),
    False: (
        (0.6, 0.04, 0.38),
        (0.8, 0.155, 0.09),
        (0.93, 0.245, 0.02),
        (0.98, 0.48, 0.008),
        (1.0, 0.08, 0.013),
    ),
}

FLAT = np.array(
    json.loads((ROOT / "tests/hands-test/hands.json").read_text())["hands"][0]["world"], float
)
NAMES = {0: "none", 1: "between", 2: "fist", 3: "open"}


def turn(axis, a):
    x, y, z = axis / (np.linalg.norm(axis) or 1)
    c, s = math.cos(a), math.sin(a)
    d = 1 - c
    return np.array(
        [
            [c + x * x * d, x * y * d - z * s, x * z * d + y * s],
            [y * x * d + z * s, c + y * y * d, y * z * d - x * s],
            [z * x * d - y * s, z * y * d + x * s, c + z * z * d],
        ]
    )


class World:
    """The guesses. worse: all of them at once larger."""

    def __init__(self, seed, worse=1.0):
        self.r = np.random.default_rng(seed)
        r = self.r
        self.fps = {"laptop": r.uniform(10, 30), "phone": r.uniform(7, 30)}
        self.noise = {c: r.uniform(0.002, 0.006) * worse for c in self.fps}  # metres
        self.depth = {c: r.uniform(0.7, 1) for c in self.fps}
        # how flat a hand looks; share of pictures without a find
        self.miss = {c: r.uniform(0, 0.15) * worse for c in self.fps}
        self.luck = {}
        self.worse = worse  # whether a side is taken for the other mostly stays so through a throw
        self.view = {c: turn(r.normal(size=3), r.uniform(0, 0.9)) for c in self.fps}


class Person:
    def __init__(self, r):
        self.bones = r.normal(1, 0.05, 4)


class Fake:
    """One hand. where: camera and time to (x, y, size) or None; bend: time to 0 open .. 1 fist."""

    def __init__(self, person, side, where, bend, points=0):
        # points: 1 its fist points to the right, -1 to the left; 0 any way
        self.person, self.side, self.where, self.bend, self.points = (
            person,
            side,
            where,
            bend,
            points,
        )

    def told(self, w, camera, fist):
        luck = w.luck.setdefault((id(self), camera, fist), w.r.random(2))
        a, b = luck if w.r.random() < 0.7 else w.r.random(2)
        total = 0
        for sure, often, wrong in SURE[fist]:
            total += often
            if a < total:
                break
        return self.side * sure * (-1 if b < wrong * w.worse else 1)

    def seen(self, w, camera, t):
        at = self.where(camera, t)
        r = w.r
        if at is None or r.random() < w.miss[camera]:
            return None
        b = np.clip(self.bend(t) + r.normal(0, 0.04, 4), 0, 1)
        base = FLAT * [1, 1, 1]
        across = base[17] - base[5]
        out = base.copy()
        for f, bend, long in zip(FINGERS, b, self.person.bones):
            total, prev = 0, base[f[0]]
            for a, c, most in zip(f, f[1:], (80, 100, 65)):
                total += math.radians(most) * bend
                prev = prev + turn(across, total) @ (base[c] - base[a]) * long
                out[c] = prev
        view = (
            w.view[camera]
            if not self.points
            else turn(np.array([0.3, 1, 0.2]), 0.3)
            @ turn(
                np.array([0, 0, 1.0]),
                math.pi / 2 * (1 - self.points) - math.atan2(*(FLAT[9] - FLAT[0])[1::-1]),
            )
        )
        out = (out @ view.T) * [1, 1, w.depth[camera]] + r.normal(0, w.noise[camera], (21, 3))
        x, y, size = at
        mid = out[[0, 5, 9, 13, 17]].mean(0)
        k = size / (np.linalg.norm(FLAT[9] - FLAT[0]))
        # upright and 4 to 3, like the pictures of the laptop's camera
        p = [(1 - (x + (q[0] - mid[0]) * k), y + (q[1] - mid[1]) * k * 4 / 3) for q in out]
        f = eyes.Find((p, [tuple(q) for q in out]))
        f.side = self.told(w, camera, self.bend(t) > 0.5)
        return f


def hands(found, main, w):
    out = []
    for f in ([main] if main else []) + [f for f in found if f is not main]:
        got = throw.every_hand([], f, 640, 480)[0]
        got["still"] = bool(f.spot and (f.spot["rest"] or f.spot["parked"]))
        out.append(got)
    return out


class Card:
    stats = None
    new = True

    def ask(self, **m):
        return True

    def move(self, x, y):
        pass

    def leave(self):
        pass


class Line:
    parcel = mock.Mock(why="")
    blind = False
    state = "ready"
    over = False

    def __init__(self):
        self.queue, self.said = [], []

    def give(self, *a):
        pass

    def say(self, **m):
        self.said.append(m)

    def event(self):
        return self.queue.pop(0) if self.queue else None

    def stop(self, cancel=False):
        pass


def play(seed, actors, grab, until, start="laptop", rules=True, worse=1.0, old=False):
    """Returns how it ended, when, which hands had it, and what was said. grab: when the first of
    the actors has closed."""
    w = World(seed, worse)
    clock = [1000.0]
    own.WHOSE = rules
    said = []
    line = Line()
    going = None
    who = whose.Whose() if rules else None
    j = carry.Judge(usual={"laptop": 0.1, "phone": 0.2})
    moving = eyes.Moving()
    shape = throw.Shape()
    true = hand.Real()
    there = throw.Shape()
    last = None
    due = {c: w.r.uniform(0, 0.1) for c in w.fps}
    n = 0
    with (
        mock.patch.object(carry.time, "time", lambda: clock[0]),
        mock.patch.object(carry.time, "sleep", lambda s: None),
        mock.patch.object(carry.threading, "Thread", mock.Mock()),
    ):
        while (t := min(due.values())) < until:
            camera = min(due, key=due.get)
            due[camera] += 1 / w.fps[camera] * w.r.uniform(0.8, 1.2)
            clock[0] = 1000 + t
            now = clock[0]
            found = []
            for a in actors:
                if f := a.seen(w, camera, t):
                    f.actor = a
                    found.append(f)
            if camera == "phone":
                n += 1
                if not found:
                    there.feed("none")
                    continue
                near = (
                    min(found, key=lambda f: math.dist(throw.palm(f[0]), last))
                    if last
                    else max(found, key=lambda f: math.dist(f[0][0], f[0][9]))
                )
                main = near
                last = throw.palm(main[0])
                both = going and going.at == "phone" and len(found) > 1
                all = hands(found if both else [main], main, w)
                h = all[0]
                steady = there.feed(h["shape"])
                if steady == "none":
                    continue
                e = {
                    "t": "see",
                    "shape": steady,
                    "score": hand.score(h["size"], h["raw"], 0.5, hand.facing(main[1]), 0.5),
                    "x": h["raw"],
                }
                if not old:
                    flat = lambda o, s: {
                        "shape": s,
                        "x": o["raw"],
                        "y": o["y"] * 4 / 3,
                        "size": o["size"],
                        "side": o["side"],
                        "k": [v for a, b in o["knuckles"] for v in (a, b * 4 / 3)],
                    }
                    e.update(flat(h, steady), tall=0.75)
                    e["more"] = [flat(o, o["shape"]) for o in all[1:]]
                if going:
                    line.queue.append(e)
                else:
                    if who:
                        who.feed("phone", carry.hands_of(e), now, old=old)
                    j.feed("phone", steady, e["score"], now, h["raw"])
            else:
                moving.elsewhere = bool(going and going.at == "phone")
                main = moving.pick(found, t) if found else None
                if main and not true(*throw.palm(main[0]), now):
                    main = None
                if main and going and (moving.thing() or going.at == "phone" and moving.resting()):
                    main = None
                all = hands(found, main, w)
                h = all[0] if main else None
                steady = shape.feed(h["shape"] if h else "none")
                score = hand.score(h["size"], h["raw"], 0.5, hand.facing(main[1]), 0.5) if h else 0
                if h and steady == "none":
                    steady = "between"
                if not going:
                    if who:
                        who.feed("laptop", all, now, first=bool(main))
                    if h:
                        j.feed("laptop", steady, score, now, h["raw"])
                elif rules:
                    going.saw(all, now, bool(main))
            if not going:
                if t > grab + 0.6:
                    # another hand was followed here, so this one could not grab: no throw at all
                    return (
                        "void",
                        t,
                        said,
                        None,
                    )
                if (
                    t >= grab
                    and camera == start
                    and main
                    and main.actor is actors[0]
                    and j.shape(start, now) in ("fist", "between")
                ):
                    j.now = start
                    going = (
                        carry.Carry(
                            {"kind": "file", "send": "text", "value": "x"},
                            {},
                            0.5,
                            0.5,
                            line,
                            j,
                            Card(),
                        )
                        if start == "laptop"
                        else carry.Bring(line, j, Card())
                    )
                    moving.grabbed()
                    if start == "phone":
                        going.shot = going.card_pic = "x"
                        going.ready.set()
                    line.queue.append({"t": "ready"})
                    going.land_laptop = lambda: "laptop"
                    going.land_phone = lambda: "phone"
                    going.back = lambda why=None: "back"
                    if who:
                        who.begin(start, now)
                        going.whose = who
                        going.tell = lambda what, c, x=None, y=None: (
                            said.append((round(t, 2), what, c)),
                            setattr(going, "refused", going.refused + (what == "other")),
                        )
                        going.given = lambda c, x, y: (
                            moving.give(1 - x, y * 4 / 3) if c == "laptop" else None
                        )
                continue
            if camera == "laptop":
                how = going.hand(
                    steady, shape.gone, h["raw"] if h else 0.5, 0.5, score, h["raw"] if h else None
                )
                if how:
                    return how, t, said, going
    return None, until, said, going


# The stories


def ease(t, a, b):
    return min(1, max(0, (t - a) / max(0.01, b - a)))


def path(r, go, take, side, hidden=None, only=True, big=1.0):
    """From the laptop to the phone between go and go + take. side: how well the laptop still sees a
    hand at the phone, 0 not at all."""
    y = r.uniform(0.4, 0.6)
    wob = r.uniform(0, 6, 4)

    def where(c, t):
        s = ease(t, go, go + take)
        shake = 0.012 * math.sin(5 * t + wob[0]), 0.012 * math.sin(4 * t + wob[1])
        if hidden and c == hidden[0] and hidden[1] < t < hidden[2]:
            return None
        if c == "laptop":
            x = 0.5 + (0.45 if side else 0.75) * s
            size = 0.1 * (1 - (1 - (side or 1)) * s)
            return (x + shake[0], y + shake[1], size) if x < 1 else None
        x = 1.35 - 0.85 * s if not side else 0.95 - 0.45 * s
        size = 0.22 * big * (0.35 + 0.65 * s)
        return (x + shake[0], y + shake[1], size) if x < 1 else None

    return where


def bends(*at):
    """(time, how long it takes, to what) one after the other, from an open hand."""

    def bend(t):
        b = 0.05
        for t0, long, to in at:
            b += (to - b) * ease(t, t0, t0 + long)
        return b

    return bend


def story(kind, seed, **how):
    r = np.random.default_rng(seed + 10**6)
    me, you = Person(r), Person(r)
    left = int(r.choice([-1, 1]))
    close = 1.0
    go = close + r.uniform(0.3, 1)
    take = r.uniform(0.25, 1)
    there = go + take
    let = there + r.uniform(0.25, 0.8)
    side = r.choice([0, r.uniform(0.3, 0.8)])
    shut = r.uniform(0.12, 0.3)
    quick = r.uniform(0.1, 0.25)
    mine = lambda *a, **k: Fake(
        me, left, path(r, go, take, side, **k), bends((close, shut, 0.92), *a)
    )
    still = lambda c, x, y, size, since=0: (
        lambda cam, t: (x + 0.01 * math.sin(3 * t), y, size) if cam == c and t >= since else None
    )
    comes = lambda c, x, size, since: (
        lambda cam, t: (
            (x + 0.35 * (1 - ease(t, since, since + 0.4)), 0.5 + 0.01 * math.sin(4 * t), size)
            if cam == c and t >= since
            else None
        )
    )
    grab = close + shut + 0.15
    end = there + 4
    own_hand = kind in ("same hand", "hides while it opens")
    if own_hand:
        gap = r.uniform(0.1, 0.6)
        a = [
            mine(
                (let, quick, 0.05),
                hidden=("phone", let, let + gap) if kind != "same hand" else None,
            )
        ]
        right = let
    elif kind == "opens before it is seen":
        a = [mine((let, quick, 0.05), hidden=("phone", 0, let + 0.3))]
        right = let
    # it wanders a little and opens where it grabbed; the other camera sees it too, from further off
    elif kind == "stays here":
        home, away = path(r, 99, 1, side), path(r, go, take, side)
        far = r.uniform(0.05, 0.11)
        near = r.uniform(0.6, 1)

        def here(c, t):
            if c == "phone":
                return (0.8 + 0.05 * math.sin(3 * t), 0.5, far)
            x, y, size = home(c, t)
            s = ease(t, go, go + take)
            return x + 0.2 * s, y, size * (1 - (1 - near) * s)

        a = [Fake(me, left, here, bends((close, shut, 0.92), (let, quick, 0.05)))]
        right = let
    elif kind == "to the laptop":
        them = path(r, go, take, side)
        flip = lambda c, t: them({"laptop": "phone", "phone": "laptop"}[c], t)
        a = [
            Fake(
                me,
                left,
                lambda c, t: (
                    (q := flip(c, t)) and (q[0], q[1], q[2] * (0.45 if c == "laptop" else 2.2))
                ),
                bends((close, shut, 0.92), (let, quick, 0.05)),
            )
        ]
        right = let
    elif kind in (
        "stranger opens there",
        "stranger makes a fist there",
        "stranger, my hand out of view",
    ):
        seen = kind != "stranger, my hand out of view"
        stay = lambda c, t: (
            (0.5 + 0.01 * math.sin(4 * t), 0.5, 0.1) if c == "laptop" and (seen or t < go) else None
        )
        s = int(r.choice([-1, 1]))
        a = [
            Fake(me, left, stay, bends((close, shut, 0.92))),
            Fake(
                you,
                s,
                comes("phone", 0.5, 0.22, there - 0.4),
                bends((there, 0.15, 0.92), (let + 0.3, quick, 0.05))
                if kind != "stranger opens there"
                else bends(),
            ),
        ]
        right = None
    elif kind in ("my other hand", "my other hand, the first gone"):
        a = [
            Fake(
                me,
                left,
                lambda c, t: (
                    (0.5, 0.5, 0.1)
                    if c == "laptop" and (t < go or kind == "my other hand")
                    else None
                ),
                bends((close, shut, 0.92)),
            ),
            Fake(
                me,
                -left,
                comes("phone", 0.5, 0.22, there - 0.4),
                bends((there, 0.15, 0.92), (let + 0.3, quick, 0.05)),
            ),
        ]
        right = None
    elif kind == "a hand rests at the laptop":
        a = [
            mine((let, quick, 0.05)),
            Fake(me, -left, still("laptop", 0.2, 0.75, 0.1), lambda t: 0.4),
        ]
        right = let
    elif kind == "two people in view":
        a = [
            mine((let, quick, 0.05)),
            Fake(
                you,
                int(r.choice([-1, 1])),
                lambda c, t: (0.15 + 0.1 * math.sin(1.5 * t), 0.4, 0.09) if c == "laptop" else None,
                lambda t: 0.5 + 0.5 * math.sin(1.1 * t),
            ),
        ]
        right = let
    # fist bumps at the phone: the giver waits there, the other comes, they touch and part, then the
    # other opens (or, after a near miss, does the same)
    else:
        near = kind != "near miss of a fist bump"
        blind = kind == "a bump nobody saw"
        other = r.random() < 0.5
        b0 = there + 0.5
        touch = r.uniform(0.25, 0.5)
        b1 = b0 + 0.4
        b2 = b1 + touch
        size = 0.15
        wide = r.uniform(0.55, 0.85) if near else r.uniform(1.3, 1.9)
        home = path(r, go, take, 0, big=0.68)
        x = lambda t: 2.9 - (2.9 - wide) * ease(t, b0, b1) + (2.9 - wide) * ease(t, b2, b2 + 0.4)
        giver = lambda c, t: (
            (q := home(c, t))
            and (q[0] - (0.2 * ease(t, b0 - 0.4, b0) if c == "phone" else 0), q[1], q[2])
        )

        def taker(c, t):
            # blind: the finder doesn't see the second one until they part
            return (
                (0.3 + size * x(t) * 1.0, 0.5, size)
                if c == "phone" and t > (b2 + 0.15 if blind else b0 - 0.3)
                else None
            )

        a = [
            Fake(me, left, giver, bends((close, shut, 0.92)), 1),
            Fake(
                me if other else you,
                -left if other else int(r.choice([-1, 1])),
                taker,
                bends((b0 - 0.3, 0.15, 0.92), (b2 + 1.1, quick, 0.05)),
                -1,
            ),
        ]
        end = b2 + 4
        right = b2 + 1.1 if near else None
        if kind == "giver opens after the bump":
            a[0].bend, a[1].bend = (
                bends((close, shut, 0.92), (b2 + 1.1, quick, 0.05)),
                bends((b0 - 0.3, 0.15, 0.92)),
            )
            right = None
    return play(
        seed, a, grab, end, **how, start="phone" if kind == "to the laptop" else "laptop"
    ), right


GOOD = (
    "same hand",
    "a bump nobody saw",
    "opens before it is seen",
    "stays here",
    "hides while it opens",
    "to the laptop",
    "a hand rests at the laptop",
    "two people in view",
    "fist bump",
)
BAD = (
    "stranger opens there",
    "stranger makes a fist there",
    "stranger, my hand out of view",
    "my other hand",
    "my other hand, the first gone",
    "near miss of a fist bump",
    "giver opens after the bump",
)


def count(kind, n, first=0, **how):
    c, late = collections.Counter(), []
    goal = "laptop" if kind in ("to the laptop", "stays here") else "phone"
    for s in range(first, first + n):
        (end, t, said, g), right = story(kind, s, **how)
        gave = any(x[1] == "gave" for x in said)
        if kind == "giver opens after the bump" and not gave and how.get("rules", True):
            end = "void"  # then it is still the giver's
        c["void" if end == "void" else "landed" if end == goal else "stayed"] += 1
        c["refused once or more"] += bool(g and g.refused)
        c["bumped"] += gave
        if end == goal and right:
            late.append(t - right)
    return c, sorted(late)


if __name__ == "__main__":
    n, worse = int((sys.argv[1:] or ["100"])[0]), float((sys.argv[2:] or ["1"])[0])
    per = lambda v, of: f"{100 * v / max(1, n - of['void']):5.1f}%"
    print(
        f"{n} throws of each kind; every number is a share of these\n{'':32}{'lands, before':>14}{'lands, now':>12}{'told no':>9}{'bump':>8}   seconds from opening to landing, middle and slowest twentieth, before / now"
    )
    for kind in GOOD + BAD:
        (b, bl), (c, cl) = count(kind, n, rules=False, worse=worse), count(kind, n, worse=worse)
        q = lambda l: f"{l[len(l) // 2]:.2f} {l[len(l) * 19 // 20]:.2f}" if l else "-"
        print(
            f"{kind:32}{per(b['landed'], b):>14}{per(c['landed'], c):>12}{per(c['refused once or more'], c):>9}{per(c['bumped'], c):>8}   {q(bl)} / {q(cl)}",
            flush=True,
        )
