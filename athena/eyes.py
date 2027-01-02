"""Finds the hand in a camera picture, also when it is dark, small or half out of view."""

import math, sys, threading, time, types
from concurrent.futures import ThreadPoolExecutor
import cv2, numpy as np
from athena import hand

# brightens the dark parts, leaves the light ones
SHADOWS = (255 * (np.arange(256) / 255.0) ** 0.5).astype(np.uint8)


def finder():
    """MediaPipe, without the chart drawing and the sound recording it brings along: nothing here
    uses them, and they take more than half of its loading time."""
    chart, plot = types.ModuleType("matplotlib"), types.ModuleType("matplotlib.pyplot")
    chart.pyplot = plot
    empty = {
        k: v
        for k, v in {"matplotlib": chart, "matplotlib.pyplot": plot, "sounddevice": None}.items()
        if "mediapipe" not in sys.modules and k not in sys.modules
    }
    sys.modules.update(empty)
    try:
        import mediapipe
    except (ImportError, AttributeError):  # another version, which needs more of them
        for k in [k for k in sys.modules if k.partition(".")[0] == "mediapipe"] + list(empty):
            sys.modules.pop(k, None)
        import mediapipe
    for k, v in empty.items():
        if sys.modules.get(k, 0) is v:
            del sys.modules[k]  # whoever does need them gets the real ones
    from mediapipe.tasks.python import BaseOptions, vision

    return mediapipe, BaseOptions, vision


def together(*make):
    """Starts all lookers at the same time and gives them back in order."""
    with ThreadPoolExecutor(len(make)) as p:
        return [f.result() for f in [p.submit(m) for m in make]]


LIT = 105  # of 255: a room this light needs no brighter picture
DARK = 32  # of 255: at night without a lamp, after the camera has done its best
DIM = 80  # of 255: the lighter part of a room with a lamp on is well above this


def lighter(p):
    """How bright the lighter part of a picture is. A dark shirt in daylight still has a wall beside
    it; at night only a face in front of the screen is lit."""
    return float(np.percentile(p[::8, ::8].mean(2), 85))


def too_dark(pictures, told=False):
    """Whether these pictures, taken after the camera got used to the light, are all too dark to see
    a hand. told: the phone found the room dark. A phone that lies
    on its face finds that too, so a picture that is clearly light still says no."""
    return len(pictures) > 2 and all(
        float(p[::8, ::8].mean()) < DARK or lighter(p) < (DIM if told else DARK) for p in pictures
    )


def room(pictures):
    """For the diary: the middle brightness, that of the lighter part, and the noise between two
    pictures, which grows when a camera brightens a dark room."""
    if not pictures:
        return None
    a, b = pictures[-1], pictures[-2] if len(pictures) > 1 else pictures[-1]
    d = cv2.absdiff(a, b).mean(2)
    h, w = d.shape[0] // 16 * 16, d.shape[1] // 16 * 16
    return [
        round(float(a.mean())),
        round(lighter(a)),
        round(
            float(np.percentile(d[:h, :w].reshape(h // 16, 16, w // 16, 16).mean((1, 3)), 40)), 1
        ),
    ]


FINE = np.array([[1, -2, 1], [-2, 4, -2], [1, -2, 1]], np.float32)
# clean photos measure at most .7, those with the noise of a cheap webcam in the evening 2.2 and
# more
GRAINY = 1.5


def grain(im):
    """How grainy a picture is. Taken from its calmest quarter, so that hair and cloth don't count
    as noise."""
    d = np.abs(cv2.filter2D(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY), cv2.CV_32F, FINE))
    h, w = d.shape[0] // 24, d.shape[1] // 24
    b = d[: h * 24, : w * 24].reshape(h, 24, w, 24).mean((1, 3))
    b = b[b > 0]  # bars beside the picture are perfectly flat
    return float(np.percentile(b, 25)) * 0.2089 if b.size else 0.0


def calm(im):
    """Without the grain, but with its edges. The finder loses one hand in three to grain."""
    return cv2.bilateralFilter(cv2.GaussianBlur(im, (0, 0), 1.2), 7, 40, 5)


def crisp(im):
    """Harder edges. This finds other fists than the plain picture does, so the two take turns."""
    soft = cv2.GaussianBlur(im, (0, 0), 3)
    return cv2.addWeighted(im, 1.8, soft, -0.8, 0)


def shown(p, w):
    """0 to 1: how much a hand is held up to the camera, fingers above the wrist and its flat side
    to us. One that hangs down, lies on the desk or isn't a hand scores low.
    Measured on 394 photos of as many people: the biggest find was the right hand in 82 of 100, the
    one with the highest score in 98."""
    up, side = (p[0][1] - p[9][1]) * 0.75, p[0][0] - p[9][0]
    lift = up / (math.hypot(up, side) or 1)
    return max(0.0, min(1.0, (lift + 0.2) / 0.8)) * max(0.0, min(1.0, (hand.facing(w) - 0.2) / 0.5))


class Find(tuple):
    """(landmarks, world), and beside that which hand it is: 1 right, -1 left, or less when the
    finder was not sure. spot: how it has moved, see Moving."""

    # sure: a second, stricter look found an open hand in the same place, or did not; None: nobody
    # looked twice
    side, spot, sure = (
        0,
        None,
        None,
    )


class Moving:
    """Tells the hand that carries something from things that only look like one: a fold of cloth, a
    handle, or the other hand resting on the desk. Those keep still."""

    # a find this small must have moved first; and after this many seconds in one place it is
    # resting
    SMALL, STILL = (
        0.055,
        0.8,
    )
    # while the phone holds something, a hand that stays in one place this long is not the one that
    # carries; it is again once it has gone this far. One that came here meanwhile may wait longer
    # before it opens
    PARKED, TRAVEL, ARRIVED = (
        0.8,
        0.12,
        3,
    )
    # a quick hand is this far off in the next picture, or this long out of it, and is still the
    # same one
    JUMP, GAP = (
        0.55,
        0.4,
    )

    # seconds a hand that was open and closed is looked at before any other
    CLOSED = 1.0

    def __init__(self):
        self.holds = False
        # elsewhere: the phone holds it, so whatever carries has yet to arrive here
        self.spots, self.mine, self.elsewhere = (
            [],
            None,
            False,
        )

    def park(self, s, t):
        away = math.dist(s["base"], (s["x"], s["y"]))
        if not self.elsewhere:
            s["from"] = None
        elif s["from"] is None:
            s["from"] = s["x"], s["y"]
        elif math.dist(s["from"], (s["x"], s["y"])) > self.TRAVEL:
            s["came"] = True
        if away > (self.TRAVEL if s["parked"] else 0.05):
            s["base"], s["still"], s["parked"] = (s["x"], s["y"]), t, False
        elif self.elsewhere and t - s["still"] > (self.ARRIVED if s["came"] else self.PARKED):
            s["parked"] = True
        return s["parked"]

    def jumped(self, x, y, size, finds, t):
        """The moving hand that was seen a moment ago and is nowhere near its place now: this new
        find is where it went."""
        gone = lambda s: all(
            math.hypot(s["x"] - q[0][9][0], s["y"] - q[0][9][1]) > 0.2 for q in finds
        )
        near = [
            s
            for s in self.spots
            if s["alive"]
            and s["ours"]
            and not s["parked"]
            and 0 < t - s["t"] < self.GAP
            and math.hypot(s["x"] - x, s["y"] - y) < self.JUMP
            and 0.5 < size / s["size"] < 2
            and gone(s)
        ]
        return min(near, key=lambda s: math.hypot(s["x"] - x, s["y"] - y), default=None)

    def pick(self, finds, t):
        """finds: [(landmarks, world)]. Returns the one to follow, or None."""
        self.spots = [s for s in self.spots if t - s["t"] < (60 if s["rest"] else 3)]
        good = []
        for f in finds:
            p = f[0]
            x, y = (
                sum(p[i][0] for i in (0, 5, 9, 13, 17)) / 5,
                sum(p[i][1] for i in (0, 5, 9, 13, 17)) / 5,
            )
            size = math.hypot(p[0][0] - p[9][0], (p[0][1] - p[9][1]) * 0.75)
            near = [
                s
                for s in self.spots
                if math.hypot(s["x"] - x, s["y"] - y)
                < (0.05 if s["rest"] or t - s["t"] > 0.6 else 0.2)
                and 0.5 < size / s["size"] < 2
            ]
            s = min(near, key=lambda s: math.hypot(s["x"] - x, s["y"] - y), default=None)
            old = None if s else self.jumped(x, y, size, finds, t)
            if s is None:
                s = dict(
                    x=x,
                    y=y,
                    size=size,
                    t=t,
                    t0=t,
                    low=(x, y),
                    high=(x, y),
                    alive=False,
                    rest=False,
                    ours=False,
                    show=shown(*f),
                    base=(x, y),
                    still=t,
                    parked=False,
                    came=False,
                    opens=0,
                    shut=None,
                )
                s["from"] = None
                self.spots.append(s)
            if old:  # it is the same hand, so what is known of it stays
                s.update(
                    alive=True,
                    ours=True,
                    came=old["came"] or self.elsewhere,
                    show=old["show"],
                    holder=old.get("holder", False),
                    opens=old["opens"],
                    shut=old["shut"],
                )
                self.spots.remove(old)
                if self.mine is old:
                    self.mine = s
            if isinstance(f, Find):
                f.spot = s
            k = 0.5
            s["x"] += (x - s["x"]) * k
            s["y"] += (y - s["y"]) * k
            s["size"] += (size - s["size"]) * 0.2
            s["show"] += (shown(*f) - s["show"]) * 0.3
            fresh, s["t"] = t > s["t"], t  # close-ups may find it twice in one picture
            if Eyes.open(f[1]):
                s["opens"], s["shut"] = s["opens"] + fresh, None
            elif s["opens"] and hand.tucked(f[1]):
                s["opens"], s["shut"] = 0, t
            s["low"] = min(s["low"][0], s["x"]), min(s["low"][1], s["y"])
            s["high"] = max(s["high"][0], s["x"]), max(s["high"][1], s["y"])
            if math.dist(s["low"], s["high"]) > 0.06:
                s["alive"], s["rest"] = True, False
            if t - s["t0"] > 3:  # looks again every 3 seconds: a hand that was put down rests too
                if s["alive"] and math.dist(s["low"], s["high"]) < 0.02:
                    s["alive"], s["rest"] = False, True
                s["t0"], s["low"], s["high"] = t, (s["x"], s["y"]), (s["x"], s["y"])
            elif not s["alive"] and t - s["t0"] > self.STILL:
                s["rest"] = True
            if s.get("holder") and not self.elsewhere:
                # it waits with the thing, for a fist bump or while its person reads; that is no
                # hand lying about
                s["rest"], s["alive"] = (
                    False,
                    True,
                )
            s["ours"] |= s["alive"]
            if self.park(s, t):
                if self.mine is s:
                    self.mine = None
                continue
            if s["alive"] or size > self.SMALL:
                good.append(
                    (
                        self.holds
                        and not self.elsewhere
                        and s is self.mine
                        and not s["rest"]
                        and s["alive"],
                        # two people: whoever closes an open hand means it, though the other one's
                        # open hand is easier to see
                        not self.holds and s["shut"] is not None and t - s["shut"] < self.CLOSED,
                        s["alive"],
                        round(s["show"] * 3),
                        s is self.mine and not s["rest"],
                        not s["rest"],
                        s is self.mine,
                        size,
                        id(s),
                        f,
                        s,
                    )
                )
        if not good:
            return None
        best = max(good, key=lambda g: g[:8])
        self.mine = best[10]
        return best[9]

    def resting(self):
        return bool(self.mine and self.mine["rest"])

    def thing(self):
        return self.resting() and not self.mine["ours"]  # it never moved at all

    def give(self, x, y):
        """The thing went to another hand: from now on that one is followed. x, y: 0..1 of the
        picture."""
        s = min(self.spots, key=lambda s: math.hypot(s["x"] - x, s["y"] - y), default=None)
        if not s or math.hypot(s["x"] - x, s["y"] - y) > 0.15:
            return False
        for q in self.spots:
            q["holder"] = False
        self.mine = s
        s.update(alive=True, rest=False, ours=True, parked=False, holder=True)
        return True

    def second(self, t):
        """Another hand that moves is in the picture, so both are looked at: it may get a fist
        bump."""
        return any(
            s is not self.mine and s["alive"] and not s["parked"] and t - s["t"] < 0.6
            for s in self.spots
        )

    def doubtful(self):
        # better look on: the hand that means it may not be found yet
        return bool(self.mine) and self.mine["show"] < 0.5 and not self.holds

    def grabbed(self):
        self.holds = True
        if self.mine:
            self.mine["ours"] = self.mine["holder"] = True


class Newest:
    """Always the newest camera picture. A camera keeps a few in a queue, so a busy laptop would
    otherwise follow where the hand was most of a second ago."""

    def __init__(self, cap, again=None):
        """again(stopped): opens a camera that came loose once more, or gives None. Until it is back
        the pictures are grey, so that the other camera can go on alone."""
        self.cap, self.n, self.seen, self.now, self.off, self.new = (
            cap,
            0,
            0,
            (True, None),
            False,
            threading.Condition(),
        )
        self.again, self.loose, self.shape, self.times = again, 0, None, 0
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self):
        while not self.off:
            got = self.cap.read()
            if got[0]:
                self.loose, self.shape = 0, got[1].shape
            elif self.again and self.shape and not self.off:
                self.loose = self.loose or time.time()
                if time.time() - self.loose > 0.5:
                    self.come_back()
                time.sleep(0.02)
                continue
            with self.new:
                self.now = got
                self.n += 1
                self.new.notify_all()
            if not got[0]:
                time.sleep(0.02)

    def come_back(self):
        """Tries it up to three times in one throw."""
        self.cap.release()
        self.times += 1
        cap = None
        try:
            cap = self.again(lambda: self.off) if self.times < 4 else None
        except Exception:
            pass
        if cap:
            self.cap, self.loose = cap, 0
        else:
            self.again = None

    def read(self):
        with self.new:
            if not self.new.wait_for(
                lambda: self.n > self.seen or self.off, 0.25 if self.again and self.shape else 1.5
            ):
                return (
                    (True, np.full(self.shape, 110, np.uint8))
                    if self.again and self.shape
                    else (False, None)
                )
            self.seen = self.n
            return self.now

    def release(self):
        self.off = True
        self.thread.join(1.5)
        with self.new:
            self.new.notify_all()
        self.cap.release()


class Eyes:
    """video: follows the hands it has found, quickly. stills: several close-up lookers that work at
    the same time. All take a BGR picture and give a MediaPipe result.
    one: follows a single hand in half the time, because it never searches for a second one. It is
    used while something is carried."""

    def __init__(self, video, stills, one=None, strict=None):
        # strict: a looker that rarely imagines a hand; brushed: something came right up to the hand
        # that carries
        self.strict, self.near, self.brushed = (
            strict,
            None,
            False,
        )
        self.one, self.on, self.holding, self.wide = one, False, False, None
        self.other, self.met = None, -9  # the second hand as it was last found, and when
        # pairs: while one hand carries, a second one that moves is followed as well; every hand of
        # the last picture; both: two hands can say something together
        self.all, self.both, self.pairs = (
            [],
            False,
            False,
        )
        self.video, self.stills, self.last, self.lost, self.turn, self.moving = (
            video,
            stills,
            None,
            99,
            0,
            Moving(),
        )
        self.cost, self.n, self.dim = 0, 0, True
        self.pool = ThreadPoolExecutor(len(stills))

    def look(self, frame, ms):
        """Returns (landmarks as (x, y), 0..1 of the whole picture; world landmarks as (x, y, z)),
        or None."""
        began = time.perf_counter()
        try:
            return self._look(frame, ms)
        finally:
            self.cost += (time.perf_counter() - began - self.cost) * 0.15

    CRISP = True
    # seconds a picture; above this the laptop is busy or saving power, and looking often beats
    # looking everywhere
    SLOW = 0.05

    def _look(self, frame, ms):
        if self.n % 15 == 0:
            self.grainy = grain(frame) > GRAINY
        if self.grainy:
            frame = calm(frame)  # before it is brightened, which would brighten the grain too
        if self.n % 15 == 0:
            # in a light room the brighter picture hides more fists than it shows
            self.dim = lighter(frame) < LIT
        im = cv2.LUT(frame, SHADOWS) if self.dim else frame
        H, W = self.shape = im.shape[:2]
        self.n += 1
        slow = self.cost > self.SLOW
        if self.holding and self.one and self.last and self.lost < 3 and not self.moving.resting():
            found = self.follow(im, ms, W, H)
            if found:
                return self.keep(found, W, H)
        self.near, self.brushed = None, False
        if self.wide:
            self.wide.result()
            self.wide = None  # its looker is needed below
        self.on = False  # another hand may be followed after this
        # first only where the hand just was; now and then everywhere, for the other hand
        if (
            slow
            and self.last
            and self.lost < 3
            and self.n % 6
            and not (self.both and len(self.all) > 1)
        ):
            finds = self.all = self.close(self.stills[0], im, *self.around(), 0)
            found = self.moving.pick(finds, ms / 1000)
            if found and not self.moving.resting():
                return self.keep(found, W, H)
        finds = self.all = self.read(self.video(im, ms), 0, 0, W, H, W, H)
        found = self.moving.pick(finds, ms / 1000)
        # nothing, or only something resting or not held up: look closer. A closed, blurred or dark
        # fist is seldom found at the first look.
        if not found or self.moving.resting() or self.moving.doubtful():
            grid = [
                (x, y, W // 2, H * 5 // 8, 0) for x in (W // 4, 0, W // 2) for y in (0, H * 3 // 8)
            ]
            # where it just was, also turned on its side
            spots = (
                [(*self.around(), 0), (*self.around(3.6), 1)]
                if self.last and self.lost < 20
                else []
            )
            if slow:
                spots = spots[:1]
            while len(spots) < (2 if slow else len(self.stills)):
                spots.append(grid[self.turn % 6])
                self.turn += 1
            if self.n % 2 and self.CRISP:
                im = crisp(im)
            more = [
                f
                for part in self.pool.map(lambda s, q: self.close(s, im, *q), self.stills, spots)
                for f in part
            ]
            self.all = finds + more
            if more:
                found = self.moving.pick(finds + more, ms / 1000) or found
        return self.keep(found, W, H)

    MET = 0.5  # seconds the second hand is still known after it was last found

    def follow(self, im, ms, W, H):
        """Only the hand that carries, in every picture, so what it holds never stutters. Meanwhile
        another looker searches for a second one, in a picture where the first is painted over:
        two fists that touch look like one hand to the finder, and it would name either of them."""
        t = ms / 1000
        other = self.other if self.pairs and t - self.met < self.MET else None
        only = im
        if not self.on:  # it starts with the hand it was, not with another one in the picture
            x, y, w, h = self.last
            a, b, c, d = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
            only = np.full_like(im, 110)
            only[b:d, a:c] = im[b:d, a:c]
            if other:
                only = self.without(only, other, W, H)
        finds = self.read(self.one(only, ms), 0, 0, W, H, W, H)
        fresh = []
        if finds and other and self.taken(finds[0], other):
            finds = []  # it slipped over to the other hand
        if not finds and other:
            finds = [
                f
                for f in self.close(
                    self.stills[0], self.without(im, other, W, H), *self.around(), 0
                )
                if not self.taken(f, other)
            ][:1]
            self.on = False
        else:
            self.on = bool(finds)
        if not finds:
            return None
        if self.wide and self.wide.done():
            fresh = [f for f in self.wide.result() if self.apart(f, finds[0]) > 0.55]
            self.wide = None  # it saw the carrying hand too, where it was a moment ago
        if fresh:
            self.other, self.met = max(fresh, key=lambda f: math.dist(f[0][0], f[0][9])), t
        if not self.wide and (
            self.n % 2 if self.pairs and not other else self.pairs or self.n % 6 == 0
        ):
            self.wide = (
                self.pool.submit(self.second, im, finds[0], other, self.n // 2 % 2, W, H)
                if self.pairs
                else self.pool.submit(self.close, self.stills[-1], im, 0, 0, W, H, 0)
            )
        self.brushed = self.pairs and self.brush(im, finds[0], W, H)
        self.all = finds + fresh
        found = self.moving.pick(self.all, t)
        if (
            found is not finds[0]
            and self.pairs
            and not self.moving.elsewhere
            and not finds[0].spot["rest"]
        ):
            found = finds[0]
            self.moving.mine = found.spot  # a second hand that comes in doesn't take it over
        self.on = self.on and found is finds[0] and not self.moving.resting()
        return found if found and not self.moving.resting() else None

    def second(self, im, first, other, near, W, H):
        """Every other hand: near the second one when it is known, else by turns around the first
        and in the whole picture, where a small fist is easily missed."""
        f = other or first
        long = (
            math.hypot((first[0][0][0] - first[0][9][0]) * W, (first[0][0][1] - first[0][9][1]) * H)
            or 1
        )
        side = int(max(150, long * (5 if other else 9)))
        (x, y) = self.middle(f)
        box = (
            (int(x * W - side / 2), int(y * H - side / 2), side, side)
            if other or near
            else (0, 0, W, H)
        )
        im = self.without(im, first, W, H, True)
        finds = self.close(self.stills[-1], im, *box, 0)
        for g in finds:
            if self.strict and self.open(g[1]):
                g.sure = self.twice(g, im, W, H)
        return finds

    def twice(self, f, im, W, H):
        """Is this open hand real? The finder has to find low, so it also imagines hands in arms,
        necks and cloth. Asked again, strictly and close up,
        it found an open hand in the middle in 99 of 100 photos of real ones, and in 9 of 100
        imagined ones, most of which were real hands half out of the picture."""
        x, y = self.middle(f)
        s = int(
            max(90, 4.4 * math.hypot((f[0][0][0] - f[0][9][0]) * W, (f[0][0][1] - f[0][9][1]) * H))
        )
        finds = self.read(
            self.strict(self.cut(im, int(x * W - s / 2), int(y * H - s / 2), s, s)),
            0,
            0,
            1,
            1,
            1,
            1,
        )
        return any(math.dist(self.middle(g), (0.5, 0.5)) < 0.15 and self.open(g[1]) for g in finds)

    @staticmethod
    def open(w):
        d = lambda i: math.dist(w[i], w[0])
        return sum(d(a) > 1.15 * d(b) for a, b in ((8, 6), (12, 10), (16, 14), (20, 18))) >= 3

    # palms around the hand; how much a spot must change; and which share of them: 0 when nothing
    # comes, up to .05 when something passes at a distance, more when it touches
    AROUND = (
        1.5,
        25,
        0.06,
    )

    def brush(self, im, f, W, H):
        """Something moves right beside the hand that carries: a second fist, perhaps, that is too
        blurred to be found."""
        k = 160 / W
        small = cv2.cvtColor(
            cv2.resize(im, (160, int(H * k)), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY
        ).astype(np.int16)
        p = np.array([(x * W * k, y * H * k) for x, y in f[0]], np.float32)
        long = float(np.linalg.norm(p[0] - p[9])) or 1
        mine = np.zeros(small.shape, np.uint8)
        cv2.fillConvexPoly(mine, cv2.convexHull(p).astype(np.int32), 1)
        cv2.polylines(mine, [cv2.convexHull(p).astype(np.int32)], True, 1, max(1, int(long * 0.6)))
        cv2.line(
            mine,
            tuple(map(int, p[0])),
            tuple(map(int, p[0] + (p[0] - p[[5, 9, 13, 17]].mean(0)) * 4)),
            1,
            max(1, int(long * 1.4)),
        )
        ring = np.zeros(small.shape, np.uint8)
        cv2.circle(
            ring, tuple(map(int, p[[5, 9, 13, 17]].mean(0))), int(long * self.AROUND[0]), 1, -1
        )
        was, self.near = self.near, (small, mine)
        if was is None or was[0].shape != small.shape:
            return False
        look = (ring == 1) & (mine == 0) & (was[1] == 0)
        return bool(
            look.sum() > 30
            and (np.abs(small - was[0]) > self.AROUND[1])[look].mean() > self.AROUND[2]
        )

    @staticmethod
    def middle(f):
        return sum(f[0][i][0] for i in (0, 5, 9, 13, 17)) / 5, sum(
            f[0][i][1] for i in (0, 5, 9, 13, 17)
        ) / 5

    @staticmethod
    def apart(f, g):
        """How far two hands are from each other, in palms."""
        long = lambda f: math.hypot(f[0][0][0] - f[0][9][0], (f[0][0][1] - f[0][9][1]) * 0.75)
        (a, b), (c, d) = Eyes.middle(f), Eyes.middle(g)
        return math.hypot(a - c, (b - d) * 0.75) / (max(long(f), long(g)) or 1)

    def taken(self, f, other):
        """This find is where the second hand is, not where the carrying one was."""
        x, y, w, h = self.last
        H, W = self.shape
        a, b = self.middle(f)
        mine = math.hypot(a * W - x - w / 2, b * H - y - h / 2)
        c, d = self.middle(other)
        return math.hypot((a - c) * W, (b - d) * H) < mine * 0.7

    @staticmethod
    def without(im, f, W, H, arm=False):
        """The picture with this hand painted over, and with the arm it hangs on, which is taken for
        one more hand otherwise."""
        p = np.array([(x * W, y * H) for x, y in f[0]], np.float32)
        out = im.copy()
        hull = cv2.convexHull(p).astype(np.int32)
        way = p[0] - p[[5, 9, 13, 17]].mean(0)
        long = float(np.linalg.norm(p[0] - p[9]))
        grey = (110, 110, 110)
        cv2.fillConvexPoly(out, hull, grey)
        cv2.polylines(out, [hull], True, grey, max(1, int(long * 0.16)))
        if arm:
            cv2.line(
                out,
                tuple(map(int, p[0])),
                tuple(map(int, p[0] + way * 2.5)),
                grey,
                max(1, int(long * 0.95)),
            )
        return out

    def give(self, x, y):
        """The thing went to the hand at x, y: from the next picture on that one is followed."""
        if not self.moving.give(x, y):
            return False
        self.other, was = None, self.other
        self.on = False
        if was and math.dist(self.middle(was), (x, y)) < 0.2:
            self.keep(was, *self.shape[::-1])
        return True

    def around(self, wide=4.6):
        """Where the hand just was, with the arm and what is behind it. A fist alone, filling the
        close-up, was found in 78 of 100 photos; with this much around it in 98."""
        x, y, w, _ = self.last
        side = int(w * wide / 2.6)
        return x - (side - w) // 2, y - (side - w) // 2, side, side

    def keep(self, found, W, H):
        if found:
            xs, ys = [p[0] * W for p in found[0]], [p[1] * H for p in found[0]]
            side = int(max(120, 2.6 * max(max(xs) - min(xs), max(ys) - min(ys))))
            self.last = (
                int((max(xs) + min(xs) - side) / 2),
                int((max(ys) + min(ys) - side) / 2),
                side,
                side,
            )
            self.lost = 0
        else:
            self.lost += 1
        return found

    def close(self, still, im, x, y, w, h, side):
        H, W = im.shape[:2]
        q = self.cut(im, x, y, w, h)
        if not side:
            return self.read(still(q), x, y, w, h, W, H)
        # turned a quarter to the left, so the find is turned back
        r = still(np.ascontiguousarray(np.rot90(q)))
        return Eyes.sided(
            r,
            [
                (
                    [((x + (1 - p.y) * w) / W, (y + p.x * h) / H) for p in a],
                    [(-p.y, p.x, p.z) for p in b],
                )
                for a, b in zip(r.hand_landmarks, r.hand_world_landmarks)
            ],
        )

    @staticmethod
    def cut(im, x, y, w, h):
        """A close-up. Past the edge of the picture it is grey, which helps with a hand that is half
        out."""
        H, W = im.shape[:2]
        out = np.full((h, w, 3), 110, np.uint8)
        a, b, c, d = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
        if c > a and d > b:
            out[b - y : d - y, a - x : c - x] = im[b:d, a:c]
        return out

    @staticmethod
    def read(r, x, y, w, h, W, H):
        return Eyes.sided(
            r,
            [
                ([((x + p.x * w) / W, (y + p.y * h) / H) for p in a], [(p.x, p.y, p.z) for p in b])
                for a, b in zip(r.hand_landmarks, r.hand_world_landmarks)
            ],
        )

    @staticmethod
    def sided(r, finds):
        """The finder names a hand rightly in a plain picture, like this camera's: in 352 of 359
        photos of open palms, going by where the thumb is. In a mirror's it says the other one, see
        Catch.java."""
        finds = [Find(f) for f in finds]
        for f, said in zip(finds, getattr(r, "handedness", None) or ()):
            if said:
                f.side = said[0].score * (1 if said[0].category_name == "Right" else -1)
        return finds
